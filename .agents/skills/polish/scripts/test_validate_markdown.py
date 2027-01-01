#!/usr/bin/env python3
"""Unit tests for validate_markdown.py."""

from __future__ import annotations

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
SCRIPT_PATH = SCRIPT_DIR / "validate_markdown.py"
sys.path.insert(0, str(SCRIPT_DIR))

import validate_markdown as vm  # noqa: E402


class ValidateMarkdownTests(unittest.TestCase):
    def validate_text(self, content: str, suffix: str = ".md") -> list[str]:
        with tempfile.TemporaryDirectory() as tmpdir:
            path = Path(tmpdir) / f"sample{suffix}"
            path.write_text(content, encoding="utf-8")
            return vm.validate(path)

    def test_valid_document_passes(self) -> None:
        content = """---
title: 示例文档
---

## 背景

这里使用「中文引号」，也统一写其它内容。

- 第一项；
- 第二项。
"""
        self.assertEqual(self.validate_text(content), [])

    def test_title_and_body_rules(self) -> None:
        content = """# 1. 标题：含 `code`

#### 四级标题

正文用了其他写法——以及“弯引号”。

参考细节见「另一节」。
"""
        errors = self.validate_text(content)
        joined = "\n".join(errors)
        self.assertIn("标题不能带序号", joined)
        self.assertIn("标题不能使用冒号", joined)
        self.assertIn("标题不能使用行内代码", joined)
        self.assertIn("标题层级不能超过三级", joined)
        self.assertIn("统一使用「其它」", joined)
        self.assertIn("正文不能使用破折号", joined)
        self.assertIn("正文自然语言引号统一使用「」", joined)
        self.assertIn("避免句内跨节跳转", joined)

    def test_mdx_import_and_jsx_attributes_are_exempt(self) -> None:
        content = """---
title: MDX 示例
---

import { Demo } from "./Demo";
export const meta = { name: "demo" };

## 示例

<Demo title="hello" mode='compact' />

公式 $a = "x"$ 与行内代码 `const s = "ok"` 不应误报。
"""
        self.assertEqual(self.validate_text(content, suffix=".mdx"), [])

    def test_list_semicolon_and_period_enforced(self) -> None:
        content = """## 列表

- 第一项。
- 第二项；
"""
        errors = self.validate_text(content)
        self.assertTrue(any("列表非末项应以中文分号结尾" in e for e in errors))
        self.assertTrue(any("列表末项应以中文句号结尾" in e for e in errors))

    def test_pure_link_reference_list_is_exempt(self) -> None:
        content = """## 参考资料

- [官方文档](https://example.com/docs)
- [源码仓库](https://example.com/repo)
- <https://example.com/spec>
"""
        self.assertEqual(self.validate_text(content), [])

    def test_nested_list_parent_with_colon_and_continuation_line(self) -> None:
        content = """## 嵌套列表

- 第一项：
  - 子项一；
  - 子项二。
- 第二项包含
  缩进续行。
"""
        self.assertEqual(self.validate_text(content), [])

    def test_english_list_semicolon_period_and_nested_colon(self) -> None:
        content = """## English list

- First item:
  - Nested item one;
  - Nested item two.
- Second item.
"""
        self.assertEqual(self.validate_text(content), [])

    def test_english_and_chinese_list_punctuation_mismatch(self) -> None:
        en_bad = """## English list

- First item.
- Second item;
"""
        en_errors = self.validate_text(en_bad)
        self.assertTrue(any("英文列表非末项应以英文分号结尾" in e for e in en_errors))
        self.assertTrue(any("英文列表末项应以英文句号结尾" in e for e in en_errors))

        zh_mixed = """## 中文列表

- 第一项;
- 第二项.
"""
        zh_errors = self.validate_text(zh_mixed)
        self.assertTrue(any("列表非末项应以中文分号结尾" in e for e in zh_errors))
        self.assertTrue(any("列表末项应以中文句号结尾" in e for e in zh_errors))

    def test_lines_option_filters_out_of_scope_errors(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            path = Path(tmpdir) / "partial.md"
            path.write_text(
                "## 标题\n\n历史“弯引号”。\n\n合规改动行。\n\n范围内用了其他。\n",
                encoding="utf-8",
            )
            ok_proc = subprocess.run(
                [sys.executable, str(SCRIPT_PATH), "--lines", "5", str(path)],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(ok_proc.returncode, 0)
            self.assertIn(f"validation passed: {path}", ok_proc.stdout)

            bad_proc = subprocess.run(
                [sys.executable, str(SCRIPT_PATH), "--lines", "7", str(path)],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(bad_proc.returncode, 1)
            self.assertIn("统一使用「其它」", bad_proc.stderr)
            self.assertNotIn("弯引号", bad_proc.stderr)

    def test_unclosed_structural_errors_bypass_line_filter(self) -> None:
        content = """## 标题

历史用了其他。

这里「引号没闭合。

合规改动行。
"""
        with tempfile.TemporaryDirectory() as tmpdir:
            path = Path(tmpdir) / "unclosed.md"
            path.write_text(content, encoding="utf-8")
            errors = vm.validate(path, line_ranges=[(7, 7)])
            self.assertEqual(len(errors), 1)
            self.assertIn("没有闭合", errors[0])

    def test_unclosed_fence_bypasses_line_filter(self) -> None:
        content = """## 标题

```ts
const a = 1
"""
        with tempfile.TemporaryDirectory() as tmpdir:
            path = Path(tmpdir) / "fence.md"
            path.write_text(content, encoding="utf-8")
            errors = vm.validate(path, line_ranges=[(1, 1)])
            self.assertEqual(len(errors), 1)
            self.assertIn("代码围栏没有闭合", errors[0])

    def test_parse_diff_added_lines(self) -> None:
        diff = """diff --git a/doc.md b/doc.md
--- a/doc.md
+++ b/doc.md
@@ -3 +3 @@
@@ -10,2 +12,3 @@
@@ -20,2 +25,0 @@
"""
        self.assertEqual(vm.parse_diff_added_lines(diff), [(3, 3), (12, 14)])

    def test_cli_supports_multiple_files(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            ok_file = Path(tmpdir) / "ok.md"
            bad_file = Path(tmpdir) / "bad.md"
            ok_file.write_text("## 标题\n\n正常正文。\n", encoding="utf-8")
            bad_file.write_text("## 标题\n\n用了其他。\n", encoding="utf-8")

            proc = subprocess.run(
                [sys.executable, str(SCRIPT_PATH), str(ok_file), str(bad_file)],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(proc.returncode, 1)
            self.assertIn(f"validation passed: {ok_file}", proc.stdout)
            self.assertIn("统一使用「其它」", proc.stderr)


if __name__ == "__main__":
    unittest.main()
