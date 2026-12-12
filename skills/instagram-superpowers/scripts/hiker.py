# Adapted from EdgeLab / AgentOS instagram-superpower/scripts/analyze.sh (MIT).
import argparse
import http.client
import json
import os
import re
from datetime import datetime, timedelta, timezone
from urllib.parse import urlencode, urlsplit


HOST = "api.instagrapi.com"
CODE = r"[a-zA-Z0-9_-]{1,64}"


def api_get(endpoint, params, key):
    conn = http.client.HTTPSConnection(HOST, timeout=30)
    try:
        conn.request("GET", endpoint + "?" + urlencode(params),
                     headers={"accept": "application/json", "x-access-key": key})
        resp = conn.getresponse()
        if resp.status != 200:
            hint = {401: "Проверь ключ.", 403: "Проверь доступ и баланс.",
                    404: "Проверь ник или ссылку.", 429: "Превышен лимит запросов."}
            raise ValueError(f"HikerAPI HTTP {resp.status}. " + hint.get(resp.status, "Запрос остановлен."))
        data = json.loads(resp.read(16 * 1024 * 1024))
    finally:
        conn.close()
    if not isinstance(data, dict) or data.get("error") or data.get("status") == "fail":
        raise ValueError("HikerAPI не вернул ожидаемые данные.")
    return data


def metric(value):
    if type(value) is int and value >= 0:
        return value
    if isinstance(value, str) and re.fullmatch(r"[0-9]{1,20}", value):
        return int(value)
    return None


def public_user(user):
    if not isinstance(user, dict) or user.get("is_private"):
        raise ValueError("Нужен открытый профиль.")


def profile(username, key):
    username = username.removeprefix("@")
    if not re.fullmatch(r"[A-Za-z0-9_.]{1,30}", username):
        raise ValueError("Укажи ник открытого профиля без ссылки.")
    data = api_get("/v2/user/by/username", {"username": username}, key)
    user = data.get("user", data)
    public_user(user)
    user_id = metric(user.get("pk") or user.get("id"))
    if not user_id:
        raise ValueError("HikerAPI не вернул ID профиля.")
    return user_id, {
        "username": username,
        "followers": metric(user.get("follower_count")),
        "following": metric(user.get("following_count")),
        "posts": metric(user.get("media_count")),
    }


def media_row(media, reel=False):
    code = media.get("code")
    if not isinstance(code, str) or not re.fullmatch(CODE, code):
        raise ValueError("В ответе нет кода публикации.")
    public_user(media.get("user", {}))
    taken = metric(media.get("taken_at"))
    published = datetime.fromtimestamp(taken, tz=timezone.utc) if taken else None
    views = metric(media.get("play_count"))
    if views is None:
        views = metric(media.get("view_count"))
    likes = metric(media.get("like_count"))
    caption = media.get("caption")
    if isinstance(caption, dict):
        caption = caption.get("text")
    kind = "reel" if reel or media.get("product_type") == "clips" else "p"
    return {
        "code": code,
        "url": f"https://www.instagram.com/{kind}/{code}/",
        "date": published.isoformat() if published else None,
        "views": views,
        "likes": likes,
        "comments": metric(media.get("comment_count")),
        "caption": caption[:2200] if isinstance(caption, str) else None,
        "engagement": views + likes * 10 if views is not None and likes is not None else None,
    }


def reels(user_id, args, key):
    cutoff = datetime.now(timezone.utc) - timedelta(days=args.days) if args.days else None
    all_reels = {}
    params = {"user_id": str(user_id)}
    for page in range(1, args.pages + 1):
        data = api_get("/v2/user/clips", params, key)
        items = data.get("response", data).get("items")
        if not isinstance(items, list):
            raise ValueError("HikerAPI не вернул список Reels.")
        for item in items:
            row = media_row(item.get("media", item), reel=True)
            if cutoff and (not row["date"] or datetime.fromisoformat(row["date"]) < cutoff):
                continue
            all_reels.setdefault(row["code"], row)
        page_id = data.get("next_page_id")
        if not items or not page_id or page_id == params.get("page_id"):
            break
        if not isinstance(page_id, (str, int)) or len(str(page_id)) > 4096:
            raise ValueError("Не удалось прочитать курсор страницы.")
        params["page_id"] = page_id
    ranked = sorted(all_reels.values(), key=lambda row: (
        row[args.sort] is not None, row[args.sort]), reverse=True)
    return {"pages": page, "days": args.days, "sample_size": len(ranked),
            "sort": args.sort, "items": ranked[:args.limit]}


