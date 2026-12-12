import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "analyze.py"
HEADER = "title,format,views,saves,shares\n"


class AnalysisTest(unittest.TestCase):
    def run_cli(self, text=None, valid=True):
        self.assertTrue(SCRIPT.is_file(), "Missing analysis CLI")
        with tempfile.TemporaryDirectory() as folder:
            args = ["--demo"]
            if text is not None:
                source = Path(folder) / "local.csv"
                source.write_text(text, encoding="utf-8-sig")
                args = ["--csv", str(source)]
            result = subprocess.run([sys.executable, str(SCRIPT), *args], capture_output=True, text=True)
        if valid:
            self.assertEqual(result.returncode, 0, result.stderr)
            return json.loads(result.stdout)
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse(result.stdout)
        self.assertTrue(result.stderr)
        self.assertNotIn("Traceback", result.stderr)
        self.assertNotIn("private-title", result.stderr)

    def test_demo_has_labeled_examples_for_all_formats(self):
        report = self.run_cli()
        self.assertEqual(report["mode"], "demo")
        self.assertEqual(set(report["by_format"]), {"reel", "post", "carousel"})
        self.assertTrue(report["items"])

    def test_group_rates_use_total_views_not_average_of_post_rates(self):
        data = HEADER + '"Пример, один",reel,100,1,1\nБ,reel,900,18,3\nВ,post,1,0,0\n'
        report = self.run_cli(data)
        self.assertEqual(report["mode"], "csv")
        self.assertEqual(report["items"][0]["title"], "Пример, один")
        self.assertEqual(report["items"][0]["saves_per_1000"], 10)
        group = report["by_format"]["reel"]
        self.assertEqual(group["views"], 1000)
        self.assertEqual(group["saves_per_1000"], 19)
        self.assertEqual(group["shares_per_1000"], 4)
        self.assertEqual(report["by_format"]["post"]["shares_per_1000"], 0)

    def test_zero_view_rates_are_null_and_excluded_from_comparison(self):
        data = HEADER + "А,reel,0,4,0\nБ,reel,500,1,0\nВ,carousel,0,0,0\n"
        report = self.run_cli(data)
        self.assertIsNone(report["items"][0]["saves_per_1000"])
        self.assertEqual(report["by_format"]["reel"]["saves_per_1000"], 2)
        self.assertEqual(report["by_format"]["reel"]["excluded_zero_views"], 1)
        self.assertIsNone(report["by_format"]["carousel"]["shares_per_1000"])

    def test_bad_rows_do_not_produce_partial_reports(self):
        for row in ("private-title,reel,3,-1,2", "А,other,1,1,1", "А,post,1.5,2,3",
                    "А,reel,5,,1", "А,reel,4,1", "А,post,20,1,0,extra", ",post,3,4,0"):
            with self.subTest(row=row):
                self.run_cli(HEADER + "Б,reel,1,0,1\n" + row, valid=False)

    def test_empty_or_wrong_columns(self):
        for data in ("", HEADER, "title,format,views,likes,shares\nА,reel,100,2,3\n"):
            self.run_cli(data, valid=False)


if __name__ == "__main__":
    unittest.main()
