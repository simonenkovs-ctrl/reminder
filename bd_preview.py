import json
from collections import Counter
from datetime import date

rows = json.load(open('/tmp/bdays.json', encoding='utf-8'))
print('total:', len(rows), 'names:', len(set(r['name'] for r in rows)))

c = Counter((r['name'], r['month'], r['day']) for r in rows)
print('dups:', [k for k, v in c.items() if v > 1][:10])
print('feb29:', [r['name'] for r in rows if r['month'] == 2 and r['day'] == 29])
print('odd names:', [r['name'] for r in rows if not r['name'] or len(r['name']) < 2][:10])

today = date(2026, 11, 27)
print('next 60d:')
for r in sorted(rows, key=lambda r: (r['month'], r['day'])):
    d = None
    for y in range(2026, 2030):
        try:
            cand = date(y, r['month'], r['day'])
        except ValueError:
            continue
        if cand >= today:
            d = cand
            break
    if d and (d - today).days <= 60:
        print('  ', d.strftime('%d.%m'), (d - today).days, 'дн |', r['name'], '|', r['year'] or '-')
