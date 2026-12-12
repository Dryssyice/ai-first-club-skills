import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "prepare.py"


class PrepareTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.output = self.root / "план"
        self.data = {"wpm": 120, "scenes": [
            {"say": "Раз, два.", "shot": "Средний план", "pause": 0.5},
            {"say": "Три — четыре!", "shot": "Сменить план"},
        ]}

    def run_script(self):
        source = self.root / "речь.json"
        source.write_text(json.dumps(self.data), encoding="utf-8")
        return subprocess.run([sys.executable, SCRIPT, source, self.output],
                              capture_output=True, text=True)

    def test_speech_excludes_directions_and_pause_delays_next_shot(self):
        result = self.run_script()
        self.assertEqual(result.returncode, 0, result.stderr)
        speech = (self.output / "voiceover.txt").read_text(encoding="utf-8")
        self.assertEqual(speech.strip(), "Раз, два.\n\nТри — четыре!")
        plan = (self.output / "storyboard.txt").read_text(encoding="utf-8")
        self.assertIn("1.5–2.5", plan)
        self.assertIn("Сменить план", plan)

    def test_invalid_timing_and_unfilmable_scene_leave_no_files(self):
        for key, value in [("pause", -1), ("pause", "2"), ("shot", " "), ("say", "…")]:
            with self.subTest(key=key, value=value):
                original = self.data["scenes"][0].copy()
                self.data["scenes"][0][key] = value
                result = self.run_script()
                self.assertNotEqual(result.returncode, 0)
                self.assertIn(key, result.stderr)
                self.assertFalse(self.output.exists())
                self.data["scenes"][0] = original

    def test_zero_rate_rejected_before_writing(self):
        self.data["wpm"] = 0
        result = self.run_script()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("wpm", result.stderr)
        self.assertFalse(self.output.exists())

    def test_existing_edit_survives_rerun(self):
        self.output.mkdir()
        target = self.output / "voiceover.txt"
        target.write_text("Моя правка", encoding="utf-8")
        result = self.run_script()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn(str(self.output), result.stderr)
        self.assertEqual(target.read_text(encoding="utf-8"), "Моя правка")


if __name__ == "__main__":
    unittest.main()
