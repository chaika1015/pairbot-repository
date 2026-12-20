#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
check_7pairbots_gathering.py -- exhaustive simulation of the
7-pairbots-gathering algorithm.

The rules of the article are read from a rule file (--rulefile).  Without
--rulefile the program simulates the 69 rules as they are listed in the
preprint arXiv:2009.14426v2 (--rules arxiv, or --rules fixed with a
misprint of Rule 10 repaired); that listing does not gather from every
initial configuration and is kept for comparison only.

Model: 7 pairbots on the triangular grid, visibility 1, weak multiplicity
detection, TOTAL agreement (common frame: l_1 = east, then clockwise),
FSYNC scheduler, exclusive move (at most one robot of a pairbot moves per
round).  Initial configurations: the 7 pairbots are short and occupy 7
distinct points forming a connected set; these are enumerated up to
translation (3,652 of them).

For every initial configuration the (unique) FSYNC execution is simulated
until no robot is enabled; the script checks that
  * no robot matches two rules with different actions,
  * in a long pairbot at most one robot is enabled per round (otherwise
    the exclusive move would make the execution non-deterministic),
  * no edge collision occurs: no two robots traverse the same edge in
    opposite directions in a round (node collisions, i.e. several robots
    at one point, are allowed and are counted),
  * the execution terminates (no repeated configuration, bounded length),
  * the final configuration is a hexagon (a point and its six neighbours)
    with one short pairbot on each point,
and reports the number of rounds.

  python check_7pairbots_gathering.py --rulefile <rule file> [-v]
  python check_7pairbots_gathering.py [--rules arxiv|fixed] [-v]
