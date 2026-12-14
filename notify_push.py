"""Пинг в Telegram в момент напоминания (NOTES #3).

Запускается по cron каждые 2 минуты: для каждого напоминания вычисляет,
наступил ли его момент (сегодня по МСК и время <= текущее), отправляет
сообщение в Telegram и запоминает факт в data/sent_log.json, чтобы
не отправить повторно. Повторяющиеся (ежемесячные) записи считаются
для текущего месяца.

Ручной запуск: python notify_push.py
"""
import json
import os
import re
import sys
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

BASE = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE))
import store  # noqa: E402

MSK = timezone(timedelta(hours=3))
ENV_FILE = BASE / "config" / "reminders.env"
CHAT_FILE = BASE / "data" / "owner_chat_id.txt"
SENT_LOG = BASE / "data" / "sent_log.json"
SENT_RETENTION_DAYS = 40


def now_msk():
    return datetime.now(MSK)


def parse_date(value):
    day, month, year = (int(x) for x in value.split("."))
    return datetime(year, month, day, tzinfo=MSK)


def _parse_time(value):
    hour, minute = (int(x) for x in value.split(":"))
    return hour, minute


def _month_last_day(year, month):
    if month in (1, 3, 5, 7, 8, 10, 12):
        return 31
    if month in (4, 6, 9, 11):
        return 30
    if year % 4 == 0 and (year % 100 != 0 or year % 400 == 0):
        return 29
    return 28


def due_occurrence(item, now):
    """Дatetime актуального вхождения напоминания, или None, если не время.

    Вхождением считается момент, когда напоминание «наступило»: для
    разовых — его дата и время; для ежемесячных — день месяца (с учётом
    коротких месяцев) в текущем месяце. Пинг отправляется, только если
    момент уже прошёл и это ещё сегодня.
    """
    try:
        base = parse_date(item["date"])
        hour, minute = _parse_time(item.get("time", "09:00"))
    except (KeyError, ValueError):
        return None
    if item.get("recurrence") == "monthly":
        day = min(base.day, _month_last_day(now.year, now.month))
        candidate = datetime(
            now.year, now.month, day, hour, minute, tzinfo=MSK
        )
    else:
        candidate = base.replace(hour=hour, minute=minute)
    if candidate.date() == now.date() and candidate <= now:
        return candidate
    return None


def sent_key(item, occurrence):
    rem_id = item.get("id", "?")
    return f"{rem_id}:{occurrence:%Y-%m-%d}"


def load_sent():
    try:
        with open(SENT_LOG, "r", encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def save_sent(sent):
    cutoff = (now_msk() - timedelta(days=SENT_RETENTION_DAYS)).strftime("%Y-%m-%d")
    sent = {k: v for k, v in sent.items() if v >= cutoff}
    SENT_LOG.parent.mkdir(parents=True, exist_ok=True)
    tmp = str(SENT_LOG) + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(sent, f, ensure_ascii=False, indent=1)
    os.replace(tmp, SENT_LOG)


def bot_token():
    env = ENV_FILE.read_text(encoding="utf-8")
    m = re.search(r"^TELEGRAM_BOT_TOKEN\s*=\s*(\S+)", env, re.M)
    return m.group(1) if m else None


def chat_id():
    if CHAT_FILE.exists():
        return CHAT_FILE.read_text(encoding="utf-8").strip()
    return None


def send(text):
    token, cid = bot_token(), chat_id()
    if not token or not cid:
        return False
    url = f"https://api.telegram.org/bot{token}/sendMessage"
    data = urllib.parse.urlencode({"chat_id": cid, "text": text}).encode()
    with urllib.request.urlopen(url, data=data, timeout=20) as r:
        return r.status == 200


def format_message(item):
    lines = [
        "🔔 Напоминание",
        f"📝 {item.get('message', '(без текста)')}",
        f"🕒 {item.get('time', '?')}  📅 {item.get('date', '?')}",
    ]
    if item.get("recurrence") == "monthly":
        lines.append("🔄 Повторяется ежемесячно")
    return "\n".join(lines)


def main():
    now = now_msk()
    sent = load_sent()
    changed = False
    for item in store.load():
        occurrence = due_occurrence(item, now)
        if occurrence is None:
            continue
        key = sent_key(item, occurrence)
        if key in sent:
            continue
        if not send(format_message(item)):
            print(f"FAILED: {key}", flush=True)
            continue
        sent[key] = now.strftime("%Y-%m-%d")
        changed = True
        print(f"sent: {key}", flush=True)
    if changed:
        save_sent(sent)
    return 0


if __name__ == "__main__":
    sys.exit(main())