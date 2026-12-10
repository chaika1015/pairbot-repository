#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
run_parallel.py -- work-queue driver for marching_game.py on a multi-core PC.

  python run_parallel.py --n 6 --workers 24 --outdir results_n6

* Every connected initial configuration class of n robots is one task.
  Tasks are handed to a pool of worker processes as they become free
  (dynamic load balancing), hardest classes (largest k) first.
* The result of each class is written to its own file
  <outdir>/k<k>_<idx>.json as soon as it is available, so the run can be
  killed and restarted at any time: classes whose file already contains a
  verified certificate are skipped.
* Every certificate is re-verified by the checker before it is written.
* Progress is printed to stdout and appended to <outdir>/progress.log.
* Existing result files of marching_game.py (e.g. run_n6_s2.json) can be
  imported with --import so that their classes are skipped:
      python run_parallel.py --n 6 --outdir results_n6 --import "run_n6_s*.json"

Summarize with:  python summarize.py "results_n6/*.json"
"""
import os
import sys
import glob
import json
import time
import argparse
import multiprocessing as mp

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import marching_game as mg   # noqa: E402

_search = None


def _init(n, maxdepth, use_fail_memo):
    global _search
    _search = mg.Search(n, maxdepth, False)
    _search.use_fail_memo = use_fail_memo


def _work(task):
    k, idx, ms = task
    S = _search
    S.nodes = 0
    S.memo_hits = 0
    S.fail_hits = 0
    cfg0 = tuple(tuple(p) for p in ms)
    t1 = time.time()
    depth, cert = S.run(cfg0)
    dt = time.time() - t1
    rec = {'k': k, 'idx': idx, 'config': [list(p) for p in ms],
           'search_nodes': S.nodes, 'memo_hits': S.memo_hits,
           'fail_hits': S.fail_hits, 'time': dt, 'pid': os.getpid()}
    if cert is None:
        rec['result'] = None
        return rec
    st = mg.check_certificate(S.n, cfg0, cert)
    rec.update({'depth': depth, 'leaves': dict(st['leaves']),
                'cert_nodes': mg.cert_size(cert), 'cert': mg.jsonable(cert)})
    return rec


def result_path(outdir, k, idx):
    return os.path.join(outdir, f"k{k}_{idx:03d}.json")


def load_resolved(outdir, classes):
    resolved = set()
    for k, lst in classes.items():
        for idx in range(len(lst)):
            p = result_path(outdir, k, idx)
            if os.path.exists(p):
                try:
                    d = json.load(open(p, encoding='utf-8'))
                    r = d['results'][0]
                    if r.get('cert'):
                        resolved.add((k, idx))
                except Exception:
                    pass
    return resolved


def write_result(outdir, n, maxdepth, rec):
    d = {'n': n, 'maxdepth': maxdepth, 'results': [rec]}
    p = result_path(outdir, rec['k'], rec['idx'])
    tmp = p + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(d, f)
    os.replace(tmp, p)


def import_files(pattern, outdir, n, classes):
    cnt = 0
    for f in glob.glob(pattern):
        d = json.load(open(f, encoding='utf-8'))
        if d.get('n') != n:
            continue
        for r in d['results']:
            if not r.get('cert'):
                continue
            k, idx = r['k'], r['idx']
            if os.path.exists(result_path(outdir, k, idx)):
                continue
            cfg0 = tuple(tuple(p) for p in r['config'])
            if cfg0 != tuple(classes[k][idx]):
                print(f"  skip {f} k={k} #{idx}: configuration does not match")
                continue
            mg.check_certificate(n, cfg0, r['cert'])     # re-verify before import
            write_result(outdir, n, d.get('maxdepth', 0), r)
            cnt += 1
    print(f"imported {cnt} verified certificates from {pattern}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--n', type=int, default=6)
    ap.add_argument('--workers', type=int, default=max(1, mp.cpu_count() - 1))
    ap.add_argument('--maxdepth', type=int, default=10)
    ap.add_argument('--outdir', type=str, default=None)
    ap.add_argument('--import', dest='imp', type=str, default=None,
                    help='glob of marching_game.py result files to import')
    ap.add_argument('--no-fail-memo', action='store_true')
    ap.add_argument('--k', type=int, default=None, help='only k-point configurations')
    args = ap.parse_args()
    n = args.n
    outdir = args.outdir or f"results_n{n}"
    os.makedirs(outdir, exist_ok=True)

    classes = mg.initial_classes(n)
    total = sum(len(v) for v in classes.values())
    print(f"n = {n}: {total} connected configuration classes "
          + "  ".join(f"k={k}:{len(v)}" for k, v in classes.items()))
    if args.imp:
        import_files(args.imp, outdir, n, classes)
    resolved = load_resolved(outdir, classes)
    tasks = [(k, idx, ms) for k, lst in classes.items() for idx, ms in enumerate(lst)
             if (k, idx) not in resolved and (args.k is None or k == args.k)]
    tasks.sort(key=lambda t: (-t[0], t[1]))        # hardest (largest k) first
    print(f"{len(resolved)} already resolved, {len(tasks)} to do, {args.workers} workers")
    if not tasks:
        return 0

    log = open(os.path.join(outdir, 'progress.log'), 'a', encoding='utf-8')

    def out(line):
        print(line, flush=True)
        log.write(line + '\n')
        log.flush()

    out(f"=== start {time.strftime('%Y-%m-%d %H:%M:%S')} n={n} maxdepth={args.maxdepth} "
        f"workers={args.workers} fail_memo={not args.no_fail_memo}")
    t0 = time.time()
    done = 0
    unresolved = 0
    with mp.Pool(args.workers, initializer=_init,
                 initargs=(n, args.maxdepth, not args.no_fail_memo)) as pool:
        for rec in pool.imap_unordered(_work, tasks):
            done += 1
            write_result(outdir, n, args.maxdepth, rec)
            if rec.get('cert') is None:
                unresolved += 1
                out(f"[{done}/{len(tasks)}] k={rec['k']} #{rec['idx']:3d} {rec['config']}: "
                    f"UNRESOLVED (depth<={args.maxdepth}) {rec['search_nodes']} nodes "
                    f"{rec['time']:.0f}s")
            else:
                out(f"[{done}/{len(tasks)}] k={rec['k']} #{rec['idx']:3d} {rec['config']}: "
                    f"depth {rec['depth']}, cert {rec['cert_nodes']}, leaves {rec['leaves']}, "
                    f"{rec['search_nodes']} nodes, {rec['time']:.1f}s "
                    f"(elapsed {time.time() - t0:.0f}s)")
    out(f"=== finished {time.strftime('%Y-%m-%d %H:%M:%S')}: {done} classes in "
        f"{time.time() - t0:.0f}s, {unresolved} unresolved")
    log.close()
    return 0 if unresolved == 0 else 1


if __name__ == '__main__':
    mp.freeze_support()
    sys.exit(main())
