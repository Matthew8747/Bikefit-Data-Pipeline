"""Data-entry fixes for the demographics form and the Borg sheet (30 Nov 2026).

Makes corrected COPIES; the originals are not changed:
  demo/session-1-form.xlsx -> demo/session-1-form_v2.xlsx
  borg/borg_v2.xlsx        -> borg/borg_v3.xlsx
Then (with --patch) points notebooks_rerun/01 and 02 at the copies and fixes the
drop-time parser in notebooks_rerun/02 so decimals survive ("9.5" stays 9.5).

Rules are general (no rider is named in this code). Agreed with Matthew on 30 Nov 2026:
  D1  Date columns (Start time, Completion time, Date of Birth) holding an Excel serial
      number instead of a date: convert the serial to the date it stands for.
  D2  Every participant was 18 or older. A date of birth giving age < 18 at form
      completion is a typing error: blank it (age becomes missing; nothing is guessed).
  D3  "Cycling experience (hrs per week)" entries written as distance ("90k", "90 km"):
      not hours. Replace with "not reported (N km per week)", which the notebook parser
      reads as missing.
  B1  Borg drop-time cells written as a count ("x3" = three drops, times not recorded):
      blank the time cell and write "N drops, times not recorded (sheet said 'xN')" in
      the rider's note column (H). Notebook 02 then records a drop with unknown timing.
  P1  Notebook 02 parser: re.findall(r'\\d+') -> r'\\d+(?:\\.\\d+)?' and int -> float.

Change logs never contain dates of birth.
Usage: python fix_inputs_2026-11-30.py --repo <repo root> [--patch <notebooks_rerun dir>]
"""
import argparse, csv, datetime as dt, json, re, shutil, sys
from collections import Counter
from pathlib import Path

import openpyxl
import pandas as pd

ap = argparse.ArgumentParser()
ap.add_argument('--repo', required=True)
ap.add_argument('--patch', help='notebooks_rerun folder to patch (01 and 02)')
ap.add_argument('--logdir', help='where to write change logs (default <repo>/pipeline_v2/data_fixes_2026-11-30)')
A = ap.parse_args()
R = Path(A.repo)
LOG = Path(A.logdir) if A.logdir else R / 'pipeline_v2' / 'data_fixes_2026-11-30'
LOG.mkdir(parents=True, exist_ok=True)
EPOCH = dt.datetime(1899, 12, 30)


def is_num(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool)


# ------------------------------------------------------------------ demographics
src, dst = R / 'demo' / 'session-1-form.xlsx', R / 'demo' / 'session-1-form_v2.xlsx'
if dst.exists():
    sys.exit(f'{dst} already exists; stopping (new files only).')
wb = openpyxl.load_workbook(src)
ws = wb['Sheet1']
hdr = [c.value for c in ws[1]]
col = {h: i + 1 for i, h in enumerate(hdr)}
DATE_COLS = ['Start time', 'Completion time', 'Date of Birth']
HRS = 'Cycling experience (hrs per week)'
PID = 'Participant ID'
fmt = {}
for c in DATE_COLS:
    fmts = Counter(ws.cell(r, col[c]).number_format for r in range(2, ws.max_row + 1)
                   if isinstance(ws.cell(r, col[c]).value, dt.datetime))
    fmt[c] = fmts.most_common(1)[0][0]
changes = []
for r in range(2, ws.max_row + 1):
    pid = ws.cell(r, col[PID]).value
    if pid is None:
        continue
    for c in DATE_COLS:                                   # D1
        cell = ws.cell(r, col[c])
        if is_num(cell.value):
            cell.value = EPOCH + dt.timedelta(seconds=round(float(cell.value) * 86400))
            cell.number_format = fmt[c]
            changes.append((r, pid, c, 'D1', 'Excel serial number -> date', 'value not shown' if c == 'Date of Birth' else str(cell.value)))
    dob, end = ws.cell(r, col['Date of Birth']).value, ws.cell(r, col['Completion time']).value
    if isinstance(dob, dt.datetime) and isinstance(end, dt.datetime):     # D2
        age = (end - dob).days / 365.25
        if age < 18:
            ws.cell(r, col['Date of Birth']).value = None
            changes.append((r, pid, 'Date of Birth', 'D2', f'implied age {age:.1f} < 18', 'blanked'))
    h = ws.cell(r, col[HRS])                              # D3
    m = re.fullmatch(r'\s*(\d+(?:\.\d+)?)\s*(k|km|kms|k/week|km/week)\s*', str(h.value or ''), flags=re.I)
    if m:
        new = f'not reported ({m.group(1)} km per week)'
        changes.append((r, pid, HRS, 'D3', repr(h.value), new))
        h.value = new
