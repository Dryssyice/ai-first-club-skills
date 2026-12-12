#!/usr/bin/env python3
"""Read one public X resource via the FxTwitter / SocialData routes from AgentOS."""

import argparse
import http.client
import json
import os
import re
import sys
from urllib.parse import urlencode

STATUS = re.compile(
    r"https://(?:www\.)?(?:x|twitter)\.com/([a-zA-Z0-9_]{1,15})/status/([0-9]{1,20})/?(?:[?#].*)?"
)
PATHS = {
    "tweet": "/tweets/{id}",
    "comments": "/tweets/{id}/comments",
    "thread": "/thread/{id}",
    "article": "/article/{id}",
    "timeline": "/user/{id}/tweets",
}


def endpoint(args, parser):
    action = args.action
    value = (args.value or "").strip()
    if not action or not value:
        parser.error("Укажи действие и цель запроса.")
    if not args.socialdata and action not in ("profile", "tweet"):
        parser.error("Для этого действия нужен платный режим --socialdata.")
    if args.top and action != "search":
        parser.error("--top доступен только для search.")
    query = {}
    if args.cursor:
        if action not in ("search", "timeline", "comments", "thread"):
            parser.error("Для этого действия нет пагинации.")
        query["cursor"] = args.cursor

    if action == "profile":
        name = value.removeprefix("@")
        if not re.fullmatch(r"[a-zA-Z0-9_]{1,15}", name):
            parser.error("Укажи имя профиля без ссылки.")
        path = "/user/" + name if args.socialdata else "/2/profile/" + name
    elif action == "search":
        path = "/search"
        query.update(query=value, type="Top" if args.top else "Latest")
    else:
        status = STATUS.fullmatch(value) if action in ("tweet", "thread", "comments") else None
        if status:
            value = status.group(2)
        if not re.fullmatch(r"[0-9]{1,20}", value):
            parser.error("Нужен цифровой ID или ссылка на пост в X.")
        if args.socialdata:
            path = PATHS[action].format(id=value)
        else:
            path = "/2/status/" + value
    return ("/twitter" if args.socialdata else "") + path + ("?" + urlencode(query) if query else "")


def read(host, path, key):
    headers = {"Accept": "application/json", "User-Agent": "AI-First-Club-twitter/1.0"}
    if key:
        headers["Authorization"] = "Bearer " + key
    conn = http.client.HTTPSConnection(host, timeout=30)
    try:
        conn.request("GET", path, headers=headers)
        response = conn.getresponse()
        if response.status == 402:
            sys.exit("HTTP 402. Проверь баланс SocialData.")
        if response.status != 200:
            sys.exit(f"HTTP {response.status}. Проверь доступ к публикации и лимиты сервиса.")
        data = json.loads(response.read())
        if not isinstance(data, dict) or data.get("error") or data.get("errors") or data.get("code", 200) != 200:
            sys.exit("Сервис не вернул данные. Проверь источник.")
        return data
    finally:
        conn.close()


def main():
    parser = argparse.ArgumentParser(description="Чтение X через FxTwitter или SocialData", allow_abbrev=False)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--check", action="store_true", help="показать наличие ключа без сети")
    mode.add_argument("--live", action="store_true", help="один запрос без автоматических повторов")
    parser.add_argument("--socialdata", action="store_true", help="использовать платный SocialData")
    parser.add_argument("--top", action="store_true", help="искать популярные посты")
    parser.add_argument("--cursor", help="next_cursor из предыдущего ответа")
    parser.add_argument("action", nargs="?", choices=[*PATHS, "profile", "search"])
    parser.add_argument("value", nargs="?", help="имя профиля, ID, ссылка на публикацию или текст поиска")
    args = parser.parse_args()
    key = os.environ.get("SOCIALDATA_API_KEY", "").strip()
    if args.check:
        print(json.dumps({"mode": "offline", "SOCIALDATA_API_KEY": bool(key)}))
        return
    path = endpoint(args, parser)
    if args.socialdata and not key:
        parser.error("Задай SOCIALDATA_API_KEY в окружении.")
    host = "api.socialdata.tools" if args.socialdata else "api.fxtwitter.com"
    try:
        data = read(host, path, key if args.socialdata else None)
    except (OSError, http.client.HTTPException, ValueError):
        sys.exit(f"Не удалось получить или разобрать ответ {host}. Повторного запроса не было.")
    print(json.dumps({"provider": host, "action": args.action, "data": data}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
