"""Compare a converted site JSON with an old v1 site JSON, packet by packet.

Used once, on a ride that exists in both forms (participant-15 session 3), to
show that the converter reproduces what the old notebooks were given.
Reads both files by streaming (ijson); either may be .gz. Read-only.

Usage:
  python compare_sitejson.py OLD.json[.gz] NEW.json
Prints: header fields that differ (values only for non-user fields),
packet counts per sensor_type in each file, the number of packets that differ
and the first 5 differences (sensor_type, index, differing keys).
"""
import gzip
import sys
from collections import Counter

import ijson


def opener(p):
    return gzip.open(p, 'rb') if p.endswith('.gz') else open(p, 'rb')


def header(p):
    out, user = {}, {}
    with opener(p) as f:
        for prefix, event, value in ijson.parse(f, use_float=True):
            if prefix.startswith('sensorData'):
                break
            if event in ('string', 'number', 'boolean', 'null'):
                if prefix.startswith('user.'):
                    user[prefix[5:]] = value
                else:
                    out[prefix] = value
    return out, user


def packets(p):
    with opener(p) as f:
        yield from ijson.items(f, 'sensorData.item.item', use_float=True)


def same(a, b):
    if isinstance(a, (int, float)) and isinstance(b, (int, float)) \
            and not isinstance(a, bool) and not isinstance(b, bool):
        return a == b
    if isinstance(a, dict) and isinstance(b, dict):
        return a.keys() == b.keys() and all(same(a[k], b[k]) for k in a)
    if isinstance(a, list) and isinstance(b, list):
        return len(a) == len(b) and all(same(x, y) for x, y in zip(a, b))
    return a == b


def main(old, new):
    ho, uo = header(old)
    hn, un = header(new)
    print('HEADER (outside user): keys only in old', sorted(set(ho) - set(hn)),
          '| only in new', sorted(set(hn) - set(ho)))
    for k in sorted(set(ho) & set(hn)):
        if not same(ho[k], hn[k]):
            print('   differs: %s old=%r new=%r' % (k, ho[k], hn[k]))
    print('USER: keys only in old', sorted(set(uo) - set(un)), '| only in new',
          sorted(set(un) - set(uo)))
    print('USER: shared keys that differ', sorted(k for k in set(uo) & set(un)
                                                 if not same(uo[k], un[k])))

    co, cn, ndiff, shown, n = Counter(), Counter(), 0, 0, 0
    po, pn = packets(old), packets(new)
    sentinel = object()
    while True:
        a, b = next(po, sentinel), next(pn, sentinel)
        if a is sentinel and b is sentinel:
            break
        if a is not sentinel:
            co[a.get('sensor_type')] += 1
        if b is not sentinel:
            cn[b.get('sensor_type')] += 1
        n += 1
        if a is sentinel or b is sentinel or not same(a, b):
            ndiff += 1
            if shown < 5:
                shown += 1
                if a is sentinel or b is sentinel:
                    print('   packet %d: one file ended early' % n)
                else:
                    keys = sorted(k for k in set(a) | set(b) if not same(a.get(k), b.get(k)))
                    print('   packet %d: type old=%s new=%s, differing keys %s'
                          % (n, a.get('sensor_type'), b.get('sensor_type'), keys))
    print('PACKETS per sensor_type  old:', dict(sorted(co.items())))
    print('PACKETS per sensor_type  new:', dict(sorted(cn.items())))
    print('PACKETS compared %d, differing %d' % (n, ndiff))
    print('RESULT:', 'IDENTICAL PACKETS' if ndiff == 0 and co == cn else 'DIFFERENCES FOUND')


if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2])
