#!/usr/bin/env python3
"""Build synced horizontal, 1:1, and 3:4 SVGs for the pipeline cover layout.

Platform- and theme-agnostic by design: supports 2.35:1 (1800x766), 1.91:1 (1800x942),
and 16:9 (1800x1012) banners via automatic vertical centering, an optically centered
1:1 (1000x1000) variant derived verbatim from #editorialColumn, and a top-bottom
3:4 (1200x1600) portrait cover combining #editorialColumn with the isometric pipeline.
Each chip/stage only requires a single base `color` hex — tints and contrast shades
are derived automatically.
"""

from __future__ import annotations

import argparse
import html
import json
import shlex
import sys
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any

from cover_paths import output_path, validate_slug


SCRIPT_DIR = Path(__file__).resolve().parent
DEFAULT_OUT_DIR = "~/Documents/covers"

FONT_LATIN = "-apple-system, 'SF Pro Display', 'Helvetica Neue', sans-serif"
FONT_CJK = "'PingFang SC', -apple-system, sans-serif"
FONT_MIXED = "-apple-system, 'SF Pro Display', 'PingFang SC', sans-serif"

DEFAULT_CANVAS_BG = ["#FFFFFF", "#FCFCFC", "#F7F7F7"]

ASPECT_GEOMETRY: dict[str, tuple[int, int, int, str]] = {
    # aspect -> (width, height, vertical_offset_dy, default_single_preset)
    "2.35:1": (1800, 766, 0, "2.35x1"),
    "1.91:1": (1800, 942, 88, "og"),
    "16:9": (1800, 1012, 123, "16x9"),
    "3:4": (1200, 1600, 0, "3x4"),
}


def parse_hex(color: str) -> tuple[int, int, int]:
    c = color.strip().lstrip("#")
    if len(c) == 3:
        c = "".join(ch * 2 for ch in c)
    if len(c) != 6:
        raise ValueError(f"Expected 3- or 6-digit hex color, got: {color}")
    return int(c[0:2], 16), int(c[2:4], 16), int(c[4:6], 16)


def mix_hex(base: str, target: str, weight: float) -> str:
    r1, g1, b1 = parse_hex(base)
    r2, g2, b2 = parse_hex(target)
    r = round(r1 + (r2 - r1) * weight)
    g = round(g1 + (g2 - g1) * weight)
    b = round(b1 + (b2 - b1) * weight)
    return f"#{r:02X}{g:02X}{b:02X}"


def is_cjk_char(ch: str) -> bool:
    code = ord(ch)
    return (
        0x2E80 <= code <= 0x9FFF
        or 0xF900 <= code <= 0xFAFF
        or 0xFF00 <= code <= 0xFFEF
        or 0x3000 <= code <= 0x303F
    )


def estimate_text_width(text: str, font_size: float, tracking: float = 0.0, bold: bool = True) -> float:
    width = 0.0
    for ch in text:
        if is_cjk_char(ch):
            width += font_size * 1.02
        elif ch == " ":
            width += font_size * 0.28
        elif ch in "ilIj.,:;|!·":
            width += font_size * 0.30
        elif ch in "mwMW":
            width += font_size * (0.86 if bold else 0.80)
        elif ch.isupper():
            width += font_size * (0.69 if bold else 0.64)
        elif ch.isdigit():
            width += font_size * 0.58
        else:
            width += font_size * (0.55 if bold else 0.51)
    if len(text) > 1:
        width += tracking * (len(text) - 1)
    return width


def split_script_runs(text: str) -> list[tuple[str, str]]:
    runs: list[tuple[str, str]] = []
    buf = ""
    cur_kind: str | None = None
    for ch in text:
        if ch.isspace():
            buf += ch
            continue
        kind = "cjk" if is_cjk_char(ch) else "latin"
        if cur_kind is None:
            cur_kind = kind
            buf += ch
        elif kind == cur_kind:
            buf += ch
        else:
            runs.append((cur_kind, buf.strip()))
            buf = ch
            cur_kind = kind
    if cur_kind is not None and buf.strip():
        runs.append((cur_kind, buf.strip()))
    return runs


def normalize_bg_stops(canvas: dict[str, Any]) -> list[tuple[str, str]]:
    bg = canvas.get("bg", DEFAULT_CANVAS_BG)
    if len(bg) == 2:
        return [("0%", bg[0]), ("100%", bg[1])]
    if len(bg) >= 3:
        return [("0%", bg[0]), ("56%", bg[1]), ("100%", bg[2])]
    return [("0%", bg[0]), ("100%", bg[0])]


CJK_PUNCT_NO_PAD = set("，。、；：！？「」『』（）【】《》〈〉—…·“”‘’")


def inter_run_gap(prev_chunk: str, next_chunk: str) -> float:
    if prev_chunk and prev_chunk[-1] in CJK_PUNCT_NO_PAD:
        return 0.0
    if next_chunk and next_chunk[0] in CJK_PUNCT_NO_PAD:
        return 0.0
    return 16.0


