"""Diagnose packet-order differences between an old and a converted site JSON.
For each sensor type: are the packet sets identical (by _id and full content)?
Which ordering rule reproduces the old order: file order, sort by timestamp
(stable), sort by _id, or sort by (timestamp, _id)?  Read-only.
Usage: python order_check.py OLD.json[.gz] NEW.json [types, e.g. 2,5]
"""
import gzip, sys, json
from collections import defaultdict
import ijson

WANT = set(int(x) for x in sys.argv[3].split(',')) if len(sys.argv) > 3 else None

def load(p):
    f = gzip.open(p, 'rb') if p.endswith('.gz') else open(p, 'rb')
    d = defaultdict(list)
    with f:
        for pk in ijson.items(f, 'sensorData.item.item', use_float=True):
            if WANT is None or pk.get('sensor_type') in WANT:
                d[pk.get('sensor_type')].append(pk)
    return d

old, new = load(sys.argv[1]), load(sys.argv[2])
key = lambda p: json.dumps(p, sort_keys=True)
for st in sorted(set(old) | set(new)):
    o, n = old.get(st, []), new.get(st, [])
    oid, nid = [p['_id'] for p in o], [p['_id'] for p in n]
    same_set = sorted(map(key, o)) == sorted(map(key, n))
    rules = {
        'file order': n,
        'timestamp (stable)': sorted(n, key=lambda p: p['timestamp']),
        '_id': sorted(n, key=lambda p: p['_id']),
        '(timestamp,_id)': sorted(n, key=lambda p: (p['timestamp'], p['_id'])),
        'packet_number': sorted(n, key=lambda p: p.get('packet_number', -1)),
    }
    match = [r for r, seq in rules.items() if [p['_id'] for p in seq] == oid]
    nmis = sum(a != b for a, b in zip(oid, nid))
    old_sorted_ts = all(o[i]['timestamp'] <= o[i+1]['timestamp'] for i in range(len(o)-1))
    print('type %2s: n old %6d new %6d | same packets (content) %s | positions differing %4d | '
          'old is timestamp-sorted %s | rules reproducing old order: %s'
          % (st, len(o), len(n), same_set, nmis, old_sorted_ts, match or 'NONE'))