def media_by_code(target, key):
    if re.fullmatch(CODE, target):
        code = target
    else:
        url = urlsplit(target)
        match = re.fullmatch(rf"/(?:p|reels?)/({CODE})/?", url.path)
        if url.scheme != "https" or url.netloc not in ("www.instagram.com", "instagram.com") or not match:
            raise ValueError("Укажи код или ссылку https://www.instagram.com/reel/…")
        code = match.group(1)
    data = api_get("/v2/media/info/by/code", {"code": code}, key)
    result = data.get("response", data)
    media = result["items"][0] if result.get("items") else result.get("media", result)
    if media.get("code") != code:
        raise ValueError("Не удалось подтвердить код публикации.")
    public_user(media.get("user", {}))
    return media


def comments(media, limit, key):
    media_id = str(media.get("pk") or media.get("id") or "").split("_", 1)[0]
    if not metric(media_id):
        raise ValueError("HikerAPI не вернул ID публикации.")
    data = api_get("/v2/media/comments", {"id": media_id}, key)
    items = data.get("response", data).get("comments")
    if not isinstance(items, list):
        raise ValueError("HikerAPI не вернул список комментариев.")
    return [{"text": item["text"][:2200], "likes": metric(item.get("comment_like_count"))}
            for item in items[:limit] if isinstance(item.get("text"), str)]


def main():
    parser = argparse.ArgumentParser(allow_abbrev=False, description="Аналитика открытых публикаций через HikerAPI")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--check", action="store_true", help="Проверить наличие ключа без сети")
    mode.add_argument("--live", action="store_true", help="Сделать запросы с расходом баланса")
    parser.add_argument("action", nargs="?", choices=("profile", "reels", "media", "comments"))
    parser.add_argument("target", nargs="?", help="Ник для profile/reels, код или ссылка для media/comments")
    parser.add_argument("--limit", type=int, default=5)
    parser.add_argument("--pages", type=int, default=1, help="Страниц Reels от 1 до 5")
    parser.add_argument("--days", type=int, help="Отобрать Reels за последние N дней")
    parser.add_argument("--sort", choices=("views", "engagement"), default="views")
    args = parser.parse_args()
    key = os.environ.get("HIKERAPI_KEY", "").strip()
    if key and (not key.isascii() or not key.isprintable() or " " in key):
        parser.error("Проверь формат HIKERAPI_KEY. Нужен один ключ без пробелов.")
    if args.check:
        print(json.dumps({"provider": "HikerAPI", "configured": bool(key), "network": False}))
        return
    if not key:
        parser.error("Задай HIKERAPI_KEY в окружении.")
    if not args.target or not args.action:
        parser.error("Укажи действие и ник или код публикации.")
    if not 1 <= args.limit <= 60 or not 1 <= args.pages <= 5 or (args.days is not None and not 1 <= args.days <= 3650):
        parser.error("Укажи от 1 до 60 результатов, от 1 до 5 страниц и от 1 до 3650 дней.")
    result = {"mode": "live", "provider": "HikerAPI", "action": args.action}
    try:
        if args.action in ("profile", "reels"):
            user_id, result["profile"] = profile(args.target, key)
            if args.action == "reels":
                result.update(reels(user_id, args, key))
        else:
            media = media_by_code(args.target, key)
            result["item"] = media_row(media)
            if args.action == "comments":
                result["items"] = comments(media, args.limit, key)
    except (OSError, http.client.HTTPException):
        parser.error("Нет соединения с HikerAPI. Автоматического повтора не было.")
    except (AttributeError, IndexError, KeyError, TypeError, OverflowError, UnicodeError,
            json.JSONDecodeError, RecursionError):
        parser.error("Неожиданный формат ответа HikerAPI.")
    except ValueError as exc:
        parser.error(str(exc).replace(key, "***"))
    result["measured_at"] = datetime.now(timezone.utc).isoformat()
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
