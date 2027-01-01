#!/usr/bin/env python3
"""Validate objective Markdown constraints required by the polish skill."""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
from pathlib import Path


FENCE_RE = re.compile(r"^\s*(`{3,}|~{3,})")
HEADING_RE = re.compile(r"^(#{1,6})\s+(.+?)\s*$")
LIST_RE = re.compile(r"^(\s*)(?:[-+*]|\d+[.)])\s+(.+?)\s*$")
NUMBERED_TITLE_RE = re.compile(
    r"^(?:\d+(?:\.\d+)*(?:[.、．)）]\s*|\s+|$)|"
    r"[一二三四五六七八九十百]+(?:[、.．)）]\s*|\s+|$)|"
    r"[（(][一二三四五六七八九十百\d]+[）)]|第[一二三四五六七八九十百\d]+[章节部分])\s*"
)
DASH_CHARACTERS = ("—", "–", "―")
FORBIDDEN_QUOTE_CHARACTERS = ('"', "“", "”", "‘", "’", "＂")
OPENING_QUOTES = {"「": "」", "『": "』"}
CLOSING_QUOTES = {"」": "「", "』": "『"}
INLINE_CODE_RE = re.compile(r"`+[^`\n]*`+")
LINK_DESTINATION_RE = re.compile(r"\]\((?:[^()]|\([^()]*\))*\)")
HTML_TAG_RE = re.compile(r"</?[A-Za-z][^>\n]*>")
INLINE_MATH_RE = re.compile(r"(?<!\\)\$(?!\s)[^$\n]+(?<!\s)\$")
MDX_IMPORT_EXPORT_RE = re.compile(r"^(?:import|export)\s+")
PURE_LINK_RE = re.compile(r"^(?:\[[^\]]+\]\([^)\s]+\)|<https?://[^>\s]+>|https?://\S+)$")
CROSS_SECTION_RE = re.compile(r"见「[^」]+」")
CJK_RE = re.compile(r"[\u4e00-\u9fff]")
DIFF_HUNK_RE = re.compile(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,(\d+))? @@")

Issue = tuple[int, str, bool]  # (line_number, message, always_report)


def record(issues: list[Issue], line: int, message: str, *, always_report: bool = False) -> None:
    issues.append((line, message, always_report))


def validate_title(issues: list[Issue], line: int, title: str) -> None:
    value = title.strip().strip("\"'")
    if NUMBERED_TITLE_RE.match(value):
        record(issues, line, "标题不能带序号")
    if "`" in value or "<code>" in value:
        record(issues, line, "标题不能使用行内代码")
    if ":" in value or "：" in value:
        record(issues, line, "标题不能使用冒号")
    if any(character in value for character in DASH_CHARACTERS):
        record(issues, line, "标题不能使用破折号")


def visible_lines(lines: list[str]) -> tuple[list[tuple[int, str]], bool]:
    visible: list[tuple[int, str]] = []
    fence_char = ""
    fence_size = 0

    for number, line in enumerate(lines, 1):
        match = FENCE_RE.match(line)
        if match:
            marker = match.group(1)
            if not fence_char:
                fence_char = marker[0]
                fence_size = len(marker)
            elif marker[0] == fence_char and len(marker) >= fence_size:
                fence_char = ""
                fence_size = 0
            continue
        if not fence_char:
            visible.append((number, line))

    return visible, bool(fence_char)


def mask_protected_spans(line: str) -> str:
    """Mask inline code, link destinations, HTML/JSX tags, and inline math."""

    masked = INLINE_CODE_RE.sub(lambda match: " " * len(match.group(0)), line)
    masked = LINK_DESTINATION_RE.sub(
        lambda match: "]" + " " * (len(match.group(0)) - 1), masked
    )
    masked = HTML_TAG_RE.sub(lambda match: " " * len(match.group(0)), masked)
    return INLINE_MATH_RE.sub(lambda match: " " * len(match.group(0)), masked)


def validate_quotes(issues: list[Issue], lines: list[tuple[int, str]]) -> None:
    quote_stack: list[tuple[str, int]] = []

    for number, line in lines:
        text = mask_protected_spans(line)
        if any(character in text for character in FORBIDDEN_QUOTE_CHARACTERS):
            record(issues, number, "正文自然语言引号统一使用「」")

        for character in text:
            if character in OPENING_QUOTES:
                quote_stack.append((character, number))
                continue
            if character not in CLOSING_QUOTES:
                continue
            expected_opening = CLOSING_QUOTES[character]
            if not quote_stack:
                record(issues, number, "引号缺少开头")
            elif quote_stack[-1][0] != expected_opening:
                record(issues, number, "引号嵌套或配对错误")
            else:
                quote_stack.pop()

    for opening, number in quote_stack:
        record(
            issues,
            number,
            f"引号 {opening}{OPENING_QUOTES[opening]} 没有闭合",
            always_report=True,
        )


