"""Хранилище напоминаний: data/reminders.json (список dict)."""
import json
import os
import uuid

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
    os.replace(tmp, PATH)


from datetime import datetime


def add(date, time, message, recurrence="none"):
    items = load()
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
    return rec


RECURRING_WORDS = ("квартира", "кредит", "аренда", "ипотека", "коммуналка")


def guess_recurrence(message):
    m = (message or "").lower()
    for w in RECURRING_WORDS:
        if w in m:
            return "monthly"
    return "none"


def delete(rid):
    items = [x for x in load() if x.get("id") != rid]
    save(items)
