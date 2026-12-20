#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
make_plot_data.py -- data files for the plots of the article.

Reads the result files of the game search (results_n1 ... results_n6 of
the directory marching_game) and re-runs the exhaustive simulation of the
7-pairbots-gathering algorithm, and writes

  figures/data/scaling.dat        per-n totals of the search
  figures/data/depth_hist.dat     number of strategy trees by depth
  figures/data/leaves.dat         share of the winning situations [%]
  figures/data/time_rank_n6.dat   per-configuration cost for n = 6
  figures/data/gather_hist.dat    histogram of the rounds to gather
  figures/data/gather_diam.dat    rounds by diameter of the initial set
  figures/data/stats.json         all numbers quoted in the text

  python tools/make_plot_data.py  [<path to the directory marching_game>]

Without an argument the directory is looked for next to the directory that
contains tools/ (the layout of the repository).
"""
import os
import sys
import glob
import json
import statistics

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, '..', 'figures', 'data')
MG = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, '..', '..', 'marching_game')
MG = os.path.abspath(MG)
if not os.path.isfile(os.path.join(MG, 'marching_game.py')):
    sys.exit('marching_game.py not found in ' + MG + '; pass the directory as the first argument')
sys.path.insert(0, MG)
os.makedirs(OUT, exist_ok=True)

stats = {}


def write(name, header, rows):
    with open(os.path.join(OUT, name), 'w', encoding='utf-8', newline='\n') as f:
        f.write(' '.join(header) + '\n')
        for r in rows:
            f.write(' '.join(str(x) for x in r) + '\n')
    print('wrote', name, len(rows), 'rows')


# ---------------------------------------------------------------- search
def tree_depth(tree):
    """Largest number of steps (rounds in which a robot moves) on a path
    from the root to a leaf.  The field 'depth' of a record is something
    else: the limit of the iterative deepening at which the tree was found.
    A tree can be deeper than that limit, because subtrees taken from the
    certificate cache are not subject to it."""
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


per_n = {}
for n in range(1, 7):
    recs = []
    for f in sorted(glob.glob(os.path.join(MG, f'results_n{n}', 'k*_*.json'))):
        d = json.load(open(f, encoding='utf-8'))
        recs.extend(d['results'])
    assert recs and all(r.get('cert') is not None for r in recs), n
    for r in recs:
        r['limit'] = r['depth']
        r['depth'] = tree_depth(r['cert'])
        assert r['depth'] >= 1
    per_n[n] = recs

KINDS = ['W1', 'W4', 'W2', 'W2r', 'W3']       # deadlock, disconnection, cycle, rotated cycle, clash
rows = []
leaf_rows = []
stats['search'] = {}
for n, recs in per_n.items():
    leaves = {k: 0 for k in KINDS}
    for r in recs:
        for k, c in r['leaves'].items():
            leaves[k] += c
    tot_leaves = sum(leaves.values())
    s = {
        'classes': len(recs),
        'max_depth': max(r['depth'] for r in recs),
        'max_limit': max(r['limit'] for r in recs),
        'deeper_than_limit': sum(1 for r in recs if r['depth'] > r['limit']),
        'max_size': max(r['cert_nodes'] for r in recs),
        'tree_nodes': sum(r['cert_nodes'] for r in recs),
        'positions': sum(r['search_nodes'] for r in recs),
        'cpu_seconds': round(sum(r['time'] for r in recs), 1),
        'leaves': leaves,
        'by_k': {},
    }
    for r in recs:
        b = s['by_k'].setdefault(r['k'], {'classes': 0, 'cpu_seconds': 0.0, 'positions': 0})
        b['classes'] += 1
        b['cpu_seconds'] += r['time']
        b['positions'] += r['search_nodes']
    stats['search'][n] = s
    rows.append((n, s['classes'], s['tree_nodes'], s['positions'], max(s['cpu_seconds'], 0.01),
                 s['max_depth'], s['max_size']))
    leaf_rows.append((n,) + tuple(round(100.0 * leaves[k] / tot_leaves, 2) for k in KINDS))
write('scaling.dat', ['n', 'classes', 'treenodes', 'positions', 'cpusec', 'maxdepth', 'maxsize'], rows)
write('leaves.dat', ['n', 'deadlock', 'disconnection', 'cycle', 'rotcycle', 'clash'], leaf_rows)

maxd = max(s['max_depth'] for s in stats['search'].values())
rows = []
for dpt in range(1, maxd + 1):
    rows.append((dpt,) + tuple(sum(1 for r in per_n[n] if r['depth'] == dpt) for n in (4, 5, 6)))
write('depth_hist.dat', ['depth', 'n4', 'n5', 'n6'], rows)

recs6 = sorted(per_n[6], key=lambda r: -r['time'])
rows = []
for i, r in enumerate(recs6, 1):
    rows.append((i, max(round(r['time'], 3), 0.001), r['search_nodes'], r['cert_nodes'], r['k'],
                 1 if r.get('split') else 0))
write('time_rank_n6.dat', ['rank', 'cpusec', 'positions', 'treenodes', 'k', 'split'], rows)
tot6 = sum(r['time'] for r in recs6)
stats['n6_time'] = {
    'total_cpu_hours': round(tot6 / 3600, 1),
    'top5_share': round(sum(r['time'] for r in recs6[:5]) / tot6, 3),
    'top10_share': round(sum(r['time'] for r in recs6[:10]) / tot6, 3),
    'median_seconds': round(statistics.median(r['time'] for r in recs6), 2),
    'under_1min': sum(1 for r in recs6 if r['time'] < 60),
    'over_1h': sum(1 for r in recs6 if r['time'] > 3600),
    'over_10h': sum(1 for r in recs6 if r['time'] > 36000),
    'split': [{'k': r['k'], 'idx': r['idx'], 'jobs': r['jobs'], 'cpu_hours': round(r['time'] / 3600, 2),
               'positions': r['search_nodes'], 'depth': r['depth'], 'limit': r['limit'],
               'size': r['cert_nodes']}
              for r in per_n[6] if r.get('split')],
    'slowest': {'k': recs6[0]['k'], 'idx': recs6[0]['idx'], 'cpu_hours': round(recs6[0]['time'] / 3600, 1),
                'positions': recs6[0]['search_nodes']},
}

# pairbot variant
stats['pairbot'] = {}
for name in ('run_pb1_fsync', 'run_pb2_fsync', 'run_pb2_ssync'):
    p = os.path.join(MG, name + '.json')
    if os.path.exists(p):
        d = json.load(open(p, encoding='utf-8'))
        rs = d['results']
        leaves = {}
        for r in rs:
            for k, c in (r.get('leaves') or {}).items():
                leaves[k] = leaves.get(k, 0) + c
        stats['pairbot'][name] = {
            'classes': len(rs),
            'resolved': sum(1 for r in rs if r.get('cert') is not None),
            'max_depth': max(tree_depth(r['cert']) for r in rs if r.get('cert') is not None),
            'max_limit': max(r.get('depth', 0) for r in rs),
            'max_size': max(r.get('cert_nodes', 0) for r in rs),
            'positions': sum(r.get('search_nodes', 0) for r in rs),
            'cpu_seconds': round(sum(r.get('time', 0) for r in rs), 2),
            'leaves': leaves,
        }

# ------------------------------------------------------------- gathering
import check_7pairbots_gathering as g   # noqa: E402

# the 75 rules of the article: the rule file of the simulator
# (marching_game/data/completerules.txt, 76 rules) without its Rule 43,
# which never applies alone
rules = g.load_rulefile(os.path.join(HERE, 'data', 'gathering_rules_75.txt'))
inits = g.initial_sets(7)


def dist(u, v):
    dx, dy = u[0] - v[0], u[1] - v[1]
    return abs(dx) + abs(dy) if dx * dy >= 0 else max(abs(dx), abs(dy))


per = []
rule_use = {}
allstats = {}
for pts in inits:
    cfg0 = []
    for p in pts:
        cfg0 += [p, p]
    st = {}
    rounds, goal, cfg, problems = g.simulate(cfg0, rules, stats=st)
    assert goal and not problems, pts
    diam = max(dist(a, b) for a in pts for b in pts)
    per.append((rounds, st.get('moves', 0), diam))
    for no in st.get('used', ()):
        rule_use[no] = rule_use.get(no, 0) + 1
    allstats['max_mult'] = max(allstats.get('max_mult', 0), st.get('max_mult', 0))
    allstats['disconnected_rounds'] = allstats.get('disconnected_rounds', 0) + st.get('disconnected_rounds', 0)
    allstats['conflicts'] = allstats.get('conflicts', 0) + st.get('conflicts', 0)
    allstats['edge_collisions'] = allstats.get('edge_collisions', 0) + st.get('edge_collisions', 0)
    allstats['shared_point_rounds'] = allstats.get('shared_point_rounds', 0) + st.get('shared_rounds', 0)
    allstats['shared_point_executions'] = (allstats.get('shared_point_executions', 0)
                                           + (st.get('shared_rounds', 0) > 0))

rounds = sorted(r for r, _, _ in per)
moves = [m for _, m, _ in per]
BIN = 10
hist = {}
for r in rounds:
    hist[(r // BIN) * BIN] = hist.get((r // BIN) * BIN, 0) + 1
write('gather_hist.dat', ['lo', 'mid', 'count'],
      [(lo, lo + BIN / 2, hist.get(lo, 0)) for lo in range(0, (max(rounds) // BIN + 1) * BIN, BIN)])
rows = []
for dm in sorted({d for _, _, d in per}):
    rs = [r for r, _, d in per if d == dm]
    rows.append((dm, len(rs), round(statistics.mean(rs), 2), min(rs), max(rs), statistics.median(rs)))
write('gather_diam.dat', ['diam', 'count', 'mean', 'min', 'max', 'median'], rows)
stats['gathering'] = {
    'configs': len(inits), 'rules': len(rules),
    'rounds_max': max(rounds), 'rounds_min': min(rounds), 'rounds_total': sum(rounds),
    'rounds_mean': round(statistics.mean(rounds), 1), 'rounds_median': statistics.median(rounds),
    'moves_mean': round(statistics.mean(moves), 1), 'moves_max': max(moves), 'moves_min': min(moves),
    'rules_used': len(rule_use), 'least_used_rule_configs': min(rule_use.values()),
    'most_used_rule_configs': max(rule_use.values()),
    'by_diameter': {r[0]: {'count': r[1], 'mean': r[2], 'min': r[3], 'max': r[4]} for r in rows},
}
stats['gathering'].update(allstats)

with open(os.path.join(OUT, 'stats.json'), 'w', encoding='utf-8') as f:
    json.dump(stats, f, indent=1)
print(json.dumps(stats, indent=1))
