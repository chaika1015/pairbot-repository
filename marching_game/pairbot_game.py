#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
pairbot_game.py -- game search for the impossibility of perpetual marching
by m PAIRBOTS (visibility 1, weak multiplicity detection, no agreement)
under a fair FSYNC or SSYNC scheduler.

Differences from marching_game.py (LCM-robots):
* a configuration is a tuple of 2m points, robot 2i and 2i+1 being buddies;
  the pairing constraint (distance <= 1) is maintained by construction;
* the view of a robot is (c_0,...,c_6, b): the counts at its point and at
  the six neighbours in the local frame, and the local label b of its buddy
  (0 = same point);
* the designer's choices for a canonical view are: for a short robot
  (b = 0) STAY or one representative per orbit of the six directions under
  the stabilizer of the view; for a long robot STAY or 'B' (move onto the
  buddy), as the pairing constraint requires;
* the adversary activates PAIRBOTS: a nonempty set of pairbots (SSYNC) or
  all of them (FSYNC); for every activated pairbot, if it is short and its
  rule is a move, one of its robots moves to a destination chosen by the
  adversary among the consistent ones (the two robots are interchangeable);
  if it is long, the robots whose rule is 'B' are enabled, and if both are
  enabled the adversary chooses which one moves (exclusive move);
* fairness is required per pairbot.
The winning situations W1-W4 and the cuts are as in marching_game.py.

  python pairbot_game.py --m 2 --sched fsync|ssync [--maxdepth 10] [--json out]
  python pairbot_game.py --m 3 --sched ssync --cinit    # sanity check from C_init
"""
import sys
import os
import json
import time
import argparse
import itertools
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from marching_game import (DIRS, GROUP, PERM, I, STAY, mapply, is_rotation,   # noqa: E402
                           nbr, connected, counts_of)

BUDDY = 'B'


# ----------------------------------------------------------------------
# configurations of pairbots
# ----------------------------------------------------------------------
def pairs_of(cfg):
    return tuple(sorted(tuple(sorted((cfg[i], cfg[i + 1]))) for i in range(0, len(cfg), 2)))


def transform_pairs(ps, M):
    return tuple(sorted(tuple(sorted((mapply(M, a), mapply(M, b)))) for a, b in ps))


def norm_pairs(ps):
    x0, y0 = ps[0][0]
    return tuple(tuple((a[0] - x0, a[1] - y0) for a in pr) for pr in ps)


def class_key(ps):
    return min(norm_pairs(transform_pairs(ps, M)) for M in GROUP)


def stabilizer(ps):
    nm = norm_pairs(ps)
    return [M for M in GROUP if norm_pairs(transform_pairs(ps, M)) == nm]


def relations(ps_a, ps_b):
    out = []
    for M in GROUP:
        t = transform_pairs(ps_a, M)
        tau = (ps_b[0][0][0] - t[0][0][0], ps_b[0][0][1] - t[0][0][1])
        if tuple(tuple((a[0] + tau[0], a[1] + tau[1]) for a in pr) for pr in t) == ps_b:
            out.append((M, tau))
    return out


def relation(ps_a, ps_b):
    rels = relations(ps_a, ps_b)
    if not rels:
        return None
    for M, tau in rels:
        if M == I:
            return M, tau
    for M, tau in rels:
        if is_rotation(M):
            return M, tau
    return rels[0]


# ----------------------------------------------------------------------
# views
# ----------------------------------------------------------------------
_view_cache = {}


def canon_view(selfc, nb, bd):
    """selfc: count at own point; nb: counts at the six global directions;
    bd: global direction index of the buddy or None (same point).
    Returns (canonical view, outcomes) where outcomes[a] for a in 1..6 is
    the set of global direction indices of the action 'local direction a'
    over the canonical frames, and outcomes['B'] is the buddy direction."""
    key = (selfc, nb, bd)
    r = _view_cache.get(key)
    if r is not None:
        return r
    best = None
    locs = []
    for M in GROUP:
        pm = PERM[M]
        if bd is None:
            bl = 0
        else:
            bl = 1 + pm.index(bd)
        L = (selfc,) + tuple(nb[pm[i]] for i in range(6)) + (bl,)
        locs.append((L, pm))
        if best is None or L < best:
            best = L
    frames = [pm for L, pm in locs if L == best]
    outcomes = {a: frozenset(pm[a - 1] for pm in frames) for a in range(1, 7)}
    r = (best, outcomes)
    _view_cache[key] = r
    return r


_choice_cache = {}


def choices(V):
    """designer's distinct choices for canonical view V."""
    r = _choice_cache.get(V)
    if r is not None:
        return r
    if V[7] != 0:
        r = [STAY, BUDDY]
    else:
        _, outc = canon_view(V[0], V[1:7], None)
        reps, seen = [], set()
        for a in range(1, 7):
            if outc[a] not in seen:
                seen.add(outc[a])
                reps.append(a)
        r = [STAY] + reps
    _choice_cache[V] = r
    return r


