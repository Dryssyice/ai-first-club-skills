import argparse
import http.client
import json
import os
import re
from datetime import datetime, timezone
from urllib.parse import urlencode


def get_json(path, params, token):
    conn = http.client.HTTPSConnection("youtube.googleapis.com", timeout=15)
    try:
        conn.request("GET", path + "?" + urlencode(params),
                     headers={"X-Goog-Api-Key": token})
        response = conn.getresponse()
        if response.status != 200:
            raise SystemExit(f"HTTP {response.status}. Проверьте запрос, доступ и квоту YouTube.")
        return json.loads(response.read())
    finally:
        conn.close()


def video_row(video):
    snippet = video["snippet"]
    stats = video.get("statistics", {})
    return {
        "url": f"https://www.youtube.com/watch?v={video['id']}",
        "published_at": snippet["publishedAt"],
        "channel": snippet["channelTitle"],
        "title": snippet["title"],
        "views": int(stats["viewCount"]) if "viewCount" in stats else None,
        "likes": int(stats["likeCount"]) if "likeCount" in stats else None,
        "comments": int(stats["commentCount"]) if "commentCount" in stats else None,
    }


def search(query, limit, token):
    hits = get_json("/youtube/v3/search", {
        "q": query, "part": "snippet", "type": "video",
        "order": "relevance", "maxResults": limit,
    }, token)
    ids = list(dict.fromkeys(hit["id"]["videoId"] for hit in hits["items"]))
    if not ids:
        return {"items": [], "unavailable": 0}
    if not all(re.fullmatch(r"[A-Za-z0-9_-]+", value) for value in ids):
        raise ValueError
    result = get_json("/youtube/v3/videos", {
        "part": "snippet,statistics", "id": ",".join(ids),
    }, token)
    videos = {video["id"]: video for video in result["items"]}
    rows = [video_row(videos[key]) for key in ids if key in videos]
    return {"items": rows, "unavailable": len(ids) - len(rows)}


def demo():
    return {"mode": "demo", "query": "ИИ и монтаж", "unavailable": 0, "items": [{
        "url": None, "published_at": "2026-01-02T10:00:00Z", "channel": "Учебный канал",
        "title": "Учебный пример. Проверяем три ИИ-редактора на одном видео",
        "views": 1640, "likes": 45, "comments": None,
    }]}


def main():
    parser = argparse.ArgumentParser(description="Поиск видео YouTube со статистикой", allow_abbrev=False)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--demo", action="store_true", help="Учебные данные без сети (по умолчанию)")
    mode.add_argument("--live", action="store_true", help="Использовать квоту YouTube Data API")
    parser.add_argument("--query", default="", help="Тема поиска в режиме --live")
    parser.add_argument("--limit", type=int, default=10, help="Число результатов 1–50, по умолчанию 10")
    args = parser.parse_args()
    if not args.live:
        if args.query:
            parser.error("Для поиска по теме нужен --live. Для проверки запустите --demo без темы.")
        result = demo()
    else:
        query = args.query.strip()
        if not query or not 1 <= args.limit <= 50:
            parser.error("Укажите --query и --limit от 1 до 50.")
        token = os.environ.get("YOUTUBE_API_KEY", "").strip()
        if not token:
            parser.error("Задайте YOUTUBE_API_KEY в окружении или запустите --demo.")
        try:
            result = search(query, args.limit, token)
        except (OSError, http.client.HTTPException):
            raise SystemExit("Ошибка соединения с YouTube. Повторного запроса не было.") from None
        except (ValueError, KeyError, TypeError, AttributeError):
            raise SystemExit("Не удалось разобрать ответ YouTube. Проверьте параметры API.") from None
        result.update(mode="live", query=query, fetched_at=datetime.now(timezone.utc).isoformat())
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