def estimate_title_line_width(text: str, title_cfg: dict[str, Any]) -> float:
    runs = split_script_runs(text)
    if not runs:
        return 0.0
    latin_size = float(title_cfg.get("latin_size", 82))
    latin_tracking = float(title_cfg.get("latin_tracking", -1.9))
    cjk_size = float(title_cfg.get("cjk_size", 80))
    cjk_tracking = float(title_cfg.get("cjk_tracking", 0.5))
    total = 0.0
    for idx, (kind, chunk) in enumerate(runs):
        if idx > 0:
            total += inter_run_gap(runs[idx - 1][1], chunk)
        if kind == "cjk":
            total += estimate_text_width(chunk, cjk_size, cjk_tracking, bold=False)
        else:
            total += estimate_text_width(chunk, latin_size, latin_tracking, bold=True)
    return total


def render_title_line(text: str, y: float, title_cfg: dict[str, Any]) -> str:
    runs = split_script_runs(text)
    if not runs:
        return ""
    latin_size = title_cfg.get("latin_size", 82)
    latin_tracking = title_cfg.get("latin_tracking", -1.9)
    cjk_size = title_cfg.get("cjk_size", 80)
    cjk_tracking = title_cfg.get("cjk_tracking", 0.5)
    latin_color = title_cfg.get("color", "#111827")
    cjk_color = title_cfg.get("cjk_color", latin_color)

    if len(runs) == 1:
        kind, chunk = runs[0]
        esc = html.escape(chunk)
        if kind == "cjk":
            return (
                f'    <text x="84" y="{y}" font-family="{FONT_CJK}" '
                f'font-size="{cjk_size}" font-weight="600" fill="{cjk_color}" '
                f'letter-spacing="{cjk_tracking}">{esc}</text>'
            )
        return (
            f'    <text x="84" y="{y}" font-family="{FONT_LATIN}" '
            f'font-size="{latin_size}" font-weight="700" fill="{latin_color}" '
            f'letter-spacing="{latin_tracking}">{esc}</text>'
        )

    parts: list[str] = []
    for idx, (kind, chunk) in enumerate(runs):
        gap = inter_run_gap(runs[idx - 1][1], chunk) if idx > 0 else 0.0
        dx = f' dx="{gap:g}"' if gap > 0 else ""
        esc = html.escape(chunk)
        if kind == "cjk":
            parts.append(
                f'<tspan{dx} font-family="{FONT_CJK}" font-size="{cjk_size}" '
                f'font-weight="600" fill="{cjk_color}" letter-spacing="{cjk_tracking}">{esc}</tspan>'
            )
        else:
            parts.append(
                f'<tspan{dx} font-family="{FONT_LATIN}" font-size="{latin_size}" '
                f'font-weight="700" fill="{latin_color}" letter-spacing="{latin_tracking}">{esc}</tspan>'
            )
    return (
        f'    <text x="84" y="{y}" font-family="{FONT_MIXED}" '
        f'font-size="{cjk_size}" font-weight="700" fill="{latin_color}">{"".join(parts)}</text>'
    )


def render_eyebrow(eyebrow: str | dict[str, Any]) -> tuple[str, float]:
    cfg = {"text": eyebrow} if isinstance(eyebrow, str) else eyebrow
    text = cfg["text"]
    icon_type = cfg.get("icon", "single_dot")
    font_size = float(cfg.get("font_size", 16.5))
    letter_spacing = float(cfg.get("letter_spacing", 1.3))
    fill = cfg.get("fill", "#FFFFFF")
    stroke = cfg.get("stroke", "#E5E7EB")
    text_color = cfg.get("text_color", "#171717")

    icon_markup = ""
    text_x = 24
    if icon_type == "four_dots":
        colors = cfg.get("dot_colors", ["#4285F4", "#34A853", "#FBBC05", "#EA4335"])
        icon_markup = "\n".join(
            f'      <circle cx="{24 + i * 15}" cy="22" r="5.5" fill="{c}" />'
            for i, c in enumerate(colors[:4])
        )
        text_x = 24 + len(colors[:4]) * 15 + 4
    elif icon_type == "triangle_slash":
        mark_color = cfg.get("mark_color", "#000000")
        slash_color = cfg.get("slash_color", "#D4D4D4")
        icon_markup = "\n".join([
            f'      <polygon points="28,15 36.5,29.5 19.5,29.5" fill="{mark_color}" />',
            f'      <line x1="48" y1="30" x2="55" y2="14" stroke="{slash_color}" stroke-width="1.6" stroke-linecap="round" />',
        ])
        text_x = 66
    elif icon_type == "single_dot":
        dot_color = cfg.get("dot_color", text_color)
        icon_markup = f'      <circle cx="24" cy="22" r="5.5" fill="{dot_color}" />'
        text_x = 40
    elif icon_type == "raw":
        icon_markup = cfg.get("icon_svg", "")
        text_x = int(cfg.get("text_x", 56))

    text_w = estimate_text_width(text, font_size, letter_spacing, bold=True)
    pill_w = round(text_x + text_w + 26)
    esc = html.escape(text)
    icon_block = f"\n{icon_markup}" if icon_markup else ""

    markup = f"""    <!-- Category pill badge -->
    <g transform="translate(84, 174)">
      <rect x="0" y="0" width="{pill_w}" height="44" rx="22" fill="{fill}" stroke="{stroke}" stroke-width="1.4" />{icon_block}
      <text x="{text_x}" y="28" font-family="{FONT_MIXED}" font-size="{font_size:g}" font-weight="600" letter-spacing="{letter_spacing:g}" fill="{text_color}">{esc}</text>
    </g>"""
    return markup, float(pill_w)


