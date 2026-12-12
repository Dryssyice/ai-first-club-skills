"""Build a spoken script and an estimated shot schedule from a local JSON file."""

import argparse
import json
import math
from pathlib import Path
import re


def prepare(data):
    scenes = data.get("scenes") if isinstance(data, dict) else None
    if not isinstance(scenes, list) or not scenes:
        raise ValueError("Добавьте непустой список scenes.")
    wpm = data.get("wpm", 130)
    if type(wpm) is not int or wpm <= 0:
        raise ValueError("wpm должен быть целым числом больше нуля.")

    speech, shots = [], []
    start = 0.0
    for i, scene in enumerate(scenes, 1):
        for key in ("say", "shot"):
            text = scene.get(key) if isinstance(scene, dict) else None
            if not isinstance(text, str) or not text.strip():
                raise ValueError(f"Сцена {i}. Заполните {key}.")
        pause = scene.get("pause", 0)
        if type(pause) not in (int, float) or not math.isfinite(pause) or pause < 0:
            raise ValueError(f"Сцена {i}. Укажите pause в секундах от нуля.")
        say = scene["say"].strip()
        words = re.findall(r"\w+(?:[-‑'’]\w+)*", say)
        if not words:
            raise ValueError(f"Сцена {i}. В поле say нужны слова.")
        end = start + len(words) * 60 / wpm + pause
        speech.append(say)
        shots.append(
            f"{i:02} · {start:.1f}–{end:.1f} с\n"
            f"Речь — {say}\nКадр — {scene['shot'].strip()}\n"
            f"Пауза в конце — {pause:g} с"
        )
        start = end

    heading = f"Оценка — {start:.1f} с при темпе {wpm} слов в минуту. Паузы включены."
    return "\n\n".join(speech) + "\n", "\n\n".join([heading, *shots]) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="Сценарий JSON")
    parser.add_argument("output", type=Path, help="Новая папка для результата")
    args = parser.parse_args()
    try:
        speech, shots = prepare(json.loads(args.source.read_text(encoding="utf-8")))
        args.output.mkdir(parents=True)
        (args.output / "voiceover.txt").write_text(speech, encoding="utf-8")
        (args.output / "storyboard.txt").write_text(shots, encoding="utf-8")
    except FileExistsError:
        parser.error(f"{args.output} уже существует. Выберите новую папку.")
    except (OSError, ValueError, OverflowError) as error:
        parser.error(str(error))
    print(shots.splitlines()[0])
    print(args.output.resolve())


if __name__ == "__main__":
    main()
