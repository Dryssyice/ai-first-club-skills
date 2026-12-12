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

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "twitter.py"
LIVE = ["--live", "--socialdata"]


class ReaderTest(unittest.TestCase):
    def cli(self, args, data=None, status=200, token="offline-test", success=True):
        self.assertTrue(SCRIPT.is_file(), "Missing reader CLI")
        stdout, stderr = io.StringIO(), io.StringIO()
        with patch.dict(os.environ, {"SOCIALDATA_API_KEY": token}, clear=True), \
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
        request = None
        if https.called:
            self.assertEqual(https.call_count, 1)
            conn.request.assert_called_once()
            method, request = conn.request.call_args.args
            self.assertEqual(method, "GET")
            self.assertNotIn("offline-test", request)
            headers = conn.request.call_args.kwargs["headers"]
            if "--socialdata" in args:
                self.assertEqual(https.call_args.args[0], "api.socialdata.tools")
                self.assertEqual(headers["Authorization"], "Bearer offline-test")
            else:
                self.assertEqual(https.call_args.args[0], "api.fxtwitter.com")
                self.assertNotIn("Authorization", headers)
        return (json.loads(stdout.getvalue()) if success else None), request

    def test_check_key_and_validate_before_network(self):
        for token in ("", "offline-test"):
            out, call = self.cli(["--check"], token=token)
            self.assertIsNone(call)
            self.assertEqual(out["SOCIALDATA_API_KEY"], bool(token))
        args = [*LIVE, "thread", "42"]
        self.assertIsNone(self.cli(args, token="", success=False)[1])
        for flags in ([], ["--li"], ["--live"]):
            self.assertIsNone(self.cli([*flags, "thread", "42"], success=False)[1])
        for action, value in (("tweet", "https://x.com.evil.example/a/status/42"),
                              ("profile", "../a"), ("timeline", "1?5"), ("comments", "-1")):
            self.assertIsNone(self.cli([*LIVE, action, value], success=False)[1])

    def test_free_profile_and_post(self):
        profile, url = self.cli(["--live", "profile", "@NASA"], {"code": 200, "user": {"id": "42"}})
        self.assertEqual(url, "/2/profile/NASA")
        self.assertEqual(profile["data"]["user"]["id"], "42")
        _, url = self.cli(["--live", "tweet", "https://x.com/NASA/status/42?s=7"], {"status": {"id": "42"}})
        self.assertEqual(url, "/2/status/42")

    def test_socialdata_paths(self):
        for action, value, path in (("thread", "42", "/thread/42"), ("comments", "42", "/tweets/42/comments"),
                                    ("tweet", "42", "/tweets/42"), ("article", "42", "/article/42"),
                                    ("profile", "@NASA", "/user/NASA"), ("timeline", "42", "/user/42/tweets")):
            _, url = self.cli([*LIVE, action, value], {"id_str": "42", "tweets": []})
            self.assertEqual(url, "/twitter" + path)

    def test_search_does_not_follow_cursor(self):
        result, url = self.cli([*LIVE, "search", "монтаж & ИИ", "--top"],
                               {"tweets": [{"id_str": "42"}], "next_cursor": "more"})
        self.assertEqual(parse_qs(urlsplit(url).query), {"query": ["монтаж & ИИ"], "type": ["Top"]})
        self.assertEqual(result["data"]["next_cursor"], "more")
        _, url = self.cli([*LIVE, "thread", "42", "--cursor", "123&4"], {"tweets": []})
        self.assertEqual(parse_qs(urlsplit(url).query), {"cursor": ["123&4"]})

    def test_no_retry_or_error_body(self):
        for status in (200, 307, 401, 402, 429, 500):
            self.cli([*LIVE, "thread", "42"], {"error": "offline-test"}, status, success=False)
        self.cli(["--live", "profile", "NASA"], {"code": 404}, success=False)
