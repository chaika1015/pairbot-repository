#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Pretty-print adversary strategy certificates produced by marching_game.py.

  python print_cert.py results_n3/k2_000.json            # list the configurations of the file
  python print_cert.py results_n3/k2_000.json 2 0        # print the tree of k=2, #0
  python print_cert.py results_n3/k2_000.json 2 0 --depth 6    # only the first levels

In the output, "limit" is the field 'depth' of the record (the limit of the
iterative deepening at which the tree was found) and "depth" the largest
number of steps on a path of the tree; see summarize.py.
"""
import sys
import json

DIRNAMES = ['E', 'NE', 'NW', 'W', 'SW', 'SE']   # d0..d5 of marching_game.py


def fmt_view(V):
    return f"(self={V[0]}; " + ",".join(str(c) for c in V[1:]) + ")"


def fmt_choice(ch):
    return 'STAY' if ch == 'S' else f"move {DIRNAMES[int(ch)]}"


def show(node, indent=0, maxdepth=99):
    pad = '  ' * indent
    if 'leaf' in node:
        extra = {k: v for k, v in node.items() if k != 'leaf'}
        print(f"{pad}=> adversary wins: {node['leaf']} {extra if extra else ''}")
        return
    if indent > maxdepth:
        print(f"{pad}...")
        return
    if 'and' in node:
        print(f"{pad}[ALG] rule for view {fmt_view(node['and'])} ?")
        for ch, sub in node['branches'].items():
            print(f"{pad}  if {fmt_choice(ch)}:")
            show(sub, indent + 2, maxdepth)
        return
    op = node['or']
    if op.get('noop'):
        print(f"{pad}[ADV] activate {op['activate']} (no robot moves)")
    else:
        mv = ", ".join(f"{tuple(p)}->{DIRNAMES[d]}" for p, d in op['moves'])
        print(f"{pad}[ADV] activate {op['activate']}: {mv}")
    show(node['next'], indent, maxdepth)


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
    data = json.load(open(sys.argv[1], encoding='utf-8'))
    res = data['results']
    if len(sys.argv) < 4:
        for r in res:
            td = tree_depth(r['cert']) if r.get('cert') else None
            print(f"k={r['k']} #{r['idx']} {r['config']} limit={r.get('depth')} depth={td} "
                  f"cert={r.get('cert_nodes')} leaves={r.get('leaves')}")
        return
    k, idx = int(sys.argv[2]), int(sys.argv[3])
    maxdepth = 99
    if '--depth' in sys.argv:
        maxdepth = int(sys.argv[sys.argv.index('--depth') + 1])
    for r in res:
        if r['k'] == k and r['idx'] == idx:
            print(f"initial configuration: {r['config']}  (limit {r['depth']}, "
                  f"depth {tree_depth(r['cert'])}, {r['cert_nodes']} nodes)")
            show(r['cert'], 0, maxdepth)
            return
    print("not found")


if __name__ == '__main__':
    main()