def render_chips(chips: list[dict[str, Any]], text_color: str, y: int = 502) -> tuple[str, float]:
    gap = 16
    x = 0.0
    blocks: list[str] = []

    for idx, chip in enumerate(chips):
        label = chip["label"]
        base_color = chip.get("color", chip.get("dot", "#171717"))
        dot_color = chip.get("dot", base_color)
        stroke_color = chip.get("stroke", mix_hex(base_color, "#FFFFFF", 0.72))
        if "width" in chip:
            w = float(chip["width"])
        else:
            est = estimate_text_width(label, 20.0, 0.0, bold=True)
            w = max(92.0, round(38.0 + est + 24.0))

        esc = html.escape(label)
        inner = f"""        <g filter="url(#chipShadow)">
          <rect x="0" y="0" width="{w:g}" height="52" rx="14" fill="#FFFFFF" stroke="{stroke_color}" stroke-width="1.5" />
        </g>
        <circle cx="22" cy="26" r="6" fill="{dot_color}" />
        <text x="38" y="33" font-family="{FONT_MIXED}" font-size="20" font-weight="600" fill="{text_color}">{esc}</text>"""

        if idx == 0:
            blocks.append(inner)
        else:
            blocks.append(
                f'      <g transform="translate({x:g}, 0)">\n{inner}\n      </g>'
            )
        x += w + gap

    total_width = max(0.0, x - gap)
    markup = (
        '    <!-- Concept chips (independent, no gap dots or connecting lines) -->\n'
        f'    <g transform="translate(84, {y})">\n'
        + "\n\n".join(blocks)
        + "\n    </g>"
    )
    return markup, total_width


