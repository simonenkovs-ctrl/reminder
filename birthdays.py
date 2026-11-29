import json
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

BASE = Path(__file__).resolve().parent
CACHE = BASE / 'data' / 'birthdays.json'
CARD = BASE / 'data' / 'birthday_cards.json'
SRC = Path('/tmp/bdays.json')
TZ_OFFSET = timedelta(hours=3)
CARD_DAYS = (7, 2, 0)


def load_json(p, default):
    if p.exists():
        try:
            return json.loads(p.read_text(encoding='utf-8'))
        except Exception:
            return default
    return default


def save_json(p, data):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding='utf-8')


def save_if_changed(p, data):
    """Пишет только при реальном изменении — чтобы не дёргать mtime кэша."""
    if p.exists():
        try:
            if json.loads(p.read_text(encoding='utf-8')) == data:
                return False
        except Exception:
            pass
    save_json(p, data)
    return True


def save_if_changed(p, data):
    """Записывает только при реальном изменении — не трогать mtime кэша."""
    old = None
    if p.exists():
        try:
            old = json.loads(p.read_text(encoding='utf-8'))
        except Exception:
            old = None
    if old == data:
        return False
    save_json(p, data)
    return True

def today_msk():
    return (datetime.now(timezone.utc) + TZ_OFFSET).date()


def build_cache():
    rows = json.loads(SRC.read_text(encoding='utf-8'))
    cards = load_json(CARD, {})
    out = []
    for r in sorted(rows, key=lambda r: (r['month'], r['day'], r['name'])):
        key = f"{r['month']:02d}{r['day']:02d}"
        out.append({
            'name': cards.get(key, r['name']) or r['name'],
            'raw_name': r['name'],
            'month': r['month'],
            'day': r['day'],
            'year': r.get('year'),
            'card': key in cards,
        })
    save_if_changed(CACHE, out)
    return out


def next_occurrence(month, day, today):
    for y in (today.year, today.year + 1, today.year + 2):
        try:
            d = date(y, month, day)
        except ValueError:
            continue
        if d >= today:
            return d
    return None


def emit_bot_lines(today):
    data = load_json(CACHE, [])
    lines, seen = [], set()
    for r in data:
        d = next_occurrence(r['month'], r['day'], today)
        if not d:
            continue
        delta = (d - today).days
        if delta not in CARD_DAYS:
            continue
        age = ''
        if r.get('year') and r['year'] > 1900:
            a = d.year - r['year']
            if 0 < a < 130:
                age = f" ({a})"
        if delta == 0:
            msg = f"🎂 Сегодня день рождения: {r['name']}{age}"
        elif delta == 1:
            msg = f"🎈 Завтра день рождения: {r['name']}{age}"
        elif delta == 7:
            msg = f"🎁 Через неделю день рождения: {r['name']}{age}"
        elif delta == 2:
            msg = f"🎁 Послезавтра день рождения: {r['name']}{age}"
        else:
            msg = f"🎁 Через {delta} дн. день рождения: {r['name']}{age}"
        if msg not in seen:
            seen.add(msg)
            lines.append(msg)
    return lines


if __name__ == '__main__':
    cmd = sys.argv[1] if len(sys.argv) > 1 else 'today'
    t = today_msk()
    if cmd == 'build':
        data = build_cache()
        print(f'[OK] кэш: {len(data)} записей → {CACHE}')
    elif cmd == 'today':
        lines = emit_bot_lines(t)
        print('\n'.join(lines) if lines else '')
    elif cmd == 'refresh':
        # тянем People API и обновляем кэш (кэш трогаем только при изменениях)
        from google.oauth2.credentials import Credentials
        from google.auth.transport.requests import Request
        from googleapiclient.discovery import build


        creds = Credentials.from_authorized_user_file(str(BASE / 'token.json'))
        if not creds.valid:
            if creds.expired and creds.refresh_token:
                creds.refresh(Request())
                (BASE / 'token.json').write_text(creds.to_json(), encoding='utf-8')
            else:
                print('TOKEN_INVALID')
                raise SystemExit(1)
        svc = build('people', 'v1', credentials=creds)
        conns, token = [], None
        while True:
            res = svc.people().connections().list(
                resourceName='people/me', pageSize=1000,
                personFields='names,birthdays', pageToken=token,
            ).execute()
            conns.extend(res.get('connections', []))
            token = res.get('nextPageToken')
            if not token:
                break
        rows = []
        for p in conns:
            name = (p.get('names') or [{}])[0].get('displayName', '?')
            for b in (p.get('birthdays') or []):
                d = b.get('date') or {}
                if d.get('month') and d.get('day'):
                    rows.append({'name': name, 'year': d.get('year'),
                                 'month': d['month'], 'day': d['day']})
        SRC.write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding='utf-8')
        data = build_cache()
        print(f'[OK] обновлено: {len(rows)} дней рождения')
