#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
check_enumeration.py -- compare the initial configurations of the stored
strategy trees with a brute-force enumeration.

A configuration that is not enumerated has no strategy tree, so the
enumeration of the initial configurations is part of what the impossibility
results rest on.  The search programs enumerate by growing a configuration
one point (or one pairbot) at a time.  This program uses a different method
and shares no code with them: it lists ALL placements inside a region that
is large enough, keeps the connected ones, and reduces them to one
representative per isometry class with its own canonical form.  It then
checks that the stored trees are for exactly these classes, one tree each.

  n LCM robots (n <= 6):  results_n<n>/k*_*.json
  m pairbots (m <= 2):    run_pb1_fsync.json, run_pb2_fsync.json,
                          run_pb2_ssync.json

  python check_enumeration.py [directory of the result files]

Exit status 0 if and only if every comparison succeeds.  A few seconds.
"""
import glob
import itertools
import json
import os
import sys
import time

# axial coordinates on the triangular grid; the six neighbours of a point
NEIGHBOURS = ((1, 0), (0, 1), (-1, 1), (-1, 0), (0, -1), (1, -1))


def rot(p):
    """rotation by 60 degrees about the origin"""
    return (-p[1], p[0] + p[1])


def ref(p):
    """a reflection that fixes the origin"""
    return (p[1], p[0])


def isometries():
    """the twelve isometries of the grid that fix the origin"""
    out = []
    for flip in (False, True):
        for turns in range(6):
            def f(p, flip=flip, turns=turns):
                if flip:
                    p = ref(p)
                for _ in range(turns):
                    p = rot(p)
                return p
            out.append(f)
    return out


ISO = isometries()


def dist(p):
    """distance from the origin in steps of the grid"""
    return max(abs(p[0]), abs(p[1]), abs(p[0] + p[1]))


def is_connected(points):
    points = set(points)
    start = next(iter(points))
    seen = {start}
    stack = [start]
    while stack:
        x, y = stack.pop()
        for dx, dy in NEIGHBOURS:
            q = (x + dx, y + dy)
            if q in points and q not in seen:
                seen.add(q)
                stack.append(q)
    return len(seen) == len(points)


# ----------------------------------------------------------------------
# LCM robots: a configuration is a multiset of points
# ----------------------------------------------------------------------
def canon_multiset(ms):
    best = None
    for f in ISO:
        t = sorted(f(p) for p in ms)
        x0, y0 = t[0]
        t = tuple((x - x0, y - y0) for x, y in t)
        if best is None or t < best:
            best = t
    return best


def compositions(n, k):
    """all ways to write n as an ordered sum of k positive integers"""
    if k == 1:
        yield (n,)
        return
    for first in range(1, n - k + 2):
        for rest in compositions(n - first, k - 1):
            yield (first,) + rest


def brute_lcm(n):
    """Classes of connected configurations of n robots.  Up to translation
    the smallest occupied point (in the order of tuples) is the origin; the
    other occupied points are larger and at distance at most k - 1."""
    classes = set()
    for k in range(1, n + 1):
        region = [(x, y) for x in range(0, k) for y in range(-(k - 1), k)
                  if (x, y) > (0, 0) and dist((x, y)) <= k - 1]
        for others in itertools.combinations(region, k - 1):
            pts = ((0, 0),) + others
            if not is_connected(pts):
                continue
            for comp in compositions(n, k):
                ms = []
                for p, c in zip(pts, comp):
                    ms.extend([p] * c)
                classes.add(canon_multiset(ms))
    return classes


# ----------------------------------------------------------------------
# pairbots: a configuration is a multiset of pairs of points
# ----------------------------------------------------------------------
def canon_pairs(ps):
    best = None
    for f in ISO:
        t = sorted(tuple(sorted((f(a), f(b)))) for a, b in ps)
        x0, y0 = t[0][0]
        t = tuple(tuple((x - x0, y - y0) for x, y in pr) for pr in t)
        if best is None or t < best:
            best = t
    return best


def brute_pairbots(m):
    """Classes of connected configurations of m pairbots.  Up to translation
    one pairbot has a robot at the origin; every occupied point is then at
    distance at most 2m - 1 from the origin."""
    radius = 2 * m - 1
    ball = [(x, y) for x in range(-radius, radius + 1) for y in range(-radius, radius + 1)
            if dist((x, y)) <= radius]
    inside = set(ball)
    pairs = set()
    for p in ball:
        pairs.add((p, p))                                   # short pairbot
        for dx, dy in NEIGHBOURS:                           # long pairbot
            q = (p[0] + dx, p[1] + dy)
            if q in inside:
                pairs.add(tuple(sorted((p, q))))
    pairs = sorted(pairs)
    first = [pr for pr in pairs if (0, 0) in pr]
    classes = set()
    for pr0 in first:
        for rest in itertools.combinations_with_replacement(pairs, m - 1):
            ps = (pr0,) + rest
            if is_connected({a for pr in ps for a in pr}):
                classes.add(canon_pairs(ps))
    return classes


# ----------------------------------------------------------------------
def compare(label, brute, stored):
    """stored: list of canonical forms, one per stored tree"""
    ok = len(stored) == len(set(stored)) and set(stored) == brute
    print(f"{label}: brute force {len(brute)} classes, stored trees {len(stored)}, "
          f"not stored {len(brute - set(stored))}, stored but not connected {len(set(stored) - brute)}, "
          f"stored twice {len(stored) - len(set(stored))}: {'ok' if ok else 'MISMATCH'}")
    return ok


def main():
    here = sys.argv[1] if len(sys.argv) > 1 else os.path.dirname(os.path.abspath(__file__))
    t0 = time.time()
    good = True
    for n in range(1, 7):
        stored = []
        for path in sorted(glob.glob(os.path.join(here, f'results_n{n}', 'k*_*.json'))):
            with open(path, encoding='utf-8') as f:
                for r in json.load(f)['results']:
                    if r.get('cert') is not None:
                        stored.append(canon_multiset([tuple(p) for p in r['config']]))
        good &= compare(f"LCM robots n={n}", brute_lcm(n), stored)
    for name, m in (('run_pb1_fsync', 1), ('run_pb2_fsync', 2), ('run_pb2_ssync', 2)):
        with open(os.path.join(here, name + '.json'), encoding='utf-8') as f:
            data = json.load(f)
        stored = [canon_pairs([(tuple(a), tuple(b)) for a, b in r['config']])
                  for r in data['results'] if r.get('cert') is not None]
        good &= compare(f"pairbots m={m} ({name})", brute_pairbots(m), stored)
    print(('ENUMERATION CONFIRMED' if good else 'ENUMERATION MISMATCH') + f" ({time.time() - t0:.0f} s)")
    return 0 if good else 1


if __name__ == '__main__':
    sys.exit(main())
