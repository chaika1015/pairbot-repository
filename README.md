# Pairbots: programs, strategy trees, and rule files

This repository accompanies the article

> Y. Kim, Y. Katayama, and K. Wada,
> "Pairbots: Paired Oblivious Mobile Robots for Programmable Matter With
> Computer-Verified Algorithms and Impossibility Results."

It contains what is needed to check the computer-assisted results of the
article and to run the computations again:

- the **strategy trees** (certificates) behind the impossibility results, and
  the **checker** that validates them in a few seconds;
- **two programs that share no code** and simulate the gathering algorithm from
  all 3,652 initial configurations;
- the **search programs** that produced the trees, the **rule files**, and the
  data of the tables and plots;
- [SPECIFICATION.md](SPECIFICATION.md), which describes the search, the format
  of the trees, the checker, and the simulations in enough detail to
  reimplement them.

Theorem, table, and figure numbers below are those of the article.

## Requirements

Python 3.10 or later. No external library is used. All commands are run from
the root of the repository. They were last run with Python 3.15.

## Quick check (about two minutes)

```
python marching_game/verify_all.py
python marching_game/check_enumeration.py
python article/tools/verify_manuscript_algorithms.py --rulefile article/tools/data/gathering_rules_75.txt
python marching_game/check_7pairbots_gathering.py --rulefile article/tools/data/gathering_rules_75.txt
```

The four commands end with

```
ALL ACCEPTED (4 s)
ENUMERATION CONFIRMED (2 s)
ALL CHECKS PASSED
success: 3652/3652; failures: 0; max rounds: 161
```

(the times vary by a second or two, and the last line is followed by
statistics). Every program returns exit status 0 if and only if
its check succeeds.

## Which result rests on what

| Result of the article | What this repository provides | Command | Time |
|---|---|---|---|
| Theorem 1 and Lemma 2: three pairbots march under ASYNC (proved by hand) | Mechanical check: the seven rules of Algorithm 1 are evaluated in all twelve frames for every robot of the configurations of Table 4, and all asynchronous executions are explored | `python article/tools/verify_manuscript_algorithms.py` (first part), or `python marching_game/check_pairbot_marching.py --fixed` | < 1 s |
| Theorem 2: at most six LCM robots cannot march under SSYNC | 311 strategy trees, one per connected initial configuration up to isometry (`marching_game/results_n1` to `results_n6`) | `python marching_game/verify_all.py` | 4 s |
| Theorems 3 and 4: one or two pairbots cannot march, even under FSYNC | 34 strategy trees (`marching_game/run_pb*.json`: 2 for one pairbot, 16 + 16 for two pairbots under FSYNC and SSYNC) | `python marching_game/verify_all.py` | (included) |
| Theorems 2 to 4: no initial configuration is missing | Brute-force enumeration of the connected configurations by a program that shares no code with the search, compared with the stored trees | `python marching_game/check_enumeration.py` | 2 s |
| Theorem 5 and Table 10: seven pairbots gather from every initial configuration, without an edge collision (no two robots traverse an edge in opposite directions) | Exhaustive simulation by two programs: one reads the rule file, the other reads the rules back from the TeX source of Fig. 11. An edge collision in any round is an error; the node collisions between different pairbots, which are allowed, are counted | the third and fourth command of the quick check | 50 s and 35 s |
| Tables 6 to 10, Figs. 12 and 13 | The numbers are computed from the result files and the simulation (`article/figures/data`) | `python article/tools/make_plot_data.py` | 45 s |
| Consistency check with a positive instance (Section VII-E) | The pairbot search from the initial configuration of the marching algorithm must not find a tree | `python marching_game/pairbot_game.py --m 3 --sched fsync --cinit` | < 1 s |

`verify_all.py` validates every stored tree with the checker and also confirms
that there is exactly one tree for every configuration of the enumeration of
the search programs. `check_enumeration.py` confirms that enumeration itself:
it lists all placements within a region that is large enough, keeps the
connected ones, and checks that the stored trees are for exactly these
configurations up to isometry (311 for LCM robots, 2 and 16 for one and two
pairbots). The impossibility results rest on the checker and on the
enumeration, not on the search.
The last command of the table prints `UNRESOLVED (depth<=10, 7001 nodes, ...)`
and returns exit status 1; this is the expected outcome, because three
pairbots can march from that configuration.

