import json
from pathlib import Path
from google.oauth2.credentials import Credentials
from google.auth.transport.requests import Request
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError

BASE = Path(__file__).resolve().parent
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
        resourceName='people/me',
        pageSize=1000,
        personFields='names,birthdays,emailAddresses',
        pageToken=token,
    ).execute()
    conns.extend(res.get('connections', []))
    token = res.get('nextPageToken')
    if not token:
        break

rows = []
for p in conns:
    names = p.get('names') or [{}]
    name = next((n.get('displayName') for n in names if n.get('displayName')), '?')
    emails = [e.get('value') for e in (p.get('emailAddresses') or []) if e.get('value')]
    for b in (p.get('birthdays') or []):
        d = b.get('date') or {}
        if d.get('month') and d.get('day'):
            rows.append({
                'name': name,
                'email': emails[0] if emails else '',
                'year': d.get('year'),
                'month': d['month'],
                'day': d['day'],
            })

with_year = sum(1 for r in rows if r.get('year'))
print('CONTACTS:', len(conns), '| with_birthday:', len(rows), '| known_year:', with_year)
Path('/tmp/bdays.json').write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding='utf-8')