def render_defs(canvas: dict[str, Any], width: int, height: int, is_square: bool, extra_defs: str = "") -> str:
    sr, sg, sb = canvas.get("shadow_rgb", "0.08 0.10 0.18").split()
    chip_alpha = canvas.get("chip_shadow_alpha", 0.07)
    badge_alpha = canvas.get("badge_shadow_alpha", 0.075)
    dot_color = canvas.get("dot_color", "#A3A3A3")
    dot_opacity = canvas.get("dot_opacity_square" if is_square else "dot_opacity_banner", 0.21)

    bg_stops = "\n".join(
        f'      <stop offset="{off}" stop-color="{col}" />'
        for off, col in normalize_bg_stops(canvas)
    )

    top_bar = canvas.get("top_bar")
    top_bar_def = ""
    if top_bar and top_bar.get("stops"):
        tb_stops = "\n".join(
            f'      <stop offset="{s["offset"]}" stop-color="{s["color"]}" />'
            for s in top_bar["stops"]
        )
        top_bar_def = f"""
    <linearGradient id="topBarGrad" x1="0%" y1="0%" x2="100%" y2="0%">
{tb_stops}
    </linearGradient>"""

    extra_block = f"\n{extra_defs.strip()}" if extra_defs.strip() else ""
    banner_defs = ""
    if not is_square:
        plane_end = canvas.get("plane_end_color", "#F9FAFB")
        g0, g1, g2 = canvas.get("glass_edge", ["#D4D4D8", "#A1A1AA", "#D4D4D8"])
        banner_defs = f"""
    <filter id="badgeShadow" x="-10%" y="-25%" width="120%" height="175%">
      <feGaussianBlur in="SourceAlpha" stdDeviation="6" result="blur" />
      <feOffset in="blur" dx="0" dy="5" result="offsetBlur" />
      <feColorMatrix in="offsetBlur" type="matrix"
        values="0 0 0 0 {sr}   0 0 0 0 {sg}   0 0 0 0 {sb}   0 0 0 {badge_alpha} 0" result="shadow" />
      <feMerge>
        <feMergeNode in="shadow" />
        <feMergeNode in="SourceGraphic" />
      </feMerge>
    </filter>

    <linearGradient id="planeGrad" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="#FFFFFF" stop-opacity="0.99" />
      <stop offset="100%" stop-color="{plane_end}" stop-opacity="0.95" />
    </linearGradient>

    <rect id="isoSlab" x="-145" y="-90" width="290" height="180" rx="14" ry="14" />

    <filter id="softIsoShadow" x="-30%" y="-40%" width="160%" height="200%">
      <feGaussianBlur stdDeviation="10" />
    </filter>

    <filter id="liftedShadow" x="-30%" y="-30%" width="160%" height="180%">
      <feGaussianBlur stdDeviation="5" />
    </filter>

    <linearGradient id="glassEdgeNeutral" x1="0%" y1="100%" x2="100%" y2="0%">
      <stop offset="0%" stop-color="{g0}" />
      <stop offset="50%" stop-color="{g1}" />
      <stop offset="100%" stop-color="{g2}" />
    </linearGradient>

    <clipPath id="planeClip">
      <rect x="-145" y="-90" width="290" height="180" rx="14" ry="14" />
    </clipPath>"""

    return f"""  <defs>
    <linearGradient id="bgGrad" x1="0%" y1="0%" x2="100%" y2="100%">
{bg_stops}
    </linearGradient>{top_bar_def}

    <pattern id="dotGrid" width="28" height="28" patternUnits="userSpaceOnUse">
      <circle cx="2" cy="2" r="1.2" fill="{dot_color}" fill-opacity="{dot_opacity}" />
    </pattern>

    <linearGradient id="gridFade" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="#FFFFFF" stop-opacity="0.55" />
      <stop offset="50%" stop-color="#FFFFFF" stop-opacity="0.95" />
      <stop offset="100%" stop-color="#FFFFFF" stop-opacity="0.35" />
    </linearGradient>

    <mask id="gridMask">
      <rect width="{width}" height="{height}" fill="url(#gridFade)" />
    </mask>

    <filter id="chipShadow" x="-16%" y="-25%" width="132%" height="175%">
      <feGaussianBlur in="SourceAlpha" stdDeviation="5" result="blur" />
      <feOffset in="blur" dx="0" dy="4" result="offsetBlur" />
      <feColorMatrix in="offsetBlur" type="matrix"
        values="0 0 0 0 {sr}   0 0 0 0 {sg}   0 0 0 0 {sb}   0 0 0 {chip_alpha} 0" result="shadow" />
      <feMerge>
        <feMergeNode in="shadow" />
        <feMergeNode in="SourceGraphic" />
      </feMerge>
    </filter>{banner_defs}{extra_block}
  </defs>"""


def render_top_bar(canvas: dict[str, Any], width: int, is_square: bool) -> str:
    top_bar = canvas.get("top_bar")
    if not top_bar or not top_bar.get("stops"):
        return ""
    h = top_bar.get("height_square", 6) if is_square else top_bar.get("height_banner", 5)
    return f'\n  <rect x="0" y="0" width="{width}" height="{h}" fill="url(#topBarGrad)" />'


def stage_y_positions(count: int) -> list[int]:
    if count <= 0:
        return []
    if count == 1:
        return [376]
    if count == 2:
        return [252, 500]
    if count == 3:
        return [200, 376, 552]
    if count == 4:
        return [160, 312, 464, 616]
    if count == 5:
        return [128, 252, 376, 500, 624]
    start, end = 128, 624
    step = (end - start) / (count - 1)
    return [round(start + i * step) for i in range(count)]


def resolve_stage_colors(stage: dict[str, Any]) -> dict[str, Any]:
    base = stage.get("color", "#4B5563")
    return {
        "plane_stroke": stage.get("plane_stroke", base),
        "plane_opacity": stage.get("plane_opacity", 0.88),
        "line": stage.get("line", base),
        "line_opacity": stage.get("line_opacity", 0.84),
        "badge_stroke": stage.get("badge_stroke", mix_hex(base, "#FFFFFF", 0.58)),
        "num_fill": stage.get("num_fill", mix_hex(base, "#FFFFFF", 0.90)),
        "num_stroke": stage.get("num_stroke", mix_hex(base, "#FFFFFF", 0.45)),
        "num_text": stage.get("num_text", mix_hex(base, "#000000", 0.22)),
    }


def load_stage_svg(stage: dict[str, Any], spec_dir: Path, idx: int, accent: str) -> str:
    if stage.get("svg"):
        return str(stage["svg"])
    if stage.get("svg_file"):
        svg_file = (spec_dir / stage["svg_file"]).resolve()
        if not svg_file.is_file():
            raise SystemExit(f"ERROR: stage svg_file not found: {svg_file}")
        return svg_file.read_text(encoding="utf-8")

    num = f"{idx + 1:02d}"
    return f"""        <!-- SLOT: stage {num} micro-diagram (safe bounds x:-132..132, y:-76..76) -->
        <rect x="-132" y="-76" width="264" height="152" rx="9" fill="#FFFFFF" fill-opacity="0.7" stroke="{accent}" stroke-opacity="0.35" stroke-width="1.8" stroke-dasharray="6 4" />
        <rect x="-108" y="-44" width="128" height="14" rx="7" fill="{accent}" fill-opacity="0.22" />
        <rect x="-108" y="-18" width="216" height="10" rx="5" fill="{accent}" fill-opacity="0.14" />
        <rect x="-108" y="2" width="176" height="10" rx="5" fill="{accent}" fill-opacity="0.14" />
        <rect x="-108" y="30" width="96" height="24" rx="6" fill="{accent}" fill-opacity="0.18" />"""


