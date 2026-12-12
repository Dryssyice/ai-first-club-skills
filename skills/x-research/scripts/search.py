import argparse
import http.client
import json
import os
import re
from datetime import datetime, timezone
from urllib.parse import urlencode


def get_json(path, params, token):
    conn = http.client.HTTPSConnection("api.x.com", timeout=15)
    try:
        conn.request("GET", path + "?" + urlencode(params),
                     headers={"Authorization": "Bearer " + token})
        response = conn.getresponse()
        if response.status != 200:
            raise SystemExit(f"HTTP {response.status}. Проверьте запрос, доступ и баланс X.")
        return json.loads(response.read())
    finally:
        conn.close()


def post_row(post):
    post_id = post["id"]
    if not re.fullmatch(r"[0-9]{1,19}", post_id):
        raise ValueError
    metrics = post.get("public_metrics", {})
    return {
        "url": f"https://x.com/i/status/{post_id}",
        "published_at": post["created_at"],
        "author_id": post.get("author_id"),
        "text": post["text"],
        "likes": metrics.get("like_count"),
        "replies": metrics.get("reply_count"),
        "reposts": metrics.get("retweet_count"),
        "quotes": metrics.get("quote_count"),
        "impressions": metrics.get("impression_count"),
    }


def search(query, limit, token):
    result = get_json("/2/tweets/search/recent", {
        "query": query,
        "max_results": limit,
        "sort_order": "recency",
        "tweet.fields": "created_at,author_id,public_metrics",
    }, token)
    if result.get("errors") or result.get("error"):
        raise ValueError
    if "data" not in result and result["meta"]["result_count"] != 0:
        raise ValueError
    return {"items": [post_row(post) for post in result.get("data", [])]}


def demo():
    return {"mode": "demo", "query": "ИИ и монтаж", "items": [{
        "url": None, "published_at": "2026-01-02T10:00:00Z", "author_id": None,
        "text": "Учебный пример. Как я сравнил субтитры трёх ИИ-редакторов.",
        "likes": 28, "replies": 9, "reposts": 3, "quotes": 1, "impressions": None,
    }]}


def main():
    parser = argparse.ArgumentParser(description="Поиск постов X за 7 дней", allow_abbrev=False)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--demo", action="store_true", help="Учебные данные без сети (по умолчанию)")
    mode.add_argument("--live", action="store_true", help="Платный запрос к X")
    parser.add_argument("--query", default="", help="Тема поиска в режиме --live")
    parser.add_argument("--limit", type=int, default=10, help="Число результатов 10–100, по умолчанию 10")
    args = parser.parse_args()
    if not args.live:
        if args.query:
            parser.error("Для поиска по теме нужен --live. Для проверки запустите --demo без темы.")
        result = demo()
    else:
        query = args.query.strip()
        if not query or len(query) > 512 or not 10 <= args.limit <= 100:
            parser.error("Укажите --query (1–512 символов) и --limit от 10 до 100.")
        token = os.environ.get("X_BEARER_TOKEN", "").strip()
        if not token:
            parser.error("Задайте X_BEARER_TOKEN в окружении или запустите --demo.")
        try:
            result = search(query, args.limit, token)
        except (OSError, http.client.HTTPException):
            raise SystemExit("Ошибка соединения с X. Повторного запроса не было.") from None
        except (ValueError, KeyError, TypeError, AttributeError):
            raise SystemExit("Не удалось разобрать ответ X. Проверьте параметры API.") from None
        result.update(mode="live", query=query, fetched_at=datetime.now(timezone.utc).isoformat())
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