wb.save(dst)
with open(LOG / 'changes_session-1-form_v2.csv', 'w', newline='', encoding='utf-8') as f:
    w = csv.writer(f)
    w.writerow(['sheet_row', 'participant_id', 'column', 'rule', 'was', 'now'])
    w.writerows(changes)
print(f'demographics: {len(changes)} cells changed -> {dst.name}')
for ch in changes:
    print('  ', ch)

# check, the way notebook 01 reads it
d = pd.read_excel(dst, sheet_name='Sheet1')
d = d[pd.to_numeric(d[PID], errors='coerce').notna()]
age = (pd.to_datetime(d['Completion time'], errors='coerce') - pd.to_datetime(d['Date of Birth'], errors='coerce')).dt.days / 365.25
print(f'check: riders {len(d)}; age missing {int(age.isna().sum())}; age < 18: {int((age < 18).sum())}; '
      f'range {age.min():.1f}-{age.max():.1f}')
assert (age.dropna() >= 18).all()

# ------------------------------------------------------------------ Borg
bsrc, bdst = R / 'borg' / 'borg_v2.xlsx', R / 'borg' / 'borg_v3.xlsx'
if bdst.exists():
    sys.exit(f'{bdst} already exists; stopping (new files only).')
wb = openpyxl.load_workbook(bsrc)
ws = wb['Sheet1']
DROP_COLS, NOTE_COL = [6, 13], 8                         # F = S2 drop times, M = S3 drop times, H = notes
bchanges = []
for r in range(4, ws.max_row + 1):
    pid = ws.cell(r, 1).value
    for c in DROP_COLS:
        v = ws.cell(r, c).value
        m = re.fullmatch(r'\s*x\s*(\d+)\s*', str(v or ''), flags=re.I)
        if m:                                            # B1
            note = f"{m.group(1)} drops, times not recorded (sheet said '{v}')"
            old = ws.cell(r, NOTE_COL).value
            ws.cell(r, NOTE_COL).value = note if not old else f'{old}; {note}'
            ws.cell(r, c).value = None
            bchanges.append((r, pid, 'S2' if c == 6 else 'S3', 'B1', repr(v), note))
wb.save(bdst)
with open(LOG / 'changes_borg_v3.csv', 'w', newline='', encoding='utf-8') as f:
    w = csv.writer(f)
    w.writerow(['sheet_row', 'participant_id', 'session', 'rule', 'was', 'now'])
    w.writerows(bchanges)
print(f'borg: {len(bchanges)} cells changed -> {bdst.name}')
for ch in bchanges:
    print('  ', ch)

# ------------------------------------------------------------------ notebook patches
if A.patch:
    NB = Path(A.patch)
    plan = {
        '01_demographics.ipynb': [("session-1-form.xlsx'", "session-1-form_v2.xlsx'")],
        '02_borg_rpe.ipynb': [("borg_v2.xlsx'", "borg_v3.xlsx'"),
                              ("re.findall(r'\\d+', s)", "re.findall(r'\\d+(?:\\.\\d+)?', s)"),
                              ("[int(n) for n in nums]", "[float(n) for n in nums]")],
    }
    for name, reps in plan.items():
        p = NB / name
        nb = json.load(open(p, encoding='utf-8'))
        for old, new in reps:
            hits = [(i, j) for i, c in enumerate(nb['cells']) for j, line in enumerate(c['source']) if old in line]
            if len(hits) != 1:
                sys.exit(f'{name}: expected 1 match for {old!r}, found {len(hits)}; nothing patched in this file.')
        bak = p.with_suffix('.before_fix_2026-11-30.ipynb.bak')
        if not bak.exists():
            shutil.copy2(p, bak)
        for old, new in reps:
            for c in nb['cells']:
                c['source'] = [line.replace(old, new) for line in c['source']]
            print(f'  patched {name}: {old!r} -> {new!r}')
        json.dump(nb, open(p, 'w', encoding='utf-8'), indent=1, ensure_ascii=False)
        open(p, 'a', encoding='utf-8').write('\n')
print('done')
