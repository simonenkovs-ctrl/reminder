# PROMPT_NEXT_SESSION — reminder_app (обновлено 2026-11-29 18:05 MSK)

Ты Циркуль 📐, личный ассистент Сергея (Telegram, chat_id 1985506718, Europe/Moscow UTC+3).
Отвечать только ему. Стиль: кратко, прагматично, без болтовни. Честный статус важнее «готово».

## Где всё живёт
- **Основное: `/opt/reminder_app`** (переезд из workspace завершён 2026-11-28).
- Старая папка в workspace — страховка, **не удалять** без проверки (см. Задачи п.2).
- venv: `.venv/bin/python` (aiogram 3.13.1, groq 1.7.0, google-api-python-client, google-auth-oauthlib).
- systemd: `reminder-stt.service` (active, enable'd, лог `/opt/reminder_app/bot.log`). Перезапуск: `systemctl restart reminder-stt.service`, проверка: `systemctl is-active reminder-stt.service` + `tail bot.log` + `ps aux | grep [s]tt_bot.py | wc -l` == 1.
- Системный крон (08:00): `cd /opt/reminder_app && python3 birthdays.py refresh; python3 bday_push.py` → логи `/tmp/bday_refresh.log`, `/tmp/bday_push.log`. **`/root/calendar_bot` НЕ ТРОГАТЬ СОВСЕМ** (общий чат, запрет Сергея).
- `birthdays.py` и `bd_login.py` уже с автоопределением пути (Path(__file__).resolve().parent).

## GitHub (сделано 2026-11-29)
- Репо: **`simonenkovs-ctrl/reminder`** — **ПУБЛИЧНЫЙ**. Ветка основная — `main`. Remote: `git@github.com:simonenkovs-ctrl/reminder.git`.
- История: `a0c1087` → `b0f0d9c` (исключены `.env.example`, заметки) → `06d8681` (README.md). HEAD на момент правки — `2e14687` (коммит этого промта).
- Аккаунт: `simonenkovs-ctrl`. `gh` CLI НЕ установлен. PAT-токены Сергея работают на чтение (`admin/push` в репо), но создание репо и добавление deploy keys через API отдают `Resource not accessible` — поэтому репо и ключ он создавал руками в UI.
- **SSH**: на машине два ключа. `~/.ssh/github_calendar` — старый, привязан деплой-ключом к `calendarBot` (к `reminder` доступа нет). `~/.ssh/reminder_app_deploy` — новый, подключён **deploy key с write** к `reminder`; он прописан в `~/.ssh/config` как ключ для `github.com`, пуш работает без пароля (`Hi simonenkovs-ctrl/reminder!`).
- Грабли: `git@github.com:simonenkovs-ctrl/-.git` (репо с именем `-`) работать не будет — GitHub его нормализует/редиректит, мы получили 301 и «Repository not found». Не пытаться; правильный путь — `reminder.git`.
- В репо лежит чистый код: секреты (`config/reminders.env`, `token.json`, `client_secret.json`, `.pkce.json`, `data/*`) — в `.gitignore` и НЕ закоммичены. Проверено grep'ом по токенам/приватным ключам. Если Сергей попросит проверить ещё раз — удобно: `git grep -nE '(github_pat_|gsk_|PRIVATE KEY|AKfycb|[0-9]{9}:[A-Za-z0-9_-]{30,})'`.
- README.md описывает: возможности, таблицу файлов, зависимости, конфиг, первый запуск, scopes, systemd, cron, голос, безопасность, статус. Если какая-то деталь реализации изменится — README надо обновлять вместе с кодом.
- **Внимание:** репо публичный. Перед любым коммитом проверять, что не залипают личные данные (чаты, имена ДР, id) и секреты. Conventional commits (`feat:`, `fix:`, `docs:`) БЕЗ подписи OpenClaw/ассистента. Пушить через `core.sshCommand` или напрямую (ключ уже по умолчанию).

## Состояние (всё работает, проверено пользователем)
- Бот: текст / `/remind` / голос (Groq whisper-large-v3, ru) → «Распознал: … Верно?» → Да/Нет → сохранение в `data/reminders.json` + событие в Google Calendar.
- `stt_bot.py` → `gcal_sync.create_event(message, date, time, duration_min=30)`, календарь `primary`, MSK. Ответ: «📅 Записано в Google Календарь» или «⚠️ В календарь не записано: <причина>» (локально сохраняется всё равно).
- 2026-11-28 пользователь подтвердил: «Все работает!!!» (скрин события в календаре).
- **Один общий** `token.json` (perms 600) на 3 scope: calendar.readonly, calendar.events, contacts.readonly. Бэкапы: `token.json.bak.20261128_{182907,195858,202321}`. Контроль после замены: `birthdays.py refresh` → «[OK] обновлено: 86 дней рождения».
- `config/reminders.env` (600): TELEGRAM_BOT_TOKEN + GROQ_API_KEY (+ чужие ключи — не трогать).

## ЗАДАЧА №1 — чистка текста в `parser.py` (главная, незакрыта)
Проблема: в названии события остаётся распознанная дата/время: «завтра в 12:00 купить хлеб» → в календаре дубль «12:00 завтра в 12:00 купить хлеб…». Нужно: «завтра в 12:00 купить хлеб» → дата 29.11.2026, время 12:00, текст **`Купить хлеб`**.

Текущее состояние: `parser.py` откатан на рабочую версию 103 строк (md5 bac2a3767c812a4ae031b2856f59e791, как `parser.py.bak.20261128_205006`), возвращает `final_date, final_time, b`. Битый вариант `_clean_text` сохранён в `parser.py.brokenclean.*` — **не использовать как основу**: его регулярка жрала куски слов («Упить хлеб», «Поз онить сер ис»), т.к. `_JUNK` режет по одной букве/токену, а не по слову.

Как делать (пошагово, проверять каждый шаг реальным выводом, НЕ py_compile'ом):
1. Написать `_clean_text(low)`:
   - вырезать фразы по одной регулярке: `\bчерез\s+\d+\s+(?:день|дня|дней)\b`, `\bчерез\s+недел(?:ю|и|я|ей)?\b`, `\bзавтра\b`, `\bпослезавтра\b`, `\bсегодня\b`,
   - `\b\d{1,2}\s+(?:числа\s+)?(?:январ|феврал|март|апрел|ма[йя]|июн|июл|август|сентябр|октябр|ноябр|декабр)\w*\b` и зеркально `месяц\s+\d{1,2}` (стемы брать из `MONTHS.values()` + «мая»/«мае»),
   - `\b\d{1,2}[./]\d{1,2}(?:[./]\d{4})?\b`, `\bв\s+\d{1,2}:\d{2}\b`, `\b\d{1,2}:\d{2}\b`, `\bв\s+\d{1,2}\s+час(?:а|ов)?\b`, `\b\d{1,2}\s+час(?:а|ов)?\b`,
   - ВАЖНО: все альтернативы — ЦЕЛЫЕ слова/фразы с `\b`, никаких одиночных букв (это и сломало битую версию).
   - после замены на пробел: схлопнуть пробелы, strip(" ,;.-—:"); если остаток пустой (<2 символов) — вернуть исходный `low` (календарь не должен получить пустой summary).
2. В `parse()` заменить `return final_date, final_time, b` на `... , _clean_text(b)`.
3. Тест (обязателен, живой):
```
.venv/bin/python - <<'PY'
import parser
from datetime import datetime
b=datetime(2026,11,28,21,30)
for t in ["завтра в 12:00 купить хлеб","послезавтра позвонить маме","через неделю оплатить квартиру","5 декабря в 18:30 встреча","19.12.2026 в 9:00 врач","сегодня в 21 час кино"]:
    print(repr(t),'->',parser.parse(t,b))
PY
```
Ожидаемое: ('29.11.2026','12:00','Купить хлеб'), ('30.11.2026','09:00','Позвонить маме'), …, ('28.11.2026','21:00','Кино').
4. Только после шага 3: `systemctl restart reminder-stt.service` + проверка.
5. Коммит в GitHub (`fix: clean date/time from event summary`) + push, и обновить README (раздел «Статус»), если задача закрыта.
6. Опционально: удалить в календаре мусор-события 29.11 («…купить хлеб», «…позвонить в сервис» с грязными названиями) через API (events().list + delete), спросить Сергея.

## ЗАДАЧИ-ХВОСТЫ
- Удалить старую папку `/root/.openclaw/workspace/reminder_app`: сначала `mv ... /root/reminder_app_old_20261128`, `rm` — только после подтверждения Сергея.
- Проверить логи утреннего крона: `/tmp/bday_refresh.log` (ожидается «[OK] обновлено: 86 дней рождения») и `/tmp/bday_push.log` («нет ДР — молчим» или «sent»).
- Спросить Сергея: оставлять репо публичным или переключить в private (Settings → General → Danger zone)? Если private — можно вернуть `.env.example` с заглушками.

## КРИТИЧНО: модель ломает длинные генерации кода
Модели этой сессии инжектят мусорные токены в длинный код (виделось: `8Black`, `date表层`, `srcoli`, `sManaged`, `合法性`, `Bristol`, `wiped`, `lag`, `Breed`, `Tetã`, `ddrough`, `问问`, `听力`, ` учитывая `, `污染物` и т.п.). Правила:
- писать код блоками 15–20 строк; после каждого блока `py_compile`;
- доверять ТОЛЬКО реальному выводу функций, не «compile OK»;
- при мусоре: откат `cp parser.py.bak. parser.py` (бэкапы с датой рядом) и писать заново;
- русские строки в регулярках — через `\uXXXX`-эскейпы;
- `apply_patch`/`edit` работают только внутри workspace — для `/opt/reminder_app` использовать `exec` + python-скрипт-патчер или `write`;
- мусор особенно липнет к **документации/README/заголовкам** — после записи любого .md всегда проверять: `grep -nP '[\x{4e00}-\x{9fff}]' файл` (китайский/японский), потом `grep -nE '\bBristol\b|\bwiped\b|\bsrcoli\b|\bddrough\b|RestartS' файл`, и глазами пройти `head -30`;
- временные файлы `chk_*.py`, `/tmp/*.py` — чистить. `rm` — через `trash`/сначала `mv`.

## Полезные факты
- `store.py`: load/save `data/reminders.json`, `store.add(date,time,message,recurrence)`, `store.guess_recurrence`.
- `gcal_sync.py`: команды `authurl|login|sync`; `create_event()` добавлена 2026-11-28 (DEFAULT_DURATION_MIN=30, MSK=UTC+3, refresh токена при expired). Также есть `sync()`, которая тянет события сегодня/завтра из Google Calendar в локальные reminders — но бот создаёт события через `create_event`, `sync()` в основной цепочке бота не участвует.
- Парсер: `parse(text, base=None)` → `(дата DD.MM.YYYY, время HH:MM, текст)`. Поддерживает: завтра/сегодня/послезавтра, `через N дней`, `ДД.ММ(.YYYY)`, `N месяца`, время `ЧЧ:ММ`/`ЧЧ час(а)`, `в N часов`, дефолт 09:00.
- Голос: Groq `POST https://api.groq.com/openai/v1/audio/transcriptions`, whisper-large-v3, language ru, prompt про напоминания, temperature 0.
- Тест-фразы для STT: «Завтра в девять вечера забрать посылку» и т.п.
