"""Хранилище напоминаний: data/reminders.json (список dict)."""
import json
import os
import uuid
from datetime import datetime

BASE = os.path.dirname(os.path.abspath(__file__))
PATH = os.path.join(BASE, "data", "reminders.json")


def load():
    try:
        with open(PATH, "r", encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, list) else []
    except (OSError, ValueError):
        return []


def save(items):
    os.makedirs(os.path.dirname(PATH), exist_ok=True)
    tmp = PATH + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(items, f, ensure_ascii=False, indent=2)
    os.chmod(tmp, 0o600)
    os.replace(tmp, PATH)


def _duplicate_key(date, time, message):
    normalized = " ".join((message or "").casefold().split())
    return date, time, normalized


def find(rid):
    return next((item for item in load() if item.get("id") == rid), None)


def has_duplicate(date, time, message, exclude_id=None):
    key = _duplicate_key(date, time, message)
    return any(
        item.get("id") != exclude_id
        and _duplicate_key(
            item.get("date"), item.get("time"), item.get("message")
        ) == key
        for item in load()
    )


def add(date, time, message, recurrence="none"):
    """Add once; return (record, created), suppressing exact duplicate reminders."""
    items = load()
    key = _duplicate_key(date, time, message)
    for item in items:
        if _duplicate_key(item.get("date"), item.get("time"), item.get("message")) == key:
            return item, False
    rec = {
        "id": uuid.uuid4().hex[:8],
        "date": date,
        "time": time,
        "message": message,
        "created": datetime.now().strftime("%d.%m.%Y %H:%M"),
        "recurrence": recurrence,
    }
    items.append(rec)
    save(items)
    return rec, True


RECURRING_WORDS = ("квартира", "кредит", "аренда", "ипотека", "коммуналка")


def guess_recurrence(message):
    m = (message or "").lower()
    for w in RECURRING_WORDS:
        if w in m:
            return "monthly"
    return "none"


def update(rid, date, time, message, recurrence=None):
    items = load()
    if any(
        item.get("id") != rid
        and _duplicate_key(
            item.get("date"), item.get("time"), item.get("message")
        ) == _duplicate_key(date, time, message)
        for item in items
    ):
        return None
    for item in items:
        if item.get("id") == rid:
            item["date"] = date
            item["time"] = time
            item["message"] = message
            item["recurrence"] = recurrence or guess_recurrence(message)
            save(items)
            return item
    return None


def set_calendar_event_id(rid, event_id):
    items = load()
    for item in items:
        if item.get("id") == rid:
            item["calendar_event_id"] = event_id
            save(items)
            return item
    return None


def delete(rid):
    items = load()
    remaining = [item for item in items if item.get("id") != rid]
    if len(remaining) == len(items):
        return False
    save(remaining)
    return True
