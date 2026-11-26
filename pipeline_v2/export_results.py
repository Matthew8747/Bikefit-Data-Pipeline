"""Split the notebook re-run outputs into a public results folder and a private bundle.

Run from the repo root (standard library only):
    python pipeline_v2/export_results.py --src processed_rerun/export_20261126_1536 \
        --tag rerun_2026-11-26 --private-dir E:/bikefit_results_private_2026-11-26

PUBLIC  -> results/<tag>/  (tracked in git)
    stats/    group-level statistics tables only (no rider rows)
    figures/  charts, except the two single-rider charts
    MANIFEST.csv, README.md
PRIVATE -> --private-dir and <private-dir>.zip  (never committed)
    every output file, the executed notebooks and the pipeline logs.

Nothing in --src, processed_rerun/ or notebooks_rerun/ is changed, moved or deleted.
"""
import argparse
import csv
import glob
import hashlib
import os
import re
import shutil
import sys
import zipfile

csv.field_size_limit(10 ** 9)

STATS_PUBLIC = [
    'bootstrap_cis', 'cci_anova_results', 'crossmodal_spearman', 'effect_sizes_summary',
    'feature_importance_with_modality', 'gender_stats_summary', 'gender_stats_summary_full',
    'h1_prepost_overall', 'imu_stats', 'mixed_anova_results', 'normality_tests',
    'pressure_stats', 'rf_feature_importances', 'stats_corrected', 'strain_gauge_stats',
    'threeway_anova_results', 'tidal_flow_stats',
]
FIGURES_PRIVATE = {'mocap_angles_p01_s2_overview.png', 'pressure_maps_p01_s2.png'}
BAD_COL = re.compile(r'(participant|^pid$|rider_id|subject|username|^name$|dob|birth|email|^file$|test_date)', re.I)
BAD_VAL = re.compile(r'(participant[-_ ]?\d|@[a-z0-9-]+\.[a-z]{2,})', re.I)
PER_RIDE = re.compile(r'(mocap_(angles|cycles)_p.*\.csv|.*\.npy)$', re.I)
LOG_PAT = re.compile(r'_log|log\.csv$|log_\d', re.I)


def sha(p):
    h = hashlib.sha256()
    with open(p, 'rb') as f:
        for b in iter(lambda: f.read(1 << 20), b''):
            h.update(b)
    return h.hexdigest()


def csv_rows(p):
    with open(p, newline='', encoding='utf-8', errors='replace') as f:
        rd = csv.reader(f)
        hdr = next(rd, [])
        rows = list(rd)
    return hdr, rows


def copy(src, dst, manifest, root):
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    shutil.copy2(src, dst)
    a, b = sha(src), sha(dst)
    if a != b:
        sys.exit('HASH MISMATCH %s' % dst)
    n = ''
    if dst.endswith('.csv'):
        n = len(csv_rows(dst)[1])
    manifest.append((os.path.relpath(dst, root).replace('\\', '/'), os.path.getsize(dst), n, b, src.replace('\\', '/')))


def write_manifest(rows, path):
    with open(path, 'w', newline='', encoding='utf-8') as f:
        w = csv.writer(f)
        w.writerow(['file', 'bytes', 'rows', 'sha256', 'copied_from'])
        w.writerows(sorted(rows))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--src', required=True)
    ap.add_argument('--tag', required=True)
    ap.add_argument('--private-dir', required=True)
    ap.add_argument('--part', choices=['all', 'public', 'private'], default='all')
    a = ap.parse_args()

    src = a.src
    allfiles = sorted(glob.glob(os.path.join(src, '*')))
    print('source files in %s: %d' % (src, len(allfiles)))

    if a.part in ('all', 'public'):
        build_public(a, src)
    if a.part in ('all', 'private'):
        build_private(a, src, allfiles)


