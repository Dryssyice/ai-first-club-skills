import datetime
import io
import json
import os
import runpy
import subprocess
import sys
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "yt_search.py"
A, B = "a2345678901", "b2345678901"
TODAY = datetime.datetime.now(datetime.timezone.utc).date()


class RadarTest(unittest.TestCase):
    def cli(self, args, outputs=(), data=(), status=200, ok=True):
        self.assertTrue(SCRIPT.is_file(), "Missing YouTube radar")
        stdout, stderr = io.StringIO(), io.StringIO()
        with patch.dict(os.environ, {"YOUTUBE_API_KEY": "offline-test", "TRANSCRIPT_API_KEY": "offline-test"}), \
                patch.object(sys, "path", [str(SCRIPT.parent), *sys.path]), \
                patch.object(sys, "argv", [str(SCRIPT), "--json", *args]), \
                patch("http.client.HTTPSConnection") as https, patch("subprocess.run") as run, \
                redirect_stdout(stdout), redirect_stderr(stderr):
            run.side_effect = [subprocess.CompletedProcess([], int(out is None), stdout=out) for out in outputs]
            conn = https.return_value
            response = conn.getresponse.return_value
            response.status = status
            response.read.side_effect = [json.dumps(item).encode() for item in data]
            try:
                runpy.run_path(str(SCRIPT), run_name="__main__")
                code = 0
            except SystemExit as exc:
                code = exc.code
        self.assertEqual(code == 0, ok, stderr.getvalue())
        self.assertNotIn("offline-test", stdout.getvalue() + stderr.getvalue() + str(code))
        commands, requests = [], []
        for call in run.call_args_list:
            self.assertNotIn("offline-test", call.kwargs["env"].values())
            self.assertIn("--ignore-config", call.args[0])
            self.assertIn("--no-plugin-dirs", call.args[0])
            commands.append(call.args[0])
        for call in conn.request.call_args_list:
            self.assertEqual(https.call_args.args[0], "youtube.googleapis.com")
            self.assertNotIn("offline-test", call.args[1])
            self.assertEqual(call.kwargs["headers"]["X-Goog-Api-Key"], "offline-test")
            requests.append(urlsplit(call.args[1]))
        return json.loads(stdout.getvalue()) if ok else None, commands, requests

    def test_handles_and_unsafe_limits_block_all_network_calls(self):
        for args in (["--handles", "@channel/anything"], ["--handles", "first,https://example.org"],
                     ["--handles", "@channel", "--api"], ["topic", "--limit", "51"], ["topic", "--limit", "0"]):
            self.assertEqual(self.cli(args, ok=False)[1:], ([], []))

    def test_rank_by_views_per_day_and_ignore_external_urls_from_metadata(self):
        listing = "\n".join(json.dumps({"id": key, "title": key, "url": "https://example.org/", "view_count": n})
                            for key, n in [(A, 1000), (B, 500), ("wrong", 5000)])
        videos = [json.dumps({"upload_date": (TODAY - datetime.timedelta(days=n)).strftime("%Y%m%d"),
                              "like_count": 20}) for n in (10, 2)]
        rows, commands, _ = self.cli(["--handles", "@YouTube", "--by", "velocity"], [listing, *videos])
        self.assertIn("https://www.youtube.com/@YouTube/videos", commands[0])
        self.assertEqual(len(commands), 3)
        self.assertIn("https://youtu.be/" + A, commands[1])
        self.assertNotIn("https://example.org/", commands[2])
        self.assertEqual([x["id"] for x in rows], [B, A])
        self.assertEqual(rows[0]["velocity"], 250)
        self.assertEqual(rows[0]["likes"], 20)

    def test_search_no_api_does_not_drop_zero_or_unavailable_views(self):
        listing = "\n".join(json.dumps({"id": key, "view_count": n}) for key, n in [(A, 0), (B, None)])
        rows, commands, _ = self.cli(["тема", "--limit", "2"], [listing])
        self.assertIn("ytsearch2:тема", commands[0])
        self.assertEqual([r["views"] for r in rows], [0, None])

    def test_unavailable_item_does_not_hide_the_whole_search(self):
        listing = "\n".join(json.dumps({"id": key, "view_count": 10}) for key in [A, B])
        detail = json.dumps({"upload_date": TODAY.strftime("%Y%m%d")})
        rows, _, _ = self.cli(["topic", "--by", "velocity"], [listing, None, detail])
        self.assertEqual([(r["id"], r.get("velocity")) for r in rows], [(B, 10), (A, None)])
        self.cli(["topic"], [None], ok=False)

    def test_api_uses_existing_key_header_and_batch_for_ranking(self):
        hits = {"items": [{"id": {"videoId": key}} for key in [A, B]]}
        info = {"title": "Урок", "channelTitle": "Канал", "publishedAt": "2026-01-02T00:00:00Z"}
        videos = {"items": [{"id": key, "snippet": info, "statistics": {"viewCount": str(n)}}
                            for key, n in [(A, 5), (B, 99)]]}
        rows, _, requests = self.cli(["тема", "--api"], data=[hits, videos])
        self.assertEqual([r["id"] for r in rows], [B, A])
        self.assertEqual(parse_qs(requests[0].query)["order"], ["viewCount"])
        self.assertEqual(parse_qs(requests[1].query)["id"], [A + "," + B])
        self.assertEqual(len(requests), 2)
        self.assertEqual(len(self.cli(["тема", "--api"], status=302, ok=False)[2]), 1)


if __name__ == "__main__":
    unittest.main()
