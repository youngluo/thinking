#!/usr/bin/env python3
"""Render high-DPI cover PNGs from SVG sources across multiple platform presets.

Uses macOS headless Chrome for native CoreText typography (SF Pro Display + PingFang SC),
renders at 2x supersampling, and downsamples via ffmpeg Lanczos with ultra-light luma
sharpening to lossless 24-bit RGB PNG.

Supported presets:
  - 16x9    : 1920x1080 single SVG (blog / Juejin / Zhihu / Bilibili)
  - og      : 2400x1260 single SVG (Open Graph / X / Twitter 2x card)
  - 2.35x1  : 2000x851  single SVG (standalone ultra-wide banner)
  - square  : 1200x1200 single SVG (1:1 share card / avatar / Xiaohongshu)
  - 3x4     : 1200x1600 single SVG (3:4 portrait sticker cover / WeChat image post)
  - custom  : --width x --height single SVG
  - wechat  : 2000x2883 2-in-1 (2.35:1 top + 32px bleed buffer + 1:1 bottom, <= 6MP) + companion 1200x1600 3:4 PNG
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import html
import json
import re
import shutil
import subprocess
import sys
import tempfile
from xml.dom import minidom
from xml.parsers.expat import ExpatError
from collections.abc import Callable
from pathlib import Path
from typing import Any

from build_pipeline import ASPECT_GEOMETRY, build_pipeline
from cover_paths import output_path, validate_slug


DEFAULT_CHROME_BIN = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
DEFAULT_OUT_DIR = "~/Documents/covers"
WECHAT_PIXEL_LIMIT = 6_000_000

LAYOUT_BUILDERS: dict[str, Callable[..., dict[str, Any]]] = {
    # layout codename -> SVG builder function
    "pipeline": build_pipeline,
}

SINGLE_PRESETS: dict[str, tuple[int, int, str]] = {
    # preset -> (width, height, filename_suffix)
    "16x9": (1920, 1080, "16x9"),
    "og": (2400, 1260, "og"),
    "2.35x1": (2000, 851, "2.35x1"),
    "square": (1200, 1200, "1x1"),
    "3x4": (1200, 1600, "3x4"),
}


def get_image_dimensions(path: Path) -> tuple[int, int]:
    proc = subprocess.run(
        ["sips", "-g", "pixelWidth", "-g", "pixelHeight", str(path)],
        capture_output=True,
        text=True,
        check=True,
    )
    width_match = re.search(r"pixelWidth:\s*(\d+)", proc.stdout)
    height_match = re.search(r"pixelHeight:\s*(\d+)", proc.stdout)
    if not width_match or not height_match:
        raise SystemExit(f"ERROR: Could not read pixel dimensions for {path}:\n{proc.stdout}")
    return int(width_match.group(1)), int(height_match.group(1))


def resolve_geometry(args: argparse.Namespace) -> tuple[int, int]:
    if args.preset == "wechat":
        w = args.width if args.width is not None else 2000
        top_h = args.top_height if args.top_height is not None else 851
        buf_top = args.buffer_top if args.buffer_top is not None else 20
        buf_bleed = args.buffer_bleed if args.buffer_bleed is not None else 12
        args.width, args.top_height, args.buffer_top, args.buffer_bleed = w, top_h, buf_top, buf_bleed
        args.height = top_h + buf_top + buf_bleed + w
        if args.portrait or (args.spec and not args.no_portrait):
            args.portrait_width = args.portrait_width if args.portrait_width is not None else 1200
            args.portrait_height = args.portrait_height if args.portrait_height is not None else 1600
        else:
            args.portrait_width = None
            args.portrait_height = None
        return w, args.height

    args.portrait_width = None
    args.portrait_height = None
    if args.preset in SINGLE_PRESETS:
        dw, dh, _ = SINGLE_PRESETS[args.preset]
        w = args.width if args.width is not None else dw
        h = args.height if args.height is not None else dh
        args.width, args.height = w, h
        return w, h

    # custom preset
    if args.width is None or args.height is None:
        raise SystemExit("ERROR: --width and --height are required when --preset custom is used.")
    return args.width, args.height


def resolve_output_png(args: argparse.Namespace, width: int, height: int) -> tuple[Path, Path, str]:
    slug = validate_slug(args.slug)
    if args.out:
        out_png = Path(args.out).expanduser().resolve()
        out_dir = out_png.parent
        return out_png, out_dir, slug

    out_dir = Path(args.out_dir).expanduser().resolve()
    if args.preset == "wechat":
        suffix = "wechat"
    elif args.preset in SINGLE_PRESETS:
        suffix = SINGLE_PRESETS[args.preset][2]
    else:
        suffix = f"{width}x{height}"
    return output_path(out_dir, slug, suffix, "png"), out_dir, slug


def digest(path: Path) -> str:
    if not path.is_file():
        raise SystemExit(f"ERROR: Missing render input: {path}")
    return hashlib.sha256(path.read_bytes()).hexdigest()


def resolve_layout_builder(spec_path: Path) -> Callable[..., dict[str, Any]]:
    if not spec_path.is_file():
        raise SystemExit(f"ERROR: Missing spec file: {spec_path}")
    try:
        spec = json.loads(spec_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise SystemExit(f"ERROR: Invalid JSON in {spec_path}: {exc}") from exc
    if not isinstance(spec, dict):
        raise SystemExit(f"ERROR: Spec file must contain a JSON object: {spec_path}")
    layout = spec.get("layout", "pipeline")
    if not isinstance(layout, str) or layout not in LAYOUT_BUILDERS:
        supported = ", ".join(sorted(LAYOUT_BUILDERS))
        raise SystemExit(f"ERROR: Unsupported layout {layout!r} in {spec_path}. Supported: {supported}.")
    return LAYOUT_BUILDERS[layout]


def prepare_sources(args: argparse.Namespace, work_dir: Path) -> None:
    if args.preset != "wechat" and (args.portrait or args.no_portrait):
        raise SystemExit(
            "ERROR: --portrait and --no-portrait are only supported with --preset wechat. "
            "Use --preset 3x4 --svg <file> for a standalone 3:4 cover."
        )
    if args.portrait and args.no_portrait:
        raise SystemExit("ERROR: Cannot combine --portrait with --no-portrait.")
    if args.spec:
        if (work_dir / "sources").is_symlink():
            raise SystemExit("ERROR: Refusing symbolic link for staged sources.")
        if args.svg or args.top or args.square or args.portrait:
            raise SystemExit("ERROR: Choose --spec or SVG inputs, not both.")
        if args.preset == "custom":
            raise SystemExit("ERROR: Use --svg with a matching viewBox for custom dimensions.")
        spec_path = Path(args.spec).expanduser().resolve()
        builder = resolve_layout_builder(spec_path)
        aspect = next((key for key, geometry in ASPECT_GEOMETRY.items()
                       if geometry[3] == args.preset), "2.35:1")
        result = builder(
            spec_path, work_dir / "sources", aspect, args.slug,
            no_square=args.preset not in ("wechat", "square"),
            square_only=args.preset == "square",
            no_portrait=args.preset not in ("wechat", "3x4") or args.no_portrait,
            portrait_only=args.preset == "3x4",
        )
        args.slug = result["slug"]
        args.copy_svgs = True
        if args.preset == "wechat":
            args.top, args.square = result["banner_svg"], result["square_svg"]
            args.portrait = result.get("portrait_svg")
        elif args.preset == "3x4":
            args.svg = result["portrait_svg"]
        else:
            args.svg = result["square_svg"] or result["banner_svg"]

    if args.preset == "wechat":
        if not args.top or not args.square or args.svg:
            raise SystemExit("ERROR: WeChat requires --top and --square or --spec.")
        args.top = str(Path(args.top).expanduser().resolve())
        args.square = str(Path(args.square).expanduser().resolve())
        if args.portrait:
            args.portrait = str(Path(args.portrait).expanduser().resolve())
        else:
            args.portrait_width = None
            args.portrait_height = None
        if args.slug is None:
            args.slug = Path(args.top).stem.removesuffix("-2.35x1")
    else:
        if not args.svg or args.top or args.square:
            raise SystemExit(f"ERROR: --preset {args.preset} requires a single SVG or supported spec.")
        args.svg = str(Path(args.svg).expanduser().resolve())
        if args.slug is None:
            args.slug = Path(args.svg).stem
    validate_slug(args.slug)


def check_geometry(args: argparse.Namespace) -> tuple[int, int]:
    width, height = resolve_geometry(args)
    if min(width, height, args.scale) < 1:
        raise SystemExit("ERROR: Width, height and scale must be positive.")
    if args.portrait_width is not None or args.portrait_height is not None:
        if (args.portrait_width or 0) < 1 or (args.portrait_height or 0) < 1:
            raise SystemExit("ERROR: Portrait width and height must be positive.")
    if args.preset == "wechat":
        if args.top_height < 1 or min(args.buffer_top, args.buffer_bleed) < 0:
            raise SystemExit("ERROR: Invalid WeChat banner or buffer height.")
        if width * height > WECHAT_PIXEL_LIMIT and not args.allow_over_6mp:
            raise SystemExit("ERROR: WeChat cover exceeds 6 MP. Use --allow-over-6mp to override.")
    return width, height


GEOMETRY = ("preset", "width", "height", "top_height", "buffer_top", "buffer_bleed",
            "portrait_width", "portrait_height", "scale")
INPUTS = ("svg", "top", "square", "portrait")


def save_prepare_meta(args: argparse.Namespace, work_dir: Path) -> dict:
    keys = GEOMETRY + INPUTS + ("slug", "copy_svgs", "no_portrait", "top_buffer_bg", "bottom_bleed_bg", "allow_over_6mp")
    meta = {key: getattr(args, key) for key in keys}
    meta["sources"] = {path: digest(Path(path)) for key in INPUTS if (path := meta[key])}
    meta["html_sha256"] = digest(work_dir / "cover-render.html")
    meta["portrait_html_sha256"] = digest(work_dir / "cover-render-3x4.html") if args.portrait else None
    (work_dir / "prepare-meta.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
    return meta


def load_prepare_meta(args: argparse.Namespace, work_dir: Path) -> dict:
    path = work_dir / "prepare-meta.json"
    if not path.is_file():
        raise SystemExit("ERROR: Run prepare before chrome or finalize.")
    meta = json.loads(path.read_text(encoding="utf-8"))
    if args.no_portrait and meta.get("portrait"):
        raise SystemExit("ERROR: no_portrait differs from prepared job. Run prepare again.")
    for key in GEOMETRY + INPUTS + ("top_buffer_bg", "bottom_bleed_bg"):
        value = getattr(args, key)
        if key in INPUTS and value:
            value = str(Path(value).expanduser().resolve())
        if value is not None and value != meta.get(key):
            raise SystemExit(f"ERROR: {key} differs from prepared job. Run prepare again.")
        setattr(args, key, meta.get(key))
    args.slug = validate_slug(args.slug if args.slug is not None else meta["slug"])
    args.copy_svgs = args.copy_svgs or meta["copy_svgs"]
    args.no_portrait = meta.get("no_portrait", False)
    args.allow_over_6mp = meta["allow_over_6mp"]
    if digest(work_dir / "cover-render.html") != meta["html_sha256"]:
        raise SystemExit("ERROR: Prepared HTML changed. Run prepare again.")
    if args.portrait and digest(work_dir / "cover-render-3x4.html") != meta.get("portrait_html_sha256"):
        raise SystemExit("ERROR: Prepared 3:4 HTML changed. Run prepare again.")
    if args.copy_svgs and args.step == "finalize":
        for source, expected in meta["sources"].items():
            if digest(Path(source)) != expected:
                raise SystemExit("ERROR: SVG changed. Run prepare again.")
    return meta


def svg_image(path: str, width: int, height: int, fit: str) -> str:
    # Each SVG is an independent image document. IDs, selectors and CSS URLs stay local.
    try:
        doc = minidom.parse(path)
    except (OSError, ExpatError) as exc:
        raise SystemExit(f"ERROR: Cannot read SVG {path}: {exc}") from exc
    root = doc.documentElement
    if root.localName != "svg":
        raise SystemExit(f"ERROR: Expected an SVG root in {path}.")
    if not root.hasAttribute("xmlns"):
        root.setAttribute("xmlns", "http://www.w3.org/2000/svg")
    viewbox = root.getAttribute("viewBox")
    if not viewbox:
        dims = [root.getAttribute(k).removesuffix("px") for k in ("width", "height")]
        viewbox = "0 0 " + " ".join(dims)
        root.setAttribute("viewBox", viewbox)
    try:
        _, _, w, h = map(float, re.split(r"[\s,]+", viewbox.strip()))
        if min(w, h) <= 0:
            raise ValueError
    except ValueError:
        raise SystemExit(f"ERROR: Set a valid viewBox or pixel dimensions in {path}.") from None
    if abs((w / h) / (width / height) - 1) > 0.02:
        print(f"WARNING: {path} viewBox differs from {width}x{height}. Check cropping and aspect ratio.",
              file=sys.stderr)
    root.setAttribute("width", str(width))
    root.setAttribute("height", str(height))
    root.setAttribute("preserveAspectRatio", fit)
    data = base64.b64encode(doc.toxml(encoding="utf-8")).decode("ascii")
    return f'<img width="{width}" height="{height}" src="data:image/svg+xml;base64,{data}">'


def write_html_page(body: str, width: int, height: int, path: Path) -> Path:
    page = f"""<!doctype html>
