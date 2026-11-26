"""Clear outputs from notebooks so they can be committed without rider-level printouts.

    python pipeline_v2/strip_notebook_outputs.py --backup-dir <dir> notebooks_rerun/*.ipynb

A notebook is only stripped if <backup-dir>/<same name> exists and is byte-identical
(the executed version is kept there). Standard library only.
"""
import argparse
import glob
import hashlib
import json
import os
import sys


def sha(p):
    with open(p, 'rb') as f:
        return hashlib.sha256(f.read()).hexdigest()


ap = argparse.ArgumentParser()
ap.add_argument('--backup-dir', required=True)
ap.add_argument('notebooks', nargs='+')
a = ap.parse_args()
paths = sorted({p for g in a.notebooks for p in glob.glob(g)})
for p in paths:
    b = os.path.join(a.backup_dir, os.path.basename(p))
    if not os.path.exists(b) or sha(b) != sha(p):
        sys.exit('NO IDENTICAL BACKUP for %s at %s; nothing stripped from here on' % (p, b))
for p in paths:
    before = os.path.getsize(p)
    with open(p, encoding='utf-8') as f:
        nb = json.load(f)
    n_out = 0
    for c in nb.get('cells', []):
        if c.get('cell_type') == 'code':
            n_out += len(c.get('outputs', []))
            c['outputs'] = []
            c['execution_count'] = None
    with open(p, 'w', encoding='utf-8', newline='\n') as f:
        json.dump(nb, f, indent=1, ensure_ascii=False)
        f.write('\n')
    print('stripped %-45s %4d outputs removed, %8d -> %8d bytes' % (p, n_out, before, os.path.getsize(p)))
