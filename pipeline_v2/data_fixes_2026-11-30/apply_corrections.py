"""Apply a list of agreed, per-cell data corrections to a copy of a spreadsheet.

The corrections live in a CSV (one row per cell, with the value expected now, the new value,
the reason and who decided). No rider is named in this code. The source file is never changed;
the result is written to a new file, and every applied change is logged.

Usage:
  python apply_corrections.py --src demo/session-1-form_v2.xlsx --dst demo/session-1-form_v3.xlsx
      --corrections pipeline_v2/data_fixes_2026-11-30/corrections_2026-12-01.csv
      --log pipeline_v2/data_fixes_2026-11-30/applied_corrections_2026-12-01.csv
      [--sheet Sheet1] [--id-column "Participant ID"]
Stops without writing if any expected value does not match (so a correction is never applied twice
or to the wrong cell). Dates of birth must never be listed in the corrections file.
"""
import argparse, csv, sys
from pathlib import Path

import openpyxl

ap = argparse.ArgumentParser()
ap.add_argument('--src', required=True)
ap.add_argument('--dst', required=True)
ap.add_argument('--corrections', required=True)
ap.add_argument('--log', required=True)
ap.add_argument('--sheet', default='Sheet1')
ap.add_argument('--id-column', default='Participant ID')
A = ap.parse_args()

if Path(A.dst).exists():
    sys.exit(f'{A.dst} already exists; stopping (new files only).')
rows = list(csv.DictReader(open(A.corrections, encoding='utf-8')))
if any('birth' in r['column'].lower() for r in rows):
    sys.exit('Corrections file lists a date-of-birth column; not allowed (never log dates of birth).')

wb = openpyxl.load_workbook(A.src)
ws = wb[A.sheet]
hdr = [c.value for c in ws[1]]
col = {h: i + 1 for i, h in enumerate(hdr) if h is not None}
idc = col[A.id_column]
where = {}
for r in range(2, ws.max_row + 1):
    v = ws.cell(r, idc).value
    if v is not None and str(v).strip():
        where.setdefault(str(v).strip(), []).append(r)


def norm(v):
    return '' if v is None else str(v).strip()


plan, errors = [], []
for c in rows:
    pid, name = str(c['participant_id']).strip(), c['column']
    if name not in col:
        errors.append(f'column not found: {name!r}')
        continue
    rr = where.get(pid, [])
    if len(rr) != 1:
        errors.append(f'participant {pid}: {len(rr)} rows found (need exactly 1)')
        continue
    cur = ws.cell(rr[0], col[name]).value
    if norm(cur) != norm(c['expected_current_value']):
        errors.append(f'participant {pid} {name!r}: current value {cur!r} != expected {c["expected_current_value"]!r}')
        continue
    new = c['new_value']
    try:
        new_v = float(new) if '.' in new else int(new)
    except ValueError:
        new_v = new
    plan.append((rr[0], pid, name, cur, new_v, c['reason'], c['decided_by'], c['date']))
if errors:
    print('NOTHING WRITTEN. Problems:')
    for e in errors:
        print('  ', e)
    sys.exit(1)

for r, pid, name, cur, new_v, *_ in plan:
    ws.cell(r, col[name]).value = new_v
wb.save(A.dst)
with open(A.log, 'w', newline='', encoding='utf-8') as f:
    w = csv.writer(f)
    w.writerow(['sheet_row', 'participant_id', 'column', 'was', 'now', 'reason', 'decided_by', 'date'])
    for p in plan:
        w.writerow(p)
print(f'{len(plan)} corrections applied: {A.src} -> {A.dst}')
for p in plan:
    print('  ', p[:5])