def render_stages(stages: list[dict[str, Any]], canvas: dict[str, Any], spec_dir: Path) -> str:
    ys = stage_y_positions(len(stages))
    iso_shadow_color = canvas.get("iso_shadow_color", "#0F172A")
    front_opacity = canvas.get("iso_shadow_opacity_front", 0.105)
    std_opacity = canvas.get("iso_shadow_opacity", 0.095)
    stage_text_color = canvas.get("stage_text_color", "#171717")
    stage_en_color = canvas.get("stage_en_color", "#525252")
    guide_color = canvas.get("guide_color", "#A3A3A3")
    guide_lines = ""
    if ys:
        guide_lines = (
            f'  <line x1="1004" y1="{ys[0]}" x2="1004" y2="{ys[-1] + 12}" stroke="{guide_color}" stroke-opacity="0.25" stroke-width="1.2" stroke-dasharray="4 6" />\n'
            f'  <line x1="804" y1="{ys[0] - 14}" x2="804" y2="{ys[-1] - 14}" stroke="{guide_color}" stroke-opacity="0.20" stroke-width="1.0" stroke-dasharray="3 6" />'
        )

    planes: list[str] = []
    for idx in range(len(stages) - 1, -1, -1):
        stage = stages[idx]
        y = ys[idx]
        num = f"{idx + 1:02d}"
        style = resolve_stage_colors(stage)
        sh_opacity = front_opacity if idx == len(stages) - 1 else std_opacity
        inner_svg = load_stage_svg(stage, spec_dir, idx, style["plane_stroke"])
        overlay_svg = stage.get("overlay_svg", "")
        if not overlay_svg and stage.get("overlay_svg_file"):
            ov_path = (spec_dir / stage["overlay_svg_file"]).resolve()
            if not ov_path.is_file():
                raise SystemExit(f"ERROR: stage overlay_svg_file not found: {ov_path}")
            overlay_svg = ov_path.read_text(encoding="utf-8")

        slabs = "\n".join(
            f'      <use href="#isoSlab" transform="matrix(0.85, 0.248, -0.85, 0.248, 1004, {y + d})" />'
            for d in (5, 4, 3, 2, 1)
        )
        overlay_block = f"\n{overlay_svg}" if overlay_svg else ""

        planes.append(f"""  <!-- ===== PLANE {num} ===== -->
  <g id="plane{num}">
    <g transform="matrix(0.85, 0.248, -0.85, 0.248, 1004, {y + 14})" filter="url(#softIsoShadow)">
      <use href="#isoSlab" fill="{iso_shadow_color}" fill-opacity="{sh_opacity}" />
    </g>
    <g fill="url(#glassEdgeNeutral)">
{slabs}
    </g>
    <g transform="matrix(0.85, 0.248, -0.85, 0.248, 1004, {y})">
      <rect x="-145" y="-90" width="290" height="180" rx="14" fill="url(#planeGrad)" stroke="{style["plane_stroke"]}" stroke-width="2.2" stroke-opacity="{style["plane_opacity"]}" />
      <g clip-path="url(#planeClip)">
{inner_svg}
      </g>
    </g>{overlay_block}
  </g>""")

    callouts: list[str] = []
    for idx, stage in enumerate(stages):
        y_mid = ys[idx] + 14
        num = f"{idx + 1:02d}"
        style = resolve_stage_colors(stage)
        zh = html.escape(stage.get("zh", ""))
        en = html.escape(stage.get("en", ""))
        en_span = (
            f'<tspan dx="14" font-family="{FONT_LATIN}" font-size="26" font-weight="500" fill="{stage_en_color}">{en}</tspan>'
            if en
            else ""
        )
        callouts.append(f"""  <!-- Badge {num} -->
  <g id="callout{num}">
    <line x1="1218" y1="{y_mid}" x2="1308" y2="{y_mid}" stroke="{style["line"]}" stroke-width="2.4" stroke-opacity="{style["line_opacity"]}" />
    <circle cx="1218" cy="{y_mid}" r="5.5" fill="{style["line"]}" />
    <g transform="translate(1308, {y_mid - 44})" filter="url(#badgeShadow)">
      <rect x="0" y="0" width="404" height="88" rx="18" fill="#FFFFFF" stroke="{style["badge_stroke"]}" stroke-width="1.8" />
    </g>
    <circle cx="1356" cy="{y_mid}" r="24" fill="{style["num_fill"]}" stroke="{style["num_stroke"]}" stroke-width="1.8" />
    <text x="1356" y="{y_mid + 7.5}" text-anchor="middle" font-family="{FONT_LATIN}" font-size="21" font-weight="700" fill="{style["num_text"]}">{num}</text>
    <text x="1398" y="{y_mid + 12}" font-family="{FONT_CJK}" font-size="36" font-weight="600" fill="{stage_text_color}">{zh}{en_span}</text>
  </g>""")

    return (
        "  <!-- 3. Right Isometric Layered Pipeline -->\n"
        + guide_lines
        + "\n\n"
        + "\n\n".join(planes)
        + "\n\n  <!-- 4. Leader Lines & Stage Callout Badges -->\n"
        + "\n\n".join(callouts)
    )


