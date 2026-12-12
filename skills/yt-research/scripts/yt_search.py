#!/usr/bin/env python3
"""Adapted from EdgeLab / AgentOS (MIT) at 490ed51.

yt-research — YouTube niche/competitor search + stats.

Default path: yt-dlp (no API key). Optional: YouTube Data API v3 (--api, needs YOUTUBE_API_KEY).
Ranks results by views and by view-velocity (views/day since upload) to spot what's taking off.
"""
import argparse
import datetime
import json
import os
import subprocess
import sys
import re
import http.client

from search import get_json


def _run(cmd, timeout=150):
    env = {k: os.environ[k] for k in ("PATH", "HOME", "LANG", "SYSTEMROOT", "TEMP", "TMP", "USERPROFILE")
           if k in os.environ}
    raw = subprocess.run([cmd[0], "--ignore-config", "--no-plugin-dirs", "--no-cache-dir", *cmd[1:]],
                         capture_output=True, encoding="utf-8", timeout=timeout, env=env)
    if raw.returncode:
        raise subprocess.CalledProcessError(raw.returncode, cmd)
    return raw


def _parse_jsonl(text):
    rows = []
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            d = json.loads(line)
        except json.JSONDecodeError:
            continue
        if not isinstance(d, dict) or not re.fullmatch(r"[a-zA-Z0-9_-]{11}", d.get("id") or ""):
            continue
        rows.append({
            "id": d.get("id"),
            "title": d.get("title"),
            "channel": d.get("channel") or d.get("uploader"),
            "views": d.get("view_count"),
            "duration": d.get("duration"),
            "url": f"https://youtu.be/{d['id']}",
        })
    return rows


def ytdlp_search(query, limit):
    cmd = ["yt-dlp", f"ytsearch{limit}:{query}", "--flat-playlist", "--dump-json", "--no-warnings"]
    return _parse_jsonl(_run(cmd).stdout)


def ytdlp_channel(handle, limit):
    h = handle.lstrip("@")
    url = f"https://www.youtube.com/@{h}/videos"
    cmd = ["yt-dlp", url, "--flat-playlist", "--dump-json", "--playlist-end", str(limit), "--no-warnings"]
    rows = _parse_jsonl(_run(cmd).stdout)
    for r in rows:
        r["channel"] = r["channel"] or h
    return rows


def enrich(rows):
    """Add upload_date / likes / comments / channel_subs via full per-video extract."""
    for r in rows:
        if not r.get("url"):
            continue
        cmd = ["yt-dlp", r["url"], "--dump-single-json", "--skip-download", "--no-warnings"]
        try:
            d = json.loads(_run(cmd, 90).stdout)
        except (json.JSONDecodeError, subprocess.CalledProcessError, subprocess.TimeoutExpired):
            continue
        r["upload_date"] = d.get("upload_date")
        r["likes"] = d.get("like_count")
        r["comments"] = d.get("comment_count")
        r["channel_subs"] = d.get("channel_follower_count")
        if r.get("views") is None:
            r["views"] = d.get("view_count")
    return rows


def velocity(r):
    ud, v = r.get("upload_date"), r.get("views")
    if not ud or v is None:
        return None
    try:
        d = datetime.datetime.strptime(str(ud), "%Y%m%d").date()
        days = max((datetime.datetime.now(datetime.timezone.utc).date() - d).days, 1)
        return round(v / days)
    except ValueError:
        return None


