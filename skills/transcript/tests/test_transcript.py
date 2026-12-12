import io
import json
import os
import runpy
import sys
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "transcript.py"
SEGMENT = {"text": "Первая фраза", "start": 60.5, "duration": 3.2}
VIDEO = "abc123_DEF-"


class TranscriptTest(unittest.TestCase):
    def cli(self, args, data=None, status=200, token="offline-test", success=True):
        self.assertTrue(SCRIPT.is_file(), "Missing transcript CLI")
        stdout, stderr = io.StringIO(), io.StringIO()
        with patch.dict(os.environ, {"TRANSCRIPT_API_KEY": token}), \
                patch.object(sys, "argv", [str(SCRIPT), *args]), \
                patch("http.client.HTTPSConnection") as https, \
                redirect_stdout(stdout), redirect_stderr(stderr):
            conn = https.return_value
            response = conn.getresponse.return_value
            response.status = status
            response.read.return_value = json.dumps(data).encode()
            try:
                runpy.run_path(str(SCRIPT), run_name="__main__")
                code = 0
            except SystemExit as exc:
                code = exc.code
        self.assertEqual(code == 0, success, stderr.getvalue())
        self.assertNotIn("offline-test", stdout.getvalue() + stderr.getvalue() + str(code))
        if https.called:
            self.assertEqual(https.call_count, 1)
            self.assertEqual(https.call_args.args[0], "transcriptapi.com")
            self.assertGreater(https.call_args.kwargs["timeout"], 0)
            conn.request.assert_called_once()
            method, path = conn.request.call_args.args
            self.assertEqual(method, "GET")
            self.assertNotIn(token, path)
            self.assertEqual(conn.request.call_args.kwargs["headers"]["Authorization"], "Bearer " + token)
            self.assertEqual(urlsplit(path).path, "/api/v2/youtube/transcript")
            return stdout.getvalue(), parse_qs(urlsplit(path).query)
        return stdout.getvalue(), None

    def test_check_reports_local_setup_only(self):
        for token in ("", "offline-test"):
            out, params = self.cli(["--check"], token=token)
            self.assertIsNone(params)
            self.assertEqual(json.loads(out)["configured"], bool(token))

    def test_no_spend_without_valid_id_live_and_key(self):
        for args in (["--live"], ["--video", VIDEO], ["--live", "--video", "http://example.org/" + VIDEO],
                     ["--live", "--video", "https://youtube.com.example.org/watch?v=" + VIDEO],
                     ["--live", "--video", "https://youtube.com/watch?v=" + VIDEO + "&v=" + VIDEO]):
            self.assertIsNone(self.cli(args, success=False)[1])
        self.assertIsNone(self.cli(["--live", "--video", VIDEO], token="", success=False)[1])

    def test_only_send_id_and_return_timestamped_captions(self):
        for link in (VIDEO, "https://youtu.be/" + VIDEO + "?si=tracking",
                     "https://www.youtube.com/shorts/" + VIDEO,
                     "https://m.youtube.com/watch?v=" + VIDEO + "&t=10"):
            out, params = self.cli(["--live", "--video", link], {"transcript": [SEGMENT]})
            self.assertEqual(params, {"video_url": [VIDEO], "format": ["json"],
                                      "include_timestamp": ["true"], "send_metadata": ["true"]})
            self.assertEqual(json.loads(out)["transcript"], [SEGMENT])

    def test_plain_text_without_extra_requests(self):
        out, _ = self.cli(["--live", "--video", VIDEO, "--text"], {"transcript": [SEGMENT]})
        self.assertEqual(out.strip(), SEGMENT["text"])

    def test_no_redirect_retry_or_leaked_error_body(self):
        for code in (301, 401, 402, 403, 404, 429, 500, 200):
            self.cli(["--live", "--video", VIDEO], {"error": "offline-test"}, status=code, success=False)


if __name__ == "__main__":
    unittest.main()
