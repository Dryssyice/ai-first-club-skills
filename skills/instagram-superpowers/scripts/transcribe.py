import argparse
import http.client
import json
import os
from pathlib import Path
import secrets


MAX_BYTES = 24_000_000
AUDIO = {".mp3": "audio/mpeg", ".wav": "audio/wav", ".flac": "audio/flac",
         ".ogg": "audio/ogg", ".m4a": "audio/mp4"}
MODEL = "whisper-large-v3-turbo"


def main():
    parser = argparse.ArgumentParser(allow_abbrev=False, description="Отправить один выбранный аудиофайл в Groq Whisper")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--check", action="store_true", help="Только наличие ключа без обращения к сети")
    mode.add_argument("--send-to-groq", action="store_true",
                        help="Разрешить передачу файла в Groq и расход личной квоты")
    parser.add_argument("audio", nargs="?", type=Path)
    args = parser.parse_args()
    key = os.environ.get("GROQ_API_KEY", "").strip()
    if args.check:
        print(json.dumps({"configured": bool(key), "network": False}))
        return
    if not args.audio:
        parser.error("Укажи аудиофайл после --send-to-groq.")
    if not key:
        parser.error("Задай GROQ_API_KEY в окружении.")
    if not key.isascii() or not key.isprintable() or " " in key:
        parser.error("Проверь формат GROQ_API_KEY. Нужен один ключ без пробелов.")
    suffix = args.audio.suffix.lower()
    try:
        if suffix not in AUDIO or args.audio.is_symlink() or not args.audio.is_file():
            parser.error("Выбери обычный локальный MP3, WAV, FLAC, OGG или M4A.")
        with args.audio.open("rb") as source:
            data = source.read(MAX_BYTES + 1)
    except OSError:
        parser.error("Не удалось открыть выбранное аудио.")
    if not data or len(data) > MAX_BYTES:
        parser.error("Выбери непустой аудиофайл до 24 МБ.")

    boundary = secrets.token_hex(24)
    prefix = (f'--{boundary}\r\nContent-Disposition: form-data; name="model"\r\n\r\n{MODEL}\r\n'
              f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="clip{suffix}"\r\n'
              f'Content-Type: {AUDIO[suffix]}\r\n\r\n')
    body = prefix.encode() + data + f"\r\n--{boundary}--\r\n".encode()
    conn = http.client.HTTPSConnection("api.groq.com", timeout=120)
    try:
        conn.request("POST", "/openai/v1/audio/transcriptions", body=body, headers={
            "Content-Type": f"multipart/form-data; boundary={boundary}",
            "Authorization": "Bearer " + key,
        })
        response = conn.getresponse()
        if response.status != 200:
            parser.error(f"Groq HTTP {response.status}. Проверь ключ, тариф и формат аудио.")
        result = json.loads(response.read(4 * 1024 * 1024))
        if not isinstance(result, dict) or not isinstance(result.get("text"), str):
            parser.error("Groq не вернул текст.")
    except (OSError, ValueError, RecursionError, http.client.HTTPException):
        parser.error("Не удалось получить расшифровку. Проверь расход в Groq перед повтором.")
    finally:
        conn.close()
    print(json.dumps({"provider": "Groq", "model": MODEL, "text": result["text"]}, ensure_ascii=False))


if __name__ == "__main__":
    main()