<meta charset="utf-8">
<style>
  body {{ margin:0; width:{width}px; height:{height}px; overflow:hidden; background:white;
         -webkit-font-smoothing:antialiased }}
  img {{ display:block }}
</style>
{body}"""
    path.write_text(page, encoding="utf-8")
    return path


def build_html(args: argparse.Namespace, work_dir: Path, width: int, height: int) -> Path:
    if args.preset == "wechat":
        body = svg_image(args.top, width, args.top_height, "xMidYMid slice")
        for size, bg in [(args.buffer_top, args.top_buffer_bg), (args.buffer_bleed, args.bottom_bleed_bg)]:
            if size:
                body += f'<div style="height:{size}px;background:{html.escape(bg or "white")}"></div>'
        body += svg_image(args.square, width, width, "xMidYMid slice")
        if args.portrait:
            portrait_body = svg_image(args.portrait, args.portrait_width, args.portrait_height, "xMidYMid slice")
            write_html_page(portrait_body, args.portrait_width, args.portrait_height, work_dir / "cover-render-3x4.html")
    else:
        body = svg_image(args.svg, width, height, "xMidYMid slice")
    return write_html_page(body, width, height, work_dir / "cover-render.html")


def run_chrome(args: argparse.Namespace, html_path: Path, raw_png_path: Path, width: int, height: int) -> None:
    if not Path(args.chrome_bin).is_file():
        raise SystemExit(f"ERROR: Chrome binary not found: {args.chrome_bin}")
    if not html_path.is_file():
        raise SystemExit(f"ERROR: Prepared HTML not found: {html_path} (run --step prepare first)")

    auto_profile: tempfile.TemporaryDirectory[str] | None = None
    if args.user_data_dir:
        user_data_dir = args.user_data_dir
    else:
        auto_profile = tempfile.TemporaryDirectory(prefix="cover-design-chrome-")
        user_data_dir = auto_profile.name

    try:
        cmd = [
            args.chrome_bin,
            "--headless=new",
            "--disable-gpu",
            f"--user-data-dir={user_data_dir}",
            "--no-first-run",
            "--no-default-browser-check",
            "--hide-scrollbars",
            f"--window-size={width},{height}",
            f"--force-device-scale-factor={args.scale}",
            f"--screenshot={raw_png_path}",
            html_path.as_uri(),
        ]
        proc = subprocess.run(cmd, capture_output=True, text=True)
    finally:
        if auto_profile is not None:
            auto_profile.cleanup()

    if proc.returncode != 0:
        detail = (proc.stderr or proc.stdout).strip()
        raise SystemExit(
            f"ERROR: Headless Chrome failed (exit {proc.returncode}).\n"
            f"If running inside a restricted sandbox, rerun ONLY '--step chrome' unsandboxed.\n"
            f"{detail}"
        )

    expected_w = width * args.scale
    expected_h = height * args.scale
    actual_w, actual_h = get_image_dimensions(raw_png_path)
    if (actual_w, actual_h) != (expected_w, expected_h):
        raise SystemExit(
            f"ERROR: Chrome rendered {actual_w}x{actual_h}, expected {expected_w}x{expected_h}."
        )


def encode_png(raw_png_path: Path, out_png: Path, width: int, height: int, vf_parts: list[str]) -> tuple[int, int]:
    vf = ",".join(vf_parts)
    cmd = [
        "ffmpeg",
        "-y",
        "-i",
        str(raw_png_path),
        "-vf",
        vf,
        "-pix_fmt",
        "rgb24",
        "-compression_level",
        "9",
        str(out_png),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        raise SystemExit(f"ERROR: ffmpeg failed (exit {proc.returncode}):\n{proc.stderr}")

    actual_w, actual_h = get_image_dimensions(out_png)
    if (actual_w, actual_h) != (width, height):
        raise SystemExit(f"ERROR: Final PNG is {actual_w}x{actual_h}, expected {width}x{height}.")
    return actual_w, actual_h


def run_finalize(args: argparse.Namespace, raw_png_path: Path, width: int, height: int,
                 portrait_raw_path: Path | None = None) -> dict[str, object]:
    if not raw_png_path.is_file():
        raise SystemExit(f"ERROR: Raw Chrome PNG not found: {raw_png_path} (run --step chrome first)")

    out_png, out_dir, slug = resolve_output_png(args, width, height)
    out_dir.mkdir(parents=True, exist_ok=True)

    vf_parts = []
    if args.preset == "wechat":
        # Extend actual edge pixels at capture resolution, before Lanczos samples the seam.
        split = (args.top_height + args.buffer_top) * args.scale
        lower = height * args.scale - split
        top = 0 if args.top_buffer_bg else args.buffer_top * args.scale
        bottom = 0 if args.bottom_bleed_bg else args.buffer_bleed * args.scale
        if top or bottom:
            vf_parts.append(
                "format=gbrp,split=2[a][b];"
                f"[a]crop=iw:{split}:0:0,fillborders=bottom={top}:mode=smear[upper];"
                f"[b]crop=iw:{lower}:0:{split},fillborders=top={bottom}:mode=smear[lower];"
                "[upper][lower]vstack"
            )
    vf_parts.append(f"scale={width}:{height}:flags=lanczos+accurate_rnd")
    if args.unsharp > 0:
        vf_parts.append(f"unsharp=3:3:{args.unsharp:.2f}:3:3:0.0")
    actual_w, actual_h = encode_png(raw_png_path, out_png, width, height, vf_parts)

    portrait_info: dict[str, object] | None = None
    portrait_png: Path | None = None
    if args.preset == "wechat" and args.portrait:
        if portrait_raw_path is None or not portrait_raw_path.is_file():
            raise SystemExit(f"ERROR: Raw Chrome 3:4 PNG not found: {portrait_raw_path} (run --step chrome first)")
        pw, ph = args.portrait_width, args.portrait_height
        portrait_png = output_path(out_dir, slug, "3x4", "png")
        p_vf = [f"scale={pw}:{ph}:flags=lanczos+accurate_rnd"]
        if args.unsharp > 0:
            p_vf.append(f"unsharp=3:3:{args.unsharp:.2f}:3:3:0.0")
        actual_pw, actual_ph = encode_png(portrait_raw_path, portrait_png, pw, ph, p_vf)
        portrait_info = {
            "output_png": str(portrait_png),
            "width": actual_pw,
            "height": actual_ph,
            "total_pixels": actual_pw * actual_ph,
            "bytes": portrait_png.stat().st_size,
        }

    copied_svgs: list[str] = []
    if args.copy_svgs:
        if args.preset == "wechat":
            pairs = [
                (Path(args.top), output_path(out_dir, slug, "2.35x1", "svg")),
                (Path(args.square), output_path(out_dir, slug, "1x1", "svg")),
            ]
            if args.portrait:
                pairs.append((Path(args.portrait), output_path(out_dir, slug, "3x4", "svg")))
        else:
            suffix = SINGLE_PRESETS[args.preset][2] if args.preset in SINGLE_PRESETS else f"{width}x{height}"
            pairs = [(Path(args.svg), output_path(out_dir, slug, suffix, "svg"))]
        for src, dst in pairs:
            if src != dst:
                shutil.copy2(src, dst)
            copied_svgs.append(str(dst))

    inspect_files: list[str] = []
    if args.inspect_dir:
        inspect_dir = Path(args.inspect_dir).expanduser().resolve()
        inspect_dir.mkdir(parents=True, exist_ok=True)

        detail_crop = output_path(inspect_dir, "detail", "crop", "png")
        shutil.copy2(out_png, detail_crop)
        if args.preset == "wechat":
            detail_x = int(actual_w * 0.44)
            detail_w = actual_w - detail_x
            detail_y = 0
            detail_h = args.top_height
        elif args.preset == "square":
            detail_x = int(actual_w * 0.15)
            detail_w = max(1, actual_w - detail_x * 2)
            detail_y = int(actual_h * 0.15)
            detail_h = max(1, actual_h - detail_y * 2)
        elif args.preset == "3x4":
            detail_x = int(actual_w * 0.08)
            detail_w = max(1, actual_w - detail_x * 2)
            detail_y = int(actual_h * 0.42)
            detail_h = max(1, int(actual_h * 0.50))
        else:
            detail_x = int(actual_w * 0.45)
            detail_w = actual_w - detail_x
            detail_y = int(actual_h * 0.04)
            detail_h = max(1, actual_h - detail_y * 2)
        subprocess.run(
            ["sips", "-c", str(detail_h), str(detail_w), "--cropOffset", str(detail_y), str(detail_x), str(detail_crop)],
            capture_output=True,
            text=True,
            check=True,
        )
        inspect_files.append(str(detail_crop))

        if args.preset == "wechat":
            seam_crop = output_path(inspect_dir, "seam", "crop", "png")
            seam_y = max(0, args.top_height - 31)
            seam_w = actual_w
            seam_h = min(actual_h - seam_y, 128 + args.buffer_top + args.buffer_bleed)
            shutil.copy2(out_png, seam_crop)
            subprocess.run(
                ["sips", "-c", str(seam_h), str(seam_w), "--cropOffset", str(seam_y), "0", str(seam_crop)],
                capture_output=True,
                text=True,
                check=True,
            )
            inspect_files.append(str(seam_crop))

            if portrait_png is not None and portrait_info is not None:
                p_w = int(portrait_info["width"])
                p_h = int(portrait_info["height"])
                portrait_crop = output_path(inspect_dir, "portrait-detail", "crop", "png")
                shutil.copy2(portrait_png, portrait_crop)
                px = int(p_w * 0.08)
                pw_c = max(1, p_w - px * 2)
                py = int(p_h * 0.42)
                ph_c = max(1, int(p_h * 0.50))
                subprocess.run(
                    ["sips", "-c", str(ph_c), str(pw_c), "--cropOffset", str(py), str(px), str(portrait_crop)],
                    capture_output=True,
                    text=True,
                    check=True,
                )
                inspect_files.append(str(portrait_crop))

    result: dict[str, object] = {
        "preset": args.preset,
        "output_png": str(out_png),
        "width": actual_w,
        "height": actual_h,
        "total_pixels": actual_w * actual_h,
        "bytes": out_png.stat().st_size,
        "copied_svgs": copied_svgs,
        "inspect_files": inspect_files,
    }
    if portrait_info is not None:
        result["portrait"] = portrait_info
    return result


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Render 2x supersampled cover PNGs for 16x9, og, 2.35x1, square, 3x4, custom, or wechat 2-in-1 + 3:4."
    )
    parser.add_argument(
        "--preset",
        choices=["16x9", "og", "2.35x1", "square", "3x4", "custom", "wechat"],
        default=None,
        help="Target platform preset (default: 16x9, or restored from prepare-meta.json).",
    )
    parser.add_argument(
        "--spec",
        help="Layout spec JSON (routed by layout; default: pipeline). Generates and delivers matching SVG sources.",
    )
    parser.add_argument("--svg", help="Input SVG path (for single-SVG presets: 16x9, og, 2.35x1, square, 3x4, custom).")
    parser.add_argument("--top", help="Top 2.35:1 SVG path (for --preset wechat).")
    parser.add_argument("--square", help="Bottom 1:1 SVG path (for --preset wechat).")
    parser.add_argument("--portrait", help="Companion 3:4 SVG path (for --preset wechat).")
    parser.add_argument("--no-portrait", action="store_true", help="Skip companion 3:4 output (for --preset wechat).")
    parser.add_argument("--portrait-width", type=int, default=None, help="WeChat companion 3:4 width (default: 1200).")
    parser.add_argument("--portrait-height", type=int, default=None, help="WeChat companion 3:4 height (default: 1600).")
    parser.add_argument("--slug", help="Output filename stem (defaults to input SVG stem or prepare metadata).")
    parser.add_argument("--out-dir", default=DEFAULT_OUT_DIR, help=f"Output dir (default: {DEFAULT_OUT_DIR}).")
    parser.add_argument("--out", help="Explicit output PNG path (overrides --out-dir/--slug).")
    parser.add_argument("--width", type=int, default=None, help="Output width (overrides preset default).")
    parser.add_argument("--height", type=int, default=None, help="Output height (for single-SVG presets).")
    parser.add_argument("--top-height", type=int, default=None, help="WeChat top 2.35:1 height (default: 851).")
    parser.add_argument("--buffer-top", type=int, default=None, help="WeChat top cushion height (default: 20).")
    parser.add_argument("--buffer-bleed", type=int, default=None, help="WeChat upward bleed height (default: 12).")
    parser.add_argument("--top-buffer-bg", help="WeChat upper buffer CSS background.")
    parser.add_argument("--bottom-bleed-bg", help="WeChat upward bleed CSS background.")
    parser.add_argument("--scale", type=int, default=None, help="Chrome supersampling factor (default: 2).")
    parser.add_argument("--unsharp", type=float, default=0.20, help="Luma unsharp amount (0 disables, default: 0.20).")
    parser.add_argument("--chrome-bin", default=DEFAULT_CHROME_BIN, help="Path to Google Chrome executable.")
    parser.add_argument("--user-data-dir", default=None, help="Optional Chrome user-data-dir (auto temp dir by default).")
    parser.add_argument("--work-dir", help="Intermediate working directory (required when splitting --step).")
    parser.add_argument(
        "--step",
        choices=["all", "prepare", "chrome", "finalize"],
        default="all",
        help="Run full pipeline or a single step (default: all).",
    )
    parser.add_argument("--copy-svgs", action="store_true", help="Copy input SVG(s) to output directory.")
    parser.add_argument("--inspect-dir", help="Optional dir to write QA crop PNG(s).")
    parser.add_argument("--keep-temp", action="store_true", help="Keep intermediate HTML and raw PNG.")
    parser.add_argument("--allow-over-6mp", action="store_true", help="Allow WeChat output exceeding 6,000,000 pixels.")
    return parser.parse_args()


def run(args: argparse.Namespace, work_dir: Path) -> dict:
    html_path = work_dir / "cover-render.html"
    portrait_html_path = work_dir / "cover-render-3x4.html"
    raw = work_dir / "cover-render-raw.png"
    portrait_raw = work_dir / "cover-render-3x4-raw.png"
    meta_path = work_dir / "prepare-meta.json"
    if any(path.is_symlink() for path in (meta_path, raw, html_path, portrait_raw, portrait_html_path)):
        raise SystemExit("ERROR: Refusing symbolic links in the render job.")
    if args.step in ("all", "prepare"):
        meta_path.unlink(missing_ok=True)
        raw.unlink(missing_ok=True)
        portrait_html_path.unlink(missing_ok=True)
        portrait_raw.unlink(missing_ok=True)
        args.preset = args.preset or ("wechat" if args.top and args.square else "16x9")
        if args.scale is None:
            args.scale = 2
        width, height = check_geometry(args)
        prepare_sources(args, work_dir)
        build_html(args, work_dir, width, height)
        meta = save_prepare_meta(args, work_dir)
        if args.step == "prepare":
            prepared: dict[str, object] = {
                "preset": args.preset, "width": width, "height": height,
                "html": str(html_path), "meta": str(meta_path),
            }
            if args.portrait:
                prepared["portrait_html"] = str(portrait_html_path)
                prepared["portrait_width"] = args.portrait_width
                prepared["portrait_height"] = args.portrait_height
            return prepared
    else:
        if args.spec:
            raise SystemExit("ERROR: Pass --spec only to prepare or all.")
        meta = load_prepare_meta(args, work_dir)
        width, height = check_geometry(args)

    if args.step in ("all", "chrome"):
        prepared_job = digest(meta_path)
        raw.unlink(missing_ok=True)
        portrait_raw.unlink(missing_ok=True)
        run_chrome(args, html_path, raw, width, height)
        if args.portrait:
            run_chrome(args, portrait_html_path, portrait_raw, args.portrait_width, args.portrait_height)
        if args.step == "chrome" or args.work_dir or args.keep_temp:
            if (digest(meta_path) != prepared_job
                    or digest(html_path) != meta["html_sha256"]
                    or (args.portrait and digest(portrait_html_path) != meta.get("portrait_html_sha256"))):
                raise SystemExit("ERROR: Render inputs changed during capture.")
            meta["raw_sha256"] = digest(raw)
            if args.portrait:
                meta["portrait_raw_sha256"] = digest(portrait_raw)
            meta_path.write_text(json.dumps(meta, indent=2), encoding="utf-8")
        if args.step == "chrome":
            captured: dict[str, object] = {
                "preset": args.preset, "raw_png": str(raw),
                "width": width * args.scale, "height": height * args.scale,
            }
            if args.portrait:
                captured["portrait_raw_png"] = str(portrait_raw)
                captured["portrait_width"] = args.portrait_width * args.scale
                captured["portrait_height"] = args.portrait_height * args.scale
            return captured
    else:
        if not meta.get("raw_sha256") or digest(raw) != meta["raw_sha256"]:
            raise SystemExit("ERROR: No matching screenshot. Run --step chrome again.")
        if get_image_dimensions(raw) != (width * args.scale, height * args.scale):
            raise SystemExit("ERROR: Screenshot dimensions do not match prepared job.")
        if args.portrait:
            if not meta.get("portrait_raw_sha256") or digest(portrait_raw) != meta["portrait_raw_sha256"]:
                raise SystemExit("ERROR: No matching 3:4 screenshot. Run --step chrome again.")
            if get_image_dimensions(portrait_raw) != (args.portrait_width * args.scale, args.portrait_height * args.scale):
                raise SystemExit("ERROR: 3:4 screenshot dimensions do not match prepared job.")
    if args.portrait:
        return run_finalize(args, raw, width, height, portrait_raw_path=portrait_raw)
    return run_finalize(args, raw, width, height)


def main() -> None:
    args = parse_args()
    if args.step != "all" and not args.work_dir:
        raise SystemExit("ERROR: --work-dir is required when splitting steps.")
    if args.work_dir or args.keep_temp:
        work_dir = (Path(args.work_dir).expanduser().resolve() if args.work_dir
                    else Path(tempfile.mkdtemp(prefix="cover-design-")))
        work_dir.mkdir(parents=True, exist_ok=True)
        print(f"Keeping work directory: {work_dir}", file=sys.stderr)
        result = run(args, work_dir)
        result["work_dir"] = str(work_dir)
    else:
        with tempfile.TemporaryDirectory(prefix="cover-design-") as tmp:
            result = run(args, Path(tmp))
    print(json.dumps({"step": args.step, **result}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
