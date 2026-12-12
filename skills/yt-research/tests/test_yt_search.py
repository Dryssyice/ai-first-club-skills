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
        with patch.dict(os.environ, {"YOUTUBE_API_KEY": token}), \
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
            self.assertEqual(call.args[0], "youtube.googleapis.com")
            self.assertGreater(call.kwargs["timeout"], 0)
        for call in conn.request.call_args_list:
            method, path = call.args
            self.assertEqual(method, "GET")
            self.assertNotIn("offline-test", path)
            self.assertEqual(call.kwargs["headers"]["X-Goog-Api-Key"], "offline-test")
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
        for args in (["--live"], [*live, "--demo"], [*live, "--limit", "51"], ["--li", "--query", "abc"]):
            self.assertEqual(self.cli(args, success=False)[1], [])
        self.assertEqual(self.cli(live, token="", success=False)[1], [])

    def test_error_no_retry_or_secret(self):
        for status in (301, 403, 429, 500, 200):
            _, calls = self.cli(["--live", "--query", "abc"], [{"error": "offline-test"}],
                                status=status, success=False)
            self.assertEqual(len(calls), 1)

    def test_single_batch_keeps_search_order_and_null_counts(self):
        ids = ["abc123_DEF-", "def456GHIjk", "missing_123"]
        hits = {"items": [{"id": {"videoId": i}} for i in ids], "nextPageToken": "more"}
        info = {"title": "Урок", "channelTitle": "Канал", "publishedAt": "2026-01-02T00:00:00Z"}
        videos = {"items": [{"id": ids[1], "snippet": info, "statistics": {"likeCount": "0"}},
                            {"id": ids[0], "snippet": info, "statistics": {"viewCount": "52"}}]}
        result, calls = self.cli(["--live", "--query", "ИИ & кино", "--limit", "3"], [hits, videos])
        (search_path, search), (videos_path, details) = calls
        self.assertEqual(search_path, "/youtube/v3/search")
        self.assertEqual(search["type"], ["video"])
        self.assertEqual(search["q"], ["ИИ & кино"])
        self.assertEqual(search["maxResults"], ["3"])
        self.assertEqual(videos_path, "/youtube/v3/videos")
        self.assertEqual(details["id"], ["abc123_DEF-,def456GHIjk,missing_123"])
        self.assertIn("statistics", details["part"][0])
        self.assertEqual(result["mode"], "live")
        first, second = result["items"]
        self.assertEqual(first["url"], "https://www.youtube.com/watch?v=abc123_DEF-")
        self.assertEqual(first["views"], 52)
        self.assertIsNone(first["likes"])
        self.assertEqual(second["likes"], 0)
        self.assertEqual(result["unavailable"], 1)

    def test_empty_search_skips_details(self):
        result, calls = self.cli(["--live", "--query", "abc"], [{"items": []}])
        self.assertEqual(result["items"], [])
        self.assertEqual(len(calls), 1)


if __name__ == "__main__":
    unittest.main()
