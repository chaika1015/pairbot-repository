#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
run_split.py -- parallelize the game search WITHIN one hard initial
configuration by splitting on the designer's choices for the canonical
views of the initial configuration.

Every combination of rules for the views that occur in the initial
configuration is one job (the designer commits to these rules first; any
strategy of the scheduler must learn them anyway).  Each job runs the
ordinary search from the initial configuration with the partial table
fixed, in its own worker process, and writes its own result file, so the
run is resumable.  When all jobs have a tree, the trees are assembled
into one strategy tree (nested designer nodes for the initial views),
verified by the checker, and written in the format of run_parallel.py.

  python run_split.py --n 6 --k 5 --idx 37 --workers 24 --outdir split_n6_k5_037
  python run_split.py ... --shard 0/2     # only every 2nd job (several machines)
"""
import os
import sys
import json
import time
import argparse
import itertools
import multiprocessing as mp

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import marching_game as mg   # noqa: E402

_search = None


def _init(n, maxdepth):
    global _search
    _search = mg.Search(n, maxdepth, False)


def _work(task):
    jid, cfg0, T0items = task
    T0 = {tuple(V): (a if a == mg.STAY else int(a)) for V, a in T0items}
    S = _search
    S.nodes = 0
    S.memo_hits = 0
    S.fail_hits = 0
    t1 = time.time()
    depth, cert = S.run(tuple(tuple(p) for p in cfg0), T0)
    dt = time.time() - t1
    rec = {'job': jid, 'T0': T0items, 'search_nodes': S.nodes, 'time': dt, 'pid': os.getpid()}
    if cert is None:
        rec['cert'] = None
    else:
        rec['depth'] = depth
        rec['cert_nodes'] = mg.cert_size(cert)
        rec['cert'] = mg.jsonable(cert)
    return rec


def assemble(views, jobs, idx, T0):
    """Nested designer nodes over `views` (in order) with the job trees as
    leaves; jobs: dict from tuple of choices -> tree."""
    if idx == len(views):
        return jobs[tuple(T0)]
    V = views[idx]
    node = {'and': list(V), 'branches': {}}
    for ch in mg.choices(V):
        node['branches'][str(ch)] = assemble(views, jobs, idx + 1, T0 + [ch])
    return node


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--n', type=int, required=True)
    ap.add_argument('--k', type=int, required=True)
    ap.add_argument('--idx', type=int, required=True)
    ap.add_argument('--workers', type=int, default=max(1, mp.cpu_count() - 1))
    ap.add_argument('--maxdepth', type=int, default=10)
    ap.add_argument('--outdir', type=str, default=None)
    ap.add_argument('--shard', type=str, default=None, help='i/N: only jobs with number %% N == i')
    args = ap.parse_args()
    n, k, idx = args.n, args.k, args.idx
    outdir = args.outdir or f"split_n{n}_k{k}_{idx:03d}"
    os.makedirs(outdir, exist_ok=True)
    shard_i, shard_n = (0, 1) if not args.shard else tuple(int(x) for x in args.shard.split('/'))

    classes = mg.initial_classes(n)
    ms = classes[k][idx]
    cfg0 = tuple(ms)
    cnt = mg.counts_of(cfg0)
    views = sorted({mg.canon_view(*mg.view_of(cnt, p))[0] for p in cnt})
    choice_lists = [mg.choices(V) for V in views]
    combos = list(itertools.product(*choice_lists))
    print(f"n={n} k={k} #{idx} {ms}: {len(views)} distinct initial views, "
          f"{' x '.join(str(len(c)) for c in choice_lists)} = {len(combos)} jobs, {args.workers} workers")

    def job_path(j):
        return os.path.join(outdir, f"job_{j:05d}.json")

    done = {}
    for j in range(len(combos)):
        p = job_path(j)
        if os.path.exists(p):
            try:
                rec = json.load(open(p, encoding='utf-8'))
                if rec.get('cert') is not None:      # unresolved jobs are retried
                    done[j] = rec
            except Exception:
                pass
    tasks = [(j, [list(p) for p in cfg0], [[list(V), a] for V, a in zip(views, combos[j])])
             for j in range(len(combos)) if j not in done and j % shard_n == shard_i]
    print(f"{len(done)} jobs already done, {len(tasks)} to do")
    log = open(os.path.join(outdir, 'progress.log'), 'a', encoding='utf-8')

    def out(line):
        print(line, flush=True)
        log.write(line + '\n')
        log.flush()

    t0 = time.time()
    if tasks:
        out(f"=== start {time.strftime('%Y-%m-%d %H:%M:%S')} n={n} k={k} idx={idx} "
            f"jobs={len(tasks)} workers={args.workers} maxdepth={args.maxdepth}")
        # hardest jobs are usually those where every initial rule is a move toward the others;
        # no reliable ordering is known, so keep the natural order
        with mp.Pool(args.workers, initializer=_init, initargs=(n, args.maxdepth)) as pool:
            cnt_done = 0
            for rec in pool.imap_unordered(_work, tasks):
                cnt_done += 1
                j = rec['job']
                tmp = job_path(j) + '.tmp'
                with open(tmp, 'w', encoding='utf-8') as f:
                    json.dump(rec, f)
                os.replace(tmp, job_path(j))
                done[j] = rec
                status = ('UNRESOLVED' if rec.get('cert') is None else
                          f"depth {rec['depth']}, cert {rec['cert_nodes']}")
                out(f"[{cnt_done}/{len(tasks)}] job {j} {[a for _, a in rec['T0']]}: {status}, "
                    f"{rec['search_nodes']} nodes, {rec['time']:.1f}s (elapsed {time.time() - t0:.0f}s)")
        out(f"=== finished {time.strftime('%Y-%m-%d %H:%M:%S')}")

    if len(done) < len(combos):
        print(f"{len(combos) - len(done)} jobs still missing; not assembling")
        return 1
    unresolved = [j for j, r in done.items() if r.get('cert') is None]
    if unresolved:
        print(f"UNRESOLVED jobs: {unresolved[:20]}{' ...' if len(unresolved) > 20 else ''}; not assembling")
        return 1
    jobs = {tuple(combos[j]): done[j]['cert'] for j in range(len(combos))}
    tree = assemble(views, jobs, 0, [])
    st = mg.check_certificate(n, cfg0, tree)
    total_nodes = sum(r['search_nodes'] for r in done.values())
    total_time = sum(r['time'] for r in done.values())
    rec = {'k': k, 'idx': idx, 'config': [list(p) for p in ms],
           'depth': max(r['depth'] for r in done.values()),
           'leaves': dict(st['leaves']), 'cert_nodes': mg.cert_size(tree),
           'search_nodes': total_nodes, 'time': total_time, 'jobs': len(combos),
           'split': True, 'cert': tree}
    outp = os.path.join(outdir, f"k{k}_{idx:03d}.json")
    with open(outp, 'w', encoding='utf-8') as f:
        json.dump({'n': n, 'maxdepth': args.maxdepth, 'results': [rec]}, f)
    print(f"assembled and verified: depth {rec['depth']}, cert {rec['cert_nodes']} nodes, "
          f"leaves {rec['leaves']}, {total_nodes} search nodes, {total_time/3600:.2f} CPU hours; "
          f"written to {outp} (copy it into the results directory)")
    return 0


if __name__ == '__main__':
    mp.freeze_support()
    sys.exit(main())
