"""Rebuild the old site-data JSON files from the labelled per-ride BSON files.

Why: notebooks/05_site_data.ipynb and loading.py read
site-data/participant-N-session-S.json. The new source of truth is
E:/bikefit_genericSensorData_split/labelled_v2/participant-N_session-S.bson
(raw MongoDB packets, one per document). This script writes the same layout
as the v1 export, so the notebooks can run unchanged on the new data:

  {<trial document fields>, "duration": "<s>s", "user": {<customer fields>},
   "sensorData": [[packets of one sensor_type], [next sensor_type], ...]}

  - one inner array per sensor_type, in ascending type order
  - within a type, packets sorted by (timestamp, _id). The v1 export was
    sorted this way; the BSON file keeps database storage order, which
    differs for a few packets (checked on participant-15 session 3: same
    packets, 106 of 134,464 in a different position before sorting)
  - ObjectId -> 24-character hex string, datetime -> ISO 8601 with 'Z'
  - json.dumps default separators (", " and ": "), as in the v1 files

Choices (all listed in the manifest for every file):
  - The rider comes from the file name (labels_v3), not from the trial's
    database link. This matters for P1 session 2, recorded under P27's account.
  - "user" is the customer record whose username is participant-N. Only
    non-identifying fields are kept; names and e-mail are dropped. If more
    than one record has that username (participant-48 in the 22/06/2026 dump),
    the one the trial links to (trial -> session -> customer) is used; if that
    does not pick exactly one, the ride fails. The choice is written to the
    manifest column trial_customer_link_differs.
  - "user.sex" is the sex in labels_v3.csv (P16 corrected to Female there).
    The database value is kept in the manifest as db_sex.
  - "duration" is copied from the trial record if it has one; otherwise it is
    (last - first) packet timestamp in seconds, ignoring timestamps of 0,
    which is how the v1 file's value is reproduced.
  - Timestamps of 0 are copied unchanged and counted.
  - NaN or infinite numbers cannot be written as JSON that ijson can read.
    They are written as null and counted. Nothing is filled or interpolated.

Read-only on all inputs. Writes only into --out (created if missing; an
existing output file is never overwritten unless --overwrite is given).

Usage (lab PC, from the repo root):
  .venv\\Scripts\\python pipeline_v2\\bson_to_sitejson\\bson_to_sitejson.py ^
      --split E:\\bikefit_genericSensorData_split ^
      --dump F:\\bikefit-db-backup\\bikefit-database ^
      --out E:\\bikefit_sitejson_v2 [--only participant-15_session-3]
"""
import argparse
import csv
import datetime as dt
import hashlib
import json
import math
import os
import re
import shutil
import sys
import time

import bson
from bson.codec_options import CodecOptions
from bson.objectid import ObjectId

CODEC = CodecOptions(document_class=dict, tz_aware=False)
USER_KEEP = ['_id', 'bikefitter', 'username', 'age', 'heightCM', 'weightKG', 'sex',
             'cyclingExp', 'torsoLengthCM', 'insideLegLengthCM', 'dateCreated', '__v']
NAME_RE = re.compile(r'^participant-(\d+)_session-(\d+)\.bson$')


def to_json_value(o):
    """json.dumps default= hook for BSON types."""
    if isinstance(o, ObjectId):
        return str(o)
    if isinstance(o, dt.datetime):
        if o.tzinfo is not None:
            o = o.astimezone(dt.timezone.utc).replace(tzinfo=None)
        return o.isoformat() + 'Z'
    raise TypeError('unhandled BSON type %s' % type(o).__name__)


def nan_to_none(x, counter):
    if isinstance(x, float) and not math.isfinite(x):
        counter[0] += 1
        return None
    if isinstance(x, dict):
        return {k: nan_to_none(v, counter) for k, v in x.items()}
    if isinstance(x, list):
        return [nan_to_none(v, counter) for v in x]
    return x


def dumps(obj, counter):
    try:
        return json.dumps(obj, default=to_json_value, allow_nan=False)
    except ValueError:
        return json.dumps(nan_to_none(obj, counter), default=to_json_value, allow_nan=False)


def load_collection(path):
    with open(path, 'rb') as f:
        return list(bson.decode_file_iter(f, CODEC))


def read_labels(path):
    with open(path, newline='', encoding='utf-8') as f:
        rows = list(csv.DictReader(f))
    sex = {}
    for r in rows:
        p = 'participant-%s' % r['participant'].strip()
        s = r['sex'].strip()
        if p in sex and sex[p] != s:
            sys.exit('labels_v3.csv gives two sexes for %s' % p)
        sex[p] = s
    return sex