def view_of(cfg, cnt, r):
    p = cfg[r]
    q = cfg[r ^ 1]
    selfc = min(2, cnt[p])
    nb = tuple(min(2, cnt.get(nbr(p, i), 0)) for i in range(6))
    bd = None if q == p else DIRS.index((q[0] - p[0], q[1] - p[1]))
    return canon_view(selfc, nb, bd)


# ----------------------------------------------------------------------
# enumeration of connected initial configurations (up to isometry)
# ----------------------------------------------------------------------
def initial_classes(m):
    """Connected configurations of m pairbots up to isometry, as tuples of
    pairs; generated by adding pairbots that touch the current set.

    A pairbot touches the set if one of its points, p, is occupied or
    adjacent to an occupied point; the other point of a long pairbot is any
    neighbour of p.  (Until 2026-12-10 the other point also had to be
    occupied or adjacent to an occupied point, which left out the four
    classes of two long pairbots that touch only end to end: 12 instead
    of 16 classes for m = 2.)"""
    def placements(occ):
        out = set()
        cand = set()
        for p in occ:
            cand.add(p)
            for i in range(6):
                cand.add(nbr(p, i))
        for p in cand:
            out.add((p, p))
            for i in range(6):
                out.add(tuple(sorted((p, nbr(p, i)))))
        return out
    level = {class_key((((0, 0), (0, 0)),)), class_key((((0, 0), (1, 0)),))}
    for _ in range(m - 1):
        nxt = set()
        for ps in level:
            occ = {a for pr in ps for a in pr}
            for pr in placements(occ):
                ps2 = tuple(sorted(ps + (pr,)))
                occ2 = occ | set(pr)
                if connected({a: 1 for a in occ2}):
                    nxt.add(class_key(ps2))
        level = nxt
    return sorted(level)


def cfg_from_pairs(ps):
    cfg = []
    for a, b in ps:
        cfg += [a, b]
    return tuple(cfg)


# ----------------------------------------------------------------------
# fairness (per pairbot)
# ----------------------------------------------------------------------
def harmless(cfg, cnt, T, i):
    """pairbot i can be activated without effect: both rules are STAY."""
    for r in (2 * i, 2 * i + 1):
        if T.get(view_of(cfg, cnt, r)[0]) != STAY:
            return False
    return True


def cycle_fair(m, path, j, T, rel):
    end = len(path) - 1
    covered = set()
    for i in range(j + 1, end + 1):
        covered |= path[i][2]
    for i in range(j, end + 1):
        covered |= path[i][3]
    for i in range(j, end + 1):
        cfg = path[i][1]
        cnt = counts_of(cfg)
        for pb in range(m):
            if pb not in covered and harmless(cfg, cnt, T, pb):
                covered.add(pb)
    if len(covered) == m:
        return True
    cfgj, cfge = path[j][1], path[end][1]
    if rel is None:
        f = lambda p: p
    else:
        M, tau = rel
        f = lambda p: (mapply(M, p)[0] + tau[0], mapply(M, p)[1] + tau[1])
    by_pair = defaultdict(list)
    for pb in range(m):
        by_pair[tuple(sorted((cfge[2 * pb], cfge[2 * pb + 1])))].append(pb)
    used = defaultdict(int)
    pi = {}
    for pb in range(m):
        key = tuple(sorted((f(cfgj[2 * pb]), f(cfgj[2 * pb + 1]))))
        pi[pb] = by_pair[key][used[key]]
        used[key] += 1
    seen = set()
    for pb in range(m):
        if pb in seen:
            continue
        orb, x = [], pb
        while x not in seen:
            seen.add(x)
            orb.append(x)
            x = pi[x]
        if not any(y in covered for y in orb):
            return False
    return True


