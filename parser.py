"""Razbor russkogo teksta napominaniya v datu/vremya (MSK)."""
import re
from datetime import datetime, timedelta


def now():
    return datetime.now()


MONTHS = {
    1: "январ",
    2: "феврал",
    3: "март",
    4: "апрел",
    5: "май",
    6: "июн",
    7: "июл",
    8: "август",
    9: "сентябр",
    10: "октябр",
    11: "ноябр",
    12: "декабр",
}

DEFAULT_TIME = "09:00"


def _norm(s):
    return re.sub(r"\s+", " ", s.lower().strip())


def _month_num(text):
    t = _norm(text)
    for num, stem in MONTHS.items():
        if stem == "май":
            if re.search(r"\bма[йяе]\w*\b", t):
                return num
        elif re.search(r"\b" + re.escape(stem) + r"\w*\b", t):
            return num
    return None


def _next_day_of_month(day, base):
    """Return the nearest valid date on/after base with the requested day."""
    if not 1 <= day <= 31:
        return base
    year, month = base.year, base.month
    for _ in range(24):
        try:
            candidate = datetime(year, month, day)
        except ValueError:
            candidate = None
        if candidate is not None and candidate.date() >= base.date():
            return candidate
        month += 1
        if month > 12:
            month = 1
            year += 1
    return base


def _next_date_for_month_day(day, month, base):
    """Return the next valid occurrence of a calendar month/day pair."""
    if not 1 <= day <= 31 or not 1 <= month <= 12:
        return base
    for year in range(base.year, base.year + 9):
        try:
            candidate = datetime(year, month, day)
        except ValueError:
            continue
        if candidate.date() >= base.date():
            return candidate
    return base


DATE_RE = re.compile(r"\b(\d{1,2})[./](\d{1,2})(?:[./](\d{4}))?\b")
TIME_RE = re.compile(r"\b(\d{1,2}):(\d{2})\b")
HOUR_RE = re.compile(r"\bв\s+(\d{1,2})\s*(?:час(?:а|ов)?|ч\.?)(?=\s|$|[,;:.!?])")
DAYMONTH_RE = re.compile(r"\b(\d{1,2})\s+(?:числа)?\s*([а-яё]+)")
REL_RE = re.compile(r"\bчерез\s+(?:(\d+)\s+)?(день|дня|дней|недел[а-яё]*)\b")

_MONTH_WORD = "(?:" + "|".join(re.escape(x) for x in MONTHS.values() if x != "май") + r"|ма[йяе])"
MONTH_DAY_RE = re.compile(r"\b(" + _MONTH_WORD + r"\w*)\s+(\d{1,2})\b", re.IGNORECASE)
MONTH_NUMBER_RE = re.compile(r"\bмесяц\s+(\d{1,2})\b")
RELATIVE_DAY_RE = re.compile(r"\b(послезавтра|завтра|сегодня)\b")
_CLEAN_RE = re.compile(
    r"\bчерез\s+(?:\d+\s+)?(?:день|дня|дней|недел[а-яё]*)\b"
    r"|\b(?:завтра|послезавтра|сегодня)\b"
    r"|\b\d{1,2}\s+(?:числа\s+)?" + _MONTH_WORD + r"\w*\b"
    r"|\b" + _MONTH_WORD + r"\w*\s+\d{1,2}\b"
    r"|\bмесяц\s+\d{1,2}\b"
    r"|\b\d{1,2}[./]\d{1,2}(?:[./]\d{4})?\b"
    r"|\bв\s+\d{1,2}:\d{2}\b"
    r"|\b\d{1,2}:\d{2}\b"
    r"|\bв\s+\d{1,2}\s+(?:час(?:а|ов)?|ч\.?)(?=\s|$|[,;:.!?])"
    r"|\b\d{1,2}\s+(?:час(?:а|ов)?|ч\.?)(?=\s|$|[,;:.!?])",
    re.IGNORECASE,
)


def _clean_text(text):
    """Remove parsed date/time phrases while keeping a safe event title."""
    cleaned = _CLEAN_RE.sub(" ", text)
    cleaned = re.sub(r"\s+", " ", cleaned).strip(" ,;.-—:")
    if len(cleaned) < 2:
        return text
    return cleaned[0].upper() + cleaned[1:]


def _time_from(text):
    m = TIME_RE.search(text)
    if m:
        h, mi = int(m.group(1)), int(m.group(2))
        if 0 <= h <= 23 and 0 <= mi <= 59:
            return f"{h:02d}:{mi:02d}"
    m = HOUR_RE.search(text)
    if m:
        h = int(m.group(1))
        if 0 <= h <= 23:
            return f"{h:02d}:00"
    return None


def parse(text, base=None):
    b = _norm(text if text is not None else "")
    d = base or now()
    res_date = None
    res_time = _time_from(b)

    relative = RELATIVE_DAY_RE.search(b)
    if relative:
        word = relative.group(1)
        offset = {"сегодня": 0, "завтра": 1, "послезавтра": 2}[word]
        res_date = d + timedelta(days=offset)
    else:
        mrel = REL_RE.search(b)
        if mrel:
            amount = int(mrel.group(1) or 1)
            if mrel.group(2).startswith("недел"):
                amount *= 7
            res_date = d + timedelta(days=amount)
        else:
            m = DATE_RE.search(b)
            if m:
                day, month = int(m.group(1)), int(m.group(2))
                if m.group(3):
                    try:
                        res_date = datetime(int(m.group(3)), month, day)
                    except ValueError:
                        res_date = d
                else:
                    res_date = _next_date_for_month_day(day, month, d)
            else:
                md = None
                for dm in DAYMONTH_RE.finditer(b):
                    mo = _month_num(dm.group(2))
                    if mo:
                        md = (int(dm.group(1)), mo)
                        break
                if md:
                    res_date = _next_date_for_month_day(md[0], md[1], d)
                else:
                    reverse = MONTH_DAY_RE.search(b)
                    if reverse:
                        mo = _month_num(reverse.group(1))
                        day = int(reverse.group(2))
                        if mo:
                            res_date = _next_date_for_month_day(day, mo, d)
                    else:
                        month_day = MONTH_NUMBER_RE.search(b)
                        if month_day:
                            res_date = _next_day_of_month(int(month_day.group(1)), d)
                        else:
                            res_date = d
    
    if res_date is None:
        res_date = d

    final_date = res_date.strftime("%d.%m.%Y")
    final_time = res_time or DEFAULT_TIME
    
    return final_date, final_time, _clean_text(b)
