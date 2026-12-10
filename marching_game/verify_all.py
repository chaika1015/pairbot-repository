#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
verify_all.py -- re-validate every stored strategy tree with the checker.

For n = 1..6 (LCM-robots) the result directories results_n<n> must
contain exactly one verified tree for every connected initial
configuration of the enumeration; for m = 1, 2 pairbots the files
run_pb*.json are checked with the scheduler model they were computed
for (under FSYNC every round must activate all pairbots).

  python verify_all.py [--workers 16]

Exit status 0 iff everything is complete and accepted.
"""
import os
import sys
import glob
import json
import time
import argparse
import multiprocessing as mp

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import marching_game as mg      # noqa: E402
import pairbot_game as pg       # noqa: E402


def tup(x):
    return tuple(tup(y) for y in x) if isinstance(x, list) else x


def check_lcm(task):
    n, path = task
    d = json.load(open(path, encoding='utf-8'))
    out = []
    for r in d['results']:
        cfg0 = tup(r['config'])
        try:
            st = mg.check_certificate(n, cfg0, r['cert'])
            ok = dict(st['leaves']) == {k: v for k, v in r['leaves'].items()}
            out.append((r['k'], r['idx'], cfg0, 'ok' if ok else 'leaf counts differ', mg.cert_size(r['cert'])))
        except Exception as e:      # CheckError or malformed tree
            out.append((r['k'], r['idx'], cfg0, 'REJECTED: %s' % e, 0))
    return n, out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--workers', type=int, default=max(1, mp.cpu_count() - 2))
    args = ap.parse_args()
    bad = 0
    t0 = time.time()

    tasks = []
    for n in range(1, 7):
        for f in sorted(glob.glob(os.path.join(HERE, f'results_n{n}', 'k*_*.json'))):
            tasks.append((n, f))
    tasks.sort(key=lambda t: -os.path.getsize(t[1]))
    res = {n: [] for n in range(1, 7)}
    with mp.Pool(args.workers) as pool:
        for n, out in pool.imap_unordered(check_lcm, tasks):
            res[n].extend(out)
    for n in range(1, 7):
        classes = mg.initial_classes(n)
        ks = sorted(classes.keys()) if isinstance(classes, dict) else [k for k in range(len(classes)) if classes[k]]
        want = {(k, i): tuple(classes[k][i]) for k in ks for i in range(len(classes[k]))}
        got = {(k, i): cfg for k, i, cfg, _, _ in res[n]}
        missing = sorted(set(want) - set(got))
        wrongcfg = [key for key in got if key in want and tuple(sorted(got[key])) != tuple(sorted(want[key]))]
        rejected = [(k, i, s) for k, i, _, s, _ in res[n] if s != 'ok']
        nodes = sum(sz for _, _, _, _, sz in res[n])
        print(f"LCM n={n}: {len(want)} configurations, {len(got)} trees, {nodes} tree nodes, "
              f"missing {len(missing)}, wrong configuration {len(wrongcfg)}, not accepted {len(rejected)}")
        for x in (missing[:5] + wrongcfg[:5] + rejected[:5]):
            print("   ", x)
        bad += len(missing) + len(wrongcfg) + len(rejected) + (len(got) != len(res[n]))

    for name in ('run_pb1_fsync', 'run_pb2_fsync', 'run_pb2_ssync'):
        p = os.path.join(HERE, name + '.json')
        if not os.path.exists(p):
            print(f"pairbots {name}: file missing")
            bad += 1
            continue
        d = json.load(open(p, encoding='utf-8'))
        m, sched = d['m'], d['sched']
        classes = pg.initial_classes(m)
        rejected = []
        seen = set()
        for r in d['results']:
            ps = tup(r['config'])
            seen.add(pg.class_key(ps))
            try:
                pg.check_certificate(m, pg.cfg_from_pairs(ps), r['cert'], sched)
            except Exception as e:
                rejected.append((r['idx'], str(e)))
        want = {pg.class_key(tup(list(c))) for c in classes}
        print(f"pairbots m={m} {sched}: {len(classes)} configurations, {len(d['results'])} trees, "
              f"classes covered {len(seen & want)}/{len(want)}, not accepted {len(rejected)}")
        for x in rejected[:5]:
            print("   ", x)
        bad += len(rejected) + (len(seen & want) != len(want))

    print(f"{'ALL ACCEPTED' if bad == 0 else 'PROBLEMS: %d' % bad} ({time.time() - t0:.0f} s)")
    return 0 if bad == 0 else 1


if __name__ == '__main__':
    mp.freeze_support()
    sys.exit(main())