# ----------------------------------------------------------------------
# search
# ----------------------------------------------------------------------
def is_cut(x):
    return isinstance(x, dict) and 'cut' in x


def velocity_differs(c1, c2):
    """velocities tau1/m1 and tau2/m2 differ (cross-multiplied)."""
    t1, m1 = c1['tau'], c1['steps']
    t2, m2 = c2['tau'], c2['steps']
    return (t1[0] * m2, t1[1] * m2) != (t2[0] * m1, t2[1] * m1)


class Search:
    def __init__(self, m, sched='ssync', maxdepth=10):
        self.m = m
        self.sched = sched
        self.maxdepth = maxdepth
        self.nodes = 0
        self.ands = 0          # number of designer nodes on the current branch

    def terminal(self, cfg, cnt, T, path):
        """leaf dict, a 'cut' dict (fair translation cycle: potential
        marching, with its velocity), None, or 'FAIL' (reflected return)."""
        if not connected(cnt):
            return {'leaf': 'W4'}
        ps, cur_cls = path[-1][0], path[-1][4]
        for j in range(len(path) - 1):
            kj, cfgj, _, _, clsj = path[j]
            if clsj != cur_cls:
                continue
            if kj == ps:
                if cycle_fair(self.m, path, j, T, None):
                    return {'leaf': 'W2', 'j': j}
                continue
            M, tau = relation(kj, ps)
            if not cycle_fair(self.m, path, j, T, (M, tau)):
                continue
            if M == I:
                for S in stabilizer(kj):
                    if S != I and mapply(S, tau) != tau:
                        return {'leaf': 'W3', 'j': j}
                return {'cut': True, 'j': j, 'tau': tau, 'steps': len(path) - 1 - j,
                        'ands': self.ands, 'chain': []}
            if is_rotation(M):
                return {'leaf': 'W2r', 'j': j}
            continue        # reflected return: keep searching (the mirrored
                            # second pass may return exactly, etc.)
        if all(T.get(view_of(cfg, cnt, r)[0]) == STAY for r in range(len(cfg))):
            return {'leaf': 'W1'}
        return None

    def solve(self, cfg, T, path, limit):
        self.nodes += 1
        cnt = counts_of(cfg)
        t = self.terminal(cfg, cnt, T, path)
        if t == 'FAIL':
            return None
        if t is not None:
            return t                     # a win leaf or a cut
        if limit <= 0:
            return None
        cand = [pb for pb in range(self.m) if not harmless(cfg, cnt, T, pb)]
        if not cand:
            return None
        if self.sched == 'fsync':
            options = [tuple(range(self.m))]
        else:
            last = path[-1][2]
            options = [(pb,) for pb in sorted(cand, key=lambda pb: (pb not in last, pb))]
            if len(cand) > 1:
                options.append(tuple(cand))
                for size in range(2, len(cand)):
                    options.extend(itertools.combinations(cand, size))
        cuts = []
        for S in options:
            res = self.expand(cfg, cnt, T, path, limit, S)
            if is_cut(res):
                cuts.append(res)
                continue
            if res is not None:
                return res
        return self.clash_or_cut(cuts)

    def clash_or_cut(self, cuts):
        """Among the potential marching cycles found below this position
        (with no designer node in between, i.e. available for every
        completion of the table), two with different velocities give a
        velocity clash (W5).  Otherwise return one cut (or None)."""
        same = [c for c in cuts if c['ands'] == self.ands]
        for i in range(len(same)):
            for k in range(i + 1, len(same)):
                if velocity_differs(same[i], same[k]):
                    return {'leaf': 'W5', 'cycles': [
                        {'chain': same[i]['chain'], 'j': same[i]['j']},
                        {'chain': same[k]['chain'], 'j': same[k]['j']}]}
        return cuts[0] if cuts else None

    def expand(self, cfg, cnt, T, path, limit, S):
        # designer nodes for undefined views of the robots of S
        for pb in S:
            for r in (2 * pb, 2 * pb + 1):
                V = view_of(cfg, cnt, r)[0]
                if V not in T:
                    node = {'and': V, 'branches': {}}
                    self.ands += 1
                    for ch in choices(V):
                        T2 = dict(T)
                        T2[V] = ch
                        res = self.expand(cfg, cnt, T2, path, limit, S)
                        if res is None or is_cut(res):
                            self.ands -= 1
                            return None
                        node['branches'][ch] = res
                    self.ands -= 1
                    return node
        # options per activated pairbot
        per_pb = []
        for pb in S:
            a, b = 2 * pb, 2 * pb + 1
            if cfg[a] == cfg[b]:
                V, outc = view_of(cfg, cnt, a)
                act = T[V]
                if act == STAY:
                    per_pb.append([None])
                else:
                    per_pb.append([(a, nbr(cfg[a], d)) for d in sorted(outc[act])])
            else:
                opts = []
                for r in (a, b):
                    if T[view_of(cfg, cnt, r)[0]] == BUDDY:
                        opts.append((r, cfg[r ^ 1]))
                per_pb.append(opts if opts else [None])
        ids_S = frozenset(S)
        if all(o == [None] for o in per_pb):
            last = path[-1]
            path2 = path[:-1] + [(last[0], last[1], last[2], last[3] | ids_S, last[4])]
            res = self.solve(cfg, T, path2, limit)
            if res is None:
                return None
            op = {'activate': sorted(S), 'noop': True}
            if is_cut(res):
                res = dict(res)
                res['chain'] = [op] + res['chain']
                return res
            return {'or': op, 'next': res}
        cuts = []
        for combo in itertools.product(*per_pb):
            cfg2 = list(cfg)
            moves = []
            for mv in combo:
                if mv is None:
                    continue
                r, dest = mv
                cfg2[r] = dest
                moves.append([r, dest])
            cfg2 = tuple(cfg2)
            ps2 = pairs_of(cfg2)
            entry = (ps2, cfg2, ids_S, frozenset(), class_key(ps2))
            res = self.solve(cfg2, T, path + [entry], limit - 1)
            op = {'activate': sorted(S), 'moves': moves}
            if is_cut(res):
                res = dict(res)
                res['chain'] = [op] + res['chain']
                cuts.append(res)
                continue
            if res is not None:
                return {'or': op, 'next': res}
        return self.clash_or_cut(cuts)

    def run(self, cfg0):
        ps = pairs_of(cfg0)
        path = [(ps, cfg0, frozenset(), frozenset(), class_key(ps))]
        for limit in range(1, self.maxdepth + 1):
            self.ands = 0
            res = self.solve(cfg0, {}, path, limit)
            if res is not None and not is_cut(res):
                return limit, res
        return None, None


