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
        if stem in t:
            return num
    return None


DATE_RE = re.compile(r"\b(\d{1,2})[./](\d{1,2})(?:[./](\d{4}))?\b")
TIME_RE = re.compile(r"\b(\d{1,2}):(\d{2})\b")
HOUR_RE = re.compile(r"\bв\s+(\d{1,2})\s*(?:час|ч)\b")
DAYMONTH_RE = re.compile(r"\b(\d{1,2})\s+(?:числа)?\s*([а-яё]+)")
REL_RE = re.compile(r"\bчерез\s+(\d+)\s+(день|дня|дней|недел\w*)")

_MONTH_WORD = "(?:" + "|".join(re.escape(x) for x in MONTHS.values() if x != "май") + r"|ма[йяе])"
_CLEAN_RE = re.compile(
    r"\bчерез\s+\d+\s+(?:день|дня|дней)\b"
    r"|\bчерез\s+недел(?:ю|и|я|ей)?\b"
    r"|\b(?:завтра|послезавтра|сегодня)\b"
    r"|\b\d{1,2}\s+(?:числа\s+)?" + _MONTH_WORD + r"\w*\b"
    r"|\b" + _MONTH_WORD + r"\w*\s+\d{1,2}\b"
    r"|\bмесяц\s+\d{1,2}\b"
    r"|\b\d{1,2}[./]\d{1,2}(?:[./]\d{4})?\b"
    r"|\bв\s+\d{1,2}:\d{2}\b"
    r"|\b\d{1,2}:\d{2}\b"
    r"|\bв\s+\d{1,2}\s+час(?:а|ов)?\b"
    r"|\b\d{1,2}\s+час(?:а|ов)?\b",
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

    if "послезавтра" in b:
        res_date = d + timedelta(days=2)
    elif "завтра" in b:
        res_date = d + timedelta(days=1)
    elif "сегодня" in b:
        res_date = d
    else:
        mrel = REL_RE.search(b)
        if mrel and "недел" not in mrel.group(2):
            res_date = d + timedelta(days=int(mrel.group(1)))
        else:
            m = DATE_RE.search(b)
            if m:
                res_date = datetime(d.year, int(m.group(2)), int(m.group(1)))
                if res_date.date() < d.date():
                    res_date = res_date.replace(year=d.year + 1)
            else:
                md = None
                for dm in DAYMONTH_RE.finditer(b):
                    mo = _month_num(dm.group(2))
                    if mo:
                        md = (int(dm.group(1)), mo)
                        break
                if md:
                    res_date = datetime(d.year, md[1], md[0])
                    if res_date.date() < d.date():
                        res_date = res_date.replace(year=d.year + 1)
                else:
                    res_date = d
    
    if res_date is None:
        res_date = d

    final_date = res_date.strftime("%d.%m.%Y")
    final_time = res_time or DEFAULT_TIME
    
    return final_date, final_time, _clean_text(b)
