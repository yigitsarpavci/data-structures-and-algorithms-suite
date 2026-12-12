# Randomized 3-SAT Solvers

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Language: Python 3](https://img.shields.io/badge/Language-Python%203.10%2B-3776AB?logo=python&logoColor=white)](#installation--usage)

Three solvers for 3-SAT, compared on random formulas: exact backtracking, a **Las Vegas** solver and a **Monte Carlo** solver, both built on Schöning's random walk. Written for the **CMPE 300 (Analysis of Algorithms)** course at **Boğaziçi University**. The solvers use only the Python standard library.

---

## The Three Solvers

| Solver | Answer | Running time | Work counted |
| :-- | :-- | :-- | :-- |
| **Backtracking** | Always correct | Exponential in the worst case | Search-tree nodes |
| **Las Vegas** | A found assignment is always right; may give up (`UNKNOWN`) after 10,000 tries | Random | Variable flips |
| **Monte Carlo** | `SAT` is always right; `UNSAT` can be wrong | Bounded by `t` tries of `3n` flips | Variable flips |

The random walk keeps a true-literal counter per clause and a list of unsatisfied clauses with each clause's position in it. Testing for a solution and picking a random unsatisfied clause are both $O(1)$, and a flip touches only the clauses that contain the flipped variable. Every run owns a seeded `random.Random`, so results repeat exactly.

---

## Results

Measured by `experiments.py` on the 1,400 formulas from `tools/generate_instances.py` (10 to 30 variables, seven clause/variable ratios α, 50 formulas each).

**Phase transition.** Formulas go from almost always satisfiable to almost never as α grows, and backtracking works hardest near that point.

![Fraction of satisfiable formulas](results/exp1_sat_fraction.png)
![Median backtracking nodes](results/exp1_median_nodes.png)

**Las Vegas.** On satisfiable formulas with 20 variables, the mean number of tries rises from 1.5 at α = 3.0 to 8.0 at α = 4.26.

![Tries histogram](results/exp2_hist_tries.png)

**Monte Carlo.** The share of wrong `UNSAT` answers on satisfiable formulas falls from 73% with one try to 0.6% with 100, close to the curve predicted from the per-try success probability.

![Monte Carlo error](results/exp3_error.png)

---

## Full Technical Report

The [report](report/report.pdf) covers the data structures, the analysis of each solver, the three experiments and when to use which solver. Its figures were measured on the course's formula set, so they differ slightly from the numbers above, which come from the generated formulas.

---

## Project Structure

```text
06-randomized-3sat-solvers/
├── sat.py                    # The three solvers and the DIMACS reader
├── experiments.py            # Phase transition, Las Vegas and Monte Carlo experiments
├── tools/
│   ├── generate_instances.py # Seeded random 3-CNF formulas
│   └── verify_solvers.py     # Cross-check against exhaustive search (run in CI)
├── results/                  # Plots
└── report/report.pdf         # Design, analysis and experiments
```

---

## Installation & Usage

```bash
git clone https://github.com/yigitsarpavci/data-structures-and-algorithms-suite.git
cd data-structures-and-algorithms-suite/06-randomized-3sat-solvers

python3 tools/generate_instances.py
python3 sat.py det instances/n20_a4.26_001.cnf
python3 sat.py lv  instances/n20_a4.26_001.cnf 7          # seed
python3 sat.py mc  instances/n20_a4.26_001.cnf 30 7       # tries, seed

python3 tools/verify_solvers.py
python3 -m pip install matplotlib && python3 experiments.py   # about a minute
```

---

## Known Limitations

- Backtracking assigns variables in index order, with no unit propagation or variable-ordering heuristic, so it is only practical for small formulas.
- The experiments stop at 30 variables; 50 formulas per point leaves visible noise in the curves.

---

## License

[MIT](LICENSE) · Yiğit Sarp Avcı · [GitHub](https://github.com/yigitsarpavci) · [LinkedIn](https://www.linkedin.com/in/yigitsarpavci)
