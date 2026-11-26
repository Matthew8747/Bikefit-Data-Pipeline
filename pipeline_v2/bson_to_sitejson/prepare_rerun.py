"""Prepare the repo to rerun the v1 notebooks on the new data. Run from the repo root.

1. run_notebooks.ps1: put back the double dashes that the hand-in tidy-up turned
   into single dashes (python --version, pip install --upgrade, nbconvert --to
   ... --execute --inplace --ExecutePreprocessor..., --no-input, --output,
   --output-dir, ipykernel --user --name --display-name). Every changed line
   is printed. Nothing else in the file changes.
2. notebooks_rerun/: copies of notebooks/*.ipynb with outputs cleared and only
   these path changes in code cells:
     ROOT / 'processed', Path('../processed')  ->  processed_rerun
     ROOT / 'site-data'                         ->  --site-dir (converted JSON)
   The originals in notebooks/ are not touched.
3. run_notebooks_rerun.ps1: copy of the fixed runner that executes
   notebooks_rerun/ and exports the HTML report to processed_rerun/.

Usage:  python pipeline_v2\\bson_to_sitejson\\prepare_rerun.py --site-dir E:\\bikefit_sitejson_v2
"""
import argparse
import json
import os
import re
import sys

DASH_FIXES = [
    (r'\$\(python -version\)', '$(python --version)'),
    (r'\$\(pip -version\)', '$(pip --version)'),
    (r'pip install -upgrade pip', 'pip install --upgrade pip'),
    (r'ipykernel install -user -name (\S+) -display-name',
     r'ipykernel install --user --name \1 --display-name'),
    (r'^(\s*)-(to|execute|inplace|no-input|output-dir|output|ExecutePreprocessor\.)',
     r'\1--\2'),
    (r'^(\s*#\s*)-(ExecutePreprocessor\.)', r'\1--\2'),
]


def read_text(path):
    raw = open(path, 'rb').read()
    bom = raw.startswith(b'\xef\xbb\xbf')
    return raw.decode('utf-8-sig'), bom


def write_text(path, text, bom):
    with open(path, 'wb') as f:
        f.write((b'\xef\xbb\xbf' if bom else b'') + text.encode('utf-8'))


def fix_runner(path):
    text, bom = read_text(path)
    lines = text.split('\n')
    changed = 0
    for i, line in enumerate(lines):
        new = line
        for pat, rep in DASH_FIXES:
            new = re.sub(pat, rep, new)
        if new != line:
            changed += 1
            print('  line %3d: %s\n         -> %s' % (i + 1, line.strip(), new.strip()))
            lines[i] = new
    text = '\n'.join(lines)
    write_text(path, text, bom)
    print('run_notebooks.ps1: %d lines fixed' % changed)
    return text, bom


def make_rerun_runner(text, bom, path):
    reps = [('Join-Path $ROOT "notebooks"', 'Join-Path $ROOT "notebooks_rerun"'),
            ('(Join-Path $ROOT "processed")', '(Join-Path $ROOT "processed_rerun")'),
            ('processed/analysis_report.html', 'processed_rerun/analysis_report.html')]
    for a, b in reps:
        n = text.count(a)
        if n == 0:
            sys.exit('runner: expected text not found: %s' % a)
        text = text.replace(a, b)
        print('run_notebooks_rerun.ps1: %d x  %s  ->  %s' % (n, a, b))
    write_text(path, text, bom)


def make_rerun_notebooks(site_dir):
    os.makedirs('notebooks_rerun', exist_ok=True)
    os.makedirs('processed_rerun', exist_ok=True)
    reps = [(r"ROOT\s*/\s*'processed'", "ROOT / 'processed_rerun'"),
            (r'''Path\((["'])\.\./processed\1\)''', "Path('../processed_rerun')"),
            (r"ROOT\s*/\s*'site-data'", 'Path(r"%s")' % site_dir)]
    for nb in sorted(os.listdir('notebooks')):
        if not nb.endswith('.ipynb'):
            continue
        dst = os.path.join('notebooks_rerun', nb)
        if os.path.exists(dst):
            sys.exit('%s exists; remove it by hand if you want it rebuilt' % dst)
        d = json.load(open(os.path.join('notebooks', nb), encoding='utf-8'))
        counts = [0, 0, 0]
        for c in d['cells']:
            if c['cell_type'] != 'code':
                continue
            src = ''.join(c['source'])
            for k, (pat, rep) in enumerate(reps):
                # a function as the replacement, so backslashes in paths are
                # inserted literally (a plain string would turn \b into a backspace)
                src, n = re.subn(pat, lambda m, rep=rep: rep, src)
                counts[k] += n
            c['source'] = src.splitlines(keepends=True)
            c['outputs'] = []
            c['execution_count'] = None
        left = []
        for c in d['cells']:
            if c['cell_type'] == 'code':
                for ln in ''.join(c['source']).splitlines():
                    if re.search(r'''['"/\\]processed(?!_rerun)''', ln) or 'site-data' in ln:
                        left.append(ln.strip()[:110])
        json.dump(d, open(dst, 'w', encoding='utf-8', newline='\n'), indent=1,
                  ensure_ascii=False)
        print('%-28s processed->rerun %d, ../processed->rerun %d, site-data->%s %d'
              % (nb, counts[0], counts[1], site_dir, counts[2]))
        for ln in left:
            print('      still mentions processed/site-data (check): %s' % ln)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--site-dir', required=True)
    a = ap.parse_args()
    if not os.path.isdir('notebooks') or not os.path.isfile('run_notebooks.ps1'):
        sys.exit('run this from the repo root')
    text, bom = fix_runner('run_notebooks.ps1')
    make_rerun_runner(text, bom, 'run_notebooks_rerun.ps1')
    make_rerun_notebooks(a.site_dir)


if __name__ == '__main__':
    main()
