#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
check_pairbot_marching.py -- mechanical check of the perpetual marching
algorithm for three pairbots (Algorithm 1 of the paper).

Rules are written exactly as in the pseudocode: labels l_0..l_6, where
l_1..l_6 enumerate the six neighbours in cyclic order; a rule applies to a
robot if SOME local frame (12 isometries) makes its view satisfy the
condition ("rotatable and reflectable"), and the action is taken in that
frame.  The script reports, for every configuration of the execution,
which robots are enabled, whether their destination is unique, and whether
exactly one pairbot is enabled (which makes the execution forced under any
scheduler, including ASYNC).

  python check_pairbot_marching.py --fixed    # Algorithm 1 of the article
  python check_pairbot_marching.py            # the rules as printed in the preprint
                                              # arXiv:2009.14426v2, in which Rules 4
                                              # and 7 are misprinted (the check fails)
"""
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from marching_game import DIRS, GROUP, PERM, mapply, nbr, connected, counts_of  # noqa: E402

STAY = 0

# Rule = (buddy_label, {label: count}, action_label)
RULES_ARXIV = [
    (0, {2: 0, 3: 0, 4: 0, 5: 0, 6: 0, 1: 1}, 1),                  # Rule 1
    (0, {1: 0, 2: 0, 3: 0, 4: 0, 5: 2, 6: 1}, 1),                  # Rule 2
    (1, {2: 0, 3: 0, 4: 0, 0: 1, 1: 1, 6: 1, 5: 2}, 1),            # Rule 3
    (0, {2: 0, 3: 0, 5: 0, 6: 0, 1: 2, 4: 1}, 1),                  # Rule 4 (as printed)
    (1, {2: 0, 3: 0, 4: 0, 5: 0, 6: 0, 0: 1, 1: 1}, 1),            # Rule 5
    (0, {1: 0, 3: 0, 5: 0, 6: 0, 2: 1, 4: 2}, 1),                  # Rule 6
    (0, {3: 0, 5: 0, 6: 0, 2: 1, 4: 2}, 2),                        # Rule 7 (as printed)
]
RULES_FIXED = list(RULES_ARXIV)
RULES_FIXED[3] = (1, {2: 0, 3: 0, 5: 0, 6: 0, 0: 2, 1: 2, 4: 1}, 1)   # Rule 4: buddy at l_1
RULES_FIXED[6] = (2, {3: 0, 5: 0, 6: 0, 1: 1, 2: 1, 0: 2, 4: 2}, 2)  # Rule 7: buddy at l_2, l_1 = 1

# initial configuration: pairbots (A, L, B); robot ids 0..5, buddy = id ^ 1
C_INIT = [(0, 0), (0, 0), (1, 0), (2, 0), (2, -1), (2, -1)]


def local_view(cfg, cnt, r, M):
    """(buddy label, {label: count}) of robot r in frame M."""
    p = cfg[r]
    q = cfg[r ^ 1]
    pm = PERM[M]
    v = {0: min(2, cnt[p])}
    b = None
    if q == p:
        b = 0
    for i in range(1, 7):
        pt = nbr(p, pm[i - 1])
        v[i] = min(2, cnt.get(pt, 0))
        if pt == q:
            b = i
    return b, v


def enabled(cfg, rules):
    """For each robot: set of (rule number, global destination)."""
    cnt = counts_of(cfg)
    out = {}
    for r in range(len(cfg)):
        hits = set()
        for M in GROUP:
            b, v = local_view(cfg, cnt, r, M)
            for no, (rb, cond, act) in enumerate(rules, 1):
                if b != rb:
                    continue
                if all(v[l] == c for l, c in cond.items()):
                    dest = cfg[r] if act == 0 else nbr(cfg[r], PERM[M][act - 1])
                    hits.add((no, dest))
        out[r] = hits
    return out


def translate_of(c0, c1):
    """Return the translation vector if c1 is a translate of c0 (as multisets
    of pairbot point-pairs), else None."""
    def pairs(c):
        return sorted(tuple(sorted((c[2 * i], c[2 * i + 1]))) for i in range(len(c) // 2))
    p0, p1 = pairs(c0), pairs(c1)
    dx, dy = p1[0][0][0] - p0[0][0][0], p1[0][0][1] - p0[0][0][1]
    sh = sorted(tuple(sorted(((a[0] + dx, a[1] + dy), (b[0] + dx, b[1] + dy)))) for a, b in p0)
    return (dx, dy) if sh == p1 else None


def run(rules, steps=16):
    cfg = list(C_INIT)
    print("step  configuration (pairs)                                   enabled")
    ok = True
    history = [tuple(cfg)]
    for s in range(steps):
        en = enabled(cfg, rules)
        active = {r: h for r, h in en.items() if h}
        pairs = sorted({r // 2 for r in active})
        desc = "; ".join(f"r{r}:{sorted(h)}" for r, h in sorted(active.items()))
        print(f"{s:4d}  {[tuple(sorted((cfg[2*i], cfg[2*i+1]))) for i in range(3)]}  {desc}")
        if not connected(counts_of(cfg)):
            print("      !! configuration is disconnected"); ok = False
        if len(pairs) != 1:
            print(f"      !! {len(pairs)} pairbots enabled (expected exactly 1)"); ok = False
            break
        for r, h in active.items():
            if len({d for _, d in h}) != 1:
                print(f"      !! robot r{r} has several destinations {sorted(h)}"); ok = False
            if len({no for no, _ in h}) != 1:
                print(f"      !! robot r{r} matches several rules {sorted(h)}"); ok = False
        if not ok:
            break
        # exclusive move: one robot of the enabled pairbot moves (any of them)
        r = min(active)
        (no, dest), = {(no, d) for no, d in active[r]} if len(active[r]) == 1 else (next(iter(active[r])),)
        cfg[r] = dest
        history.append(tuple(cfg))
        for j, old in enumerate(history[:-1]):
            tv = translate_of(old, history[-1])
            if tv is not None and tv != (0, 0):
                print(f"      configuration after step {s+1} is the translate of the one after step {j} by {tv}")
                if j == 0:
                    print(f"OK: period {s+1} steps, translation {tv}")
                    return ok
    print("FAILED" if not ok else "no translation found within the step bound")
    return False


if __name__ == '__main__':
    rules = RULES_FIXED if '--fixed' in sys.argv else RULES_ARXIV
    print("rules:", "Algorithm 1 of the article (--fixed)" if '--fixed' in sys.argv
          else "as printed in the preprint arXiv:2009.14426v2")
    sys.exit(0 if run(rules) else 1)
