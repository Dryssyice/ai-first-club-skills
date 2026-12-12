# AI First Club · Скиллы для контента

Выбери задачу и установи одну папку в проект своего агента. Внутри есть инструкция `SKILL.md`, скрипты и тесты. Доступ к внешним сервисам оплачивает владелец ключа. Ключи клуба не нужны.

| Задача | Папка | Как работает |
| --- | --- | --- |
| Сравнить Reels публичного аккаунта | [Instagram Superpowers](skills/instagram-superpowers/) | HikerAPI даёт профиль, Reels, публикации и комментарии. Для своего аудио есть Groq Whisper. Можно отдельно разобрать CSV. |
| Найти ролики и сравнить каналы | [YouTube](skills/yt-research/) | Поиск через yt-dlp без ключа или через YouTube Data API. Сравнение просмотров в сутки. |
| Получить доступные субтитры с таймкодами | [TranscriptAPI](skills/transcript/) | Одна ссылка YouTube, текст и время начала фрагментов. |
| Прочитать исходный пост, тред или ленту автора | [Twitter](skills/twitter/) | FxTwitter без ключа для одного поста или профиля. SocialData для тредов, поиска, ответов и ленты. |
| Разобраться в обсуждении по нескольким источникам | [Поиск в X](skills/x-research/) | Grok через xAI возвращает сводку со ссылками. Отдельно доступен поиск через официальный X API. |
| Подготовить запись для HeyGen | [ИИ-аватар](skills/ai-avatar/) | Текст для озвучки и план пяти сцен. Генерация видео остаётся в HeyGen. |
| Сделать карусель | [Карусель](skills/carousel/) | Локальная галерея с выгрузкой пяти PNG 1080 × 1350. |

## Первый запуск с агентом

Открой пустую папку проекта в Codex или Claude Code. Например, чтобы сделать карусель, отправь агенту задание ниже.

> Открой https://github.com/Dryssyice/ai-first-club-skills/tree/main/skills/carousel . Прочитай SKILL.md и код. Объясни, какие файлы нужны и куда их поместишь в этом проекте. Спроси перед установкой. Сохрани всю папку carousel вместе со scripts и assets, не заменяй мои файлы. Запусти локальный пример без внешних сервисов. Покажи, как открыть галерею и скачать первую карточку.

Если агенту недоступен GitHub, скачай [архив репозитория](https://github.com/Dryssyice/ai-first-club-skills/archive/refs/heads/main.zip), распакуй и укажи путь к нужной папке. Проверь содержимое перед запуском. Рабочие материалы и ключи храни вне каталога скилла.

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

Данные в демо вымышленные. В командах из инструкций `--live` обозначает сетевой вызов. Для поиска через yt-dlp и чтения статистики через yt_search.py обращение к сети начинается при запуске поиска. Транскрибация в Groq отправляет выбранную запись только с параметром `--send-to-groq`.

## Подключи только нужный сервис

Создай ключ в личном кабинете сервиса. В настройках окружения, из которого запускается агент, добавь переменную из таблицы. Перезапусти агента. Не вставляй ключ в чат, командную строку, SKILL.md или GitHub.

| Сервис | Имя переменной | Проверка без сети из корня репозитория |
| --- | --- | --- |
| [TranscriptAPI](https://transcriptapi.com/) | `TRANSCRIPT_API_KEY` | `python3 skills/transcript/scripts/transcript.py --check` |
| [SocialData](https://dashboard.socialdata.tools/) | `SOCIALDATA_API_KEY` | `python3 skills/twitter/scripts/twitter.py --check` |
| [HikerAPI](https://hikerapi.com/) | `HIKERAPI_KEY` | `python3 skills/instagram-superpowers/scripts/hiker.py --check` |
| [Grok от xAI](https://console.x.ai/) | `XAI_API_KEY` | `python3 skills/x-research/scripts/x_search.py --check` |
| [Groq Whisper](https://console.groq.com/keys) | `GROQ_API_KEY` | `python3 skills/instagram-superpowers/scripts/transcribe.py --check` |

`--check` проверяет наличие переменной. Проверить, действует ли ключ и хватает ли средств, можно только в кабинете сервиса или реальным запросом. До него посмотри условия оплаты. Для официальных API YouTube и X используются отдельные переменные `YOUTUBE_API_KEY` и `X_BEARER_TOKEN`.

## Исходники

Скиллы для работы с YouTube, Instagram и Twitter адаптированы из [AgentOS](https://github.com/qwwiwi/agentos-skills-public), поиск Grok из [x-research](https://github.com/qwwiwi/x-research). В папках сохранены исходные лицензии MIT и ссылки на использованные версии. Команды для личной машины заменены переносимыми скриптами. Для чтения инструкций и запуска проверок доступ к закрытому коду клуба не нужен.
