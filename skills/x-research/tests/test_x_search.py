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

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "search.py"


class SearchTest(unittest.TestCase):
    def cli(self, args, data=(), status=200, token="offline-test", success=True):
        self.assertTrue(SCRIPT.is_file(), "Missing search CLI")
        stdout, stderr = io.StringIO(), io.StringIO()
        with patch.dict(os.environ, {"X_BEARER_TOKEN": token}), \
                patch.object(sys, "argv", [str(SCRIPT), *args]), \
                patch("http.client.HTTPSConnection") as https, \
                redirect_stdout(stdout), redirect_stderr(stderr):
            conn = https.return_value
            response = conn.getresponse.return_value
            response.status = status
            response.read.side_effect = [json.dumps(item).encode() for item in data]
            try:
                runpy.run_path(str(SCRIPT), run_name="__main__")
                code = 0
            except SystemExit as exc:
                code = exc.code
        self.assertEqual(code == 0, success, stderr.getvalue())
        self.assertNotIn("offline-test", stdout.getvalue() + stderr.getvalue() + str(code))
        calls = []
        for call in https.call_args_list:
            self.assertEqual(call.args[0], "api.x.com")
            self.assertGreater(call.kwargs["timeout"], 0)
        for call in conn.request.call_args_list:
            method, path = call.args
            self.assertEqual(method, "GET")
            self.assertNotIn("offline-test", path)
            self.assertEqual(call.kwargs["headers"]["Authorization"], "Bearer offline-test")
            url = urlsplit(path)
            calls.append((url.path, parse_qs(url.query)))
        return json.loads(stdout.getvalue()) if success else None, calls

    def test_default_and_demo_stay_offline(self):
        for args in ([], ["--demo"]):
            result, calls = self.cli(args, token="")
            self.assertEqual(calls, [])
            self.assertEqual(result["mode"], "demo")
            self.assertTrue(result["items"])
            self.assertIsNone(result["items"][0]["url"])

    def test_invalid_args_and_missing_key_stay_offline(self):
        live = ["--live", "--query", "abc"]
        for args in (["--live"], [*live, "--demo"], [*live, "--limit", "9"], ["--li", "--query", "abc"]):
            self.assertEqual(self.cli(args, success=False)[1], [])
        self.assertEqual(self.cli(live, token="", success=False)[1], [])

    def test_error_no_retry_or_secret(self):
        for status in (301, 403, 429, 500, 200):
            _, calls = self.cli(["--live", "--query", "abc"], [{"error": "offline-test"}],
                                status=status, success=False)
            self.assertEqual(len(calls), 1)

    def test_posts_no_profile_requests(self):
        data = {"data": [{"id": "42", "text": "пример", "created_at": "2026-01-02T00:00:00Z",
                          "author_id": "567", "public_metrics": {"like_count": 0, "retweet_count": 7}}],
                "meta": {"result_count": 1, "next_token": "more"}}
        result, calls = self.cli(["--live", "--query", "ИИ & кино", "--limit", "12"], [data])
        self.assertEqual(len(calls), 1)
        path, params = calls[0]
        self.assertEqual(path, "/2/tweets/search/recent")
        self.assertEqual(params["query"], ["ИИ & кино"])
        self.assertEqual(params["max_results"], ["12"])
        self.assertIn("public_metrics", params["tweet.fields"][0])
        self.assertNotIn("expansions", params)
        self.assertEqual(result["mode"], "live")
        post, = result["items"]
        self.assertEqual(post["url"], "https://x.com/i/status/42")
        self.assertEqual(post["reposts"], 7)
        self.assertEqual(post["likes"], 0)
        self.assertIsNone(post["replies"])

    def test_empty_search(self):
        result, calls = self.cli(["--live", "--query", "abc"], [{"meta": {"result_count": 0}}])
        self.assertEqual(result["items"], [])
        self.assertEqual(len(calls), 1)


if __name__ == "__main__":
    unittest.main()
