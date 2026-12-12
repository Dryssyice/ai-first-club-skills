import io
import json
import os
import runpy
import sys
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "x_search.py"


class GrokTest(unittest.TestCase):
    def cli(self, args, data=None, status=200, token="offline-test", success=True):
        self.assertTrue(SCRIPT.is_file(), "Missing Grok CLI")
        stdout, stderr = io.StringIO(), io.StringIO()
        with patch.dict(os.environ, {"XAI_API_KEY": token}, clear=True), \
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
            self.assertEqual(https.call_args.args[0], "api.x.ai")
            self.assertEqual(https.call_count, 1)
            conn.request.assert_called_once()
            self.assertEqual(conn.request.call_args.args, ("POST", "/v1/responses"))
            self.assertEqual(conn.request.call_args.kwargs["headers"]["Authorization"], "Bearer offline-test")
            return stdout.getvalue(), json.loads(conn.request.call_args.kwargs["body"])
        return stdout.getvalue(), None

    def test_check_key_and_validate_before_network(self):
        for token in ("", "offline-test"):
            output, request = self.cli(["--check"], token=token)
            self.assertIsNone(request)
            self.assertEqual(json.loads(output)["XAI_API_KEY"], bool(token))
        self.assertIsNone(self.cli(["--live", "AI"], token="", success=False)[1])
        for flags in ([], ["--li"], ["--live", "--handles", "a", "--exclude", "b"],
                      ["--live", "--from", "yesterday"], ["--live", "--from", "2026-03-04", "--to", "2026-01-01"]):
            self.assertIsNone(self.cli(["AI", *flags], success=False)[1])

    def test_scoped_x_search_and_citations(self):
        url = "https://x.com/NASA/status/42"
        data = {"citations": [url], "output": [{"type": "message", "content": [
            {"type": "output_text", "text": "Результат",
             "annotations": [{"type": "url_citation", "url": url}]}]}]}
        output, request = self.cli(["--live", "Астрономия", "--handles", "@NASA,esa",
                                    "--from", "2026-01-02", "--videos"], data)
        self.assertEqual(output.count(url), 1)
        self.assertIn("Результат", output)
        self.assertFalse(request["store"])
        self.assertEqual(request["input"][0]["content"], "Астрономия")
        self.assertEqual(request["tools"], [{"type": "x_search", "allowed_x_handles": ["NASA", "esa"],
                                              "from_date": "2026-01-02", "enable_video_understanding": True}])

    def test_errors_no_body_redirects_or_retries(self):
        for status in (200, 307, 401, 429, 500):
            output, request = self.cli(["--live", "test"], {"error": "offline-test"}, status, success=False)
            self.assertIsNotNone(request)
            self.assertFalse(output)
