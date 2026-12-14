# reminder_app

Личный Telegram-бот-напоминалка: принимает напоминания текстом или голосом, вытаскивает
из фразы дату и время, спрашивает подтверждение и записывает событие в Google Calendar.
Отдельно умеет присылать дни рождения из Google Контактов.

Проект написан «под себя» — один владелец, личный чат, Europe/Moscow.

## Что умеет

- **Текст**: `завтра в 12:00 купить хлеб` → событие на 29.11 12:00 с названием `Купить хлеб`
- **Голос**: отправляешь голосовое, бот распознаёт речь через Groq (`whisper-large-v3`, ru)
  и дальше обрабатывает так же, как текст
- **Команда** `/remind` — для явного создания напоминания
- **Управление**: `/list` показывает напоминания с кнопками изменения и удаления;
  `/del <ID>` предлагает удаление с подтверждением, `/cancel` отменяет изменение;
  `/help` показывает команды
- **Защита от дублей**: одинаковая дата, время и текст не добавляются повторно
- **Подтверждение**: бот отвечает «Распознал: … Верно?» с кнопками ✅ Да / ❌ Нет;
  после «Да» — сохранение локально (`data/reminders.json`) и событие в Google Calendar
- **Google Calendar**: пишет в `primary`, таймзона MSK, длительность 30 минут по умолчанию;
  если календарь недоступен — напоминание всё равно сохраняется локально,
  в ответе будет `⚠️ В календарь не записано: <причина>`
- **Дни рождения**: берёт из Google Контактов (People API) и раз в сутки в 08:00 пушит
  в Telegram напоминания о тех, у кого ДР через 7 дней, через 2 дня и сегодня
- **Пинг в момент напоминания**: `notify_push.py` каждые 2 минуты проверяет, не наступил
  ли момент напоминания, и присылает сообщение; ежемесячные события повторяются
  (день месяца подстраивается под короткие месяцы)

## Структура

| Файл | Назначение |
|---|---|
| `stt_bot.py` | Основной бот на aiogram 3: приём текста/голоса, FSM подтверждения, отправка в store и gcal |
| `parser.py` | Разбор русской фразы в `(дата, время, текст)`: «завтра», «через неделю», «5 декабря», «19.12.2026», «в 18:30», «в 9 часов» |
| `store.py` | Хранилище напоминаний в `data/reminders.json` (атомарная запись, id, повторяемость, дедупликация) |
| `gcal_sync.py` | OAuth2 Desktop-флоу (PKCE) и запись событий в Google Calendar |
| `birthdays.py` | Синхронизация дней рождения из People API в кэш `data/birthdays.json`, сборка текста |
| `bday_push.py` | Отправка утреннего пуша про ДР в Telegram (cron 08:00) |
| `notify_push.py` | Пинг в Telegram в момент напоминания (cron каждые 2 минуты) |
| `bd_login.py`, `bd_preview.py` | Вспомогательные скрипты для отладки доступа к контактам |
| `reminder.py` | Ранняя консольная версия планировщика (не участвует в работе бота) |
| `chk_scope.py`, `clean_patch.py` | Утилиты проверки scope токена и правки патчей |
| `tests/` | pytest-тесты парсера, store, gcal_sync и управления ботом |
| `requirements.txt` | зафиксированные зависимости для развёртывания |
| `systemd/reminder-stt.service` | юнит systemd-сервиса |
| `config/reminders.env.example` | шаблон конфигурации |

## Зависимости

Python 3.10+, пакеты (в виртуальном окружении `.venv`):

```text
aiogram==3.13.1
groq==1.7.0
python-dotenv
google-api-python-client
google-auth
google-auth-oauthlib
```

Версии зафиксированы в `requirements.txt` — установка: `pip install -r requirements.txt`.

## Конфигурация

Все секреты лежат вне репозитория — в `config/reminders.env` (права `600`) и `token.json`. Шаблон для заполнения — `config/reminders.env.example`.
В репозитории эти файлы прописаны в `.gitignore`.

`config/reminders.env`:

```ini
TELEGRAM_BOT_TOKEN=<токен бота из BotFather>
GROQ_API_KEY=<ключ Groq для распознавания речи>

# Google
GOOGLE_SHEET_ID=<id таблицы, если используется>
GOOGLE_CREDENTIALS_B64=<base64 сервисного аккаунта>
```

Google Calendar работает не через сервисный аккаунт, а через OAuth2 Desktop-приложение:
рядом должно лежать `client_secret.json`, после авторизации — `token.json`.