# ----------------------------------------------------------------------
# checker
# ----------------------------------------------------------------------
class CheckError(Exception):
    pass


def check_certificate(m, cfg0, cert, sched='ssync'):
    """Validate a strategy tree.  With sched='fsync' every round must
    activate all m pairbots, so that the tree is a strategy of the fully
    synchronous scheduler (which only chooses frames and exclusive moves)."""
    ps = pairs_of(cfg0)
    path = [(ps, cfg0, frozenset(), frozenset(), class_key(ps))]
    stats = defaultdict(int)

    def apply_round(cfg, T, path, op):
        """Check the legality of an adversary round and apply it."""
        cnt = counts_of(cfg)
        S = list(op['activate'])
        if not S or len(set(S)) != len(S) or any(not (0 <= pb < m) for pb in S):
            raise CheckError('illegal activation set')
        if sched == 'fsync' and len(S) != m:
            raise CheckError('FSYNC round that does not activate all pairbots')
        for pb in S:
            for r in (2 * pb, 2 * pb + 1):
                if view_of(cfg, cnt, r)[0] not in T:
                    raise CheckError('activated robot with undefined view')
        ids = frozenset(S)
        if op.get('noop'):
            if any(not harmless(cfg, cnt, T, pb) for pb in S):
                raise CheckError('noop round with an enabled pairbot')
            last = path[-1]
            return cfg, path[:-1] + [(last[0], last[1], last[2], last[3] | ids, last[4])]
        moves = {r: tuple(d) for r, d in op['moves']}
        cfg2 = list(cfg)
        for pb in S:
            a, b = 2 * pb, 2 * pb + 1
            mv = [r for r in (a, b) if r in moves]
            if len(mv) > 1:
                raise CheckError('two robots of a pairbot moved')
            if cfg[a] == cfg[b]:
                V, outc = view_of(cfg, cnt, a)
                act = T[V]
                if act == STAY:
                    if mv:
                        raise CheckError('STAY pairbot moved')
                else:
                    if not mv:
                        raise CheckError('enabled short pairbot did not move')
                    r = mv[0]
                    if moves[r] not in {nbr(cfg[r], d) for d in outc[act]}:
                        raise CheckError('inconsistent destination')
                    cfg2[r] = moves[r]
            else:
                enabled = [r for r in (a, b) if T[view_of(cfg, cnt, r)[0]] == BUDDY]
                if enabled and not mv:
                    raise CheckError('enabled long pairbot did not move')
                if mv:
                    r = mv[0]
                    if r not in enabled or moves[r] != cfg[r ^ 1]:
                        raise CheckError('illegal long move')
                    cfg2[r] = moves[r]
        if set(moves) - {r for pb in S for r in (2 * pb, 2 * pb + 1)}:
            raise CheckError('mover not activated')
        cfg2 = tuple(cfg2)
        ps2 = pairs_of(cfg2)
        return cfg2, path + [(ps2, cfg2, ids, frozenset(), class_key(ps2))]

    def leaf_ok(cfg, T, path, leaf):
        cnt = counts_of(cfg)
        kind = leaf['leaf']
        if kind == 'W4':
            if connected(cnt):
                raise CheckError('W4 but connected')
            return
        if not connected(cnt):
            raise CheckError(kind + ' on a disconnected configuration')
        if kind == 'W1':
            if any(T.get(view_of(cfg, cnt, r)[0]) != STAY for r in range(len(cfg))):
                raise CheckError('W1 but some rule is not STAY')
            return
        j = leaf['j']
        if not (0 <= j < len(path) - 1):
            raise CheckError('leaf refers to an invalid path index')
        kj, psn = path[j][0], path[-1][0]
        if kind == 'W2':
            if kj != psn or not cycle_fair(m, path, j, T, None):
                raise CheckError('invalid W2')
            return
        rel = relation(kj, psn)
        if rel is None:
            raise CheckError('not isometric')
        M, tau = rel
        if kind == 'W2r':
            if M == I or not is_rotation(M) or not cycle_fair(m, path, j, T, (M, tau)):
                raise CheckError('invalid W2r')
            return
        if kind == 'W3':
            if M != I or tau == (0, 0) or not cycle_fair(m, path, j, T, (M, tau)):
                raise CheckError('invalid W3')
            if not any(S != I and mapply(S, tau) != tau for S in stabilizer(kj)):
                raise CheckError('W3 without symmetry')
            return
        if kind == 'W5':
            # two fair translation cycles from this position, available for
            # every completion of T (no designer node inside), with
            # different velocities (Lemma velocity clash, general form)
            vel = []
            for cyc in leaf['cycles']:
                c2, p2 = cfg, path
                for op in cyc['chain']:
                    c2, p2 = apply_round(c2, T, p2, op)
                if not connected(counts_of(c2)):
                    raise CheckError('W5 cycle ends disconnected')
                jj = cyc['j']
                if not (0 <= jj < len(p2) - 1):
                    raise CheckError('W5 cycle refers to an invalid path index')
                rel2 = relation(p2[jj][0], p2[-1][0])
                if rel2 is None or rel2[0] != I or rel2[1] == (0, 0):
                    raise CheckError('W5 cycle is not a translation return')
                if not cycle_fair(m, p2, jj, T, rel2):
                    raise CheckError('W5 cycle is not fair')
                vel.append((rel2[1], len(p2) - 1 - jj))
            if len(vel) != 2:
                raise CheckError('W5 needs two cycles')
            (t1, m1), (t2, m2) = vel
            if (t1[0] * m2, t1[1] * m2) == (t2[0] * m1, t2[1] * m1):
                raise CheckError('W5 cycles have the same velocity')
            return
        raise CheckError('unknown leaf')

    def walk(cfg, T, path, node):
        cnt = counts_of(cfg)
        if 'leaf' in node:
            leaf_ok(cfg, T, path, node)
            stats[node['leaf']] += 1
            return
        if not connected(cnt):
            raise CheckError('expanding a disconnected configuration')
        if 'and' in node:
            V = tuple(node['and'])
            if V in T:
                raise CheckError('AND on an assigned view')
            if not any(view_of(cfg, cnt, r)[0] == V for r in range(len(cfg))):
                raise CheckError('AND on a view not present')
            branches = {}
            for ch, sub in node['branches'].items():
                if isinstance(ch, str) and ch not in (STAY, BUDDY):
                    ch = int(ch)
                branches[ch] = sub
            if set(branches) != set(choices(V)):
                raise CheckError('AND does not cover all choices')
            for ch, sub in branches.items():
                T2 = dict(T)
                T2[V] = ch
                walk(cfg, T2, path, sub)
            return
        cfg2, path2 = apply_round(cfg, T, path, node['or'])
        walk(cfg2, T, path2, node['next'])

    walk(cfg0, {}, path, cert)
    return dict(stats)