def sha256(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for b in iter(lambda: f.read(1 << 22), b''):
            h.update(b)
    return h.hexdigest()


def convert_one(bson_path, out_dir, trials, customers, sessions, label_sex, overwrite):
    name = os.path.basename(bson_path)
    m = NAME_RE.match(name)
    rider, session = int(m.group(1)), int(m.group(2))
    username = 'participant-%d' % rider
    out_name = 'participant-%d-session-%d.json' % (rider, session)
    out_path = os.path.join(out_dir, out_name)
    rec = dict(rider=rider, session=session, bson_file=name,
               bson_bytes=os.path.getsize(bson_path), out_file=out_name, status='',
               problem='')
    if os.path.exists(out_path) and not overwrite:
        rec.update(status='skipped', problem='output exists')
        return rec

    t0 = time.time()
    tmp = os.path.join(out_dir, '_tmp_' + out_name[:-5])
    if os.path.exists(tmp):
        shutil.rmtree(tmp)
    os.makedirs(tmp)
    parts, counts, ts_zero, trial_ids = {}, {}, {}, set()
    index = {}   # sensor_type -> list of (timestamp, _id, start byte, length)
    ts_min, ts_max, nan_count, n_docs = None, None, [0], 0
    try:
        with open(bson_path, 'rb') as f:
            for doc in bson.decode_file_iter(f, CODEC):
                n_docs += 1
                st = doc.get('sensor_type')
                if not isinstance(st, int):
                    raise ValueError('document %d has sensor_type %r' % (n_docs, st))
                trial_ids.add(str(doc.get('trials')))
                ts = doc.get('timestamp')
                if ts == 0:
                    ts_zero[st] = ts_zero.get(st, 0) + 1
                elif isinstance(ts, (int, float)):
                    ts_min = ts if ts_min is None else min(ts_min, ts)
                    ts_max = ts if ts_max is None else max(ts_max, ts)
                fh = parts.get(st)
                if fh is None:
                    fh = parts[st] = open(os.path.join(tmp, 'type_%02d.part' % st), 'wb')
                    index[st] = []
                b = dumps(doc, nan_count).encode('utf-8')
                if not isinstance(ts, (int, float)):
                    raise ValueError('document %d has timestamp %r' % (n_docs, ts))
                index[st].append((ts, str(doc.get('_id')), fh.tell(), len(b)))
                fh.write(b)
                counts[st] = counts.get(st, 0) + 1
        for fh in parts.values():
            fh.close()

        if len(trial_ids) != 1:
            raise ValueError('expected one trial id in the file, found %s' % sorted(trial_ids))
        trial_id = trial_ids.pop()
        trial = trials.get(trial_id)
        if trial is None:
            raise ValueError('trial %s not in trials.bson' % trial_id)
        cust = [c for c in customers if c.get('username') == username]
        cust_note = ''
        if len(cust) > 1:
            sess = sessions.get(str(trial.get('sessionId')))
            linked = str(sess.get('customer')) if sess else None
            pick = [c for c in cust if str(c['_id']) == linked]
            if len(pick) != 1:
                raise ValueError('%d customer records with username %s and the trial links to '
                                 'none of them' % (len(cust), username))
            cust_note = ('%d customer records with username %s; used ...%s, the one the trial '
                         'links to' % (len(cust), username, linked[-6:]))
            cust = pick
        if len(cust) != 1:
            raise ValueError('%d customer records with username %s' % (len(cust), username))
        cust = cust[0]
        if username not in label_sex:
            raise ValueError('%s not in labels_v3.csv' % username)

        header = dict(trial)
        if 'duration' in header:
            duration_source = 'trial record'
        else:
            if ts_min is None:
                raise ValueError('no non-zero timestamps')
            header['duration'] = '%ss' % ((ts_max - ts_min) / 1000)
            duration_source = 'packet timestamps (non-zero)'
        user = {k: cust[k] for k in USER_KEEP if k in cust}
        dropped = sorted(k for k in cust if k not in USER_KEEP)
        user['sex'] = label_sex[username]
        header['user'] = user

        partial = out_path + '.partial'
        head = dumps(header, nan_count)
        assert head.endswith('}')
        n_moved = 0
        with open(partial, 'wb') as out:
            out.write((head[:-1] + ', "sensorData": [').encode('utf-8'))
            for i, st in enumerate(sorted(parts)):
                out.write(b'[' if i == 0 else b', [')
                idx = index[st]
                order = sorted(range(len(idx)), key=lambda k: (idx[k][0], idx[k][1]))
                n_moved += sum(1 for pos, k in enumerate(order) if pos != k)
                with open(os.path.join(tmp, 'type_%02d.part' % st), 'rb') as pf:
                    for j, k in enumerate(order):
                        if j:
                            out.write(b', ')
                        pf.seek(idx[k][2])
                        out.write(pf.read(idx[k][3]))
                out.write(b']')
            out.write(b']}')
        os.replace(partial, out_path)
        rec.update(
            status='ok', n_docs=n_docs, trial_id=trial_id, trial_name=trial.get('name'),
            customer_username=cust.get('username'), db_sex=cust.get('sex'),
            sex_used=label_sex[username],
            trial_customer_link_differs=cust_note,
            duration=header['duration'], duration_source=duration_source,
            packets_by_type=';'.join('%d:%d' % (k, counts[k]) for k in sorted(counts)),
            ts_zero_by_type=';'.join('%d:%d' % (k, ts_zero[k]) for k in sorted(ts_zero)),
            nan_written_as_null=nan_count[0], packets_reordered_by_sort=n_moved, user_fields_dropped=';'.join(dropped),
            out_bytes=os.path.getsize(out_path), out_sha256=sha256(out_path),
            seconds=round(time.time() - t0, 1))
    except Exception as e:  # recorded per file; the run continues
        for fh in parts.values():
            if not fh.closed:
                fh.close()
        rec.update(status='FAILED', problem='%s: %s' % (type(e).__name__, e))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return rec


FIELDS = ['rider', 'session', 'status', 'problem', 'bson_file', 'bson_bytes', 'n_docs',
          'trial_id', 'trial_name', 'customer_username', 'db_sex', 'sex_used',
          'trial_customer_link_differs', 'duration', 'duration_source', 'packets_by_type',
          'ts_zero_by_type', 'nan_written_as_null', 'packets_reordered_by_sort', 'user_fields_dropped', 'out_file',
          'out_bytes', 'out_sha256', 'seconds']


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--split', required=True)
    ap.add_argument('--dump', required=True)
    ap.add_argument('--out', required=True)
    ap.add_argument('--only', action='append', default=[],
                    help='participant-N_session-S (repeatable)')
    ap.add_argument('--overwrite', action='store_true')
    a = ap.parse_args()

    out = os.path.abspath(a.out)
    for src in (a.split, a.dump):
        if out.lower().startswith(os.path.abspath(src).lower()):
            sys.exit('refusing to write inside an input folder: %s' % src)
    os.makedirs(out, exist_ok=True)

    lab_dir = os.path.join(a.split, 'labelled_v2')
    files = sorted((f for f in os.listdir(lab_dir) if NAME_RE.match(f)),
                   key=lambda f: tuple(int(x) for x in NAME_RE.match(f).groups()))
    ignored = sorted(set(os.listdir(lab_dir)) - set(files))
    if a.only:
        want = {w + '.bson' for w in a.only}
        missing = want - set(files)
        if missing:
            sys.exit('not found in labelled_v2: %s' % sorted(missing))
        files = [f for f in files if f in want]
    print('labelled_v2 files to convert: %d; other names ignored: %s' % (len(files), ignored))

    trials = {str(t['_id']): t for t in load_collection(os.path.join(a.dump, 'trials.bson'))}
    customers = load_collection(os.path.join(a.dump, 'customers.bson'))
    sessions = {str(s['_id']): s for s in load_collection(os.path.join(a.dump, 'sessions.bson'))}
    cust_by_id = {str(c['_id']): c for c in customers}
    label_sex = read_labels(os.path.join(a.split, 'labels_v3.csv'))
    print('trials %d, customers %d, sessions %d, riders in labels_v3 %d'
          % (len(trials), len(customers), len(sessions), len(label_sex)))

    manifest = os.path.join(out, 'conversion_manifest.csv')
    new = not os.path.exists(manifest)
    if not new:
        with open(manifest, newline='', encoding='utf-8') as mf:
            if next(csv.reader(mf), None) != FIELDS:
                sys.exit('existing %s has different columns; use a new --out folder' % manifest)
    with open(manifest, 'a', newline='', encoding='utf-8') as mf:
        w = csv.DictWriter(mf, FIELDS)
        if new:
            w.writeheader()
        for i, f in enumerate(files, 1):
            rec = convert_one(os.path.join(lab_dir, f), out, trials, customers, sessions,
                              label_sex, a.overwrite)
            if rec['status'] == 'ok':
                s = sessions.get(str(trials[rec['trial_id']].get('sessionId')))
                linked = cust_by_id.get(str(s.get('customer'))) if s else None
                linked_user = (linked or {}).get('username')
                if linked_user != rec['customer_username']:
                    rec['trial_customer_link_differs'] = 'database links trial to %s' % linked_user
            rec['run_at'] = dt.datetime.now().isoformat(timespec='seconds')
            w.writerow({k: rec.get(k, '') for k in FIELDS})
            mf.flush()
            print('[%2d/%d] %-30s %-7s %s %s' % (i, len(files), f, rec['status'],
                                                rec.get('seconds', ''), rec['problem']),
                  flush=True)
    print('manifest:', manifest)


if __name__ == '__main__':
    main()