## Layout

```
README.md, SPECIFICATION.md
marching_game/
    marching_game.py              search and checker for LCM robots
    pairbot_game.py               search and checker for pairbots
    run_parallel.py               work-queue driver (one configuration per process)
    run_split.py                  splits one expensive configuration into jobs
    verify_all.py                 validates every stored tree
    check_enumeration.py          brute-force check of the initial configurations
    summarize.py, print_cert.py   tables from result files; prints a tree
    results_n1/ ... results_n6/   the 311 trees for n = 1..6 LCM robots (JSON),
                                  one file k<k>_<idx>.json per configuration,
                                  and the log of each run (progress.log)
    run_pb1_fsync.json            the trees for one pairbot
    run_pb2_fsync.json            the trees for two pairbots, FSYNC
    run_pb2_ssync.json            the trees for two pairbots, SSYNC
    logs/                         job logs of the four split runs
    check_pairbot_marching.py     mechanical check of the marching algorithm
    check_7pairbots_gathering.py  gathering simulation, first program
    gen_gathering_rules.py        generates Fig. 11 from the rule file
    data/completerules.txt        the rule file of the simulator (76 rules)
article/
    sections/04-marching.tex          TeX source of Algorithm 1 and Table 4
    sections/gen-marching-rules.tex   TeX source of Fig. 7 (generated)
    sections/gen-gathering-grid.tex   TeX source of Fig. 11 (generated)
    tools/verify_manuscript_algorithms.py
                                      checks both algorithms as they are printed;
                                      gathering simulation, second program
    tools/gen_marching_figure.py      generates Fig. 7 from Algorithm 1
    tools/make_plot_data.py           data of the tables and plots
    tools/data/gathering_rules_75.txt the rule file of the gathering algorithm
    figures/data/                     the data of the plots, and stats.json
```

The directory `marching_game` is named after the game between the designer of
a marching algorithm and the scheduler, which is where the work started; it
also holds the first gathering program, because the programs of this directory
import each other.

## The strategy trees

A tree is a JSON document. `k` is the number of occupied points of the initial
configuration and `idx` its index in the enumeration; the file
`results_n6/k5_033.json` holds the tree of configuration number 33 among those
of six robots on five points.

```
python marching_game/print_cert.py marching_game/results_n2/k2_000.json        # list the file
python marching_game/print_cert.py marching_game/results_n2/k2_000.json 2 0    # print the tree of k=2, #0
python marching_game/summarize.py "marching_game/results_n6/*.json"            # table by k, slowest configurations
```

These two programs read the files of LCM robots only. For the pairbot files,
`pairbot_game.py` prints one line per configuration when it is run, and
`verify_all.py` and `make_plot_data.py` report the totals.

The programs and the files name the winning situations of the scheduler by
short codes:

| Code | Winning situation | Lemma of the article |
|---|---|---|
| `W1` | deadlock | Lemma 6 |
| `W4` | disconnection | Lemma 7 |
| `W2` | bounded cycle, the same configuration is reached again | Lemma 9 |
| `W2r` | bounded cycle, a rotated copy is reached | Lemma 9 |
| `W3` | velocity clash | Lemma 10 |

In the programs, a designer node is called an AND node and an adversary node
an OR node. The format of the trees and the conditions tested by the checker
are given in [SPECIFICATION.md](SPECIFICATION.md), Sections 2.9 and 2.10, so
that the trees can be validated by an independently written checker.

Two numbers must be kept apart. The field `depth` of a record is the *limit*
of the iterative deepening at which the tree was found. The *depth* of a
tree, which the article reports, is the largest number of steps on a path from
the root to a leaf, and it can be larger than the limit, because subtrees
taken from the certificate cache are not subject to the limit: the largest
limit is 9 and the largest depth is 23, and 282 of the 311 trees are deeper
than their limit. `summarize.py`, `print_cert.py`, and `make_plot_data.py`
compute the depth from the tree and print both numbers.

## Running the computations again

