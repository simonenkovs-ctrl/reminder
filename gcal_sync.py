#!/usr/bin/env python3
"""
Google Calendar → Local Reminders Sync.

Команды:
  python gcal_sync.py authurl            — сгенерировать ссылку авторизации (сохраняет PKCE)
  python gcal_sync.py login <code> <state> — обменять code на токен (state из authurl) и сохранить
  python gcal_sync.py sync               — синхронизировать события сегодня/завтра

Auth: OAuth2 Desktop app (InstalledAppFlow), redirect_uri=http://localhost
Token: <project>/token.json
"""

import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from google.auth.transport.requests import Request
from googleapiclient.discovery import build

SCOPES = [
    "https://www.googleapis.com/auth/calendar.readonly",
    "https://www.googleapis.com/auth/calendar.events",
    "https://www.googleapis.com/auth/contacts.readonly",
]
BASE_DIR = Path(__file__).resolve().parent
TOKEN_FILE = BASE_DIR / "token.json"
CLIENT_FILE = BASE_DIR / "client_secret.json"
PKCE_FILE = BASE_DIR / ".pkce.json"
REMINDERS_FILE = BASE_DIR / "data" / "reminders.json"


def new_flow():
    flow = InstalledAppFlow.from_client_secrets_file(str(CLIENT_FILE), SCOPES)
    flow.redirect_uri = "http://localhost"
    return flow


def cmd_authurl():
    flow = new_flow()
    auth_url, state = flow.authorization_url(prompt="consent", access_type="offline")
    PKCE_FILE.write_text(json.dumps({
        "code_verifier": flow.code_verifier,
        "state": state,
    }), encoding="utf-8")
    print(auth_url)


def cmd_login(code: str, state: str):
    if not PKCE_FILE.exists():
        print("[❌] Нет PKCE-состояния. Сначала: python gcal_sync.py authurl")
        sys.exit(1)
    saved = json.loads(PKCE_FILE.read_text(encoding="utf-8"))
    if state != saved.get("state"):
        print("[❌] OAuth state mismatch; token exchange refused")
        sys.exit(1)
    flow = new_flow()
    flow.code_verifier = saved["code_verifier"]
    flow.fetch_token(code=code)
    creds = flow.credentials
    required = set(SCOPES)
    if not creds.valid or not required.issubset(set(creds.scopes or [])):
        print("[❌] OAuth credentials missing required scopes")
        sys.exit(1)

    TOKEN_FILE.parent.mkdir(parents=True, exist_ok=True)
    TOKEN_FILE.write_text(creds.to_json(), encoding='utf-8')
    TOKEN_FILE.chmod(0o600)
    print("[OK] Токен сохранён в token.json")


def get_credentials():
    if not TOKEN_FILE.exists():
        return None
    return Credentials.from_authorized_user_file(str(TOKEN_FILE), SCOPES)


DEFAULT_DURATION_MIN = 30
MSK = timezone(timedelta(hours=3))


def _calendar_service():
    creds = get_credentials()
    if creds is None:
        raise RuntimeError("token.json not found")
    if not creds.valid:
        if creds.expired and creds.refresh_token:
            creds.refresh(Request())
            TOKEN_FILE.write_text(creds.to_json(), encoding="utf-8")
        else:
            raise RuntimeError("token invalid")
    return build("calendar", "v3", credentials=creds)


def build_rrule(recurrence, date_str):
    """RRULE string for a recurrence value, or None for one-off events.

    ``date_str`` ('DD.MM.YYYY') is the first occurrence that anchors the rule.
    Only "monthly" is supported today; anything else yields None.
    """
    if recurrence != "monthly":
        return None
    day = int(date_str.split(".")[0])
    return f"RRULE:FREQ=MONTHLY;BYMONTHDAY={day}"


def _event_body(summary, date_str, time_str, duration_min=DEFAULT_DURATION_MIN,
                recurrence=None):
    day, month, year = (int(x) for x in date_str.split("."))
    hour, minute = (int(x) for x in time_str.split(":"))
    start = datetime(year, month, day, hour, minute, tzinfo=MSK)
    end = start + timedelta(minutes=duration_min)
    body = {
        "summary": summary,
        "start": {"dateTime": start.isoformat(), "timeZone": "Europe/Moscow"},
        "end": {"dateTime": end.isoformat(), "timeZone": "Europe/Moscow"},
    }
    rrule = build_rrule(recurrence, date_str)
    if rrule:
        body["recurrence"] = [rrule]
    return body


def create_event(summary, date_str, time_str, duration_min=DEFAULT_DURATION_MIN,
                 recurrence=None):
    """Create event in Google Calendar (primary), return dict."""
    service = _calendar_service()
    body = _event_body(summary, date_str, time_str, duration_min, recurrence)
    return service.events().insert(calendarId="primary", body=body).execute()