def cert_size(node):
    if 'leaf' in node:
        return 1
    if 'and' in node:
        return 1 + sum(cert_size(s) for s in node['branches'].values())
    return 1 + cert_size(node['next'])


def jsonable(node):
    if 'leaf' in node:
        return node
    if 'and' in node:
        return {'and': list(node['and']),
                'branches': {str(k): jsonable(v) for k, v in node['branches'].items()}}
    return {'or': node['or'], 'next': jsonable(node['next'])}


C_INIT_3 = ((0, 0), (0, 0), (1, 0), (2, 0), (2, -1), (2, -1))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--m', type=int, default=2)
    ap.add_argument('--sched', choices=['fsync', 'ssync'], default='ssync')
    ap.add_argument('--maxdepth', type=int, default=10)
    ap.add_argument('--json', type=str, default=None)
    ap.add_argument('--cinit', action='store_true', help='only the configuration C_init of three pairbots')
    args = ap.parse_args()
    m = args.m
    if args.cinit:
        classes = [pairs_of(C_INIT_3)]
        m = 3
    else:
        classes = initial_classes(m)
    print(f"m = {m} pairbots, scheduler {args.sched}: {len(classes)} connected initial configurations up to isometry")
    results = []
    unresolved = 0
    agg = defaultdict(int)
    t0 = time.time()
    for idx, ps in enumerate(classes):
        cfg0 = cfg_from_pairs(ps)
        S = Search(m, args.sched, args.maxdepth)
        t1 = time.time()
        depth, cert = S.run(cfg0)
        dt = time.time() - t1
        if cert is None:
            unresolved += 1
            print(f"  #{idx:3d} {ps}: UNRESOLVED (depth<={args.maxdepth}, {S.nodes} nodes, {dt:.1f}s)")
            results.append({'idx': idx, 'config': ps, 'result': None, 'search_nodes': S.nodes, 'time': dt})
            continue
        st = check_certificate(m, cfg0, cert, args.sched)
        for k, v in st.items():
            agg[k] += v
        print(f"  #{idx:3d} {ps}: depth {depth}, cert {cert_size(cert)} nodes, leaves {st}, "
              f"{S.nodes} nodes, {dt:.2f}s")
        results.append({'idx': idx, 'config': ps, 'depth': depth, 'leaves': st,
                        'cert_nodes': cert_size(cert), 'search_nodes': S.nodes,
                        'time': dt, 'cert': jsonable(cert)})
    print(f"Total {time.time() - t0:.1f}s, {unresolved} unresolved, leaves {dict(agg)}, "
          f"max depth {max((r['depth'] for r in results if r.get('depth')), default=0)}, "
          f"max cert {max((r['cert_nodes'] for r in results if r.get('cert_nodes')), default=0)}")
    if args.json:
        with open(args.json, 'w', encoding='utf-8') as f:
            json.dump({'m': m, 'sched': args.sched, 'maxdepth': args.maxdepth, 'results': results}, f)
    return 0 if unresolved == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