def validate_lists(issues: list[Issue], lines: list[tuple[int, str]]) -> None:
    stack: list[tuple[int, list[dict[str, object]]]] = []

    def flush_group(items: list[dict[str, object]]) -> None:
        if len(items) < 2:
            return
        if all(bool(item["pure_link"]) for item in items):
            return
        is_cjk = any(bool(item["is_cjk"]) for item in items)
        colon = "：" if is_cjk else ":"
        semicolon = "；" if is_cjk else ";"
        period = "。" if is_cjk else "."
        semicolon_msg = "列表非末项应以中文分号结尾" if is_cjk else "英文列表非末项应以英文分号结尾"
        period_msg = "列表末项应以中文句号结尾" if is_cjk else "英文列表末项应以英文句号结尾"
        for item in items[:-1]:
            text = str(item["text"])
            if bool(item["has_children"]) and text.endswith(colon):
                continue
            if not text.endswith(semicolon):
                record(issues, int(item["line"]), semicolon_msg)
        last = items[-1]
        last_text = str(last["text"])
        if bool(last["has_children"]) and last_text.endswith(colon):
            return
        if not last_text.endswith(period):
            record(issues, int(last["line"]), period_msg)

    def pop_while(condition) -> None:
        while stack and condition(stack[-1][0]):
            _, items = stack.pop()
            flush_group(items)

    for number, line in lines:
        if not line.strip():
            continue
        match = LIST_RE.match(line)
        if not match:
            indent = len((line[: len(line) - len(line.lstrip(" \t"))]).replace("\t", "    "))
            if stack and indent > stack[-1][0]:
                # Indented continuation line belongs to the latest list item.
                last_item = stack[-1][1][-1]
                cont_text = line.strip()
                last_item["text"] = cont_text
                last_item["pure_link"] = False
                last_item["is_cjk"] = bool(last_item["is_cjk"]) or bool(
                    CJK_RE.search(mask_protected_spans(cont_text))
                )
                continue
            pop_while(lambda _level_indent: True)
            continue

        indent = len(match.group(1).replace("\t", "    "))
        text = match.group(2).strip()
        item: dict[str, object] = {
            "line": number,
            "text": text,
            "pure_link": bool(PURE_LINK_RE.match(text)),
            "has_children": False,
            "is_cjk": bool(CJK_RE.search(mask_protected_spans(text))),
        }
        pop_while(lambda level_indent: level_indent > indent)
        if stack and indent > stack[-1][0]:
            stack[-1][1][-1]["has_children"] = True
            stack.append((indent, [item]))
        elif stack and indent == stack[-1][0]:
            stack[-1][1].append(item)
        else:
            stack.append((indent, [item]))

    pop_while(lambda _level_indent: True)


def parse_line_ranges(specs: list[str]) -> list[tuple[int, int]]:
    ranges: list[tuple[int, int]] = []
    for spec in specs:
        for part in spec.split(","):
            token = part.strip()
            if not token:
                continue
            if "-" in token:
                start_raw, end_raw = token.split("-", 1)
                start, end = int(start_raw), int(end_raw)
                if start <= 0 or end < start:
                    raise ValueError(f"invalid line range: {token}")
                ranges.append((start, end))
            else:
                line = int(token)
                if line <= 0:
                    raise ValueError(f"invalid line number: {token}")
                ranges.append((line, line))
    return ranges


def parse_diff_added_lines(diff_text: str) -> list[tuple[int, int]]:
    ranges: list[tuple[int, int]] = []
    for line in diff_text.splitlines():
        match = DIFF_HUNK_RE.match(line)
        if not match:
            continue
        start = int(match.group(1))
        count = int(match.group(2)) if match.group(2) is not None else 1
        if count > 0:
            ranges.append((start, start + count - 1))
    return ranges


def get_changed_line_ranges(path: Path) -> list[tuple[int, int]] | None:
    """Return added/modified line ranges for tracked files, or None for untracked files."""
    cwd = str(path.resolve().parent)
    name = path.resolve().name
    tracked = subprocess.run(
        ["git", "ls-files", "--error-unmatch", "--", name],
        cwd=cwd,
        capture_output=True,
        text=True,
        check=False,
    )
    if tracked.returncode != 0:
        return None

    diff_head = subprocess.run(
        ["git", "diff", "HEAD", "-U0", "--", name],
        cwd=cwd,
        capture_output=True,
        text=True,
        check=False,
    )
    if diff_head.returncode == 0:
        return parse_diff_added_lines(diff_head.stdout)

    # Fallback when HEAD is unavailable (e.g. unborn branch).
    ranges: list[tuple[int, int]] = []
    for cmd in (
        ["git", "diff", "-U0", "--", name],
        ["git", "diff", "--cached", "-U0", "--", name],
    ):
        proc = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, check=False)
        if proc.returncode == 0:
            ranges.extend(parse_diff_added_lines(proc.stdout))
    return ranges


