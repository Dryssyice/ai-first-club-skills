"""Turn a JSON deck into an offline gallery and optionally export every PNG."""

import argparse
from base64 import b64decode
import json
from pathlib import Path


def gallery(data):
    slides = data.get("slides") if isinstance(data, dict) else None
    if not isinstance(slides, list) or not slides:
        raise ValueError("Добавьте непустой список slides.")
    series = data.get("series", "")
    if not isinstance(series, str):
        raise ValueError("Для series нужна строка.")
    cards = []
    for i, slide in enumerate(slides, 1):
        for key in ("title", "body"):
            value = slide.get(key) if isinstance(slide, dict) else None
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"Карточка {i}. Заполните {key}.")
        cards.append({"title": slide["title"], "body": slide["body"]})

    template = Path(__file__).resolve().parents[1] / "assets" / "gallery.html"
    content = json.dumps({"series": series, "slides": cards}, ensure_ascii=False)
    return template.read_text(encoding="utf-8").replace("__DECK__", content.replace("<", r"\u003c"))


def export_png(html, output):
    try:
        from playwright.sync_api import Error, sync_playwright
    except ImportError:
        raise ValueError("Для --png нужен Python Playwright. Можно скачать PNG из index.html.") from None

    try:
        with sync_playwright() as pw:
            channel = None if Path(pw.chromium.executable_path).exists() else "chrome"
            with pw.chromium.launch(channel=channel) as browser:
                page = browser.new_page(offline=True)
                page.set_content(html)
                errors = page.locator("[role=alert]").all_text_contents()
                cards = page.locator("canvas")
                if errors or cards.count() == 0:
                    raise ValueError("\n".join(errors) or "Не удалось отрисовать карточки.")
                for i in range(cards.count()):
                    url = cards.nth(i).evaluate("canvas => canvas.toDataURL('image/png')")
                    (output / f"{i + 1:02}.png").write_bytes(b64decode(url.split(",", 1)[1]))
    except Error as error:
        raise ValueError(f"Проверьте установку Chromium или Chrome. {str(error).splitlines()[0]}") from error


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="Слайды JSON")
    parser.add_argument("output", type=Path, help="Новая папка для галереи")
    parser.add_argument("--png", action="store_true", help="Сохранить PNG через Playwright")
    args = parser.parse_args()
    try:
        html = gallery(json.loads(args.source.read_text(encoding="utf-8")))
        args.output.mkdir(parents=True)
        index = args.output / "index.html"
        index.write_text(html, encoding="utf-8")
        print(index.resolve())
        if args.png:
            export_png(html, args.output)
    except FileExistsError:
        parser.error(f"{args.output} уже существует. Выберите новую папку.")
    except (OSError, ValueError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
