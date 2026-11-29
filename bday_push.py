import json
import re
import sys
import urllib.parse
import urllib.request
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from birthdays import CACHE, today_msk

# Собственный конфиг приложения — рабочее приложение /root/calendar_bot не читаем
ENV_FILE = Path(__file__).resolve().parent / 'config' / 'reminders.env'
CHAT_FILE = Path(__file__).resolve().parent / 'data' / 'owner_chat_id.txt'


def bot_token():
    env = ENV_FILE.read_text(encoding='utf-8')
    m = re.search(r'^TELEGRAM_BOT_TOKEN\s*=\s*(\S+)', env, re.M)
    return m.group(1) if m else None


def chat_id():
    if CHAT_FILE.exists():
        return CHAT_FILE.read_text(encoding='utf-8').strip()
    return None


def send(text):
    token, cid = bot_token(), chat_id()
    if not token or not cid:
        print('NO_TOKEN_OR_CHAT')
        return False
    url = f"https://api.telegram.org/bot{token}/sendMessage"
    data = urllib.parse.urlencode({'chat_id': cid, 'text': text}).encode()
    with urllib.request.urlopen(url, data=data, timeout=20) as r:
        return r.status == 200


def collect(today):
    data = json.loads(CACHE.read_text(encoding='utf-8')) if CACHE.exists() else []
    lines = []
    for r in data:
        d = None
        for y in (today.year, today.year + 1):
            try:
                cand = date(y, r['month'], r['day'])
            except ValueError:
                continue
            if cand >= today:
                d = cand
                break
        if not d:
            continue
        delta = (d - today).days
        if delta not in (7, 2, 0):
            continue
        age = ''
        if r.get('year') and r['year'] > 1900:
            a = d.year - r['year']
            if 0 < a < 130:
                age = f" — {a} лет"
        if delta == 7:
            lines.append(f"🎁 Через неделю: {r['name']}{age}")
        elif delta == 2:
            lines.append(f"🎁 Послезавтра: {r['name']}{age}")
        else:
            lines.append(f"🎂 Сегодня: {r['name']}{age}")
    return lines


def main():
    today = today_msk()
    lines = collect(today)
    if not lines:
        print('нет ДР — молчим')
        return 0
    text = '🎂 Дни рождения\n\n' + '\n'.join(lines)
    ok = send(text)
    print('sent' if ok else 'FAILED')
    return 0 if ok else 9


if __name__ == '__main__':
    sys.exit(main())
