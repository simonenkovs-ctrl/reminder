from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError

crd = Credentials.from_authorized_user_file('token.json.new')
print('scopes:')
for s in crd.scopes:
    print('  ', s)

cal = build('calendar', 'v3', credentials=crd)

try:
    r = cal.calendarList().list(maxResults=5).execute()
    print('[1] READ OK', len(r.get('items', [])))
except HttpError as e:
    print('[1] READ FAIL', e.resp.status)

try:
    ev = cal.events().insert(calendarId='primary', body={
        'summary': 'test',
        'start': {'dateTime': '2026-12-01T10:00:00+03:00', 'timeZone': 'Europe/Moscow'},
        'end': {'dateTime': '2026-12-01T10:15:00+03:00', 'timeZone': 'Europe/Moscow'},
    }).execute()
    print('[2] INSERT OK', bool(ev.get('id')))
    cal.events().delete(calendarId='primary', eventId=ev['id']).execute()
    print('[2] DELETE OK')
except HttpError as e:
    print('[2] INSERT FAIL', e.resp.status)

try:
    pl = build('people', 'v1', credentials=crd)
    res = pl.people().connections().list(
        resourceName='people/me', pageSize=100,
        personFields='names,birthdays').execute()
    conns = res.get('connections', [])
    n_bd = sum(1 for c in conns if c.get('birthdays'))
    print('[3] CONTACTS OK', len(conns), 'with_birthdays', n_bd)
except HttpError as e:
    print('[3] CONTACTS FAIL', e.resp.status)
