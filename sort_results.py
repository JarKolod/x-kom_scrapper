#!/usr/bin/env python3
import csv
import sys
from pathlib import Path

in_path = Path(sys.argv[1]) if len(sys.argv) > 1 else Path('results_fixed_v2.csv')
if not in_path.exists():
    print(f"Input file not found: {in_path}")
    sys.exit(2)
out_path = in_path.with_name(in_path.stem + '_sorted.csv')

rows = []
with in_path.open('r', encoding='utf-8') as f:
    reader = csv.DictReader(f)
    fieldnames = reader.fieldnames
    for r in reader:
        disc = None
        for key in ('discount_pct','discount','discount%'):
            if key in r and r.get(key):
                val = r.get(key)
                break
        else:
            val = r.get('discount_pct') if 'discount_pct' in r else ''
        if val is None:
            val = ''
        v = str(val).replace('%','').strip()
        try:
            disc = float(v) if v != '' else None
        except Exception:
            disc = None
        if disc is None:
            disc_key = -1.0
        else:
            disc_key = disc
        r['_discount_val'] = disc_key
        rows.append(r)

# Sort by discount value descending (highest discount first). Missing/-1 go to the end.
rows.sort(key=lambda x: x['_discount_val'], reverse=True)

with out_path.open('w', encoding='utf-8', newline='') as f:
    writer = csv.writer(f)
    if fieldnames is None:
        print('No headers found in CSV')
        sys.exit(3)
    headers = fieldnames
    writer.writerow(headers)
    for r in rows:
        writer.writerow([r.get(h, '') for h in headers])

print(f"Sorted {len(rows)} rows -> {out_path}")
print('\nTop 10 by discount_pct:')
for i, r in enumerate(rows[:10], 1):
    name = r.get('name','')[:80]
    url = r.get('url','')
    p = r.get('price','')
    pb = r.get('price_before','')
    dp = r.get('discount_pct','')
    print(f"{i:2d}. {dp}% | {p} <- {pb} | {name} | {url}")