def build_public(a, src):
    pub = os.path.join('results', a.tag)
    if os.path.exists(pub):
        sys.exit('%s already exists; not overwriting' % pub)
    man = []
    for s in STATS_PUBLIC:  # check every table before copying anything
        p = os.path.join(src, s + '.csv')
        if not os.path.exists(p):
            sys.exit('missing public stats file %s' % p)
        hdr, rows = csv_rows(p)
        bad = [h for h in hdr if BAD_COL.search(h)]
        badv = sorted({c for r in rows for c in r if BAD_VAL.search(c)})[:5]
        if bad or badv:
            sys.exit('REFUSED %s: rider-level columns %s values %s' % (s, bad, badv))
    for s in STATS_PUBLIC:
        copy(os.path.join(src, s + '.csv'), os.path.join(pub, 'stats', s + '.csv'), man, pub)
    pngs = sorted(glob.glob(os.path.join(src, '*.png')))
    held = []
    for p in pngs:
        if os.path.basename(p) in FIGURES_PRIVATE:
            held.append(os.path.basename(p))
            continue
        copy(p, os.path.join(pub, 'figures', os.path.basename(p)), man, pub)
    write_manifest(man, os.path.join(pub, 'MANIFEST.csv'))
    n_stats = sum(1 for m in man if m[0].startswith('stats/'))
    n_figs = sum(1 for m in man if m[0].startswith('figures/'))
    print('PUBLIC  %s: %d stats tables, %d figures (held back as single-rider: %s)'
          % (pub, n_stats, n_figs, ', '.join(held)))



def build_private(a, src, allfiles):
    prv = a.private_dir
    if os.path.exists(prv):
        sys.exit('%s already exists; not overwriting' % prv)
    pman = []
    skipped = 0
    for p in allfiles:
        if PER_RIDE.match(os.path.basename(p)):
            skipped += 1  # per-ride mocap time series: stay on the lab PC
            continue
        if os.path.isfile(p):
            copy(p, os.path.join(prv, 'outputs', os.path.basename(p)), pman, prv)
    print('per-ride mocap files left out of the private bundle: %d' % skipped)
    exported = {os.path.basename(p) for p in allfiles}
    top = os.path.dirname(os.path.abspath(src))
    for p in sorted(glob.glob(os.path.join(top, '*'))):
        b = os.path.basename(p)
        if os.path.isfile(p) and b not in exported and not PER_RIDE.match(b):
            copy(p, os.path.join(prv, 'outputs_extra', b), pman, prv)
    for p in sorted(glob.glob('notebooks_rerun/*.ipynb')):
        copy(p, os.path.join(prv, 'notebooks_rerun_executed', os.path.basename(p)), pman, prv)
    for p in sorted(glob.glob('pipeline_v2/**/*', recursive=True)):
        if os.path.isfile(p) and LOG_PAT.search(os.path.basename(p)) and not p.endswith('.pyc'):
            copy(p, os.path.join(prv, p), pman, prv)
    write_manifest(pman, os.path.join(prv, 'MANIFEST.csv'))
    zp = prv.rstrip('/\\') + '.zip'
    with zipfile.ZipFile(zp, 'w', zipfile.ZIP_DEFLATED, compresslevel=6) as z:
        for d, _, fs in os.walk(prv):
            for f in fs:
                full = os.path.join(d, f)
                z.write(full, os.path.relpath(full, os.path.dirname(prv.rstrip('/\\'))))
    with zipfile.ZipFile(zp) as z:
        bad = z.testzip()
        nz = len(z.namelist())
    if bad:
        sys.exit('ZIP CHECK FAILED at %s' % bad)
    groups = {}
    for m in pman:
        g = m[0].split('/')[0]
        groups[g] = groups.get(g, 0) + 1
    print('PRIVATE %s: %d files %s' % (prv, len(pman), groups))
    print('ZIP     %s: %d entries, %.1f MB, testzip OK, sha256 %s'
          % (zp, nz, os.path.getsize(zp) / 1e6, sha(zp)[:16]))


if __name__ == '__main__':
    main()