def validate_svg(svg: str, label: str) -> None:
    try:
        ET.fromstring(svg)
    except ET.ParseError as exc:
        raise SystemExit(f"ERROR: Generated invalid XML for {label}: {exc}") from exc


def build_pipeline(spec_path: Path, out_dir: Path, aspect: str | None = None,
                   slug: str | None = None, no_square: bool = False,
                   square_only: bool = False, no_portrait: bool = False,
                   portrait_only: bool = False) -> dict[str, Any]:
    spec_path = spec_path.expanduser().resolve()
    if not spec_path.is_file():
        raise SystemExit(f"ERROR: Spec file not found: {spec_path}")
    try:
        spec = json.loads(spec_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise SystemExit(f"ERROR: Invalid JSON in {spec_path}: {exc}") from exc
    if not isinstance(spec, dict):
        raise SystemExit(f"ERROR: Spec file must contain a JSON object: {spec_path}")
    layout = spec.get("layout", "pipeline")
    if layout != "pipeline":
        raise SystemExit(f"ERROR: build_pipeline.py only supports layout 'pipeline', got {layout!r}.")
    spec_dir = spec_path.parent

    aspect = aspect or spec.get("aspect", "2.35:1")
    if portrait_only:
        aspect = "3:4"
    if aspect == "3:4":
        portrait_only = True
        no_square = True
        no_portrait = False
    if aspect not in ASPECT_GEOMETRY:
        raise SystemExit(f"ERROR: Unsupported aspect '{aspect}'. Choices: {', '.join(ASPECT_GEOMETRY.keys())}")
    banner_w, banner_h, dy, single_preset = ASPECT_GEOMETRY[aspect]
    build_banner = not square_only and not portrait_only
    build_square = not no_square and not portrait_only
    build_portrait = portrait_only or (not square_only and not no_portrait and aspect == "2.35:1")

    canvas = spec.get("canvas", {})
    slug = validate_slug(slug if slug is not None else spec.get("slug", spec_path.stem))
    title_lines = spec.get("title", [])
    if isinstance(title_lines, str):
        title_lines = [title_lines]
    title_cfg = spec.get("title_style", {})

    eyebrow_spec = spec.get("eyebrow")
    if eyebrow_spec:
        eyebrow_markup, eyebrow_w = render_eyebrow(eyebrow_spec)
    else:
        eyebrow_markup, eyebrow_w = "", 0.0

    title_markup_lines: list[str] = []
    title_w = 0.0
    if spec.get("line1_svg"):
        title_markup_lines.append(spec["line1_svg"])
    elif len(title_lines) >= 1:
        title_markup_lines.append(render_title_line(title_lines[0], 324, title_cfg))
        title_w = max(title_w, estimate_title_line_width(title_lines[0], title_cfg))
    if spec.get("line2_svg"):
        title_markup_lines.append(spec["line2_svg"])
    elif len(title_lines) >= 2:
        title_markup_lines.append(render_title_line(title_lines[1], 426, title_cfg))
        title_w = max(title_w, estimate_title_line_width(title_lines[1], title_cfg))

    chips = spec.get("chips", [])
    chip_text_color = canvas.get("chip_text_color", "#171717")
    single_line = len(title_markup_lines) == 1
    chips_y = 408 if single_line else 502
    chips_markup, chip_strip_w = render_chips(chips, chip_text_color, y=chips_y) if chips else ("", 0.0)

    editorial_parts: list[str] = []
    if eyebrow_markup:
        editorial_parts.append(eyebrow_markup)
    if title_markup_lines:
        editorial_parts.append("    <!-- Main Title -->\n" + "\n".join(title_markup_lines))
    if chips_markup:
        editorial_parts.append(chips_markup)
    editorial_inner = "\n\n".join(editorial_parts)

    extra_defs = spec.get("extra_defs", "")
    if not extra_defs and spec.get("extra_defs_file"):
        defs_path = (spec_dir / spec["extra_defs_file"]).resolve()
        if not defs_path.is_file():
            raise SystemExit(f"ERROR: extra_defs_file not found: {defs_path}")
        extra_defs = defs_path.read_text(encoding="utf-8")

    stages = [] if square_only else spec.get("stages", [])
    warnings: list[str] = []
    content_w = max(chip_strip_w, title_w, eyebrow_w, 520.0)
    if build_banner and 84.0 + content_w > 760.0:
        warnings.append(
            f"Left editorial column right edge (~x={84 + round(content_w)}) nears or overlaps "
            "the right isometric stack (x=804). Consider shortening the title or chip labels."
        )
    for idx, stage in enumerate(stages):
        zh = stage.get("zh", "")
        en = stage.get("en", "")
        est_label_w = estimate_text_width(zh, 36.0, 0.0, bold=False)
        if en:
            est_label_w += 14.0 + estimate_text_width(en, 26.0, 0.0, bold=False)
        right_edge = 1398.0 + est_label_w
        if right_edge > 1696.0:
            warnings.append(
                f"Stage {idx + 1:02d} ('{zh} {en}') right edge (~x={round(right_edge)}) nears or "
                "overflows the 404px badge right edge (x=1712)."
            )

    stages_markup = render_stages(stages, canvas, spec_dir) if stages and (build_banner or build_portrait) else ""
    out_dir = out_dir.expanduser().resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    banner_path = output_path(out_dir, slug, single_preset, "svg")
    if build_banner:
        editorial_transform = ' transform="translate(0, 48)"' if single_line else ""
        banner_stages_block = stages_markup if stages_markup else render_stages([], canvas, spec_dir)
        banner_body = f"""  <!-- 2. Left Editorial Column -->
  <g id="editorialColumn"{editorial_transform}>
{editorial_inner}
  </g>

{banner_stages_block}"""

        if dy > 0:
            banner_body = f'  <g transform="translate(0, {dy})">\n{banner_body}\n  </g>'

        banner_svg = f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {banner_w} {banner_h}" width="{banner_w}" height="{banner_h}">
{render_defs(canvas, banner_w, banner_h, is_square=False, extra_defs=extra_defs)}

  <!-- 1. Background -->
  <rect width="{banner_w}" height="{banner_h}" fill="url(#bgGrad)" />
  <rect width="{banner_w}" height="{banner_h}" fill="url(#dotGrid)" mask="url(#gridMask)" />{render_top_bar(canvas, banner_w, is_square=False)}

{banner_body}
</svg>
"""
        validate_svg(banner_svg, banner_path.name)
        banner_path.write_text(banner_svg, encoding="utf-8")

    square_path: Path | None = None
    scale: float | None = None
    top_y = 174.0 if eyebrow_markup else 256.0
    bottom_y = (chips_y + 52.0) if chips else (438.0 if len(title_markup_lines) >= 2 else 336.0)
    content_h = max(120.0, bottom_y - top_y)

    if build_square:
        scale = max(1.10, min(1.44, round(800.0 / content_w, 2)))
        if "square_scale" in spec:
            scale = float(spec["square_scale"])
        if content_w * scale > 960:
            warnings.append("Square title or chips may be clipped. Shorten text or reduce square_scale.")
        tx = round((1000.0 - content_w * scale) / 2.0, 1)
        ty = round((1000.0 - content_h * scale) / 2.0, 1)

        square_svg = f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1000 1000" width="1000" height="1000">
{render_defs(canvas, 1000, 1000, is_square=True, extra_defs=extra_defs)}

  <!-- 1. Background -->
  <rect width="1000" height="1000" fill="url(#bgGrad)" />
  <rect width="1000" height="1000" fill="url(#dotGrid)" mask="url(#gridMask)" />{render_top_bar(canvas, 1000, is_square=True)}

  <!-- 2. Exact #editorialColumn scaled {scale:.2f}x and optically centered -->
  <g id="editorialColumn" transform="translate({tx:g}, {ty:g}) scale({scale:.2f}) translate(-84, -{top_y:g})">
{editorial_inner}
  </g>
</svg>
"""
        validate_svg(square_svg, f"{slug}-1x1.svg")
        square_path = output_path(out_dir, slug, "1x1", "svg")
        square_path.write_text(square_svg, encoding="utf-8")

    portrait_path: Path | None = None
    portrait_scale: float | None = None
    if build_portrait:
        portrait_scale = max(0.92, min(1.24, round(1016.0 / content_w, 2)))
        if "portrait_scale" in spec:
            portrait_scale = float(spec["portrait_scale"])
        if content_w * portrait_scale > 1060:
            warnings.append("Portrait title or chips may be clipped. Shorten text or reduce portrait_scale.")
        ed_h = content_h * portrait_scale

        if stages:
            ys = stage_y_positions(len(stages))
            stage_top = ys[0] - 58.3
            stage_bottom = ys[-1] + 64.0
            stage_h = stage_bottom - stage_top
            diagram_scale = 1.12
            diagram_w = 908.0 * diagram_scale
            diagram_h = stage_h * diagram_scale
            diagram_x = round((1200.0 - diagram_w) / 2.0, 1)
            ed_x = 92.0
            remaining_h = 1600.0 - ed_h - diagram_h
            gap = max(72.0, min(128.0, round(remaining_h * 0.24, 1)))
            total_h = ed_h + gap + diagram_h
            if total_h > 1440.0:
                warnings.append("Portrait layout may be vertically cramped. Reduce portrait_scale or stage count.")
            ed_y = max(64.0, round((1600.0 - total_h) * 0.46, 1))
            diagram_y = round(ed_y + ed_h + gap, 1)
            portrait_body = f"""  <!-- 2. Top Editorial Column scaled {portrait_scale:.2f}x -->
  <g id="editorialColumn" transform="translate({ed_x:g}, {ed_y:g}) scale({portrait_scale:.2f}) translate(-84, -{top_y:g})">
{editorial_inner}
  </g>

  <!-- 3. Bottom Isometric Pipeline scaled {diagram_scale:.2f}x -->
  <g id="pipelineDiagram" transform="translate({diagram_x:g}, {diagram_y:g}) scale({diagram_scale:.2f}) translate(-804, -{stage_top:g})">
{stages_markup}
  </g>"""
        else:
            ed_x = round((1200.0 - content_w * portrait_scale) / 2.0, 1)
            ed_y = round((1600.0 - ed_h) / 2.0, 1)
            portrait_body = f"""  <!-- 2. Exact #editorialColumn scaled {portrait_scale:.2f}x and optically centered -->
  <g id="editorialColumn" transform="translate({ed_x:g}, {ed_y:g}) scale({portrait_scale:.2f}) translate(-84, -{top_y:g})">
{editorial_inner}
  </g>"""

        portrait_svg = f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1200 1600" width="1200" height="1600">
{render_defs(canvas, 1200, 1600, is_square=False, extra_defs=extra_defs)}

  <!-- 1. Background -->
  <rect width="1200" height="1600" fill="url(#bgGrad)" />
  <rect width="1200" height="1600" fill="url(#dotGrid)" mask="url(#gridMask)" />{render_top_bar(canvas, 1200, is_square=True)}

{portrait_body}
</svg>
"""
        validate_svg(portrait_svg, f"{slug}-3x4.svg")
        portrait_path = output_path(out_dir, slug, "3x4", "svg")
        portrait_path.write_text(portrait_svg, encoding="utf-8")

    command = ["python3", "-B", str(SCRIPT_DIR / "render_cover.py")]
    if square_only:
        command.extend(["--preset", "square", "--svg", str(square_path)])
    elif portrait_only:
        command.extend(["--preset", "3x4", "--svg", str(portrait_path)])
    elif aspect == "2.35:1" and square_path:
        command.extend(["--preset", "wechat", "--top", str(banner_path), "--square", str(square_path)])
        if portrait_path:
            command.extend(["--portrait", str(portrait_path)])
        else:
            command.append("--no-portrait")
    else:
        command.extend(["--preset", single_preset, "--svg", str(banner_path)])
    command.extend(["--slug", slug, "--out-dir", str(out_dir)])
    for warning in warnings:
        print(f"WARNING: {warning}", file=sys.stderr)
    return {
        "layout": "pipeline",
        "aspect": aspect,
        "banner_viewbox": f"{banner_w}x{banner_h}" if build_banner else None,
        "slug": slug,
        "banner_svg": str(banner_path) if build_banner else None,
        "square_svg": str(square_path) if square_path else None,
        "portrait_svg": str(portrait_path) if portrait_path else None,
        "content_width": round(content_w, 1),
        "content_height": content_h,
        "square_scale": scale,
        "portrait_scale": portrait_scale,
        "warnings": warnings,
        "render_hint": shlex.join(command),
    }


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Build horizontal (2.35:1 / 1.91:1 / 16:9), 1:1, and 3:4 SVGs for the pipeline layout."
    )
    parser.add_argument("--spec", required=True, help="Path to cover specification JSON.")
    parser.add_argument(
        "--aspect",
        choices=list(ASPECT_GEOMETRY.keys()),
        help="Target aspect ratio (overrides spec.aspect, default: 2.35:1).",
    )
    parser.add_argument("--no-square", action="store_true", help="Skip generating the 1:1 square SVG.")
    parser.add_argument("--no-portrait", action="store_true", help="Skip generating the 3:4 portrait SVG.")
    parser.add_argument("--slug", help="Override output slug (defaults to spec.slug).")
    parser.add_argument("--out-dir", default=DEFAULT_OUT_DIR, help=f"Output dir (default: {DEFAULT_OUT_DIR}).")
    args = parser.parse_args()

    result = build_pipeline(
        Path(args.spec), Path(args.out_dir), args.aspect, args.slug,
        no_square=args.no_square, no_portrait=args.no_portrait,
    )
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
