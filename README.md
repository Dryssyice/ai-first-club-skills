# AI First Club · Скиллы для контента

Начни с одного результата. У каждой папки есть инструкция `SKILL.md`, готовый пример и проверка без реальных ключей. Для примеров хватит Python 3.9 или новее. Тебе не нужно заводить аккаунты во всех сервисах.

| Что хочу сделать | Какой скилл взять | Что получится в демо |
| --- | --- | --- |
| Выбрать формат публикации | [Instagram Superpowers](skills/instagram-superpowers/) | Сравнение сохранений и репостов на 1 000 просмотров |
| Найти ролики по теме | [YouTube](skills/yt-research/) | Учебная карточка видео с показателями |
| Узнать, о чём спорят в нише | [X / Twitter](skills/x-research/) | Учебный пост с метриками |
| Подготовить запись для HeyGen | [ИИ-аватар](skills/ai-avatar/) | Текст для озвучки и план пяти сцен |
| Собрать пост из пяти слайдов | [Карусель](skills/carousel/) | Галерея с выгрузкой PNG 1080 × 1350 |

## Первый запуск с агентом

Открой пустую папку проекта в Codex или Claude Code. Например, чтобы сделать карусель, отправь агенту задание ниже.

> Открой https://github.com/Dryssyice/ai-first-club-skills/tree/main/skills/carousel . Прочитай SKILL.md и код. Объясни, какие файлы нужны и куда их поместишь в этом проекте. Спроси перед установкой. Сохрани всю папку carousel вместе со scripts и assets, не заменяй мои файлы. Запусти локальный пример без внешних сервисов. Покажи, как открыть галерею и скачать первую карточку.

Если агенту недоступен GitHub, скачай [архив с пятью папками](https://github.com/Dryssyice/ai-first-club-skills/archive/refs/heads/main.zip), распакуй и укажи путь к нужной папке. Проверь содержимое перед запуском. Рабочие материалы и ключи храни вне каталога скилла.

## Установка вручную

1. Скопируй целиком одну папку из `skills/` в проект. Для [Codex](https://developers.openai.com/codex/skills/) используй `.agents/skills/`, для [Claude Code](https://code.claude.com/docs/en/skills) — `.claude/skills/`. Например, в Codex получится `.agents/skills/carousel/SKILL.md`.
2. Открой проект в новой сессии. В Codex вызови `$carousel`, в Claude Code — `/carousel`. Добавь просьбу собрать пять карточек на основе примера.
3. Открой `index.html` в папке результата. Скачай первый PNG и проверь размер. Повторный запуск делай в новой папке, чтобы сохранить первый вариант.

## Проверка без установки

Из корня распакованного архива можно запустить любую строку отдельно. В Windows вместо `python3` можно использовать `py -3`.

```sh
python3 skills/instagram-superpowers/scripts/analyze.py --demo
python3 skills/yt-research/scripts/search.py --demo
python3 skills/x-research/scripts/search.py --demo
python3 skills/ai-avatar/scripts/prepare.py skills/ai-avatar/assets/demo.json avatar-demo
python3 skills/carousel/scripts/render.py skills/carousel/assets/demo.json carousel-demo
```

Данные в демо вымышленные. Для поиска по открытым публикациям нужны собственный доступ к API и явный флаг `--live`. У YouTube действуют квоты, у X возможны списания. Сначала проверь условия в кабинете своего провайдера. Значения ключей не отправляй в чат и не добавляй в репозиторий.

Instagram Superpowers работает с локальной таблицей. Скилл для аватара готовит файлы для записи. Скрипты не публикуют материалы и не запускают генерацию видео.
