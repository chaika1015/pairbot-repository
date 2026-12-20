#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
verify_manuscript_algorithms.py -- check the two algorithms exactly as they
are printed in the manuscript.

The rules are read from the TeX sources of the article, and the code below
shares nothing with the programs of the directory marching_game:

  sections/04-marching.tex         Algorithm 1 (seven rules) and Table 4
  sections/gen-marching-rules.tex  the figure of the seven rules (compared
                                   with Algorithm 1)
  sections/gen-gathering-grid.tex  the rules of the gathering figure

1. Perpetual marching (three pairbots, no agreement, ASYNC).
   * In every configuration of Table 4 exactly one pairbot is enabled, its
     destination is the same in all twelve frames, a short pairbot has the
     same destination for both robots, and a long pairbot has one enabled
     robot (Lemma "forced"); the rule and the move agree with the table.
   * All executions under an asynchronous adversary are explored (states:
     positions and pending moves; the adversary chooses the interleaving,
     the frames, and the exclusive moves).  Every step must lead from
     C_i + tau to C_{i+1} + tau with C_8 = C_0 + (1,0), every configuration
     must be connected, and no reachable state may be dead.

2. 7-pairbots-gathering (total agreement, FSYNC, visibility 1).
   * The FSYNC execution is simulated from every connected set of seven
     points (up to translation).  It must be deterministic, terminate, and
     end in a hexagon of seven short pairbots in which no rule applies.

  python tools/verify_manuscript_algorithms.py
         [--rulefile tools/data/gathering_rules_75.txt]

