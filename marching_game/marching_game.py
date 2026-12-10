#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
marching_game.py
================
Exhaustive game search for the impossibility of *perpetual marching* by n
unoriented LCM-robots (visibility range 1, weak multiplicity detection, no
agreement on axes nor chirality) on the triangular grid under a fair SSYNC
scheduler.

Model
-----
* Grid: axial coordinates, the six unit directions are DIRS; two points are
  adjacent iff their difference is in DIRS.
* Configuration: a tuple of n points (one per robot id).  Robots are
  anonymous; the multiset of points is what an algorithm can depend on.
* View of a robot at p: (count(p), count(p+d_0), ..., count(p+d_5)) with
  counts truncated to {0,1,2} (weak multiplicity).  Because the robots have
  no agreement, the algorithm sees the view in an arbitrary local frame, i.e.
  up to the 12 isometries of the grid fixing p.  A *rule table* T maps a
  canonical view to an action in {STAY} U {0..5} (a direction in the
  canonical frame).  For a robot whose actual view is V, the destinations
  consistent with T are { g(a) : g in D6, g^{-1}(V) = canonical(V) } -- the
  adversary chooses among them (it controls the local frames).

Game
----
Position: (configuration, partial rule table T, path of configurations).
* OR (adversary) nodes: choose a nonempty set S of occupied points to
  activate.  All robots on an activated point have the same view and are
  given the same frame, so they move together.  For every activated point
  whose rule is a move, the adversary chooses one consistent destination.
  (SSYNC: all activated robots take their snapshot before anybody moves.)
* AND (algorithm) nodes: when an activated point has a view whose rule is
  not yet fixed, the algorithm fixes it.  Distinct choices are STAY plus one
  representative per orbit of {0..5} under the stabilizer of the view
  (choices in the same orbit have the same set of consistent destinations).

Adversary wins (i.e. the algorithm does NOT solve perpetual marching from
the initial configuration) at
  W1  deadlock       every occupied point has rule STAY.
  W2  bounded cycle  the absolute configuration repeats and the cycle is
                     fair: every robot is activated in the cycle or can be
                     activated harmlessly (its rule is STAY in some
                     configuration of the cycle), up to the relabelling of
                     robots induced by one pass of the cycle.
  W2r rotated cycle  the configuration returns to a rotated copy of an
                     earlier one (fair): repeating the rotated strategy m
                     times (m = order of the rotation) returns exactly to
                     the earlier configuration, since the sum of a rotation
                     orbit of the offset vanishes.
  W3  velocity clash the configuration returns to a translate (offset o != 0)
                     of an earlier configuration C whose symmetry group
                     contains s with s(o) != o: the s-image of the cycle is a
                     fair cycle from C with a different velocity, so a
                     non-periodic alternation of the two cycles is a fair
                     execution that is not a marching execution.
  W4  disconnection  the configuration becomes disconnected (perpetual
                     marching is required to keep the configuration
                     connected).
A fair return to a translate of an earlier configuration without W3, or to a
reflected copy, is a potential marching execution: it is a non-win leaf for
the adversary (the search backtracks).

Soundness relies only on (i) every adversary option being legal, (ii) every
AND node covering all distinct choices of the algorithm, (iii) the win
conditions.  Depth limits, cuts and the certificate cache only make the
adversary weaker; every certificate (searched or reused from the cache) is
re-verified by the checker before it is accepted.

Usage
-----
  python marching_game.py --n 6 [--maxdepth 10] [--json out.json]
                          [--shard i/N] [--k K] [-v]
