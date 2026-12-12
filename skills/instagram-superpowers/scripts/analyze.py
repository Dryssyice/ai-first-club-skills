import argparse
import csv
import io
import json
from pathlib import Path


COLUMNS = ("title", "format", "views", "saves", "shares")
DEMO = """title,format,views,saves,shares
Проверка микрофона,reel,2000,24,16
Как записать голос,reel,1000,21,5
Подготовка комнаты,post,800,16,2
Список настроек,carousel,1200,54,9
Новая запись,post,0,0,0
"""


def add_rates(row):
    for key in ("saves", "shares"):
        row[key + "_per_1000"] = round(1000 * row[key] / row["views"], 2) if row["views"] else None


def analyze(stream):
    reader = csv.reader(stream, strict=True)
    header = next(reader, [])
    if sorted(header) != sorted(COLUMNS):
        raise ValueError("Нужны ровно пять колонок " + ",".join(COLUMNS))
    items = []
    groups = {}
    for fields in reader:
        if not fields:
            continue
        row = dict(zip(header, (value.strip() for value in fields)))
        line = f"Строка {reader.line_num}."
        if len(fields) != len(header) or not row["title"]:
            raise ValueError(line + " Проверьте название и число колонок.")
        if row["format"] not in ("reel", "post", "carousel"):
            raise ValueError(line + " Выберите reel, post или carousel.")
        for key in ("views", "saves", "shares"):
            value = row[key]
            if not value.isascii() or not value.isdecimal() or len(value) > 20:
                raise ValueError(f"{line} В {key} нужно целое число от нуля до 20 цифр.")
            row[key] = int(value)
        add_rates(row)
        items.append(row)
        group = groups.setdefault(row["format"], {
            "included": 0, "excluded_zero_views": 0, "views": 0, "saves": 0, "shares": 0,
        })
        if not row["views"]:
            group["excluded_zero_views"] += 1
            continue
        group["included"] += 1
        for key in ("views", "saves", "shares"):
            group[key] += row[key]
    if not items:
        raise ValueError("В таблице нет публикаций.")
    for group in groups.values():
        add_rates(group)
    return {"items": items, "by_format": groups}


def main():
    parser = argparse.ArgumentParser(description="Сохранения и репосты на 1 000 просмотров")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--demo", action="store_true", help="Разобрать учебный пример")
    mode.add_argument("--csv", type=Path, help="Локальный файл CSV в UTF-8 с разделителем-запятой")
    args = parser.parse_args()
    try:
        if args.demo:
            report = analyze(io.StringIO(DEMO))
        else:
            with args.csv.open(encoding="utf-8-sig", newline="") as stream:
                report = analyze(stream)
    except OSError:
        parser.error("Не удалось открыть CSV. Проверьте путь и доступ.")
    except (csv.Error, UnicodeError):
        parser.error("Проверьте кодировку UTF-8 и кавычки в CSV.")
    except ValueError as exc:
        parser.error(str(exc))
    report["mode"] = "demo" if args.demo else "csv"
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
