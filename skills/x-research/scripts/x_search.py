#!/usr/bin/env python3
"""x-search — search X (Twitter) via xAI Grok Live Search.

Backed by xAI's built-in ``x_search`` tool on the Responses API
(``https://api.x.ai/v1/responses``): Grok runs the X search server-side and
returns a synthesized answer plus citations to the source posts. No cookies,
no scraping, no MCP. Adapted from qwwiwi/x-research under the MIT license.
Use --check offline, --live for one request using XAI_API_KEY.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import http.client
import re
from datetime import date
from typing import Any, Dict, List

DEFAULT_MODEL = os.environ.get("XAI_MODEL", "").strip() or "grok-4.7"
TIMEOUT = 200


def _split_handles(raw: str) -> List[str]:
    return [h.strip().lstrip("@") for h in (raw or "").split(",") if h.strip()]


def build_payload(args: argparse.Namespace) -> Dict[str, Any]:
    tool: Dict[str, Any] = {"type": "x_search"}
    if args.handles:
        tool["allowed_x_handles"] = _split_handles(args.handles)
    if args.exclude:
        tool["excluded_x_handles"] = _split_handles(args.exclude)
    if args.from_date:
        tool["from_date"] = args.from_date.strip()
    if args.to_date:
        tool["to_date"] = args.to_date.strip()
    if args.images:
        tool["enable_image_understanding"] = True
    if args.videos:
        tool["enable_video_understanding"] = True
    return {
        "model": args.model,
        "input": [{"role": "user", "content": args.query}],
        "tools": [tool],
        "store": False,
    }


def _post(payload: Dict[str, Any], bearer: str) -> Dict[str, Any]:
    conn = http.client.HTTPSConnection("api.x.ai", timeout=TIMEOUT)
    try:
        conn.request("POST", "/v1/responses", body=json.dumps(payload).encode("utf-8"),
                     headers={"Authorization": f"Bearer {bearer}", "Content-Type": "application/json",
                              "User-Agent": "x-research-skill/1.0"})
        resp = conn.getresponse()
        if resp.status != 200:
            sys.exit(f"HTTP {resp.status}. Проверь доступ к модели и баланс xAI.")
        data = json.loads(resp.read())
        if not isinstance(data, dict) or data.get("error") or data.get("status", "completed") != "completed":
            sys.exit("xAI не завершил поиск. Проверь лимиты перед новым запросом.")
        return data
    finally:
        conn.close()


def extract_text(payload: Dict[str, Any]) -> str:
    txt = str(payload.get("output_text") or "").strip()
    if txt:
        return txt
    parts: List[str] = []
    for item in payload.get("output", []) or []:
        if item.get("type") != "message":
            continue
        for content in item.get("content", []) or []:
            if content.get("type") in {"output_text", "text"}:
                t = str(content.get("text") or "").strip()
                if t:
                    parts.append(t)
    return "\n\n".join(parts).strip()


def extract_citations(payload: Dict[str, Any]) -> List[Dict[str, str]]:
    out: List[Dict[str, str]] = []
    seen = set()

    def add(url: str, title: str = "") -> None:
        url = (url or "").strip()
        if url and url not in seen:
            seen.add(url)
            out.append({"url": url, "title": (title or "").strip()})

    for c in payload.get("citations", []) or []:
        if isinstance(c, str):
            add(c)
        elif isinstance(c, dict):
            add(c.get("url", ""), c.get("title", ""))
    for item in payload.get("output", []) or []:
        if item.get("type") != "message":
            continue
        for content in item.get("content", []) or []:
            for ann in content.get("annotations", []) or []:
                if ann.get("type") == "url_citation":
                    add(ann.get("url", ""), ann.get("title", ""))
    return out


def main() -> None:
    ap = argparse.ArgumentParser(
        prog="x-search", allow_abbrev=False,
        description="Search X (Twitter) via xAI Grok Live Search (x_search tool of the xAI Responses API).",
    )
    mode = ap.add_mutually_exclusive_group(required=True)
    mode.add_argument("--check", action="store_true", help="проверить наличие ключа без сети")
    mode.add_argument("--live", action="store_true", help="платный запрос к xAI")
    ap.add_argument("query", nargs="?", help="natural-language search query (RU/EN)")
    ap.add_argument("--handles", help="comma-separated X handles to restrict to (allowed_x_handles)")
    ap.add_argument("--exclude", help="comma-separated X handles to exclude")
    ap.add_argument("--from", dest="from_date", default="", help="from_date YYYY-MM-DD")
    ap.add_argument("--to", dest="to_date", default="", help="to_date YYYY-MM-DD")
    ap.add_argument("--model", default=DEFAULT_MODEL, help=f"xAI model (default {DEFAULT_MODEL})")
    ap.add_argument("--images", action="store_true", help="enable image understanding")
    ap.add_argument("--videos", action="store_true", help="enable video understanding")
    ap.add_argument("--json", action="store_true", help="print raw JSON response")
    args = ap.parse_args()

    bearer = os.environ.get("XAI_API_KEY", "").strip()
    if args.check:
        print(json.dumps({"XAI_API_KEY": bool(bearer), "mode": "offline"}))
        return
    if not bearer:
        ap.error("Задай XAI_API_KEY в окружении.")
    if not args.query or not args.query.strip():
        ap.error("Укажи вопрос для поиска в X.")
    if args.handles and args.exclude:
        ap.error("Выбери --handles или --exclude.")
    if args.handles or args.exclude:
        handles = _split_handles(args.handles or args.exclude)
        if not 1 <= len(handles) <= 20 or not all(re.fullmatch(r"[a-zA-Z0-9_]{1,15}", h) for h in handles):
            ap.error("Укажи от 1 до 20 имён аккаунтов через запятую.")
    try:
        for value in (args.from_date, args.to_date):
            if value and date.fromisoformat(value).isoformat() != value:
                raise ValueError
        if args.from_date and args.to_date and args.from_date > args.to_date:
            raise ValueError
    except ValueError:
        ap.error("Проверь порядок и формат дат YYYY-MM-DD.")

    payload = build_payload(args)
    try:
        data = _post(payload, bearer)
        text = extract_text(data)
        cites = extract_citations(data)
    except (OSError, http.client.HTTPException, ValueError, TypeError, AttributeError):
        sys.exit("Не удалось получить или разобрать ответ xAI. Повторного запроса не было.")
    if not text:
        sys.exit("xAI не вернул текст ответа.")
    if args.json:
        print(json.dumps(data, ensure_ascii=False, indent=2))
        return

    print(text)
    if not cites:
        print("xAI не вернул ссылки. Считай ответ непроверенным.", file=sys.stderr)
    if cites:
        print("\n--- Источники (X) ---")
        for c in cites:
            print(f"- {c['url']}" + (f"  — {c['title']}" if c["title"] else ""))


if __name__ == "__main__":
    main()