Скрипт хранит данные владельца в `data/owner_chat_id.txt` (id чата для отправки пушей),
а сами напоминания — в `data/reminders.json`.

## Первый запуск

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt

# положить client_secret.json, затем пройти авторизацию:
.venv/bin/python gcal_sync.py authurl     # откроет ссылку согласия
.venv/bin/python gcal_sync.py login <code> <state> # обменять код на token.json (state из authurl)

# проверить, что контакты читаются:
.venv/bin/python birthdays.py refresh

.venv/bin/python stt_bot.py
```

Токен должен иметь scope:

- `calendar.readonly`
- `calendar.events`
- `contacts.readonly`

## Запуск как служба

Через systemd-юнит `reminder-stt.service`:

```ini
[Unit]
Description=Reminder app: Telegram-бот (текст/голос -> Google Calendar)
After=network-online.target
Wants=network-online.target

[Service]
Type=simple
WorkingDirectory=/opt/reminder_app
ExecStart=/opt/reminder_app/.venv/bin/python /opt/reminder_app/stt_bot.py
StandardOutput=append:/opt/reminder_app/bot.log
StandardError=append:/opt/reminder_app/bot.log
Restart=always
RestartSec=5

[Install]
WantedBy=multi-user.target
```

Юнит лежит в репозитории: `systemd/reminder-stt.service`. Установка: скопировать в `/etc/systemd/system/`, затем `systemctl daemon-reload && systemctl enable --now reminder-stt.service`.

Перезапуск и проверка:

```bash
systemctl restart reminder-stt.service
systemctl is-active reminder-stt.service
tail -f /opt/reminder_app/bot.log
```

## Утренний пуш о днях рождения

Системный cron, 08:00 по времени сервера:

```cron
0 8 * * * cd /opt/reminder_app && .venv/bin/python birthdays.py refresh; .venv/bin/python bday_push.py >> /tmp/bday_push.log 2>&1
```

`birthdays.py refresh` тянет контакты и обновляет кэш (кэш перезаписывается только при
изменениях), `bday_push.py` отправляет в Telegram только то, что попадает в окно
7 / 2 / 0 дней. Если таких нет — не отправляет ничего.

## Пинг в момент напоминания

`notify_push.py` — для напоминаний, у которых момент уже наступил: сверяет дату и
время каждого напоминания с текущим временем по Москве и шлёт сообщение в Telegram.
События с повторяемостью `monthly` считаются для текущего месяца (день месяца
обрезается до конца короткого месяца, 31-е → 28/29 в феврале). Факт отправки
запоминается в `data/sent_log.json`, чтобы не дублировать; записи старее 40 дней
вычищаются.

Системный cron, каждые 2 минуты:

```cron
*/2 * * * * cd /opt/reminder_app && .venv/bin/python notify_push.py >> /opt/reminder_app/logs/notify_push.log 2>&1
```

В событии Google Calendar для ежемесячных напоминаний проставляется `RRULE`
(`FREQ=MONTHLY;BYMONTHDAY=…`), так что в самом календаре они тоже повторяются.

## Голосовой ввод

Голосовые сообщения обрабатываются через Groq (`whisper-large-v3`, язык `ru`),
результат выводится как «Распознал: …» и передаётся в тот же конвейер разбора и
подтверждения, что и текст.

## Тесты

pytest не входит в runtime-зависимости, ставится отдельно:

```bash
.venv/bin/pip install pytest
.venv/bin/python -m pytest tests/ -q
```

## Безопасность

В репозиторий не попадают:

- `config/*.env` — токены бота, Groq, SMTP
- `token.json`, `client_secret.json`, `.pkce.json` — OAuth
- `data/*` — дни рождения и напоминания (личные данные)
- `.venv/`, `__pycache__/`, `*.bak`, `*.orig.*`, `*.log`

При развёртывании на другой машине эти файлы нужно положить вручную и не коммитить.

## Статус

Бот запущен, принимает текст и голос, пишет события в Google Calendar и присылает
утренние напоминания о днях рождения. Парсер убирает дату/время из названия и
распознаёт относительные дни, недели и формы времени в часах. Команда `/list`
показывает кнопки управления; новые записи защищены от точных дублей. Новые события
связаны с локальными записями для обновления и удаления из Google Calendar.
Ежемесячные напоминания создаются в календаре с RRULE, а `notify_push.py` шлёт
пинг в момент наступления напоминания (cron каждые 2 минуты).
