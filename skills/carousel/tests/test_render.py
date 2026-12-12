import importlib.util
import json
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]


class RenderTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.output = self.root / "мои карточки"

    def render(self, source, *args):
        return subprocess.run([sys.executable, ROOT / "scripts" / "render.py",
                               source, self.output, *args], capture_output=True, text=True)

    def test_html_keeps_user_text_inert(self):
        source = self.root / "test.json"
        slide = {"title": "</script><img src=x>", "body": "Вопрос & ответ"}
        source.write_text(json.dumps({"slides": [slide, slide]}), encoding="utf-8")
        result = self.render(source)
        self.assertEqual(result.returncode, 0, result.stderr)
        html = (self.output / "index.html").read_text(encoding="utf-8")
        self.assertNotIn("<img src=x>", html)
        self.assertIn("Вопрос & ответ", html)
        self.assertNotEqual(self.render(source).returncode, 0)

    def test_bad_slide_cannot_create_a_partial_deck(self):
        source = self.root / "test.json"
        source.write_text('{"slides":[{"title":"1","body":"A"},{"title":"2"}]}', encoding="utf-8")
        result = self.render(source)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("body", result.stderr)
        self.assertFalse(self.output.exists())

    @unittest.skipUnless(importlib.util.find_spec("playwright"), "Needs Playwright and Chromium or Chrome")
    def test_demo_exports_five_portrait_pngs_in_order(self):
        result = self.render(ROOT / "assets" / "demo.json", "--png")
        self.assertEqual(result.returncode, 0, result.stderr)
        images = sorted(self.output.glob("*.png"))
        self.assertEqual([p.stem for p in images], ["01", "02", "03", "04", "05"])
        for path in images:
            header = path.read_bytes()[:24]
            self.assertEqual(header[:8], b"\x89PNG\r\n\x1a\n")
            self.assertEqual(struct.unpack(">II", header[16:24]), (1080, 1350))

    @unittest.skipUnless(importlib.util.find_spec("playwright"), "Needs Playwright and Chromium or Chrome")
    def test_gallery_keeps_art_clear_of_the_header_and_offers_real_downloads(self):
        from playwright.sync_api import sync_playwright
        result = self.render(ROOT / "assets" / "demo.json")
        self.assertEqual(result.returncode, 0, result.stderr)
        with sync_playwright() as pw:
            channel = None if Path(pw.chromium.executable_path).exists() else "chrome"
            with pw.chromium.launch(channel=channel) as browser:
                page = browser.new_page(offline=True)
                page.goto((self.output / "index.html").as_uri())
                with page.expect_download(timeout=3000) as pending:
                    page.locator("a").first.click(timeout=3000)
                downloaded = pending.value.path().read_bytes()
                self.assertEqual(struct.unpack(">II", downloaded[16:24]), (1080, 1350))
                for card in page.locator("canvas").all():
                    # A strip below the series name must be free of decorative strokes.
                    clear = card.evaluate("""canvas => {
                      const row = canvas.getContext("2d").getImageData(0, 92, 1080, 12).data;
                      return row.every((v, i) => v === row[i % 4]);
                    }""")
                    self.assertTrue(clear)


if __name__ == "__main__":
    unittest.main()
