#!/usr/bin/env python3
"""Port of AgentOS yt_transcript.sh (MIT) and the transcript skill to Python."""
import argparse
import http.client
import json
import math
import os
import re
from urllib.parse import parse_qs, urlencode, urlsplit

VIDEO_ID = re.compile(r"[A-Za-z0-9_-]{11}")
ERRORS = {
    401: "Проверьте TRANSCRIPT_API_KEY.",
    402: "Проверьте остаток кредитов.",
    403: "Провайдер отклонил запрос. Проверьте доступ в кабинете.",
    404: "Видео или субтитры недоступны.",
    429: "Лимит запросов исчерпан.",
}


def video_id(value):
    value = value.strip()
    if VIDEO_ID.fullmatch(value):
        return value
    url = urlsplit(value)
    key = ""
    if url.scheme == "https":
        if url.netloc.lower() in ("youtu.be", "www.youtu.be"):
            key = url.path.removeprefix("/")
        elif url.netloc.lower() in ("youtube.com", "www.youtube.com", "m.youtube.com", "music.youtube.com"):
            if url.path == "/watch":
                ids = parse_qs(url.query, keep_blank_values=True).get("v", [])
                if len(ids) == 1:
                    key = ids[0]
            elif url.path.startswith(("/shorts/", "/embed/", "/live/")):
                key = url.path.split("/", 2)[2]
    if not VIDEO_ID.fullmatch(key):
        raise argparse.ArgumentTypeError("Нужна HTTPS-ссылка YouTube или ID видео из 11 символов.")
    return key


def fetch(video, token):
    params = urlencode({"video_url": video, "format": "json",
                        "include_timestamp": "true", "send_metadata": "true"})
    conn = http.client.HTTPSConnection("transcriptapi.com", timeout=60)
    try:
        conn.request("GET", "/api/v2/youtube/transcript?" + params, headers={
            "Authorization": "Bearer " + token, "User-Agent": "AI-First-Club-Transcript/1.0",
            "Accept": "application/json",
        })
        response = conn.getresponse()
        if response.status != 200:
            hint = ERRORS.get(response.status, "Запрос не выполнен.")
            raise SystemExit(f"TranscriptAPI HTTP {response.status}. {hint}")
        data = json.loads(response.read())
    finally:
        conn.close()
    segments = data["transcript"]
    if not isinstance(segments, list) or not segments:
        raise SystemExit("Видео не содержит доступных субтитров.")
    for segment in segments:
        if not isinstance(segment["text"], str):
            raise ValueError
        for field in ("start", "duration"):
            if not math.isfinite(segment[field]) or segment[field] < 0:
                raise ValueError
    return {key: data[key] for key in ("video_id", "language", "metadata", "transcript") if key in data}


def main():
    parser = argparse.ArgumentParser(description="Субтитры YouTube через TranscriptAPI", allow_abbrev=False)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--check", action="store_true", help="Только наличие ключа без обращения к сети")
    mode.add_argument("--live", action="store_true", help="Один запрос TranscriptAPI с расходом кредита")
    parser.add_argument("--video", type=video_id, help="Ссылка на YouTube или ID ролика")
    parser.add_argument("--text", action="store_true", help="Вывести текст без таймкодов")
    args = parser.parse_args()
    token = os.environ.get("TRANSCRIPT_API_KEY", "").strip()
    if args.check:
        print(json.dumps({"configured": bool(token), "network": False}))
        return
    if not args.video or not token:
        parser.error("Нужны --video и переменная окружения TRANSCRIPT_API_KEY.")
    try:
        result = fetch(args.video, token)
    except (OSError, http.client.HTTPException):
        raise SystemExit("Нет ответа TranscriptAPI. Автоматического повтора не было.") from None
    except (ValueError, KeyError, TypeError, OverflowError):
        raise SystemExit("Некорректный ответ TranscriptAPI или формат ключа.") from None
    if args.text:
        print("\n".join(segment["text"] for segment in result["transcript"]))
    else:
        print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
