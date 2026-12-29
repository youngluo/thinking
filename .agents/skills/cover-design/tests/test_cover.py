"""Run with unittest discover. Set COVER_TEST_CHROME=1 for real macOS exports."""

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from build_pipeline import build_pipeline
import render_cover as render

SPEC = ROOT / "examples/frontend-build.json"


class CoverTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.work = Path(tmp.name).resolve()
        self.out = self.work / "out"
        self.raw = self.work / "cover-render-raw.png"

    def step(self, step, *flags):
        with patch.object(sys, "argv", ["render_cover.py", "--step", step, "--work-dir",
                                       str(self.work), "--out-dir", str(self.out), *map(str, flags)]):
            return render.run(render.parse_args(), self.work)

    def test_aspects_coexist(self):
        for aspect in ("2.35:1", "16:9", "1.91:1"):
            build_pipeline(SPEC, self.out, aspect, no_square=aspect != "2.35:1")
        self.assertEqual(
            {p.name: ET.parse(p).getroot().get("viewBox") for p in self.out.glob("*.svg")},
            {"frontend-build-2.35x1.svg": "0 0 1800 766", "frontend-build-1x1.svg": "0 0 1000 1000",
             "frontend-build-16x9.svg": "0 0 1800 1012", "frontend-build-og.svg": "0 0 1800 942"},
        )

    def test_unsafe_slugs_and_links(self):
        for slug in ("", "..", "../outside", r"..\outside", "/absolute", "line\nbreak"):
            with self.subTest(slug=slug), self.assertRaises(SystemExit):
                build_pipeline(SPEC, self.out, slug=slug)
            with self.subTest(slug=slug), self.assertRaises(SystemExit):
                self.step("prepare", "--svg", ROOT / "examples/chrome-rendering-cover.svg", "--slug", slug)
        self.out.mkdir()
        (self.out / "demo-16x9.svg").symlink_to(self.work / "outside")
        with self.assertRaises(SystemExit):
            build_pipeline(SPEC, self.out, "16:9", slug="demo")
        self.assertFalse((self.work / "outside").exists())

    def test_technical_labels(self):
        config = self.work / "cli.json"
        config.write_text(json.dumps({"chips": [{"label": "--watch & <dev>"}],
                                      "stages": [{"zh": "--检查", "en": "--inspect"}]}))
        result = build_pipeline(config, self.out)
        for key in ("banner_svg", "square_svg"):
            text = "".join(ET.parse(result[key]).getroot().itertext())
            self.assertIn("--watch & <dev>", text)
            if key == "banner_svg":
                self.assertIn("--inspect", text)

    def test_title_cjk_punctuation_and_single_line_layout(self):
        config = self.work / "punct.json"
        config.write_text(json.dumps({
            "slug": "punct-demo",
            "eyebrow": "前端架构",
            "title": ["深入理解「RSC」"],
            "chips": [{"label": "RSC", "color": "#0070F3"}],
            "canvas": {"top_bar": {}},
        }))
        result = build_pipeline(config, self.out)
        self.assertIn("python3 -B ", result["render_hint"])
        banner_xml = Path(result["banner_svg"]).read_text(encoding="utf-8")
        self.assertNotIn('dx="16"', banner_xml)
        self.assertNotIn("url(#topBarGrad)", banner_xml)
        self.assertIn("PingFang SC", banner_xml)
        self.assertIn('translate(84, 408)', banner_xml)

        missing_defs = self.work / "missing-defs.json"
        missing_defs.write_text(json.dumps({"slug": "missing", "extra_defs_file": "nope.svg"}))
        with self.assertRaisesRegex(SystemExit, "extra_defs_file not found"):
            build_pipeline(missing_defs, self.out)

        mixed = self.work / "mixed.json"
        mixed.write_text(json.dumps({"slug": "mixed-demo", "title": ["Chrome 渲染机制", "SSE 与 NDJSON"]}))
        mixed_res = build_pipeline(mixed, self.out)
        mixed_xml = Path(mixed_res["banner_svg"]).read_text(encoding="utf-8")
        self.assertIn('dx="16"', mixed_xml)

    def test_wechat_html_uses_slice_aspect_preservation(self):
        info = self.step("prepare", "--spec", SPEC, "--preset", "wechat")
        html_text = Path(info["html"]).read_text(encoding="utf-8")
        images = [chunk.split('"', 1)[0] for chunk in html_text.split("data:image/svg+xml;base64,")[1:]]
        self.assertEqual(len(images), 2)
        import base64
        for encoded in images:
            svg_xml = base64.b64decode(encoded).decode("utf-8")
            self.assertIn('preserveAspectRatio="xMidYMid slice"', svg_xml)

    def test_layout_dispatch_and_validation(self):
        self.assertEqual(list(render.LAYOUT_BUILDERS), ["pipeline"])
        default_spec = self.work / "default.json"
        default_spec.write_text(json.dumps({"slug": "default-layout"}))
        info = self.step("prepare", "--spec", default_spec, "--preset", "16x9")
        self.assertEqual(info["preset"], "16x9")

        unknown_spec = self.work / "unknown.json"
        unknown_spec.write_text(json.dumps({"layout": "unknown", "slug": "bad-layout"}))
        with self.assertRaisesRegex(SystemExit, "Unsupported layout"):
            self.step("prepare", "--spec", unknown_spec, "--preset", "16x9")
        with self.assertRaisesRegex(SystemExit, "only supports layout 'pipeline'"):
            build_pipeline(unknown_spec, self.out)

    def test_prepare_invalidates_previous_capture(self):
        self.step("prepare", "--spec", SPEC)
        self.raw.write_bytes(b"old")
        self.step("prepare", "--spec", SPEC, "--preset", "square")
        self.assertFalse(self.raw.exists())
        self.raw.write_bytes(b"old")
        with self.assertRaisesRegex(SystemExit, "screenshot"):
            self.step("finalize")

    def test_capture_integrity_and_repeated_finalize(self):
        self.step("prepare", "--spec", SPEC, "--preset", "og")
        with patch.object(render, "run_chrome", side_effect=lambda *args: self.raw.write_bytes(b"new")):
            self.step("chrome")
        with patch.object(render, "get_image_dimensions", return_value=(4800, 2520)), \
                patch.object(render, "run_finalize") as export:
            self.step("finalize")
            self.step("finalize", "--unsharp", "0")
            self.assertEqual(export.call_count, 2)
            self.assertEqual(export.call_args.args[0].unsharp, 0)
        with patch.object(render, "get_image_dimensions", return_value=(100, 100)), \
                self.assertRaisesRegex(SystemExit, "dimensions"):
            self.step("finalize")
        self.raw.write_bytes(b"wrong")
        with self.assertRaisesRegex(SystemExit, "screenshot"):
            self.step("finalize")

    def test_changed_job_rejected(self):
        info = self.step("prepare", "--spec", SPEC)
        with self.assertRaisesRegex(SystemExit, "width"):
            self.step("chrome", "--width", "900")
        Path(info["html"]).write_text("<html></html>")
        with self.assertRaisesRegex(SystemExit, "HTML"):
            self.step("chrome")

    @unittest.skipUnless(os.getenv("COVER_TEST_CHROME") == "1", "requires Chrome, ffmpeg and sips")
    def test_reference_isolation_and_real_edge_pixels(self):
        for name, color, ref, height in [("top", "red", "url('#g')", 851),
                                         ("square", "blue", 'url("#g")', 2000)]:
            (self.work / f"{name}.svg").write_text(f"""<svg xmlns='http://www.w3.org/2000/svg'
                viewBox='0 0 2000 {height}'><defs><linearGradient id='g' x2='100%' y2='100%'>
                <stop stop-color='{color}'/><stop offset='1' stop-color='black'/></linearGradient></defs>
                <style>.bg {{fill:{ref}}}</style><rect class='bg' width='100%' height='100%'/></svg>""")
        result = self.step("all", "--preset", "wechat", "--top", self.work / "top.svg",
                           "--square", self.work / "square.svg", "--unsharp", "0")
        pixels = subprocess.check_output(["ffmpeg", "-v", "error", "-i", result["output_png"],
                                          "-pix_fmt", "rgb24", "-f", "rawvideo", "-"])
        def rgb(x, y):
            start = (2000 * y + x) * 3
            return pixels[start:start+3]
        for x in (80, 900, 1800):
            self.assertGreater(rgb(x, 860)[0], 5)
            self.assertLess(rgb(x, 860)[2], 4)
            self.assertGreater(rgb(x, 877)[2], 100)
            self.assertLess(rgb(x, 877)[0], 4)
            for edge, bleed in ((850, 860), (883, 877)):
                self.assertLessEqual(max(abs(a - b) for a, b in zip(rgb(x, edge), rgb(x, bleed))), 3)
