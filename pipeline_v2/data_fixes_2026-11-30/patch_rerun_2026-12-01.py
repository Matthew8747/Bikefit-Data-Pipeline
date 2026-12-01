"""Patch the notebooks_rerun COPIES (never notebooks/) for the 1 Dec 2026 fixes.

01_demographics: read demo/session-1-form_v3.xlsx (agreed per-cell corrections, see
                 pipeline_v2/data_fixes_2026-11-30/corrections_2026-12-01.csv).
06_gender_analysis: pressure metrics used a 20x20 grid for every location. Foot and handlebar
                 maps are 5x5 and are stored in columns p_00_00..p_04_04, so their totals came
                 out empty and contact area 0. Both pressure cells now pick the columns by name
                 for the location's own grid. General fix; no rider named.
Each replacement must match exactly once or the file is left untouched.
Usage: python patch_rerun_2026-12-01.py <notebooks_rerun folder>
"""
import json, shutil, sys
from pathlib import Path

NB = Path(sys.argv[1])
PLAN = {
    '01_demographics.ipynb': [
        ("session-1-form_v2.xlsx'", "session-1-form_v3.xlsx'"),
    ],
    '06_gender_analysis.ipynb': [
        ("        used = pixel_cols[:nrows*ncols]\n",
         "        used = [f'p_{r:02d}_{c:02d}' for r in range(nrows) for c in range(ncols)]\n"),
        ("    mat   = row[pixel_cols].values.astype(float).reshape(PGRID, PGRID)\n",
         "    nr, nc = {'saddle': (20, 20), 'foot_left': (5, 5), 'foot_right': (5, 5),\n"
         "              'handlebar': (5, 5)}.get(row.get('location', 'saddle'), (PGRID, PGRID))\n"
         "    mat   = row[[f'p_{r:02d}_{c:02d}' for r in range(nr) for c in range(nc)]].values.astype(float).reshape(nr, nc)\n"),
        ("    idx   = np.arange(PGRID)\n    cop_x = (mat * idx[None, :]).sum() / total\n    cop_y = (mat * idx[:, None]).sum() / total\n",
         "    cop_x = (mat * np.arange(nc)[None, :]).sum() / total\n    cop_y = (mat * np.arange(nr)[:, None]).sum() / total\n"),
        ("    left  = mat[:, :PGRID // 2].sum()\n    right = mat[:, PGRID // 2:].sum()\n",
         "    left  = mat[:, :nc // 2].sum()\n    right = mat[:, nc // 2:].sum()\n"),
    ],
}
for name, reps in PLAN.items():
    p = NB / name
    nb = json.load(open(p, encoding='utf-8'))
    srcs = [''.join(c['source']) for c in nb['cells']]
    for old, _ in reps:
        n = sum(s.count(old) for s in srcs)
        if n != 1:
            sys.exit(f'{name}: expected 1 match, found {n}, for {old[:60]!r}. Nothing patched in {name}.')
    bak = p.with_suffix('.before_fix_2026-12-01.ipynb.bak')
    if not bak.exists():
        shutil.copy2(p, bak)
    for c, s in zip(nb['cells'], srcs):
        new = s
        for old, rep in reps:
            new = new.replace(old, rep)
        if new != s:
            c['source'] = new.splitlines(keepends=True)
    json.dump(nb, open(p, 'w', encoding='utf-8'), indent=1, ensure_ascii=False)
    open(p, 'a', encoding='utf-8').write('\n')
    print(f'patched {name}: {len(reps)} replacement(s); backup {bak.name}')
print('done')