"""
import sys
import os
import argparse
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from marching_game import connected, counts_of  # noqa: E402

# common frame: l_1 = east, then clockwise (axial coordinates, (0,1) = NE)
LABEL_DIR = {1: (1, 0), 2: (1, -1), 3: (0, -1), 4: (-1, 0), 5: (-1, 1), 6: (0, 1)}
GE1, NOT1 = 'ge1', 'not1'


def R(no, b, conds, act):
    return (no, b, conds, act)


def C(spec):
    """spec: list of (labels, predicate)."""
    d = {}
    for labels, pred in spec:
        for l in labels:
            d[l] = pred
    return d


RULES_ARXIV = [
    R(1, 0, C([((2, 3, 4, 5, 6), 0), ((1,), 2)]), 2),
    R(2, 0, C([((1, 3, 4, 5, 6), 0), ((2,), 2)]), 3),
    R(3, 0, C([((1, 2, 4, 5, 6), 0), ((3,), 2)]), 4),
    R(4, 0, C([((1, 2, 3, 5, 6), 0), ((4,), 2)]), 5),
    R(5, 0, C([((1, 2, 3, 4, 6), 0), ((5,), 2)]), 6),
    R(6, 0, C([((1, 2, 3, 4, 5), 0), ((6,), 2)]), 1),
    R(7, 2, C([((3, 4, 5, 6), 0), ((2,), 1), ((1,), 2)]), 2),
    R(8, 3, C([((1, 4, 5, 6), 0), ((3,), 1), ((2,), 2)]), 3),
    R(9, 4, C([((1, 2, 5, 6), 0), ((4,), 1), ((3,), 2)]), 4),
    R(10, 5, C([((1, 2, 6), 0), ((5,), 1), ((4,), 2)]), 5),        # as printed: {l1,,l2,l6}
    R(11, 6, C([((1, 2, 3, 4), 0), ((6,), 1), ((5,), 2)]), 6),
    R(12, 1, C([((2, 3, 4, 5), 0), ((0, 1), 1), ((6,), 2)]), 1),
    R(13, 0, C([((2, 3, 4, 5), 0), ((1, 6), 2)]), 2),
    R(14, 0, C([((3, 4, 5, 6), 0), ((1,), GE1), ((2,), 2)]), 3),
    R(15, 0, C([((1, 4, 5, 6), 0), ((2, 3), 2)]), 4),
    R(16, 0, C([((1, 2, 5, 6), 0), ((3,), GE1), ((4,), 2)]), 5),
    R(17, 0, C([((1, 2, 3, 6), 0), ((4,), GE1), ((5,), 2)]), 6),
    R(18, 0, C([((1, 2, 3, 4), 0), ((5, 6), 2)]), 1),
    R(19, 2, C([((3, 4, 5), 0), ((0, 2), 1), ((1, 6), 2)]), 2),
    R(20, 4, C([((1, 5, 6), 0), ((4,), 1), ((2, 3), 2)]), 4),
    R(21, 6, C([((1, 2, 3), 0), ((4,), GE1), ((5,), 2), ((6,), 1)]), 6),
    R(22, 1, C([((3, 4, 5, 6), 0), ((0, 1, 2), 1)]), 1),
    R(23, 2, C([((1, 4, 5, 6), 0), ((0, 2, 3), 1)]), 2),
    R(24, 3, C([((1, 2, 5, 6), 0), ((0, 3, 4), 1)]), 3),
    R(25, 4, C([((1, 2, 3, 6), 0), ((0, 4, 5), 1)]), 4),
    R(26, 5, C([((1, 2, 3, 4), 0), ((0, 5, 6), 1)]), 5),
    R(27, 6, C([((2, 3, 4, 5), 0), ((0, 1, 6), 1)]), 6),
    R(28, 0, C([((3, 4, 6), 0), ((2,), 1), ((1, 5), 2)]), 2),
    R(29, 0, C([((4, 5, 6), 0), ((3,), 1), ((2,), 2)]), 3),
    R(30, 0, C([((1, 5, 6), 0), ((4,), 1), ((3,), 2)]), 4),
    R(31, 0, C([((1, 2, 6), 0), ((5,), 1), ((4,), 2)]), 5),
    R(32, 0, C([((1, 2, 3), 0), ((6,), 1), ((5,), 2)]), 6),
    R(33, 0, C([((2, 3, 4), 0), ((1,), 1), ((6,), 2)]), 1),
    R(34, 0, C([((3, 4, 5, 6), 0), ((2,), 1), ((1,), 2)]), 2),
    R(35, 1, C([((2, 3), 0), ((1,), 1), ((0,), 2)]), 1),
    R(36, 2, C([((3, 4), 0), ((2,), 1), ((0,), 2)]), 2),
    R(37, 6, C([((1, 2), 0), ((6,), 1), ((0,), 2)]), 6),
    R(38, 3, C([((4, 5), 0), ((3,), 1), ((0,), 2)]), 3),
    R(39, 4, C([((5, 6), 0), ((4,), 1), ((0,), 2)]), 4),
    R(40, 5, C([((1, 6), 0), ((5,), 1), ((0,), 2)]), 5),
    R(41, 0, C([((1, 3, 4, 5), 0), ((2,), 1), ((6,), NOT1)]), 2),
    R(42, 0, C([((2, 4, 5, 6), 0), ((3,), 1), ((1,), 2)]), 3),
    R(43, 0, C([((1, 3, 5, 6), 0), ((4,), 1), ((2,), 2)]), 4),
    R(44, 0, C([((1, 3, 4, 5, 6), 0), ((2,), 1)]), 2),
    R(45, 2, C([((1, 3, 4, 5, 6), 0), ((0, 2), 1)]), 2),
    R(46, 1, C([((2,), 0), ((0, 1, 3), 1), ((4, 5, 6), 2)]), 1),
    R(47, 0, C([((2, 3), 0), ((1, 4), 1), ((5, 6), 2)]), 1),
    R(48, 2, C([((3,), 0), ((2,), 1), ((0, 1, 4, 5, 6), 2)]), 2),
    R(49, 2, C([((1, 3, 4, 5), 0), ((0, 2, 6), 1)]), 2),
    R(50, 1, C([((2, 3, 4, 5, 6), 0), ((0, 1), 1)]), 1),
    R(51, 4, C([((1, 5, 6), 0), ((0, 2, 4), 1), ((3,), 2)]), 4),
    R(52, 4, C([((5,), 0), ((4, 6), 1), ((0, 1, 2, 3), 2)]), 4),
    R(53, 2, C([((3, 4), 0), ((0, 2, 5), 1), ((1, 6), 2)]), 2),
    R(54, 5, C([((6,), 0), ((1, 5), 1), ((0, 2, 3, 4), 2)]), 5),
    R(55, 0, C([((2, 3), 0), ((1, 4, 6), 1), ((5,), 2)]), 1),
    R(56, 1, C([((2, 5), 0), ((1,), 1), ((0, 3, 4, 6), 2)]), 1),
    R(57, 3, C([((4, 5), 0), ((0, 1, 3, 6), 1), ((2,), 2)]), 3),
    R(58, 2, C([((3, 6), 0), ((2, 4), 1), ((0, 1, 5), 2)]), 2),
    R(59, 5, C([((1, 3, 6), 0), ((0, 2, 5), 1), ((4,), 2)]), 5),
    R(60, 3, C([((1, 4, 5), 0), ((0, 3, 6), 1), ((2,), 2)]), 3),
    R(61, 6, C([((1, 2), 0), ((0, 3, 6), 1), ((4, 5), 2)]), 6),       # brace fixed
    R(62, 3, C([((4,), 0), ((0, 3), 1), ((1, 2, 5, 6), 2)]), 3),
    R(63, 0, C([((3, 4), 0), ((1, 2, 5), 1), ((6,), 2)]), 2),
    R(64, 4, C([((2, 5), 0), ((4, 6), 1), ((0, 1, 3), 2)]), 4),
    R(65, 0, C([((1, 4, 5), 0), ((6,), 1), ((2, 3), 2)]), 1),
    R(66, 0, C([((3, 4, 5), 0), ((2, 6), 1), ((1,), 2)]), 2),
    R(67, 1, C([((4, 5), 0), ((0, 1, 3, 6), 1), ((2,), 2)]), 1),
    R(68, 2, C([((3, 4), 0), ((0, 2), 1), ((1, 5, 6), 2)]), 2),
    R(69, 6, C([((1, 2, 4), 0), ((0, 3, 6), 1), ((5,), 2)]), 6),
]

RULES_FIXED = list(RULES_ARXIV)
RULES_FIXED[9] = R(10, 5, C([((1, 2, 3, 6), 0), ((5,), 1), ((4,), 2)]), 5)   # Rule 10: {l1,l2,l3,l6}


def load_rulefile(path):
    """Rules in the format of the authors' verifier (PairbotSImulator):
    view[0..6];care[0..6];st;pairPos;dest  with care in {eq,pass}
    (index 0 = own point, 1..6 = labels; st 1 = short, 0 = long)."""
    rules = []
    with open(path, encoding='utf-8') as f:
        for no, line in enumerate(f, 1):
            line = line.strip()
            if not line:
                continue
            parts = line.split(';')
            view = [int(x) for x in parts[0].split(',')]
            care = parts[1].split(',')
            st, pair, dest = int(parts[2]), int(parts[3]), int(parts[4])
            conds = {i: view[i] for i in range(7) if care[i] == 'eq'}
            b = 0 if st == 1 else pair
            rules.append(R(no, b, conds, dest))
    return rules


def pred_ok(pred, c):
    if pred == GE1:
        return c >= 1
    if pred == NOT1:
        return c != 1
    return c == pred


def view(cfg, cnt, r):
    p = cfg[r]
    q = cfg[r ^ 1]
    v = {0: min(2, cnt[p])}
    b = 0 if q == p else None
    for l, d in LABEL_DIR.items():
        pt = (p[0] + d[0], p[1] + d[1])
        v[l] = min(2, cnt.get(pt, 0))
        if pt == q:
            b = l
    return b, v


def enabled(cfg, rules):
    cnt = counts_of(cfg)
    out = {}
    for r in range(len(cfg)):
        b, v = view(cfg, cnt, r)
        hits = []
        for no, rb, conds, act in rules:
            if rb == b and all(pred_ok(pred, v[l]) for l, pred in conds.items()):
                hits.append((no, act))
        if hits:
            out[r] = hits
    return out


def is_goal(cfg):
    pts = set(cfg)
    if len(pts) != 7:
        return False
    for i in range(0, len(cfg), 2):
        if cfg[i] != cfg[i + 1]:
            return False
    for c in pts:
        if all((c[0] + d[0], c[1] + d[1]) in pts for d in LABEL_DIR.values()):
            return True
    return False


def canon(cfg):
    pairs = sorted(tuple(sorted((cfg[i], cfg[i + 1]))) for i in range(0, len(cfg), 2))
    x0, y0 = pairs[0][0]
    return tuple(tuple((a[0] - x0, a[1] - y0) for a in pr) for pr in pairs)


def simulate(cfg0, rules, maxrounds=5000, last_wins=False, stats=None):
    cfg = list(cfg0)
    seen = {canon(cfg)}
    problems = []
    rounds = 0
    while True:
        en = enabled(cfg, rules)
        if not en:
            break
        moves = {}
        for r, hits in en.items():
            acts = {a for _, a in hits}
            if len(acts) > 1:
                if stats is not None:
                    stats['conflicts'] = stats.get('conflicts', 0) + 1
                    stats.setdefault('conflict_pairs', set()).add(tuple(sorted(no for no, _ in hits)))
                if not last_wins:
                    problems.append(('conflict', rounds, r, hits))
            if stats is not None:
                for no, _ in hits:
                    stats.setdefault('used', set()).add(no)
            moves[r] = LABEL_DIR[hits[-1][1] if last_wins else hits[0][1]]
        # exclusive move within each pairbot
        final = {}
        for i in range(0, len(cfg), 2):
            a, b = i, i + 1
            if a in moves and b in moves:
                if cfg[a] != cfg[b]:
                    problems.append(('both-long-enabled', rounds, i // 2))
                final[a] = moves[a]           # one robot moves (anonymous)
            elif a in moves:
                final[a] = moves[a]
            elif b in moves:
                final[b] = moves[b]
        # edge collision: two robots traverse the same edge in opposite
        # directions in this round (not allowed)
        traversed = {(cfg[r], (cfg[r][0] + d[0], cfg[r][1] + d[1])) for r, d in final.items()}
        if any((q, p) in traversed for p, q in traversed):
            problems.append(('edge-collision', rounds))
            if stats is not None:
                stats['edge_collisions'] = stats.get('edge_collisions', 0) + 1
        for r, d in final.items():
            cfg[r] = (cfg[r][0] + d[0], cfg[r][1] + d[1])
        rounds += 1
        if stats is not None:
            cnt2 = counts_of(cfg)
            stats['max_mult'] = max(stats.get('max_mult', 0), max(cnt2.values()))
            if not connected(cnt2):
                stats['disconnected_rounds'] = stats.get('disconnected_rounds', 0) + 1
            stats['moves'] = stats.get('moves', 0) + len(final)
            # node collisions between different pairbots (allowed): rounds
            # after which some point holds robots of two pairbots
            owners = {}
            for r, p in enumerate(cfg):
                owners.setdefault(p, set()).add(r // 2)
            if any(len(o) > 1 for o in owners.values()):
                stats['shared_rounds'] = stats.get('shared_rounds', 0) + 1
        key = canon(cfg)
        if key in seen:
            problems.append(('cycle', rounds))
            break
        seen.add(key)
        if rounds >= maxrounds:
            problems.append(('bound', rounds))
            break
    return rounds, is_goal(cfg), cfg, problems


def initial_sets(k=7):
    """Connected k-point sets up to translation."""
    def normalize(s):
        s = sorted(s)
        x0, y0 = s[0]
        return tuple((x - x0, y - y0) for x, y in s)
    level = {((0, 0),)}
    for _ in range(k - 1):
        nxt = set()
        for s in level:
            sset = set(s)
            for p in s:
                for d in LABEL_DIR.values():
                    q = (p[0] + d[0], p[1] + d[1])
                    if q not in sset:
                        nxt.add(normalize(sset | {q}))
        level = nxt
    return sorted(level)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--rules', choices=['arxiv', 'fixed'], default='fixed')
    ap.add_argument('--rulefile', type=str, default=None,
                    help="rule file of the algorithm (overrides --rules)")
    ap.add_argument('--last-wins', action='store_true',
                    help='resolve several matching rules by the last one (authors\' verifier)')
    ap.add_argument('-v', action='store_true')
    args = ap.parse_args()
    if args.rulefile:
        rules = load_rulefile(args.rulefile)
        name = f"{args.rulefile} ({len(rules)} rules)"
    else:
        rules = RULES_FIXED if args.rules == 'fixed' else RULES_ARXIV
        name = args.rules
    inits = initial_sets(7)
    print(f"rules: {name}; initial configurations (connected 7-point sets up to translation): {len(inits)}")
    ok = 0
    maxr = 0
    hist = {}
    bad = []
    stats = {}
    moves = []                    # robot moves of each successful execution
    shared_execs = 0              # executions in which two pairbots share a point
    for idx, pts in enumerate(inits):
        cfg0 = []
        for p in pts:
            cfg0 += [p, p]
        moves_before = stats.get('moves', 0)
        shared_before = stats.get('shared_rounds', 0)
        rounds, goal, cfg, problems = simulate(cfg0, rules, last_wins=args.last_wins, stats=stats)
        shared_execs += stats.get('shared_rounds', 0) > shared_before
        if goal and not problems:
            ok += 1
            maxr = max(maxr, rounds)
            hist[rounds] = hist.get(rounds, 0) + 1
            moves.append(stats.get('moves', 0) - moves_before)
        else:
            bad.append((idx, pts, rounds, goal, problems))
            if args.v or len(bad) <= 5:
                print(f"  #{idx} {pts}: rounds={rounds} goal={goal} problems={problems[:3]}")
    print(f"success: {ok}/{len(inits)}; failures: {len(bad)}; max rounds: {maxr}")
    if hist:
        print("rounds histogram:", dict(sorted(hist.items())))
    if hist:
        allr = sorted(r for r, c in hist.items() for _ in range(c))
        print(f"rounds: mean {sum(allr)/len(allr):.1f}, median {allr[len(allr)//2]}, max {allr[-1]}")
        print(f"robot moves per execution: mean {sum(moves)/len(moves):.1f}, max {max(moves)}")
    print(f"max robots at a point during any execution: {stats.get('max_mult')}; "
          f"rounds with a disconnected configuration: {stats.get('disconnected_rounds', 0)}")
    print(f"rounds with an edge collision (two robots traverse an edge in opposite directions): "
          f"{stats.get('edge_collisions', 0)}")
    print(f"node collisions between different pairbots (allowed): a point holds robots of two pairbots "
          f"in {shared_execs} executions, after {stats.get('shared_rounds', 0)} rounds in total")
    used = stats.get('used', set())
    print(f"rules used: {len(used)} of {len(rules)}; never used: {sorted(set(no for no, _, _, _ in rules) - used)}")
    print(f"robots that matched rules with different actions (all rounds): {stats.get('conflicts', 0)}; "
          f"rules involved: {sorted(stats.get('conflict_pairs', set()))}")
    return 0 if not bad else 1


if __name__ == '__main__':
    sys.exit(main())
