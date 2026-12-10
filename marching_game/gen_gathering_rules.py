#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
gen_gathering_rules.py -- generate the LaTeX listing (Chk notation) and the
TikZ figure of the 7-pairbots-gathering rules from a rule file.  If a file
rulestex.txt (a TeX export of the same rules) lies next to the rule file,
the two are cross-checked.

  python gen_gathering_rules.py <rule file> <output directory>

writes gen-gathering-alg-1.tex, gen-gathering-alg-2.tex (the listing) and
gen-gathering-fig.tex (the pictures).  An optional third argument N
additionally writes gen-gathering-grid.tex, the same pictures as a compact
grid with N aligned rules per row; this is the figure of the article:

  python gen_gathering_rules.py <rule file> <output directory> 13
"""
import sys
import os
import re

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from check_7pairbots_gathering import load_rulefile  # noqa: E402


def chk_notation(rule):
    no, b, conds, act = rule
    parts = [rf"\bud=\ell_{b}"]
    for val in (0, 1, 2):
        labels = sorted(l for l, v in conds.items() if v == val)
        if not labels:
            continue
        if len(labels) == 1:
            parts.append(rf"\chk(\ell_{labels[0]},{val})")
        else:
            parts.append(r"\chk(\{" + ",".join(rf"\ell_{l}" for l in labels) + r"\}," + str(val) + ")")
    return rf"\State Rule{no}: $" + r" \land ".join(parts) + rf" \to \move(\ell_{act})$"


POS = {0: (0, 0), 1: (1, 0), 2: (0.5, -0.866), 3: (-0.5, -0.866),
       4: (-1, 0), 5: (-0.5, 0.866), 6: (0.5, 0.866)}


def tikz_rule(rule, clear_arrow=False):
    """One rule as a TikZ picture.  With clear_arrow the arrow is a short
    arrow across the border between the executing robot and its destination
    that hides no number, drawn in white where it lies on the black disk of
    the buddy (in the default form the arrow starts at the center, where it
    covers the number and is hardly visible on a black center)."""
    no, b, conds, act = rule
    out = [r"\begin{tikzpicture}[x=0.36cm,y=0.36cm]"]
    for l in range(1, 7):
        x0, y0 = POS[0]
        x1, y1 = POS[l]
        out.append(rf"  \draw[gray!60,thin] ({x0:.3f},{y0:.3f}) -- ({x1:.3f},{y1:.3f});")
    for l in range(7):
        x, y = POS[l]
        fill = "black" if l == b else "white"
        txt = "white" if l == b else "black"
        style = "thick" if l == 0 else "thin"
        if l in conds:
            label = str(conds[l])
            out.append(rf"  \node[circle,draw,{style},fill={fill},text={txt},inner sep=0pt,minimum size=0.34cm,font=\tiny] at ({x:.3f},{y:.3f}) {{{label}}};")
        else:
            out.append(rf"  \node[circle,draw,{style},dashed,fill={fill},inner sep=0pt,minimum size=0.34cm] at ({x:.3f},{y:.3f}) {{}};")
    x, y = POS[act]
    if clear_arrow:
        arrow = (rf"-{{Stealth[length=1.25mm,width=1.25mm]}},line width=0.8pt] "
                 rf"({0.21*x:.3f},{0.21*y:.3f}) -- ({0.75*x:.3f},{0.75*y:.3f});")
        bx, by = POS[b]
        out.append(r"  \draw[" + arrow)
        out.append(r"  \begin{scope}")
        out.append(rf"    \clip ({bx:.3f},{by:.3f}) circle [radius=0.17cm];")
        out.append(r"    \draw[white," + arrow)
        out.append(r"  \end{scope}")
    else:
        out.append(rf"  \draw[-{{Stealth[length=1.2mm]}},very thick] (0,0) -- ({0.62*x:.3f},{0.62*y:.3f});")
    out.append(rf"  \node[font=\scriptsize] at (0,-1.85) {{{no}}};")
    out.append(r"\end{tikzpicture}")
    return "\n".join(out)


def parse_tex_export(path):
    """rulestex.txt -> list of (no, buddy, conds, act)."""
    rules = []
    for line in open(path, encoding='utf-8'):
        m = re.search(r"Rule(\d+)\s*::\s*\$(.*)\$", line)
        if not m:
            continue
        no = int(m.group(1))
        body = m.group(2)
        b = int(re.search(r"pair=l_(\d)", body).group(1))
        act = int(re.search(r"move\(l_(\d)\)", body).group(1))
        body = body.split(r"\longrightarrow")[0]
        conds = {}
        for clause in body.split(r"\land"):
            clause = clause.strip()
            if clause.startswith("pair"):
                continue
            labels = [int(x) for x in re.findall(r"occupy\(l_(\d)\)", clause)]
            val = int(re.search(r"=\s*(\d)\s*$", clause).group(1))
            for l in labels:
                conds[l] = val
        rules.append((no, b, conds, act))
    return rules


def main():
    rulefile = sys.argv[1]
    outdir = sys.argv[2]
    rules = load_rulefile(rulefile)
    texfile = os.path.join(os.path.dirname(rulefile), 'rulestex.txt')
    if os.path.exists(texfile):
        tex = parse_tex_export(texfile)
        same = len(tex) == len(rules) and all(
            (r[1], r[2], r[3]) == (t[1], t[2], t[3]) for r, t in zip(rules, tex))
        print(f"cross-check with {texfile}: {len(tex)} rules, identical order and content: {same}")
        if not same:
            for r, t in zip(rules, tex):
                if (r[1], r[2], r[3]) != (t[1], t[2], t[3]):
                    print("  differ:", r, t)
    half = (len(rules) + 1) // 2
    for part, chunk in ((1, rules[:half]), (2, rules[half:])):
        with open(os.path.join(outdir, f'gen-gathering-alg-{part}.tex'), 'w', encoding='utf-8') as f:
            f.write("%% generated by marching_game/gen_gathering_rules.py -- do not edit\n")
            for r in chunk:
                f.write(chk_notation(r) + "\n")
    with open(os.path.join(outdir, 'gen-gathering-fig.tex'), 'w', encoding='utf-8') as f:
        f.write("%% generated by marching_game/gen_gathering_rules.py -- do not edit\n")
        per_row = 8
        for i, r in enumerate(rules):
            f.write(tikz_rule(r) + "\n")
            if (i + 1) % per_row == 0:
                f.write("\n\\vspace{2pt}\n\n")
            else:
                f.write("\\hfill\n")
    print(f"wrote {len(rules)} rules to {outdir}/gen-gathering-alg.tex and gen-gathering-fig.tex")
    grid = int(sys.argv[3]) if len(sys.argv) > 3 else 0
    if grid:
        # cells of equal width: the columns are aligned and the last row is
        # flush left (to be used inside \raggedright)
        with open(os.path.join(outdir, 'gen-gathering-grid.tex'), 'w', encoding='utf-8') as f:
            f.write("%% generated by marching_game/gen_gathering_rules.py -- do not edit\n")
            for i, r in enumerate(rules):
                f.write(rf"\makebox[\dimexpr\linewidth/{grid}\relax]{{%" + "\n")
                f.write(tikz_rule(r, clear_arrow=True) + "}%\n")
                if (i + 1) % grid == 0 and i + 1 < len(rules):
                    f.write("\\par\\vspace{6pt}\n")
        print(f"wrote the grid with {grid} rules per row to {outdir}/gen-gathering-grid.tex")


if __name__ == '__main__':
    main()