"""
import sys
import json
import time
import argparse
import itertools
from collections import defaultdict

# ----------------------------------------------------------------------
# Geometry
# ----------------------------------------------------------------------
DIRS = [(1, 0), (0, 1), (-1, 1), (-1, 0), (0, -1), (1, -1)]
DIR_INDEX = {d: i for i, d in enumerate(DIRS)}
STAY = 'S'

I = (1, 0, 0, 1)
ROT = (0, -1, 1, 1)   # (x,y) -> (-y, x+y): rotation by 60 degrees
REF = (0, 1, 1, 0)    # (x,y) -> (y, x):    a reflection


def mapply(M, p):
    a, b, c, d = M
    return (a * p[0] + b * p[1], c * p[0] + d * p[1])


def mmul(M, N):      # M o N
    a, b, c, d = M
    e, f, g, h = N
    return (a * e + b * g, a * f + b * h, c * e + d * g, c * f + d * h)


def _gen_group():
    G = {I}
    frontier = [I]
    while frontier:
        M = frontier.pop()
        for X in (ROT, REF):
            N = mmul(X, M)
            if N not in G:
                G.add(N)
                frontier.append(N)
    return sorted(G)


GROUP = _gen_group()
assert len(GROUP) == 12
for M in GROUP:
    for d in DIRS:
        assert mapply(M, d) in DIR_INDEX, "isometry must permute the six directions"
PERM = {M: tuple(DIR_INDEX[mapply(M, d)] for d in DIRS) for M in GROUP}


def is_rotation(M):
    a, b, c, d = M
    return a * d - b * c == 1


def order_of(M):
    k, N = 1, M
    while N != I:
        N = mmul(M, N)
        k += 1
    return k


def nbr(p, i):
    d = DIRS[i]
    return (p[0] + d[0], p[1] + d[1])


# ----------------------------------------------------------------------
# Views
# ----------------------------------------------------------------------
_view_cache = {}


def canon_view(selfc, nb):
    """Return (canonical view, outcomes) for the actual global view (selfc, nb).
    outcomes[a] = frozenset of global direction indices a robot with this view
    may move to when the rule for the canonical view is the canonical
    direction a (one element per consistent local frame)."""
    key = (selfc, nb)
    r = _view_cache.get(key)
    if r is not None:
        return r
    locals_ = []
    best = None
    for M in GROUP:
        pm = PERM[M]
        L = (selfc,) + tuple(nb[pm[i]] for i in range(6))
        locals_.append((L, pm))
        if best is None or L < best:
            best = L
    frames = [pm for L, pm in locals_ if L == best]
    outcomes = {a: frozenset(pm[a] for pm in frames) for a in range(6)}
    r = (best, outcomes)
    _view_cache[key] = r
    return r


_choice_cache = {}


def choices(V):
    """Distinct choices of the algorithm for canonical view V."""
    r = _choice_cache.get(V)
    if r is not None:
        return r
    _, outc = canon_view(V[0], V[1:])
    reps = []
    seen = set()
    for a in range(6):
        o = outc[a]
        if o not in seen:
            seen.add(o)
            reps.append(a)
    r = [STAY] + reps
    _choice_cache[V] = r
    return r


# ----------------------------------------------------------------------
# Configurations
# ----------------------------------------------------------------------
def counts_of(cfg):
    c = {}
    for p in cfg:
        c[p] = c.get(p, 0) + 1
    return c


def view_of(cnt, p):
    selfc = min(2, cnt[p])
    nb = tuple(min(2, cnt.get(nbr(p, i), 0)) for i in range(6))
    return selfc, nb


def connected(cnt):
    pts = list(cnt)
    if not pts:
        return True
    seen = {pts[0]}
    stack = [pts[0]]
    while stack:
        p = stack.pop()
        for i in range(6):
            q = nbr(p, i)
            if q in cnt and q not in seen:
                seen.add(q)
                stack.append(q)
    return len(seen) == len(pts)


def norm(ms):
    x0, y0 = ms[0]
    return tuple((x - x0, y - y0) for x, y in ms)


def transform(ms, M):
    return tuple(sorted(mapply(M, p) for p in ms))


_class_cache = {}


def class_key(ms):
    r = _class_cache.get(ms)
    if r is None:
        r = min(norm(transform(ms, M)) for M in GROUP)
        if len(_class_cache) >= 2000000:
            _class_cache.clear()
        _class_cache[ms] = r
    return r


def stabilizer(ms):
    nm = norm(ms)
    return [M for M in GROUP if norm(transform(ms, M)) == nm]


def relations(ms_a, ms_b):
    """All (M, tau) with M(ms_a) + tau == ms_b (as multisets)."""
    out = []
    for M in GROUP:
        t = transform(ms_a, M)
        tau = (ms_b[0][0] - t[0][0], ms_b[0][1] - t[0][1])
        if all((p[0] + tau[0], p[1] + tau[1]) == q for p, q in zip(t, ms_b)):
            out.append((M, tau))
    return out


def relation(ms_a, ms_b):
    """A relation (M, tau) with M(ms_a) + tau == ms_b, preferring a pure
    translation, then a rotation, then a reflection (when the configuration
    is symmetric several relations exist; the preferred one is the one that
    gives the adversary the strongest conclusion)."""
    rels = relations(ms_a, ms_b)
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
# Enumeration of connected initial configurations (up to isometry)
# ----------------------------------------------------------------------
def connected_point_sets(k):
    """All connected sets of k grid points up to isometry+translation."""
    level = {((0, 0),)}
    for _ in range(k - 1):
        nxt = set()
        for s in level:
            sset = set(s)
            for p in s:
                for i in range(6):
                    q = nbr(p, i)
                    if q not in sset:
                        ms = tuple(sorted(sset | {q}))
                        nxt.add(class_key(ms))
        level = nxt
    return sorted(level)


def compositions(n, k):
    if k == 1:
        yield (n,)
        return
    for first in range(1, n - k + 2):
        for rest in compositions(n - first, k - 1):
            yield (first,) + rest


def initial_classes(n):
    """Connected configurations of n robots up to isometry, grouped by the
    number k of occupied points.  Returns dict k -> sorted list of canonical
    multisets (sorted tuples of points with repetition)."""
    out = {}
    for k in range(1, n + 1):
        seen = set()
        for pts in connected_point_sets(k):
            for comp in compositions(n, k):
                ms = []
                for p, c in zip(pts, comp):
                    ms.extend([p] * c)
                seen.add(class_key(tuple(sorted(ms))))
        out[k] = sorted(seen)
    return out


# ----------------------------------------------------------------------
# Fairness of a cycle path[j] .. path[-1]
# ----------------------------------------------------------------------
def cycle_fair(n, path, j, T, rel):
    end = len(path) - 1
    covered = set()
    for i in range(j + 1, end + 1):
        covered |= path[i][2]          # activation producing config i
    for i in range(j, end + 1):
        covered |= path[i][3]          # harmless activations at config i
    for i in range(j, end + 1):
        cfg = path[i][1]
        cnt = counts_of(cfg)
        for r, p in enumerate(cfg):
            if r not in covered and T.get(canon_view(*view_of(cnt, p))[0]) == STAY:
                covered.add(r)
    if len(covered) == n:
        return True
    # relabelling induced by one pass of the cycle
    cfgj, cfge = path[j][1], path[end][1]
    if rel is None:
        f = lambda p: p
    else:
        M, tau = rel
        f = lambda p: (mapply(M, p)[0] + tau[0], mapply(M, p)[1] + tau[1])
    by_pos = defaultdict(list)
    for r, p in enumerate(cfge):
        by_pos[p].append(r)
    used = defaultdict(int)
    pi = {}
    for r, p in enumerate(cfgj):
        q = f(p)
        pi[r] = by_pos[q][used[q]]
        used[q] += 1
    seen = set()
    for r in range(n):
        if r in seen:
            continue
        orb = []
        x = r
        while x not in seen:
            seen.add(x)
            orb.append(x)
            x = pi[x]
        if not any(y in covered for y in orb):
            return False
    return True


# ----------------------------------------------------------------------
# Certificate checker: replays a strategy tree from a given position and
# re-verifies every step.  Leaves carry absolute path indices 'j'.
# ----------------------------------------------------------------------
class CheckError(Exception):
    pass


class Checker:
    def __init__(self, n):
        self.n = n
        self.stats = None

    def leaf_ok(self, cfg, T, path, leaf):
        cnt = counts_of(cfg)
        kind = leaf['leaf']
        if kind == 'W4':
            if connected(cnt):
                raise CheckError('W4 but connected')
            return
        if not connected(cnt):
            raise CheckError(kind + ' on a disconnected configuration')
        if kind == 'W1':
            for p in cnt:
                if T.get(canon_view(*view_of(cnt, p))[0]) != STAY:
                    raise CheckError('W1 but some rule is not STAY')
            return
        j = leaf['j']
        if not (0 <= j < len(path) - 1):
            raise CheckError('leaf refers to an invalid path index')
        kj = path[j][0]
        msn = path[-1][0]
        if kind == 'W2':
            if kj != msn:
                raise CheckError('W2 but configurations differ')
            if not cycle_fair(self.n, path, j, T, None):
                raise CheckError('W2 cycle is not fair')
            return
        rel = relation(kj, msn)
        if rel is None:
            raise CheckError(kind + ' but configurations are not isometric')
        M, tau = rel
        if kind == 'W2r':
            if M == I or not is_rotation(M):
                raise CheckError('W2r but relation is not a proper rotation')
            if not cycle_fair(self.n, path, j, T, (M, tau)):
                raise CheckError('W2r cycle is not fair')
            return
        if kind == 'W3':
            if M != I or tau == (0, 0):
                raise CheckError('W3 but relation is not a nonzero translation')
            if not any(Sg != I and mapply(Sg, tau) != tau for Sg in stabilizer(kj)):
                raise CheckError('W3 but no symmetry moves the offset')
            if not cycle_fair(self.n, path, j, T, (M, tau)):
                raise CheckError('W3 cycle is not fair')
            return
        raise CheckError('unknown leaf ' + kind)

    def walk(self, cfg, T, path, node):
        cnt = counts_of(cfg)
        if 'leaf' in node:
            self.leaf_ok(cfg, T, path, node)
            self.stats['leaves'][node['leaf']] += 1
            return
        if not connected(cnt):
            raise CheckError('expanding a disconnected configuration')
        if 'and' in node:
            V = tuple(node['and'])
            if V in T:
                raise CheckError('AND node on an assigned view')
            if not any(canon_view(*view_of(cnt, p))[0] == V for p in cnt):
                raise CheckError('AND node on a view not present')
            # branch keys may come from JSON (strings): normalize them
            branches = {}
            for ch, sub in node['branches'].items():
                if isinstance(ch, str) and ch != STAY:
                    if not ch.lstrip('-').isdigit():
                        raise CheckError('AND node with an invalid choice ' + repr(ch))
                    ch = int(ch)
                if ch in branches:
                    raise CheckError('AND node with a duplicated choice')
                branches[ch] = sub
            if set(branches) != set(choices(V)):
                raise CheckError('AND node does not cover all choices')
            self.stats['and_nodes'] += 1
            for ch, sub in branches.items():
                T2 = dict(T)
                T2[V] = ch
                self.walk(cfg, T2, path, sub)
            return
        op = node['or']
        act = [tuple(p) for p in op['activate']]
        if not act or any(p not in cnt for p in act) or len(set(act)) != len(act):
            raise CheckError('illegal activation set')
        views = {p: canon_view(*view_of(cnt, p)) for p in act}
        for p in act:
            if views[p][0] not in T:
                raise CheckError('activated point with unassigned view')
        ids = frozenset(r for r, p in enumerate(cfg) if p in act)
        self.stats['or_nodes'] += 1
        if op.get('noop'):
            if any(T[views[p][0]] != STAY for p in act):
                raise CheckError('noop round with a moving robot')
            last = path[-1]
            path2 = path[:-1] + [(last[0], last[1], last[2], last[3] | ids, last[4])]
            self.walk(cfg, T, path2, node['next'])
            return
        moves = {tuple(p): d for p, d in op['moves']}
        for p in act:
            a = T[views[p][0]]
            if a == STAY:
                if p in moves:
                    raise CheckError('STAY point listed as mover')
            else:
                if p not in moves:
                    raise CheckError('moving point not listed')
                if moves[p] not in views[p][1][a]:
                    raise CheckError('destination not consistent with the rule')
        if set(moves) - set(act):
            raise CheckError('mover not activated')
        cfg2 = list(cfg)
        for r, pp in enumerate(cfg):
            if pp in moves:
                cfg2[r] = nbr(pp, moves[pp])
        cfg2 = tuple(cfg2)
        ms2 = tuple(sorted(cfg2))
        self.walk(cfg2, T, path + [(ms2, cfg2, ids, frozenset(), class_key(ms2))], node['next'])

    def verify(self, cfg, T, path, cert):
        """Verify cert from position (cfg, T, path); return stats or raise."""
        self.stats = {'leaves': defaultdict(int), 'and_nodes': 0, 'or_nodes': 0}
        self.walk(cfg, T, path, cert)
        return self.stats

    def ok(self, cfg, T, path, cert):
        try:
            self.verify(cfg, T, path, cert)
            return True
        except CheckError:
            return False


def check_certificate(n, cfg0, cert):
    ms = tuple(sorted(cfg0))
    path = [(ms, cfg0, frozenset(), frozenset(), class_key(ms))]
    return Checker(n).verify(cfg0, {}, path, cert)


# ----------------------------------------------------------------------
# Certificate utilities
# ----------------------------------------------------------------------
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


def transform_cert(node, M, tau, jshift):
    """Apply the isometry p -> M p + tau to a certificate and shift the
    absolute path indices of its leaves by jshift."""
    def tp(p):
        q = mapply(M, p)
        return (q[0] + tau[0], q[1] + tau[1])
    if 'leaf' in node:
        nd = {'leaf': node['leaf']}
        if 'j' in node:
            nd['j'] = node['j'] + jshift
        return nd
    if 'and' in node:
        return {'and': node['and'],
                'branches': {ch: transform_cert(sub, M, tau, jshift)
                             for ch, sub in node['branches'].items()}}
    op = node['or']
    nop = {'activate': sorted(tp(tuple(p)) for p in op['activate'])}
    if op.get('noop'):
        nop['noop'] = True
    else:
        nop['moves'] = [[tp(tuple(p)), PERM[M][d]] for p, d in op['moves']]
    return {'or': nop, 'next': transform_cert(node['next'], M, tau, jshift)}


def analyze_cert(cfg, T, node, touched, and_views, minj):
    """Collect the views of all occupied points of every configuration visited
    by the certificate (touched), the views it branches on (and_views) and
    the minimal path index referenced by its leaves."""
    cnt = counts_of(cfg)
    for p in cnt:
        touched.add(canon_view(*view_of(cnt, p))[0])
    if 'leaf' in node:
        return min(minj, node.get('j', minj))
    if 'and' in node:
        and_views.add(tuple(node['and']))
        for sub in node['branches'].values():
            minj = analyze_cert(cfg, T, sub, touched, and_views, minj)
        return minj
    op = node['or']
    if op.get('noop'):
        return analyze_cert(cfg, T, node['next'], touched, and_views, minj)
    moves = {tuple(p): d for p, d in op['moves']}
    cfg2 = tuple(nbr(pp, moves[pp]) if pp in moves else pp for pp in cfg)
    return analyze_cert(cfg2, T, node['next'], touched, and_views, minj)


# ----------------------------------------------------------------------
# The search
# ----------------------------------------------------------------------
class Search:
    def __init__(self, n, maxdepth=10, verbose=False, use_memo=True):
        self.n = n
        self.maxdepth = maxdepth
        self.verbose = verbose
        self.nodes = 0
        self.use_memo = use_memo
        self.memo = defaultdict(list)     # class_key -> list of stored certificates
        self.memo_hits = 0
        self.memo_stores = 0
        self.use_fail_memo = True
        self.fail_memo = {}               # (class, T, noop) -> largest limit known to fail
        self.fail_memo_cap = 500000
        self.fail_hits = 0
        self.minj = 10 ** 9               # smallest path index referenced below the current node
        self.checker = Checker(n)

    # ---- canonical key of the harmless activations stored at a path entry --
    @staticmethod
    def noop_key(entry):
        ms, cfg, prod, noop, cls = entry
        if not noop:
            return ()
        pts = sorted({cfg[r] for r in noop})
        best = None
        for M in GROUP:
            t = transform(ms, M)
            if norm(t) != cls:
                continue
            ox, oy = t[0]
            q = tuple(sorted((mapply(M, p)[0] - ox, mapply(M, p)[1] - oy) for p in pts))
            if best is None or q < best:
                best = q
        return best

    # ---- terminal tests ------------------------------------------------
    def terminal(self, cfg, cnt, views, T, path):
        """Return a leaf dict if the position is terminal for the adversary,
        'CUT' if it is a non-win leaf (potential marching), else None."""
        if not connected(cnt):
            return {'leaf': 'W4'}
        ms, cur_cls = path[-1][0], path[-1][4]
        for j in range(len(path) - 1):
            kj, cfgj, _, _, clsj = path[j]
            if clsj != cur_cls:
                continue
            if j < self.minj:
                self.minj = j         # this position depends on the path
            if kj == ms:
                if cycle_fair(self.n, path, j, T, None):
                    return {'leaf': 'W2', 'j': j}
                continue
            M, tau = relation(kj, ms)
            if not cycle_fair(self.n, path, j, T, (M, tau)):
                continue              # the missing robots may be covered later
            if M == I:
                for S in stabilizer(kj):
                    if S != I and mapply(S, tau) != tau:
                        return {'leaf': 'W3', 'j': j}
                return 'CUT'          # fair translation cycle: potential marching
            if is_rotation(M):
                return {'leaf': 'W2r', 'j': j}
            continue                  # fair reflected return: keep searching
                                      # (the mirrored second pass may return
                                      # exactly or give a velocity clash)
        if all(T.get(views[p][0]) == STAY for p in cnt):
            return {'leaf': 'W1'}
        return None

    # ---- certificate cache ---------------------------------------------
    def memo_lookup(self, cfg, T, path):
        ms, cls = path[-1][0], path[-1][4]
        root = len(path) - 1
        for ent in self.memo.get(cls, ()):
            cons, andv = ent['constraints'], ent['and_views']
            if any(T.get(V) != a for V, a in cons.items()):
                continue
            if any(V in T for V in andv):
                continue
            for M, tau in relations(ent['ms'], ms):
                cert = transform_cert(ent['cert'], M, tau, root)
                if self.checker.ok(cfg, T, path, cert):
                    self.memo_hits += 1
                    return cert
        return None

    def memo_store(self, cfg, T, path, cert):
        root = len(path) - 1
        touched, andv = set(), set()
        minj = analyze_cert(cfg, T, cert, touched, andv, root)
        if minj < root:
            return                    # depends on the path before this node
        cons = {V: T[V] for V in touched if V in T}
        rel = transform_cert(cert, I, (0, 0), -root)
        lst = self.memo[path[-1][4]]
        if len(lst) < 200:
            lst.append({'ms': path[-1][0], 'cert': rel, 'constraints': cons,
                        'and_views': frozenset(andv)})
            self.memo_stores += 1

    # ---- OR node -------------------------------------------------------
    def solve(self, cfg, T, path, limit):
        """OR node.  self.minj records the smallest path index that the
        terminal tests of this node or of its descendants referred to; a
        failure is cached only if nothing before this node was referred to
        (then it holds for every path leading to this position)."""
        self.nodes += 1
        root = len(path) - 1
        saved_minj = self.minj
        self.minj = 10 ** 9
        res = self._solve(cfg, T, path, limit, root)
        self.minj = min(saved_minj, self.minj)
        return res

    def _solve(self, cfg, T, path, limit, root):
        cnt = counts_of(cfg)
        views = {p: canon_view(*view_of(cnt, p)) for p in cnt}
        t = self.terminal(cfg, cnt, views, T, path)
        if t == 'CUT':
            return None
        if t is not None:
            return t
        if self.use_memo:
            c = self.memo_lookup(cfg, T, path)
            if c is not None:
                return c
        if limit <= 0:
            return None
        cand = [p for p in sorted(cnt) if T.get(views[p][0]) != STAY]
        if not cand:
            return None
        fkey = None
        if self.use_fail_memo:
            fkey = (path[-1][4], frozenset(T.items()), self.noop_key(path[-1]))
            if self.fail_memo.get(fkey, -1) >= limit:
                self.fail_hits += 1
                return None
        res = self.explore(cfg, cnt, views, T, path, limit, cand)
        if res is not None:
            if self.use_memo:
                self.memo_store(cfg, T, path, res)
            return res
        if fkey is not None and self.minj >= root:
            if len(self.fail_memo) >= self.fail_memo_cap:
                self.fail_memo.clear()
            if self.fail_memo.get(fkey, -1) < limit:
                self.fail_memo[fkey] = limit
        return None

    def explore(self, cfg, cnt, views, T, path, limit, cand):
        last = path[-1][2]
        lastpts = {cfg[r] for r in last} if last else set()
        options = [(p,) for p in cand]
        if len(cand) > 1:
            options.append(tuple(cand))
            for size in range(2, len(cand)):
                options.extend(itertools.combinations(cand, size))

        def key(S):
            unassigned = len({views[p][0] for p in S if views[p][0] not in T})
            return (unassigned, not any(p in lastpts for p in S),
                    0 if len(S) == 1 else (1 if len(S) == len(cand) else 2), len(S))
        options.sort(key=key)
        for S in options:
            res = self.expand(cfg, cnt, views, T, path, limit, S)
            if res is not None:
                return res
        return None

    # ---- AND nodes for unassigned views, then OR over destinations --------
    def expand(self, cfg, cnt, views, T, path, limit, S):
        for p in S:
            V = views[p][0]
            if V not in T:
                node = {'and': V, 'branches': {}}
                for ch in choices(V):
                    T2 = dict(T)
                    T2[V] = ch
                    res = self.expand(cfg, cnt, views, T2, path, limit, S)
                    if res is None:
                        return None
                    node['branches'][ch] = res
                return node
        movers = [p for p in S if T[views[p][0]] != STAY]
        ids_S = frozenset(r for r, p in enumerate(cfg) if p in S)
        if not movers:
            # a round in which nothing moves (every activated rule is STAY):
            # the configuration is unchanged and T has grown, so this cannot
            # loop; it is not a step and does not consume the depth limit
            last = path[-1]
            path2 = path[:-1] + [(last[0], last[1], last[2], last[3] | ids_S, last[4])]
            res = self.solve(cfg, T, path2, limit)
            if res is None:
                return None
            return {'or': {'activate': sorted(S), 'noop': True}, 'next': res}
        dest_lists = []
        for p in movers:
            V, outc = views[p]
            dest_lists.append(sorted(outc[T[V]]))
        for combo in itertools.product(*dest_lists):
            cfg2 = list(cfg)
            for p, d in zip(movers, combo):
                q = nbr(p, d)
                for r, pp in enumerate(cfg):
                    if pp == p:
                        cfg2[r] = q
            cfg2 = tuple(cfg2)
            ms2 = tuple(sorted(cfg2))
            entry = (ms2, cfg2, ids_S, frozenset(), class_key(ms2))
            res = self.solve(cfg2, T, path + [entry], limit - 1)
            if res is not None:
                return {'or': {'activate': sorted(S),
                               'moves': [[p, d] for p, d in zip(movers, combo)]},
                        'next': res}
        return None

    # ---- driver ----------------------------------------------------------
    def run(self, cfg0, T0=None):
        """Search from cfg0; T0 is an optional partial rule table that the
        designer has already committed to (used by run_split.py)."""
        ms = tuple(sorted(cfg0))
        path = [(ms, cfg0, frozenset(), frozenset(), class_key(ms))]
        for limit in range(1, self.maxdepth + 1):
            n0 = self.nodes
            res = self.solve(cfg0, dict(T0) if T0 else {}, path, limit)
            if self.verbose:
                print(f"    depth {limit}: {self.nodes - n0} nodes, memo hits {self.memo_hits}",
                      file=sys.stderr)
            if res is not None:
                return limit, res
        return None, None


# ----------------------------------------------------------------------
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--n', type=int, default=6)
    ap.add_argument('--maxdepth', type=int, default=10)
    ap.add_argument('--json', type=str, default=None)
    ap.add_argument('--k', type=int, default=None, help='only k-point configurations')
    ap.add_argument('--shard', type=str, default=None, help='i/N: process classes with index %% N == i')
    ap.add_argument('--no-memo', action='store_true', help='disable the certificate cache')
    ap.add_argument('--no-fail-memo', action='store_true', help='disable the failure cache')
    ap.add_argument('-v', '--verbose', action='store_true')
    args = ap.parse_args()
    n = args.n
    shard_i, shard_n = 0, 1
    if args.shard:
        shard_i, shard_n = (int(x) for x in args.shard.split('/'))

    classes = initial_classes(n)
    print(f"n = {n}: connected configuration classes by number of occupied points:")
    print("   " + "  ".join(f"k={k}:{len(v)}" for k, v in classes.items()) +
          f"  total={sum(len(v) for v in classes.values())}")

    results = []
    t0 = time.time()
    total_nodes = 0
    unresolved = []
    memo = Search(n, args.maxdepth, args.verbose, use_memo=not args.no_memo)
    memo.use_fail_memo = not args.no_fail_memo
    gidx = -1
    for k, lst in classes.items():
        for idx, ms in enumerate(lst):
            gidx += 1
            if args.k is not None and k != args.k:
                continue
            if gidx % shard_n != shard_i:
                continue
            cfg0 = tuple(ms)
            S = memo
            S.nodes = 0
            S.memo_hits = 0
            S.fail_hits = 0
            t1 = time.time()
            depth, cert = S.run(cfg0)
            dt = time.time() - t1
            total_nodes += S.nodes
            if cert is None:
                unresolved.append((k, idx, ms))
                print(f"  k={k} #{idx:3d} {ms}: UNRESOLVED (depth<={args.maxdepth}, "
                      f"{S.nodes} nodes, {dt:.1f}s)", flush=True)
                results.append({'k': k, 'idx': idx, 'config': ms, 'result': None,
                                'search_nodes': S.nodes, 'time': dt})
                continue
            st = check_certificate(n, cfg0, cert)
            leaves = dict(st['leaves'])
            print(f"  k={k} #{idx:3d} {ms}: depth {depth}, cert {cert_size(cert)} nodes, "
                  f"leaves {leaves}, search {S.nodes} nodes, memo hits {S.memo_hits}, "
                  f"fail hits {S.fail_hits}, {dt:.2f}s", flush=True)
            results.append({'k': k, 'idx': idx, 'config': ms, 'depth': depth,
                            'leaves': leaves, 'cert_nodes': cert_size(cert),
                            'search_nodes': S.nodes, 'memo_hits': S.memo_hits,
                            'fail_hits': S.fail_hits,
                            'time': dt, 'cert': jsonable(cert)})
    print(f"\nTotal: {time.time() - t0:.1f}s, {total_nodes} search nodes, "
          f"{len(unresolved)} unresolved, memo stores {memo.memo_stores}")
    agg = defaultdict(int)
    for r in results:
        if r.get('leaves'):
            for kind, c in r['leaves'].items():
                agg[kind] += c
    print("Leaf types over all certificates:", dict(agg))
    maxd = max((r['depth'] for r in results if r.get('depth')), default=0)
    print("Maximum depth:", maxd)
    if args.json:
        with open(args.json, 'w', encoding='utf-8') as f:
            json.dump({'n': n, 'maxdepth': args.maxdepth, 'shard': args.shard,
                       'results': results}, f)
        print("certificates written to", args.json)
    return 0 if not unresolved else 1


if __name__ == '__main__':
    sys.exit(main())