def update_event(event_id, summary, date_str, time_str,
                 duration_min=DEFAULT_DURATION_MIN, recurrence=None):
    """Update an event created by this bot."""
    service = _calendar_service()
    body = _event_body(summary, date_str, time_str, duration_min, recurrence)
    return service.events().patch(
        calendarId="primary", eventId=event_id, body=body
    ).execute()


def delete_event(event_id):
    """Delete an event created by this bot."""
    service = _calendar_service()
    service.events().delete(calendarId="primary", eventId=event_id).execute()


def load_reminders() -> list:
    if REMINDERS_FILE.exists():
        try:
            with open(REMINDERS_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
        except (json.JSONDecodeError, ValueError):
            return []
    return []


def save_reminders(reminders: list) -> None:
    REMINDERS_FILE.parent.mkdir(parents=True, exist_ok=True)
    with open(REMINDERS_FILE, "w", encoding="utf-8") as f:
        json.dump(reminders, f, ensure_ascii=False, indent=2)


def fetch_events(service, time_min: str, time_max: str) -> list:
    events = []
    page_token = None
    while True:
        resp = service.events().list(
            calendarId="primary",
            timeMin=time_min,
            timeMax=time_max,
            singleEvents=True,
            maxResults=250,
            orderBy="startTime",
            pageToken=page_token,
        ).execute()
        for ev in resp.get("items", []):
            title = ev.get("summary") or "(без названия)"
            start_raw = ev.get("start", {}).get("dateTime") or ev.get("start", {}).get("date")
            if not start_raw:
                continue
            if "T" in start_raw:
                start_dt = datetime.fromisoformat(start_raw.replace("Z", "+00:00"))
            else:
                start_dt = datetime.fromisoformat(f"{start_raw}T00:00:00+00:00")
            events.append({"title": title, "start": start_dt})
        page_token = resp.get("nextPageToken")
        if not page_token:
            break
    return events


def sync() -> None:
    creds = get_credentials()
    if creds is None:
        print("[❌] Токен не найден. Сначала: python gcal_sync.py authurl → login <code>")
        return
    if not creds.valid:
        if creds.expired and creds.refresh_token:
            creds.refresh(Request())
            TOKEN_FILE.write_text(creds.to_json(), encoding="utf-8")
        else:
            print("[❌] Токен невалиден. Перезайдите: authurl → login <code>")
            return

    service = build("calendar", "v3", credentials=creds)

    now = datetime.now(timezone.utc)
    tz = timezone(timedelta(hours=3))  # Europe/Moscow

    today_start = datetime.combine(now.astimezone(tz).date(), datetime.min.time(), tzinfo=tz)
    today_end = today_start + timedelta(days=1)
    tomorrow_start = today_end
    tomorrow_end = tomorrow_start + timedelta(days=1)

    events_today = fetch_events(service, today_start.strftime("%Y-%m-%dT%H:%M:%SZ"), today_end.strftime("%Y-%m-%dT%H:%M:%SZ"))
    events_tomorrow = fetch_events(service, tomorrow_start.strftime("%Y-%m-%dT%H:%M:%SZ"), tomorrow_end.strftime("%Y-%m-%dT%H:%M:%SZ"))

    new_reminders = []
    seen = set()
    for ev in events_today + events_tomorrow:
        start_local = ev["start"].astimezone(tz)
        date_part = start_local.strftime("%d.%m.%Y")
        time_part = f"{start_local.hour:02d}:{start_local.minute:02d}"
        msg = f"[Calendar] {ev['title']}"
        key = f"{date_part} {time_part} {msg}"
        if key in seen:
            continue
        seen.add(key)
        new_reminders.append({
            "id": f"rem_gcal_{start_local.strftime('%Y%m%d%H%M%S')}_{len(seen)}",
            "date": date_part,
            "time": time_part,
            "message": msg,
            "created": datetime.now(timezone.utc).isoformat(),
        })

    reminders = load_reminders()
    existing = {r.get("message") for r in reminders}
    added = 0
    for r in new_reminders:
        if r["message"] in existing:
            continue
        reminders.append(r)
        existing.add(r["message"])
        added += 1
    save_reminders(reminders)

    print(f"[OK] Сегодня: {len(events_today)}, завтра: {len(events_tomorrow)}. Новых напоминаний: {added}")


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "authurl":
        cmd_authurl()
    elif len(sys.argv) > 1 and sys.argv[1] == "login":
        if len(sys.argv) < 4:
            print("Использование: python gcal_sync.py login <code> <state>")
            sys.exit(1)
        cmd_login(sys.argv[2], sys.argv[3])
    elif len(sys.argv) > 1 and sys.argv[1] == "sync":
        sync()
    else:
        print("Команды: authurl | login <code> | sync")
        sys.exit(1)