With --rulefile the rules read from the figure are also compared with the
rule file from which the figure was generated.
"""
import argparse
import math
import os
import re
import statistics
import sys
from itertools import product

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)

# Axial coordinates; the six neighbours clockwise, starting in the east.
# Adjacent points differ by +-(1,0), +-(0,1) or +-(1,-1) (Section III-A).
DIRS = [(1, 0), (1, -1), (0, -1), (-1, 0), (-1, 1), (0, 1)]
# Twelve local frames: label l_i (i = 1..6) -> DIRS[(s + o*(i-1)) % 6].
FRAMES = [(s, o) for s in range(6) for o in (1, -1)]


def add(p, d):
    return (p[0] + d[0], p[1] + d[1])


def sub(p, q):
    return (p[0] - q[0], p[1] - q[1])


def label_point(p, i, frame=(0, 1)):
    """The point labelled l_i by a robot at p in the given frame."""
    if i == 0:
        return p
    s, o = frame
    return add(p, DIRS[(s + o * (i - 1)) % 6])


def connected(points):
    pts = set(points)
    if not pts:
        return True
    todo = [next(iter(pts))]
    seen = set(todo)
    while todo:
        p = todo.pop()
        for d in DIRS:
            q = add(p, d)
            if q in pts and q not in seen:
                seen.add(q)
                todo.append(q)
    return len(seen) == len(pts)


def counts(cfg):
    c = {}
    for p in cfg:
        c[p] = c.get(p, 0) + 1
    return c


def hits(cfg, cnt, r, rules, frames):
    """Set of (rule number, destination) of robot r over the given frames.
    Robots 2k and 2k+1 are buddies.  A rule is (no, buddy, conds, act)."""
    p, q = cfg[r], cfg[r ^ 1]
    out = set()
    for f in frames:
        if q == p:
            b = 0
        else:
            b = next(i for i in range(1, 7) if label_point(p, i, f) == q)
        for no, rb, conds, act in rules:
            if rb != b:
                continue
            if all(min(2, cnt.get(label_point(p, l, f), 0)) == c
                   for l, c in conds.items()):
                out.add((no, label_point(p, act, f)))
    return out


def check_legal(rules, what):
    """Pairing constraint: a long pairbot may only move onto its buddy."""
    for no, b, conds, act in rules:
        assert act != 0, f"{what} rule {no}: null action"
        assert b == 0 or act == b, \
            f"{what} rule {no}: a long pairbot must move onto its buddy"


# ---------------------------------------------------------------------
# 1. perpetual marching
# ---------------------------------------------------------------------
def parse_marching(tex):
    rules = []
    for m in re.finditer(r'\\State Rule\s*(\d+):\s*\$(.*?)\$', tex):
        no, body = int(m.group(1)), m.group(2)
        b = int(re.search(r'\\bud=\\ell_(\d)', body).group(1))
        act = int(re.search(r'\\move\(\\ell_(\d)\)', body).group(1))
        conds = {}
        for c in re.finditer(r'\\chk\((\\\{.*?\\\}|\\ell_\d),(\d)\)', body):
            for l in re.findall(r'\\ell_(\d)', c.group(1)):
                assert int(l) not in conds, f"rule {no}: label {l} twice"
                conds[int(l)] = int(c.group(2))
        rules.append((no, b, conds, act))
    return rules


POINT = re.compile(r'\((-?\d+),(-?\d+)\)')


def parse_table(tex):
    """Rows of Table 4: (i, [pair A, pair L, pair B], enabled, rule, move)."""
    start = tex.index(r'\label{tab:march-exec}')
    body = tex[start:tex.index(r'\end{tabular}', start)]
    rows = []
    for line in body.splitlines():
        cells = [c.strip() for c in line.split('&')]
        if len(cells) < 4 or not cells[0].isdigit():
            continue
        pairs = []
        for c in cells[1:4]:
            pts = [(int(x), int(y)) for x, y in POINT.findall(c)]
            assert len(pts) in (1, 2), line
            pairs.append(tuple(pts))
        enabled = rule = move = None
        m = re.search(r'\$([ALB])\$ \(Rule~(\d)\)', line)
        if m:
            enabled, rule = 'ALB'.index(m.group(1)), int(m.group(2))
            a, b = POINT.findall(cells[5])
            move = ((int(a[0]), int(a[1])), (int(b[0]), int(b[1])))
        rows.append((int(cells[0]), pairs, enabled, rule, move))
    return rows


def pairs_to_cfg(pairs):
    cfg = []
    for pr in pairs:
        cfg += [pr[0], pr[-1]]
    return tuple(cfg)


def shape(cfg):
    """Anonymous form: sorted multiset of unordered pairs of points."""
    return tuple(sorted(tuple(sorted((cfg[2 * k], cfg[2 * k + 1])))
                        for k in range(len(cfg) // 2)))


def shift(cfg, tau):
    return tuple(add(p, tau) for p in cfg)


def verify_marching(tex):
    rules = parse_marching(tex)
    rows = parse_table(tex)
    print("== Perpetual marching (Algorithm 1 and Table 4 of 04-marching.tex)")
    assert len(rules) == 7, f"expected 7 rules, found {len(rules)}"
    assert [r[0] for r in rows] == list(range(9)), "Table 4 must have rows 0..8"
    check_legal(rules, "marching")
    for no, b, conds, act in rules:
        print(f"   Rule {no}: buddy l_{b}, conditions "
              + ", ".join(f"l_{l}={c}" for l, c in sorted(conds.items()))
              + f" -> move l_{act}")
    table = [pairs_to_cfg(r[1]) for r in rows]

    # (a) Lemma "forced" on the configurations printed in Table 4
    for i in range(8):
        cfg = table[i]
        cnt = counts(cfg)
        assert connected(cnt), f"C_{i} is disconnected"
        h = {r: hits(cfg, cnt, r, rules, FRAMES) for r in range(6)}
        en = sorted({r // 2 for r in h if h[r]})
        assert len(en) == 1, f"C_{i}: enabled pairbots {en} (exactly one expected)"
        k = en[0]
        robots = [r for r in (2 * k, 2 * k + 1) if h[r]]
        for r in robots:
            assert len(h[r]) == 1, f"C_{i}: robot {r} is not forced: {sorted(h[r])}"
        if cfg[2 * k] == cfg[2 * k + 1]:
            assert len(robots) == 2 and h[robots[0]] == h[robots[1]], \
                f"C_{i}: the robots of the short pairbot disagree"
        else:
            assert len(robots) == 1, f"C_{i}: both robots of the long pairbot are enabled"
        (no, dest), = h[robots[0]]
        _, _, enabled, rule, move = rows[i]
        assert (enabled, rule) == (k, no), \
            f"C_{i}: table says pairbot {'ALB'[enabled]} by Rule {rule}, computed {'ALB'[k]} by Rule {no}"
        assert move == (cfg[robots[0]], dest), \
            f"C_{i}: table says move {move}, computed {(cfg[robots[0]], dest)}"
        nxt = list(cfg)
        nxt[robots[0]] = dest
        assert shape(nxt) == shape(table[i + 1]), f"C_{i + 1} differs from the table"
        print(f"   C_{i}: only pairbot {'ALB'[k]} enabled, Rule {no}, "
              f"{cfg[robots[0]]} -> {dest}  (as in Table 4)")
    assert connected(counts(table[8]))
    assert shape(table[8]) == shape(shift(table[0], (1, 0))), "C_8 != C_0 + (1,0)"
    print("   C_8 = C_0 + (1,0): period 8, displacement (1,0)")

    # (b) all asynchronous executions
    base = [shape(c) for c in table[:8]]
    anchors = [min(c) for c in table[:8]]

    def phase(cfg):
        """(i, tau) with shape(cfg) = shape(C_i + tau), or None."""
        mn = min(cfg)
        for i in range(8):
            tau = sub(mn, anchors[i])
            if shape(cfg) == shape(shift(table[i], tau)):
                return i, tau
        return None

    def norm(cfg, pend):
        tau = min(cfg)
        neg = (-tau[0], -tau[1])
        return (shift(cfg, neg),
                tuple(None if x is None else (x[0], add(x[1], neg)) for x in pend))

    start = norm(table[0], (None, None, None))
    seen = {start}
    todo = [start]
    steps = stale = 0
    max_pending = 0
    while todo:
        cfg, pend = todo.pop()
        cnt = counts(cfg)
        ph = phase(cfg)
        assert ph is not None, f"unexpected configuration {shape(cfg)}"
        i, tau = ph
        max_pending = max(max_pending, sum(x is not None for x in pend))
        alive = False
        succ = []
        for k in range(3):
            if pend[k] is None:
                # activation: both robots take their snapshots now, each in
                # an arbitrary frame; the adversary resolves the exclusive move
                opts = []
                for r in (2 * k, 2 * k + 1):
                    ds = sorted({d for _, d in hits(cfg, cnt, r, rules, FRAMES)})
                    opts.append([(r, d) for d in ds] or [None])
                for combo in product(*opts):
                    for mv in [m for m in combo if m is not None]:
                        alive = True
                        np = list(pend)
                        np[k] = mv
                        succ.append((cfg, tuple(np)))
            else:
                # the pending move is executed (atomic), possibly on the
                # basis of an outdated snapshot
                alive = True
                r, d = pend[k]
                nc = list(cfg)
                nc[r] = d
                assert max(abs(d[0] - nc[r ^ 1][0]), abs(d[1] - nc[r ^ 1][1]),
                           abs(d[0] - nc[r ^ 1][0] + d[1] - nc[r ^ 1][1])) <= 1, \
                    "pairing constraint violated"
                assert connected(counts(nc)), f"disconnected after a move from C_{i}"
                want = shift(table[i + 1], tau)
                assert shape(nc) == shape(want), \
                    f"a step from C_{i} does not lead to C_{i + 1}: {shape(nc)}"
                steps += 1
                np = list(pend)
                np[k] = None
                succ.append((tuple(nc), tuple(np)))
        assert alive, f"dead state at C_{i}: no pending move and no enabled pairbot"
        for s in succ:
            s = norm(*s)
            if s not in seen:
                seen.add(s)
                todo.append(s)
    print(f"   ASYNC exploration: {len(seen)} states (positions + pending moves), "
          f"{steps} step transitions, at most {max_pending} pending move at a time")
    print("   every step leads from C_i to C_{i+1}; all configurations connected; no dead state")
    print("   => marching with period 8 and displacement (1,0) under every "
          "ASYNC schedule, every choice of frames and of exclusive moves: OK")
    return rules


# ---------------------------------------------------------------------
# 2. gathering
# ---------------------------------------------------------------------
NODE = re.compile(r'\\node\[circle,draw,(?:thick|thin),(dashed,)?fill=(black|white)'
                  r'[^\]]*\] at \((-?[\d.]+),(-?[\d.]+)\) \{(\d?)\};')
SEG = re.compile(r'\((-?[\d.]+),(-?[\d.]+)\) -- \((-?[\d.]+),(-?[\d.]+)\)')
NUMBER = re.compile(r'\\node\[font=\\\w+\] at \(0,-1\.85\) \{(?:Rule~)?(\d+)\};')
# drawing position -> label: l_1 is on the right, then clockwise
ANGLE_LABEL = {0: 1, 300: 2, 240: 3, 180: 4, 120: 5, 60: 6}


def parse_grid(tex):
    rules = []
    for pic in re.findall(r'\\begin\{tikzpicture\}.*?\\end\{tikzpicture\}', tex, flags=re.S):
        conds, buddy = {}, []
        nodes = NODE.findall(pic)
        assert len(nodes) == 7, "a picture must have seven points"
        for dashed, fill, x, y, digit in nodes:
            x, y = float(x), float(y)
            if abs(x) < 1e-6 and abs(y) < 1e-6:
                label = 0
            else:
                label = ANGLE_LABEL[round(math.degrees(math.atan2(y, x))) % 360]
            assert bool(dashed) == (digit == ''), "dashed <=> no number"
            if digit:
                conds[label] = int(digit)
            if fill == 'black':
                buddy.append(label)
        assert len(buddy) == 1, "exactly one black point (the buddy)"
        acts = set()
        for line in pic.splitlines():
            if 'Stealth' in line:
                x0, y0, x1, y1 = map(float, SEG.search(line).groups())
                acts.add(ANGLE_LABEL[round(math.degrees(math.atan2(y1 - y0, x1 - x0))) % 360])
        assert len(acts) == 1, "exactly one arrow direction"
        no = int(NUMBER.search(pic).group(1))
        rules.append((no, buddy[0], conds, acts.pop()))
    return rules


def parse_rulefile(path):
    rules = []
    for no, line in enumerate((l.strip() for l in open(path, encoding='utf-8') if l.strip()), 1):
        cs, flags, _state, b, act = line.split(';')
        cs = [int(x) for x in cs.split(',')]
        flags = flags.split(',')
        conds = {l: cs[l] for l in range(7) if flags[l] == 'eq'}
        assert all(f in ('eq', 'pass') for f in flags), line
        rules.append((no, int(b), conds, int(act)))
    return rules


def initial_sets(k=7):
    """Connected sets of k points up to translation."""
    def normal(s):
        m = min(s)
        return frozenset(sub(p, m) for p in s)
    level = {frozenset([(0, 0)])}
    for _ in range(k - 1):
        nxt = set()
        for s in level:
            for p in s:
                for d in DIRS:
                    q = add(p, d)
                    if q not in s:
                        nxt.add(normal(s | {q}))
        level = nxt
    return sorted(sorted(s) for s in level)


def is_hexagon(cfg):
    pts = set(cfg)
    if len(pts) != 7 or any(cfg[2 * k] != cfg[2 * k + 1] for k in range(7)):
        return False
    return any(all(add(c, d) in pts for d in DIRS) for c in pts)


def verify_gathering(rules):
    print(f"== 7-pairbots-gathering (the {len(rules)} rules of gen-gathering-grid.tex)")
    assert [r[0] for r in rules] == list(range(1, len(rules) + 1)), "rule numbers"
    check_legal(rules, "gathering")
    n_short = sum(1 for r in rules if r[1] == 0)
    print(f"   {len(rules)} rules read from the figure: {n_short} for short pairbots, "
          f"{len(rules) - n_short} for long pairbots (all move onto the buddy)")
    common = [(0, 1)]            # total agreement: one frame for everybody
    inits = initial_sets(7)
    rounds_all, moves_all = [], []
    used = set()
    max_mult = 0
    two_rules = 0            # rounds in which a robot matched two rules
    shared_rounds = 0        # rounds after which two pairbots share a point
    shared_execs = 0         # executions with such a round
    bad = []
    for pts in inits:
        cfg = tuple(p for p in pts for _ in (0, 1))
        seen = {shape(cfg)}
        rounds = moves = 0
        shared = False
        why = None
        while True:
            cnt = counts(cfg)
            max_mult = max(max_mult, max(cnt.values()))
            if not connected(cnt):
                why = "disconnected"
                break
            h = [hits(cfg, cnt, r, rules, common) for r in range(14)]
            two_rules += any(len(x) > 1 for x in h)
            if any(len({d for _, d in x}) > 1 for x in h):
                why = "a robot matches rules with different destinations"
                break
            new = list(cfg)
            moved = 0
            for k in range(7):
                a, b = h[2 * k], h[2 * k + 1]
                if not a and not b:
                    continue
                if cfg[2 * k] == cfg[2 * k + 1]:
                    r = 2 * k           # same view, same destination
                elif a and b:
                    why = "both robots of a long pairbot are enabled"
                    break
                else:
                    r = 2 * k if a else 2 * k + 1
                used.update(no for no, _ in h[r])
                new[r] = next(iter(h[r]))[1]
                moved += 1
            if why:
                break
            if not moved:
                if not is_hexagon(cfg):
                    why = "stops in a configuration that is not a goal"
                break
            # edge collision: two robots traverse an edge in opposite directions
            crossed = {(cfg[r], new[r]) for r in range(14) if new[r] != cfg[r]}
            if any((q, p) in crossed for p, q in crossed):
                why = "an edge collision"
                break
            cfg = tuple(new)
            rounds += 1
            moves += moved
            # node collisions between different pairbots are allowed; count them
            owners = {}
            for r, p in enumerate(cfg):
                owners.setdefault(p, set()).add(r // 2)
            if any(len(o) > 1 for o in owners.values()):
                shared_rounds += 1
                shared = True
            s = shape(cfg)
            if s in seen:
                why = "a configuration repeats"
                break
            seen.add(s)
            if rounds > 5000:
                why = "more than 5000 rounds"
                break
        shared_execs += shared
        if why:
            bad.append((pts, why, rounds))
        else:
            rounds_all.append(rounds)
            moves_all.append(moves)
    print(f"   initial configurations: {len(inits)}")
    print(f"   executions that end in a hexagon with no rule applicable: "
          f"{len(rounds_all)} / {len(inits)}")
    if rounds_all:
        print(f"   rounds  max / mean / median: {max(rounds_all)} / "
              f"{statistics.mean(rounds_all):.1f} / {statistics.median(rounds_all):g}")
        print(f"   moves   max / mean: {max(moves_all)} / {statistics.mean(moves_all):.1f}")
    print("   rounds in which a robot matched two rules with different actions: 0"
          if not bad else "   (see the failures below)")
    print(f"   rounds in which a robot matched two rules with the same action: {two_rules}")
    print("   rounds in which both robots of a long pairbot were enabled: 0"
          if not bad else "   (see the failures below)")
    print("   rounds with a disconnected configuration: 0"
          if not bad else "   (see the failures below)")
    print("   rounds with an edge collision: 0"
          if not bad else "   (see the failures below)")
    print(f"   executions / rounds in which a point holds robots of two pairbots: "
          f"{shared_execs} / {shared_rounds}")
    print(f"   maximum number of robots at one point: {max_mult}")
    print(f"   rules used in at least one execution: {len(used)} of {len(rules)}")
    for pts, why, rounds in bad[:10]:
        print(f"   FAILED after {rounds} rounds ({why}): {pts}")
    assert not bad, f"{len(bad)} initial configurations fail"
    print("   => gathering from every connected initial configuration under FSYNC: OK")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--root', default=ROOT, help='manuscript folder')
    ap.add_argument('--rulefile', help='rule file of the verifier, for comparison')
    args = ap.parse_args()
    sec = os.path.join(args.root, 'sections')
    marching_tex = open(os.path.join(sec, '04-marching.tex'), encoding='utf-8').read()
    grid_tex = open(os.path.join(sec, 'gen-gathering-grid.tex'), encoding='utf-8').read()
    marching_rules = verify_marching(marching_tex)
    if r'\input{sections/gen-marching-rules}' in marching_tex:
        # the figure of the marching rules is generated from Algorithm 1
        # (tools/gen_marching_figure.py); read it back and compare
        fig = parse_grid(open(os.path.join(sec, 'gen-marching-rules.tex'), encoding='utf-8').read())
        same = fig == marching_rules
        print("== figure of the marching rules (gen-marching-rules.tex) vs. Algorithm 1: "
              + ("identical" if same else "DIFFERENT (run tools/gen_marching_figure.py)"))
        assert same, "the figure of the marching rules differs from Algorithm 1"
    rules = parse_grid(grid_tex)
    if args.rulefile:
        same = parse_rulefile(args.rulefile) == rules
        print(f"== figure vs. rule file {args.rulefile}: {'identical' if same else 'DIFFERENT'}")
        assert same
    verify_gathering(rules)
    print("ALL CHECKS PASSED")


if __name__ == '__main__':
    try:
        main()
    except AssertionError as e:
        print("CHECK FAILED:", e)
        sys.exit(1)