def format_issues(
    path: Path,
    issues: list[Issue],
    line_ranges: list[tuple[int, int]] | None = None,
) -> list[str]:
    results: list[str] = []
    for line_number, message, always_report in issues:
        if line_ranges is not None and not always_report:
            if not any(start <= line_number <= end for start, end in line_ranges):
                continue
        results.append(f"{path}:{line_number}: {message}")
    return results


def validate(path: Path, line_ranges: list[tuple[int, int]] | None = None) -> list[str]:
    issues: list[Issue] = []
    lines = path.read_text(encoding="utf-8").splitlines()
    visible, unclosed_fence = visible_lines(lines)

    if unclosed_fence:
        record(issues, len(lines), "代码围栏没有闭合", always_report=True)

    frontmatter_end = 0
    has_frontmatter_title = False
    if lines and lines[0].strip() == "---":
        for index in range(1, len(lines)):
            if lines[index].strip() == "---":
                frontmatter_end = index + 1
                break
            title_match = re.match(r"^title:\s*(.+?)\s*$", lines[index])
            if title_match:
                has_frontmatter_title = True
                validate_title(issues, index + 1, title_match.group(1))

    is_mdx = path.suffix.lower() == ".mdx"
    previous_heading_level = 1 if has_frontmatter_title else 0
    h1_count = 0
    body_lines: list[tuple[int, str]] = []

    for number, line in visible:
        if number <= frontmatter_end:
            continue
        if is_mdx and MDX_IMPORT_EXPORT_RE.match(line):
            continue
        body_lines.append((number, line))
        masked = mask_protected_spans(line)
        if any(character in masked for character in DASH_CHARACTERS):
            record(issues, number, "正文不能使用破折号")
        if "其他" in masked:
            record(issues, number, "统一使用「其它」")
        if CROSS_SECTION_RE.search(masked):
            record(issues, number, "避免句内跨节跳转，把内容在当前句内说清")
        heading_match = HEADING_RE.match(line)
        if not heading_match:
            continue
        level = len(heading_match.group(1))
        title = heading_match.group(2).rstrip("#").strip()
        validate_title(issues, number, title)
        if level == 1:
            h1_count += 1
            if has_frontmatter_title:
                record(issues, number, "frontmatter 已提供文章标题，正文不能再使用一级标题")
            elif h1_count > 1:
                record(issues, number, "正文只能有一个一级标题")
        if level > 3:
            record(issues, number, "标题层级不能超过三级")
        if previous_heading_level and level > previous_heading_level + 1:
            record(issues, number, "标题层级不能跳级")
        previous_heading_level = level

    validate_quotes(issues, body_lines)
    validate_lists(issues, body_lines)
    return format_issues(path, issues, line_ranges=line_ranges)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Validate objective Markdown constraints required by the polish skill."
    )
    parser.add_argument("files", nargs="+", help="Markdown or MDX file paths to validate")
    parser.add_argument(
        "--changed",
        action="store_true",
        help="Only report line-scoped errors on lines added or modified in git diff (structural unclosed errors are always reported)",
    )
    parser.add_argument(
        "--lines",
        action="append",
        default=[],
        help="Only report line-scoped errors within line ranges such as '10-30,45'",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    explicit_ranges: list[tuple[int, int]] | None = None
    if args.lines:
        try:
            explicit_ranges = parse_line_ranges(args.lines)
        except ValueError as error:
            print(f"invalid --lines value: {error}", file=sys.stderr)
            return 2

    has_failure = False
    for raw in args.files:
        path = Path(raw)
        if not path.is_file():
            print(f"file not found: {path}", file=sys.stderr)
            return 2

        target_ranges = explicit_ranges
        if args.changed:
            changed_ranges = get_changed_line_ranges(path)
            if changed_ranges is not None:
                if target_ranges is None:
                    target_ranges = changed_ranges
                else:
                    target_ranges = target_ranges + changed_ranges

        errors = validate(path, line_ranges=target_ranges)
        if errors:
            has_failure = True
            print("\n".join(errors), file=sys.stderr)
        else:
            print(f"validation passed: {path}")

    return 1 if has_failure else 0


if __name__ == "__main__":
    raise SystemExit(main())
