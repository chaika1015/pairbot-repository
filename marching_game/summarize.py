#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Merge and summarize result files of marching_game.py, run_parallel.py
and run_split.py.

  python summarize.py "results_n6/*.json"

Two numbers are printed for the depth.  "limit" is the field 'depth' of the
records: the limit of the iterative deepening at which the tree was found.
"depth" is computed from the tree: the largest number of steps (rounds in
which a robot moves) on a path from the root to a leaf.  A tree can be deeper
than its limit, because subtrees taken from the certificate cache are not
subject to the limit.
"""
import sys
import glob
import json
from collections import defaultdict


def tree_depth(tree):
    best = 0
    stack = [(tree, 0)]
    while stack:
        node, d = stack.pop()
        if 'leaf' in node:
            best = max(best, d)
        elif 'and' in node:
            stack.extend((sub, d) for sub in node['branches'].values())
        else:
            stack.append((node['next'], d if node['or'].get('noop') else d + 1))
    return best


def main():
    files = []
    for pat in sys.argv[1:]:
        files.extend(glob.glob(pat))
    results = []
    n = None
    for f in sorted(files):
        d = json.load(open(f, encoding='utf-8'))
        n = d['n']
        results.extend(d['results'])
    results.sort(key=lambda r: (r['k'], r['idx']))
    # resolved, unresolved, time, max limit, max cert, max depth
    perk = defaultdict(lambda: [0, 0, 0.0, 0, 0, 0])
    leaves = defaultdict(int)
    unresolved = []
    for r in results:
        s = perk[r['k']]
        s[2] += r.get('time', 0.0)
        if r.get('cert') is None:
            s[1] += 1
            unresolved.append(r)
            continue
        r['tree_depth'] = tree_depth(r['cert'])
        s[0] += 1
        s[3] = max(s[3], r['depth'])
        s[4] = max(s[4], r['cert_nodes'])
        s[5] = max(s[5], r['tree_depth'])
        for kind, c in r['leaves'].items():
            leaves[kind] += c
    print(f"n = {n}: {len(results)} configuration classes in {len(files)} file(s)")
    print(f"{'k':>3} {'resolved':>9} {'unresolved':>11} {'time[s]':>9} {'max limit':>10} "
          f"{'max depth':>10} {'max cert':>9}")
    tot = [0, 0, 0.0]
    for k in sorted(perk):
        s = perk[k]
        tot[0] += s[0]
        tot[1] += s[1]
        tot[2] += s[2]
        print(f"{k:>3} {s[0]:>9} {s[1]:>11} {s[2]:>9.0f} {s[3]:>10} {s[5]:>10} {s[4]:>9}")
    print(f"{'all':>3} {tot[0]:>9} {tot[1]:>11} {tot[2]:>9.0f}")
    print("leaf types:", dict(sorted(leaves.items())))
    if unresolved:
        print("UNRESOLVED:")
        for r in unresolved:
            print("  k=%d #%d %s" % (r['k'], r['idx'], r['config']))
    slow = sorted((r for r in results if r.get('cert')), key=lambda r: -r.get('time', 0))[:5]
    print("slowest:")
    for r in slow:
        print("  k=%d #%d %s: %.0fs, limit %d, depth %d, cert %d, nodes %d" %
              (r['k'], r['idx'], r['config'], r.get('time', 0), r['depth'], r['tree_depth'],
               r['cert_nodes'], r['search_nodes']))
    # classes of the enumeration that have no result file yet (same numbering
    # as run_parallel.py / run_split.py)
    if n is not None:
        try:
            import marching_game as mg
            classes = mg.initial_classes(n)
            ks = sorted(classes.keys()) if isinstance(classes, dict) else \
                [k for k in range(len(classes)) if classes[k]]
            have = {(r['k'], r['idx']) for r in results}
            total = sum(len(classes[k]) for k in ks)
            missing = [(k, i) for k in ks for i in range(len(classes[k])) if (k, i) not in have]
            if missing:
                print("MISSING (%d of %d classes):" % (len(missing), total),
                      ' '.join("k=%d#%d" % (k, i) for k, i in missing[:60]),
                      '...' if len(missing) > 60 else '')
            else:
                print("complete: all %d classes have a result" % total)
        except Exception as e:  # pragma: no cover
            print("could not enumerate the classes:", e)


if __name__ == '__main__':
    main()
