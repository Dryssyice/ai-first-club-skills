import io
import json
import runpy
import sys
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[1]
HIKER = ROOT / "scripts" / "hiker.py"
PROFILE = {"user": {"pk": 42, "username": "demo", "follower_count": 210, "is_private": False}}
KEY = "test-key-not-a-credential"


class HikerTest(unittest.TestCase):
    def invoke(self, args, responses=(), key=KEY, ok=True):
        self.assertTrue(HIKER.is_file(), "Missing HikerAPI client")
        sent = []
        replies = iter(responses)

        class Connection:
            def __init__(self, host, timeout):
                self.host = host

            def request(self, method, path, headers):
                sent.append((self.host, method, path, headers))

            def getresponse(self):
                status, value = next(replies)
                response = io.BytesIO(json.dumps(value).encode())
                response.status = status
                return response

            def close(self):
                pass

        out, err = io.StringIO(), io.StringIO()
        with patch("http.client.HTTPSConnection", Connection), patch.dict(
                "os.environ", {"HIKERAPI_KEY": key}, clear=True), patch.object(
                    sys, "argv", [str(HIKER), *args]), redirect_stdout(out), redirect_stderr(err):
            if ok:
                runpy.run_path(str(HIKER), run_name="__main__")
            else:
                with self.assertRaises(SystemExit) as exc:
                    runpy.run_path(str(HIKER), run_name="__main__")
                self.assertNotEqual(exc.exception.code, 0)
                self.assertFalse(out.getvalue())
        self.assertNotIn(KEY, out.getvalue() + err.getvalue())
        for host, method, path, headers in sent:
            self.assertEqual((host, method), ("api.instagrapi.com", "GET"))
            self.assertEqual(headers["x-access-key"], KEY)
            self.assertNotIn(KEY, path)
        return (json.loads(out.getvalue()) if ok else err.getvalue()), [call[2] for call in sent]

    def test_check_is_offline_and_missing_key_blocks_live(self):
        for key in ("", KEY):
            result, calls = self.invoke(["--check"], key=key)
            self.assertIs(result["configured"], bool(key))
            self.assertFalse(calls)
        self.invoke(["--live", "profile", "demo"], key="", ok=False)
        self.invoke(["--live", "profile", "demo"], key=KEY + "\nextra", ok=False)
        self.invoke(["profile", "demo"], ok=False)
        self.invoke(["--l", "profile", "demo"], ok=False)

    def test_no_arbitrary_destinations_or_unbounded_pages(self):
        for args in (["media", "https://example.org/reel/x/"], ["reels", "a&b"],
                     ["reels", "demo", "--pages", "6"], ["reels", "demo", "--limit", "0"]):
            self.invoke(["--live", *args], ok=False)

    def test_reels_account_lookup_pagination_and_real_metrics(self):
        def clip(code, **metrics):
            return {"media": {"code": code, "taken_at": 1767225600, **metrics}}
        page1 = {"response": {"items": [clip("a", play_count=25), clip("b", view_count=70),
                                        clip("c"), clip("d", play_count=0, view_count=51)]},
                 "next_page_id": "##next/+"}
        page2 = {"response": {"items": [clip("b", play_count=70), clip("e", play_count=100, like_count=2)]}}
        result, calls = self.invoke(["--live", "reels", "@demo", "--pages", "2"],
                                    [(200, PROFILE), (200, page1), (200, page2)])
        self.assertEqual(calls, ["/v2/user/by/username?username=demo", "/v2/user/clips?user_id=42",
                                 "/v2/user/clips?user_id=42&page_id=%23%23next%2F%2B"])
        self.assertEqual(result["profile"]["followers"], 210)
        self.assertEqual([r["views"] for r in result["items"]], [100, 70, 25, 0, None])
        self.assertEqual(result["items"][0]["engagement"], 120)
        self.assertIsNone(result["items"][2]["engagement"])
        self.assertEqual(result["items"][0]["url"], "https://www.instagram.com/reel/e/")

    def test_no_followup_for_private_profiles_or_redirects(self):
        for status, value in [(200, {"user": {"pk": 42, "is_private": True}}),
                              (302, {"location": "https://example.org/"}),
                              (401, {"detail": KEY}), (429, {}), (200, {})]:
            _, calls = self.invoke(["--live", "reels", "demo"], [(status, value)], ok=False)
            self.assertEqual(len(calls), 1)

    def test_engagement_sort_and_date_filter_are_applied_before_limit(self):
        import time
        now = int(time.time())
        page = {"response": {"items": [
            {"media": {"code": "old", "taken_at": 1, "play_count": 9900, "like_count": 80}},
            {"media": {"code": "fresh", "taken_at": now, "play_count": 100, "like_count": 6}},
            {"media": {"code": "leader", "taken_at": now, "play_count": 90, "like_count": 10}},
        ]}, "next_page_id": "extra"}
        result, calls = self.invoke(["--live", "reels", "demo", "--limit", "1",
                                     "--days", "14", "--sort", "engagement"],
                                    [(200, PROFILE), (200, page)])
        self.assertEqual(len(calls), 2)
        self.assertEqual(result["sample_size"], 2)
        self.assertEqual([row["code"] for row in result["items"]], ["leader"])

    def test_invalid_page_is_not_successful_empty_report(self):
        self.invoke(["--live", "reels", "demo"], [(200, PROFILE), (200, {"error": "failed"})], ok=False)

    def test_comments_strip_tracking_and_omit_author_data(self):
        media = {"items": [{"pk": "234", "code": "ABC-12", "user": {"is_private": False}}]}
        page = {"response": {"comments": [{"text": "какой свет?", "user": {"phone": "private"}},
                                           {"text": "другая тема"}]}}
        result, calls = self.invoke(["--live", "comments", "https://www.instagram.com/reel/ABC-12/?x=1",
                                     "--limit", "1"], [(200, media), (200, page)])
        self.assertEqual(calls, ["/v2/media/info/by/code?code=ABC-12", "/v2/media/comments?id=234"])
        self.assertEqual(result["items"][0]["text"], "какой свет?")
        self.assertEqual(len(result["items"]), 1)
        self.assertNotIn("private", json.dumps(result))

    def test_single_media(self):
        media = {"items": [{"pk": "234", "code": "AB", "caption": {"text": "подпись"}}]}
        result, calls = self.invoke(["--live", "media", "AB"], [(200, media)])
        self.assertEqual(result["item"]["caption"], "подпись")
        self.assertEqual(len(calls), 1)
