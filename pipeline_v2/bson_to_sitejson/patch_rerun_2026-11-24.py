"""One-off fix of the rerun notebook copies (24 Nov 2026). Run from the repo root.
- notebooks_rerun/05: SITE_DIR had a backspace character instead of '\\b'
  (prepare_rerun.py bug, now fixed), so 0 site files were found.
- notebooks_rerun/02: read borg/borg_v2.xlsx (complete session-3 Borg values).
The original notebooks/ are not touched."""
import json

def patch(path, old, new, expect):
    d = json.load(open(path, encoding='utf-8'))
    n = 0
    for c in d['cells']:
        if c['cell_type'] != 'code':
            continue
        s = ''.join(c['source'])
        if old in s:
            n += s.count(old)
            c['source'] = s.replace(old, new).splitlines(keepends=True)
    if n != expect:
        raise SystemExit('%s: expected %d replacement(s), found %d' % (path, expect, n))
    json.dump(d, open(path, 'w', encoding='utf-8', newline='\n'), indent=1, ensure_ascii=False)
    for c in d['cells']:
        for l in ''.join(c['source']).splitlines():
            if new in l:
                print('%s: %r' % (path, l.strip()))

patch(r'notebooks_rerun\05_site_data.ipynb', '\x08ikefit_sitejson_v2', '\\bikefit_sitejson_v2', 1)
patch(r'notebooks_rerun\02_borg_rpe.ipynb', "ROOT / 'borg' / 'borg.xlsx'", "ROOT / 'borg' / 'borg_v2.xlsx'", 1)
