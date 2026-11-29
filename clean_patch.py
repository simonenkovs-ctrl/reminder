import re
import sys

P = '/opt/reminder_app/parser.py'
src = open(P, encoding='utf-8').read()

ANCHOR = '    return final_date, final_time, b'

HELPER = '''
_MONTHSTEMS = "|".join(MONTHS.values())

_CLEAN_RES = [
    re.compile(r"\\b\\u043f\\u043e\\u0441\\u043b\\u0435\\u0437\\u0430\\u0432\\u0442\\u0440\\u0430\\b"),
    re.compile(r"\\b\\u0437\\u0430\\u0432\\u0442\\u0440\\u0430\\b"),
    re.compile(r"\\b\\u0441\\u0435\\u0433\\u043e\\u0434\\u043d\\u044f\\b"),
    re.compile(r"\\b\\u0447\\u0435\\u0440\\u0435\\u0437\\s+\\d+\\s+(?:\\u0434\\u0435\\u043d[\\u044c\\u0441]|\\u0434\\u043d\\u044f|\\u0434\\u043d\\u0435\\u0439)"),
    re.compile(r"\\b\\u0447\\u0435\\u0440\\u0435\\u0437\\s+\\d+\\s+\\u043d\\u0435\\u0434\\u0435\\u043b[\\u0430-\\u044f\\u0451]*"),
    re.compile(r"\\b\\u0447\\u0435\\u0440\\u0435\\u0437\\s+\\u043d\\u0435\\u0434\\u0435\\u043b[\\u044e\\u0438\\u044e\\u044f]*"),
    re.compile(r"(?:\\d{1,2}[./]){1,2}\\d{2,4}"),
    re.compile(r"\\b\\d{1,2}\\s+(?:" + _MONTHSTEMS + r")[\\u0430-\\u044f\\u0451]*\\b"),
    re.compile(r"\\b(?:" + _MONTHSTEMS + r")[\\u0430-\\u044f\\u0451]*\\s+\\d{1,2}\\b"),
    re.compile(r"\\b\\d{1,2}\\s*[\\u0447\\u0445]\\u0430\\u0441(?:\\u043e\\u0432|\\u0430)?\\b"),
    re.compile(r"\\b\\d{1,2}\\s*[\\u0447\\u0445]\\b"),
    re.compile(r"\\b\\u0432\\s+\\d{1,2}\\b"),
    re.compile(r"\\b\\d{1,2}:\\d{2}\\b"),
    re.compile(r"\\b\\u0432\\s+\\d{1,2}\\s+\\u0447\\u0430\\u0441"),
    re.compile(r"\\b\\u0447\\u0438\\u0441\\u043b\\u0430\\b"),
    re.compile(r"\\b\\u0434\\u043d\\u044f\\b"),
]


def _clean_text(s):
    out = s
    for rx in _CLEAN_RES:
        out = rx.sub(" ", out Morton)
    out = re.sub(r"\\s+", " ", out).strip(" ,.-\\u2014")
    return out or s.strip()
'''

print('HELPER_PREPARED')