# ---- Optional: YouTube Data API v3 (needs YOUTUBE_API_KEY) ----
def api_search(query, limit):
    key = os.environ.get("YOUTUBE_API_KEY", "").strip()
    if not key:
        sys.exit("Задайте YOUTUBE_API_KEY или используйте yt-dlp без --api.")
    hits = get_json("/youtube/v3/search", {"part": "snippet", "q": query, "type": "video",
                    "maxResults": limit, "order": "viewCount"}, key)
    ids = list(dict.fromkeys(hit["id"]["videoId"] for hit in hits["items"]))
    if not ids:
        return []
    if not all(re.fullmatch(r"[a-zA-Z0-9_-]{11}", vid) for vid in ids):
        raise ValueError
    vids = get_json("/youtube/v3/videos", {"part": "snippet,statistics", "id": ",".join(ids)}, key)["items"]
    rows = []
    for v in vids:
        if v["id"] not in ids:
            continue
        st, sn = v.get("statistics", {}), v.get("snippet", {})
        pub = sn.get("publishedAt", "")[:10].replace("-", "")
        rows.append({
            "id": v["id"], "title": sn.get("title"), "channel": sn.get("channelTitle"),
            "views": int(st["viewCount"]) if "viewCount" in st else None, "likes": int(st.get("likeCount", 0)) if st.get("likeCount") else None,
            "comments": int(st.get("commentCount", 0)) if st.get("commentCount") else None,
            "upload_date": pub, "url": f"https://youtu.be/{v['id']}",
        })
    return rows


def fmt(rows, by):
    for r in rows:
        r["velocity"] = velocity(r)
    rows.sort(key=lambda r: r[by] if r[by] is not None else -1, reverse=True)
    return rows


def main():
    ap = argparse.ArgumentParser(allow_abbrev=False, description="YouTube niche/competitor research (yt-dlp or Data API).")
    ap.add_argument("query", nargs="?", default="", help="search query (RU/EN)")
    ap.add_argument("--handles", help="comma-separated channel handles to scan instead of search")
    ap.add_argument("--limit", type=int, default=15, help="results per search/channel (default 15)")
    ap.add_argument("--by", choices=["views", "velocity"], default="views", help="ranking key")
    ap.add_argument("--enrich", action="store_true", help="fetch upload_date/likes (needed for --by velocity)")
    ap.add_argument("--api", action="store_true", help="use YouTube Data API v3 (needs YOUTUBE_API_KEY)")
    ap.add_argument("--json", action="store_true", help="print raw JSON")
    args = ap.parse_args()

    if not 1 <= args.limit <= 50:
        ap.error("Укажите --limit от 1 до 50.")
    if args.handles:
        handles = list(dict.fromkeys(h.strip() for h in args.handles.split(",")))
        if args.query or args.api or len(handles) > 10 or not all(
                re.fullmatch(r"@?[\w.-]{1,30}", h) and h.strip("@.-_") for h in handles):
            ap.error("Укажите до 10 имён каналов через запятую, без --api или поисковой фразы.")
        rows = [row for handle in handles for row in ytdlp_channel(handle, args.limit)]
    elif not args.query.strip():
        ap.error("provide a query or --handles")
    elif args.api:
        rows = api_search(args.query, args.limit)
    else:
        rows = ytdlp_search(args.query, args.limit)

    if (args.enrich or args.by == "velocity") and not args.api:
        rows = enrich(rows)
    rows = fmt(rows, args.by)

    if args.json:
        print(json.dumps(rows, ensure_ascii=False, indent=2))
        return
    for i, r in enumerate(rows, 1):
        vel = f" | {r['velocity']:,}/day" if r.get("velocity") is not None else ""
        dur = f" | {int(r['duration'] // 60)}m" if r.get("duration") else ""
        views = f"{r['views']:>9,}" if r["views"] is not None else "—"
        print(f"{i:>2}. {views} views{vel}{dur} — {r['title']}")
        print(f"    {r.get('channel', '?')} — {r['url']}")


if __name__ == "__main__":
    try:
        main()
    except subprocess.CalledProcessError:
        sys.exit("yt-dlp не получил данные. Проверьте обновления, доступ и название канала.")
    except FileNotFoundError:
        sys.exit("Установите yt-dlp или используйте --api.")
    except (OSError, http.client.HTTPException, subprocess.TimeoutExpired):
        sys.exit("Не удалось получить данные YouTube. Запрос не повторялся.")
    except (ValueError, KeyError, TypeError, AttributeError):
        sys.exit("Не удалось разобрать метаданные YouTube. Проверьте параметры запроса.")