```
python marching_game/run_parallel.py --n 5 --workers 16 --outdir out_n5
python marching_game/pairbot_game.py --m 2 --sched fsync --maxdepth 12 --json out_pb2_fsync.json
python marching_game/pairbot_game.py --m 2 --sched ssync --maxdepth 12 --json out_pb2_ssync.json
python marching_game/pairbot_game.py --m 1 --sched fsync --maxdepth 12 --json out_pb1_fsync.json
```

- `run_parallel.py` writes one file per configuration as soon as it is solved
  and can be interrupted and restarted. For n at most 4 it takes less than a
  second, for n = 5 one to three minutes with 16 worker processes, and for
  n = 6 about 167 processor-hours in total. The pairbot searches take less
  than a second each.
- A new run may produce trees that differ from the stored ones, because the
  caches of the search depend on the order in which the configurations are
  processed. This does not matter: a tree is accepted only if the checker
  validates it, whatever way it was found.
- Four configurations of six robots (k=5 #37, #47, #83 and k=6 #68) did not
  finish in a single process and were split into jobs:

  ```
  python marching_game/run_split.py --n 6 --k 6 --idx 68 --workers 16 --outdir split_n6_k6_068
  ```

  The assembled tree is validated by the checker and written in the format of
  `run_parallel.py`. The job logs of these runs are in `marching_game/logs`,
  one file per configuration with all invocations in order; each invocation
  begins with a line that gives its options. Two things in them need a word:
  - In the runs of #37 and #47, one job each (job 12 and job 25) ended
    without a tree in the first pass (16 worker processes, `--maxdepth 10`),
    in a worker process that had already processed other jobs. Each was
    solved when it was run again alone in a fresh process, at the limit 8.
    These second runs were started with `--maxdepth 12`, but the larger value
    played no role: a fresh process with `--maxdepth 10` finds the same two
    trees (3,273 and 1,897 nodes). Whether a tree is found within a given
    limit depends on the contents of the caches (SPECIFICATION.md,
    Section 2.7).
  - The run of #68 was interrupted once while its last job was running. That
    job was started again from the beginning, and only this second execution
    is counted in the recorded time.

  The intermediate job files are not included; the four assembled trees are
  in `results_n6`.
- All other runs for LCM robots used `--maxdepth 10`.

## The gathering algorithm

`article/tools/data/gathering_rules_75.txt` holds the 75 rules of the
algorithm, one rule per line; rule number i of Fig. 11 is line i. The format is
described in [SPECIFICATION.md](SPECIFICATION.md), Section 4.1. The file is
`marching_game/data/completerules.txt`, the rule file of the simulator with
which the algorithm was developed (76 rules), without its line 43: whenever
that rule applied, another rule with the same action applied as well, so
leaving it out changes no execution.

Fig. 11 of the article is generated from the rule file,

```
python marching_game/gen_gathering_rules.py article/tools/data/gathering_rules_75.txt article/sections 13
```

and `verify_manuscript_algorithms.py` reads the rules back from the generated
TeX source, compares them with the rule file (`--rulefile`), and simulates
them. In this way the rules shown in the article are the rules that were
verified. Without `--rulefile`, `check_7pairbots_gathering.py` simulates the 69
rules as they are listed in the preprint arXiv:2009.14426v2; that listing does
not gather from every initial configuration and is kept for comparison only.
Likewise, `check_pairbot_marching.py` without `--fixed` evaluates the marching
rules as printed in the preprint, in which Rules 4 and 7 are misprinted, and
reports the failure.

## Data of the tables and plots

`python article/tools/make_plot_data.py` reads the result files, repeats the
gathering simulation with the first program, and rewrites the files of
`article/figures/data`. `stats.json` contains every number that the article
quotes from the computations: for each n the number of configurations, the
size of the trees, the positions explored, the processor time, and the leaves
by winning situation; the distribution of the cost for n = 6; the pairbot
searches; and the statistics of the gathering executions. The times recorded
in the result files are those of the original runs.

## Files of the article

The three files of `article/sections` are copies of the TeX sources of the
article. They are here because `verify_manuscript_algorithms.py` reads
Algorithm 1, Table 4, Fig. 7, and Fig. 11 from them, so that what is checked
is what is printed.
