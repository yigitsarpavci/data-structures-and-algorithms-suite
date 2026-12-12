#!/usr/bin/env python3
"""CMPE 300 Project 3: Experiments 1-3 and the summary table (Table 4).

Usage:
    python3 experiments.py [--instances DIR] [--answers FILE] [--out DIR]

Defaults: ./instances, ./answers.csv (optional) and ./results, relative to
this file. sat.py must be in the same folder. matplotlib is needed for the
plots; without it all numbers are still computed and the plots are skipped.

Every Las Vegas and Monte Carlo run creates its own random.Random(seed) and
calls the same functions as the command line, so a run reproduces exactly
what `python3 sat.py lv <file> <seed>` or `python3 sat.py mc <file> <t>
<seed>` prints. The whole script is deterministic.

The summary numbers used in the report are printed to standard output;
per-run and per-formula data are in the CSV files. Progress messages go to
standard error. Files written to the output folder:
    exp1_det.csv            per formula: deterministic answer and nodes
    exp1_summary.csv        per (n, alpha): fraction SAT, median/mean/max nodes
    exp1_sat_fraction.png   fraction of satisfiable formulas vs alpha
    exp1_median_nodes.png   median backtracking nodes vs alpha (log y axis)
    exp2_lv_runs.csv        per Las Vegas run: answer, tries, flips
    exp2_p_hat.csv          per formula: mean tries, mean flips, p_hat
    exp2_hist_tries.png     histograms of the number of tries
    exp3_mc_runs.csv        per Monte Carlo run: answer, tries, flips
    exp3_error.csv          measured and predicted error for each t
    exp3_error.png          measured and predicted error vs t (log y axis)
    table1.tex ... table4.tex, tables.tex   the template tables, filled in
"""

from __future__ import annotations

import argparse
import csv
import math
import os
import statistics
import sys
import time
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from typing import Iterable, Optional, Sequence

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import sat  # noqa: E402  (the solvers under test)

# ---------------------------------------------------------------------------
# Parameters fixed by the project description
# ---------------------------------------------------------------------------
EXP2_N = 20
EXP2_ALPHAS = ("3.0", "4.0", "4.26")
EXP2_SEEDS = tuple(range(1, 21))            # 1, 2, ..., 20
EXP3_N = 20
EXP3_ALPHA = "4.26"
EXP3_TS = (1, 2, 5, 10, 20, 30, 50, 70, 100)
EXP3_SEEDS = tuple(range(1001, 1021))       # 1001, 1002, ..., 1020
EXP3_UNSAT_T = 100
ERROR_TARGET = 0.01                         # "error below 1%"


# ---------------------------------------------------------------------------
# Data records
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class Formula:
    name: str           # file name, e.g. n20_a4.26_017.cnf
    n: int              # n from the file name
    alpha: str          # alpha as written in the file name, e.g. "4.26"
    clauses: list       # list of clauses (lists of int)
    num_vars: int       # n from the DIMACS header


@dataclass(frozen=True)
class Run:
    """One Las Vegas or Monte Carlo run."""
    formula: str
    seed: int
    t: int              # maximum number of tries of the run
    answer: str         # SAT, UNSAT or UNKNOWN
    tries: int
    flips: int


# ---------------------------------------------------------------------------
# Small helpers
# ---------------------------------------------------------------------------
def parse_name(name: str) -> tuple[int, str]:
    """'n20_a4.26_017.cnf' -> (20, '4.26')."""
    stem = name[:-len(".cnf")] if name.endswith(".cnf") else name
    parts = stem.split("_")
    if len(parts) != 3 or parts[0][:1] != "n" or parts[1][:1] != "a":
        raise ValueError(f"unexpected file name: {name}")
    return int(parts[0][1:]), parts[1][1:]


def sig(x: Optional[float], digits: int = 3) -> str:
    """x rounded half-up to `digits` significant digits, without exponent
    notation; '--' for a missing value."""
    if x is None:
        return "--"
    if x == 0:
        return "0"
    d = Decimal(repr(float(x)))
    exponent = d.adjusted()
    r = d.quantize(Decimal(1).scaleb(exponent - digits + 1), ROUND_HALF_UP)
    if r.adjusted() != exponent:            # e.g. 9.996 -> 10.0
        r = d.quantize(Decimal(1).scaleb(exponent - digits + 2),
                       ROUND_HALF_UP)
    return format(r, "f")


def exact(x: Optional[float]) -> str:
    """An exact count; a median of an even number of counts may end in .5."""
    if x is None:
        return "--"
    return str(int(x)) if float(x).is_integer() else f"{x:.1f}"


def mean_or_none(xs: Sequence[float]) -> Optional[float]:
    return statistics.fmean(xs) if xs else None


def stdev_or_none(xs: Sequence[float]) -> Optional[float]:
    """Sample standard deviation (n - 1 in the denominator)."""
    return statistics.stdev(xs) if len(xs) >= 2 else None


def median_or_none(xs: Sequence[float]) -> Optional[float]:
    return statistics.median(xs) if xs else None


def write_csv(path: str, header: Sequence[str],
              rows: Iterable[Sequence]) -> None:
    with open(path, "w", newline="") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(header)
        writer.writerows(rows)


def log(message: str) -> None:
    print(message, file=sys.stderr, flush=True)


def heading(title: str) -> None:
    print("=" * 72)
    print(title)
    print("=" * 72)


def load_formulas(folder: str) -> dict[str, Formula]:
    formulas = {}
    for name in sorted(os.listdir(folder)):
        if not name.endswith(".cnf"):
            continue
        n, alpha = parse_name(name)
        num_vars, clauses = sat.read_dimacs(os.path.join(folder, name))
        formulas[name] = Formula(name, n, alpha, clauses, num_vars)
    if not formulas:
        raise SystemExit(f"no .cnf files found in {folder}")
    return formulas


# ---------------------------------------------------------------------------
# Experiment 1: phase transition, deterministic solver
# ---------------------------------------------------------------------------
def experiment1(formulas: dict[str, Formula], out: str, plt
                ) -> dict[str, tuple[str, int]]:
    """Run the deterministic solver on every formula.
    Return {file name: (answer, nodes)}."""
    log("Experiment 1: deterministic solver on all formulas ...")
    start = time.time()
    det: dict[str, tuple[str, int]] = {}
    for name, f in formulas.items():
        found, a, nodes = sat.backtrack(f.num_vars, f.clauses)
        if found and not sat.satisfies(a, f.clauses):
            raise AssertionError(f"backtracking returned a non-solution: {name}")
        det[name] = ("SAT" if found else "UNSAT", nodes)
    log(f"  {len(det)} formulas in {time.time() - start:.1f} s")
    write_csv(os.path.join(out, "exp1_det.csv"),
              ["file", "n", "alpha", "answer", "nodes"],
              [[name, formulas[name].n, formulas[name].alpha, ans, nodes]
               for name, (ans, nodes) in det.items()])

    groups: dict[tuple[int, str], list[tuple[str, int]]] = {}
    for name, result in det.items():
        groups.setdefault((formulas[name].n, formulas[name].alpha),
                          []).append(result)
    ns = sorted({n for n, _ in groups})
    alphas = sorted({alpha for _, alpha in groups}, key=float)

    # summary[(n, alpha)] = (formulas, fraction SAT, median, mean, max nodes)
    summary = {}
    for key, results in groups.items():
        nodes = [x for _, x in results]
        frac = sum(ans == "SAT" for ans, _ in results) / len(results)
        summary[key] = (len(results), frac, statistics.median(nodes),
                        statistics.fmean(nodes), max(nodes))
    write_csv(os.path.join(out, "exp1_summary.csv"),
              ["n", "alpha", "formulas", "frac_sat", "median_nodes",
               "mean_nodes", "max_nodes"],
              [[n, al, *summary[(n, al)]] for n in ns for al in alphas
               if (n, al) in summary])

    heading("EXPERIMENT 1: phase transition (deterministic solver)")
    print(f"{'n':>3} {'alpha':>6} {'#':>4} {'fracSAT':>8} {'median':>9} "
          f"{'mean':>9} {'max':>8}")
    for n in ns:
        for al in alphas:
            if (n, al) in summary:
                cnt, frac, med, mean, mx = summary[(n, al)]
                print(f"{n:>3} {al:>6} {cnt:>4} {frac:>8.2f} "
                      f"{exact(med):>9} {sig(mean):>9} {mx:>8}")
    print()
    for n in ns:
        present = [al for al in alphas if (n, al) in summary]
        by_median = max(present, key=lambda al: summary[(n, al)][2])
        by_mean = max(present, key=lambda al: summary[(n, al)][3])
        print(f"n={n}: slowest alpha by median nodes = {by_median}, by mean "
              f"nodes = {by_mean}; fraction SAT crosses 0.5 at alpha = "
              f"{half_crossing([(float(al), summary[(n, al)][1]) for al in present])}")
    print("Median nodes per n, and growth from the smallest to the largest n:")
    for al in alphas:
        present = [n for n in ns if (n, al) in summary]
        values = ", ".join(f"n={n}: {exact(summary[(n, al)][2])}"
                           for n in present)
        growth = summary[(present[-1], al)][2] / summary[(present[0], al)][2]
        print(f"  alpha={al}: {values} (x{sig(growth)})")
    print()

    if plt is not None:
        plot_experiment1(plt, out, ns, alphas, summary)
    return det


def half_crossing(points: list[tuple[float, float]]) -> str:
    """alpha at which the fraction SAT first falls from >= 0.5 to < 0.5,
    by linear interpolation between neighbouring tested alphas."""
    for (x0, y0), (x1, y1) in zip(points, points[1:]):
        if y0 >= 0.5 > y1:
            return f"{x0 + (y0 - 0.5) * (x1 - x0) / (y0 - y1):.2f}"
    return "not crossed"


def plot_experiment1(plt, out: str, ns: list[int], alphas: list[str],
                     summary: dict) -> None:
    xs = [float(al) for al in alphas]
    for column, ylabel, title, filename, logy in (
            (1, "fraction of satisfiable formulas",
             "Experiment 1: fraction of satisfiable formulas",
             "exp1_sat_fraction.png", False),
            (2, "median backtracking nodes (log scale)",
             "Experiment 1: median work of the deterministic solver",
             "exp1_median_nodes.png", True)):
        fig, ax = plt.subplots(figsize=(6, 4))
        for n in ns:
            pts = [(x, summary[(n, al)][column])
                   for x, al in zip(xs, alphas) if (n, al) in summary]
            ax.plot([p[0] for p in pts], [p[1] for p in pts], marker="o",
                    label=f"n = {n}")
        ax.axvline(4.26, color="gray", ls="--", lw=1,
                   label=r"$\alpha = 4.26$")
        if logy:
            ax.set_yscale("log")
            top = max(v[2] for v in summary.values())
            ax.set_ylim(top=top * 30)       # leaves room for the legend
            ax.legend(loc="upper left", ncol=3, fontsize=8)
        else:
            ax.axhline(0.5, color="gray", ls=":", lw=1)
            ax.set_ylim(-0.03, 1.03)
            ax.legend()
        ax.set_xlabel(r"clause-to-variable ratio $\alpha = m/n$")
        ax.set_ylabel(ylabel)
        ax.set_title(title)
        ax.set_xticks(xs)
        ax.set_xticklabels(alphas, fontsize=8)
        ax.grid(alpha=0.3, which="both")
        fig.tight_layout()
        fig.savefig(os.path.join(out, filename), dpi=200)
        plt.close(fig)


# ---------------------------------------------------------------------------
# Experiment 2: Las Vegas running time
# ---------------------------------------------------------------------------
def select(formulas: dict[str, Formula], det: dict[str, tuple[str, int]],
           n: int, alpha: str, answer: str) -> list[str]:
    """Names of the formulas with this n and alpha whose deterministic
    answer is `answer`, in sorted order."""
    return [name for name, f in formulas.items()
            if f.n == n and f.alpha == alpha and det[name][0] == answer]


def experiment2(formulas, det, out, plt):
    """Las Vegas runs on the satisfiable n = 20 formulas.
    Return (runs per alpha, p_hat per formula, Table 1 rows, Table 2 rows)."""
    log("Experiment 2: Las Vegas solver ...")
    start = time.time()
    runs: dict[str, list[Run]] = {}
    for alpha in EXP2_ALPHAS:
        runs[alpha] = []
        for name in select(formulas, det, EXP2_N, alpha, "SAT"):
            f = formulas[name]
            for seed in EXP2_SEEDS:
                ans, _, tries, flips = sat.las_vegas(f.num_vars, f.clauses,
                                                     seed)
                runs[alpha].append(Run(name, seed, sat.LV_MAX_TRIES, ans,
                                       tries, flips))
    log(f"  done in {time.time() - start:.1f} s")
    write_csv(os.path.join(out, "exp2_lv_runs.csv"),
              ["file", "alpha", "seed", "answer", "tries", "flips"],
              [[r.formula, al, r.seed, r.answer, r.tries, r.flips]
               for al in EXP2_ALPHAS for r in runs[al]])

    # Per formula: mean tries k_bar, mean flips, and p_hat = 1 / k_bar.
    mean_tries: dict[str, float] = {}
    mean_flips: dict[str, float] = {}
    for alpha in EXP2_ALPHAS:
        by_formula: dict[str, list[Run]] = {}
        for r in runs[alpha]:
            by_formula.setdefault(r.formula, []).append(r)
        for name, rs in by_formula.items():
            mean_tries[name] = statistics.fmean(r.tries for r in rs)
            mean_flips[name] = statistics.fmean(r.flips for r in rs)
    p_hat = {name: 1.0 / k for name, k in mean_tries.items()}
    write_csv(os.path.join(out, "exp2_p_hat.csv"),
              ["file", "mean_tries", "mean_flips", "p_hat"],
              [[name, mean_tries[name], mean_flips[name], p_hat[name]]
               for name in sorted(p_hat)])

    heading(f"EXPERIMENT 2: Las Vegas running time (n = {EXP2_N})")
    unknown = sum(r.answer != "SAT" for al in EXP2_ALPHAS for r in runs[al])
    print(f"runs that reached maxTries = {sat.LV_MAX_TRIES} (UNKNOWN): "
          f"{unknown}")
    table1 = []
    print("Table 1:")
    print(f"{'alpha':>6} {'formulas':>8} {'runs':>5} {'tries mean':>10} "
          f"{'tries std':>9} {'flips mean':>10} {'flips std':>9} "
          f"{'max tries':>9} {'1st try':>8}")
    for alpha in EXP2_ALPHAS:
        tries = [r.tries for r in runs[alpha]]
        flips = [r.flips for r in runs[alpha]]
        row = (alpha, len({r.formula for r in runs[alpha]}), len(tries),
               mean_or_none(tries), stdev_or_none(tries),
               mean_or_none(flips), stdev_or_none(flips))
        table1.append(row)
        first = sum(k == 1 for k in tries)
        print(f"{alpha:>6} {row[1]:>8} {row[2]:>5} {sig(row[3]):>10} "
              f"{sig(row[4]):>9} {sig(row[5]):>10} {sig(row[6]):>9} "
              f"{max(tries, default=0):>9} {first:>4}/{len(tries)}")
    print()

    table2 = []
    print("Table 2 (Las Vegas: per-formula means of the 20 runs first):")
    print(f"{'alpha':>6} {'formulas':>8} {'BT mean':>8} {'BT median':>9} "
          f"{'LV mean':>8} {'LV median':>9} {'med ratio':>9} "
          f"{'LV cheaper':>10}")
    for alpha in EXP2_ALPHAS:
        names = sorted({r.formula for r in runs[alpha]})
        bt = [det[name][1] for name in names]
        lv = [mean_flips[name] for name in names]
        row = (alpha, len(names), mean_or_none(bt), median_or_none(bt),
               mean_or_none(lv), median_or_none(lv))
        table2.append(row)
        ratio = row[3] / row[5] if names and row[5] else None
        cheaper = sum(mean_flips[x] < det[x][1] for x in names)
        print(f"{alpha:>6} {row[1]:>8} {sig(row[2]):>8} {exact(row[3]):>9} "
              f"{sig(row[4]):>8} {sig(row[5]):>9} {sig(ratio):>9} "
              f"{cheaper:>4}/{len(names)}")
    max_k = max(mean_tries.values(), default=None)
    print(f"largest per-formula mean number of tries: {sig(max_k)}")
    print()

    if plt is not None:
        plot_histograms(plt, out, runs)
    return runs, p_hat, table1, table2


def plot_histograms(plt, out: str, runs: dict[str, list[Run]]) -> None:
    fig, axes = plt.subplots(1, len(EXP2_ALPHAS), figsize=(11, 3.4))
    for ax, alpha in zip(axes, EXP2_ALPHAS):
        tries = [r.tries for r in runs[alpha]]
        if not tries:
            continue
        # Integer-aligned bins: width 1 for small ranges, otherwise 5
        # (1-5, 6-10, ...), so every bin holds whole numbers of tries.
        width = 1 if max(tries) <= 30 else 5
        edges = [0.5 + width * i
                 for i in range(math.ceil(max(tries) / width) + 1)]
        ax.hist(tries, bins=edges, color="C0", edgecolor="black", lw=0.4)
        ax.set_title(rf"$\alpha = {alpha}$ ({len(tries)} runs, "
                     f"bin width {width})")
        ax.set_xlabel("number of tries")
        ax.set_ylabel("number of runs")
        ax.grid(alpha=0.3)
    fig.suptitle(f"Experiment 2: Las Vegas, number of tries per run "
                 f"(n = {EXP2_N}, seeds {EXP2_SEEDS[0]}-{EXP2_SEEDS[-1]})")
    fig.tight_layout()
    fig.savefig(os.path.join(out, "exp2_hist_tries.png"), dpi=200)
    plt.close(fig)


# ---------------------------------------------------------------------------
# Experiment 3: Monte Carlo error
# ---------------------------------------------------------------------------
def run_mc(formulas, names: list[str], t: int) -> list[Run]:
    runs = []
    for name in names:
        f = formulas[name]
        for seed in EXP3_SEEDS:
            ans, _, tries, flips = sat.monte_carlo(f.num_vars, f.clauses, t,
                                                   seed)
            runs.append(Run(name, seed, t, ans, tries, flips))
    return runs


def stratified_se(runs: list[Run]) -> Optional[float]:
    """Standard error of the measured error (fraction of UNSAT answers).

    The runs are stratified: a fixed set of formulas, each run with the same
    number of seeds. With q_i the error fraction of formula i over its R_i
    runs and K formulas, the estimate is sqrt(sum q_i (1 - q_i) / (R_i - 1))
    / K, which accounts for the different error rates of the formulas.
    """
    by_formula: dict[str, list[bool]] = {}
    for r in runs:
        by_formula.setdefault(r.formula, []).append(r.answer == "UNSAT")
    if not by_formula or any(len(v) < 2 for v in by_formula.values()):
        return None
    total = sum((sum(v) / len(v)) * (1 - sum(v) / len(v)) / (len(v) - 1)
                for v in by_formula.values())
    return math.sqrt(total) / len(by_formula)


def predicted_error(p_hat: dict[str, float], names: list[str],
                    t: int) -> Optional[float]:
    """Average over the formulas of (1 - p_hat)^t."""
    return mean_or_none([(1.0 - p_hat[name]) ** t for name in names])


def experiment3(formulas, det, p_hat, out, plt):
    """Monte Carlo runs at n = 20, alpha = 4.26.
    Return (sat names, unsat names, runs per t, unsat runs, Table 3 rows)."""
    log("Experiment 3: Monte Carlo solver ...")
    start = time.time()
    sat_names = select(formulas, det, EXP3_N, EXP3_ALPHA, "SAT")
    unsat_names = select(formulas, det, EXP3_N, EXP3_ALPHA, "UNSAT")
    missing = [name for name in sat_names if name not in p_hat]
    if missing:
        raise SystemExit(f"p_hat missing for {missing}: Experiment 2 must "
                         f"include alpha = {EXP3_ALPHA}")
    mc_sat = {t: run_mc(formulas, sat_names, t) for t in EXP3_TS}
    mc_unsat = run_mc(formulas, unsat_names, EXP3_UNSAT_T)
    log(f"  done in {time.time() - start:.1f} s")
    write_csv(os.path.join(out, "exp3_mc_runs.csv"),
              ["file", "truth", "t", "seed", "answer", "tries", "flips"],
              [[r.formula, "SAT", r.t, r.seed, r.answer, r.tries, r.flips]
               for t in EXP3_TS for r in mc_sat[t]]
              + [[r.formula, "UNSAT", r.t, r.seed, r.answer, r.tries,
                  r.flips] for r in mc_unsat])

    table3 = []  # (t, measured, predicted, wrong runs, runs)
    for t in EXP3_TS:
        wrong = sum(r.answer == "UNSAT" for r in mc_sat[t])
        total = len(mc_sat[t])
        measured = wrong / total if total else None
        table3.append((t, measured, predicted_error(p_hat, sat_names, t),
                       wrong, total))
    write_csv(os.path.join(out, "exp3_error.csv"),
              ["t", "wrong_runs", "runs", "measured_error",
               "predicted_error"],
              [[t, w, total, me, pr] for t, me, pr, w, total in table3])

    heading(f"EXPERIMENT 3: Monte Carlo error (n = {EXP3_N}, "
            f"alpha = {EXP3_ALPHA})")
    print(f"satisfiable formulas: {len(sat_names)}, unsatisfiable: "
          f"{len(unsat_names)}")
    print("Table 3 (left):")
    print(f"{'t':>4} {'wrong/runs':>10} {'measured':>9} {'predicted':>9} "
          f"{'std. error of measured (stratified)':>36}")
    for t, me, pr, wrong, total in table3:
        print(f"{t:>4} {wrong:>5}/{total:<4} {sig(me):>9} {sig(pr):>9} "
              f"{sig(stratified_se(mc_sat[t])):>36}")
    first_measured = next((t for t, me, *_ in table3
                           if me is not None and me < ERROR_TARGET), None)
    first_predicted = next((t for t, _, pr, *_ in table3
                            if pr is not None and pr < ERROR_TARGET), None)
    smallest_t = None
    if sat_names:
        smallest_t = next((t for t in range(1, 100_001)
                           if predicted_error(p_hat, sat_names, t)
                           < ERROR_TARGET), None)
    print(f"first tested t with measured error < 1%:  {first_measured}")
    print(f"first tested t with predicted error < 1%: {first_predicted}")
    print(f"smallest integer t with predicted error < 1%: {smallest_t}")
    if sat_names:
        values = [p_hat[name] for name in sat_names]
        print(f"p_hat over these formulas: min {sig(min(values))}, median "
              f"{sig(statistics.median(values))}, max {sig(max(values))}")
        # The formulas with the smallest p_hat dominate the error at large t.
        # Their mean tries in Experiment 2 (seeds 1-20) and in the t = 100
        # Monte Carlo runs (seeds 1001-1020); the latter are uncensored Las
        # Vegas runs whenever none of them reached t = 100 tries.
        longest = max(EXP3_TS)
        print(f"hardest formulas: mean tries, Experiment 2 vs. Monte Carlo "
              f"t = {longest}")
        for name in sorted(sat_names, key=lambda x: p_hat[x])[:2]:
            runs_t = [r for r in mc_sat[longest] if r.formula == name]
            failed = sum(r.answer == "UNSAT" for r in runs_t)
            mc_mean = statistics.fmean(r.tries for r in runs_t)
            print(f"  {name}: {sig(1.0 / p_hat[name])} vs. {sig(mc_mean)} "
                  f"({failed} of {len(runs_t)} Monte Carlo runs failed)")
    print(f"Table 3 (right), unsatisfiable formulas, t = {EXP3_UNSAT_T}:")
    answered = sum(r.answer == "UNSAT" for r in mc_unsat)
    print(f"  runs = {len(mc_unsat)}, answered UNSAT = {answered}, "
          f"distinct tries per run = {sorted({r.tries for r in mc_unsat})}, "
          f"distinct flips per run = {sorted({r.flips for r in mc_unsat})}")
    print()

    if plt is not None:
        plot_error(plt, out, table3)
    return sat_names, unsat_names, mc_sat, mc_unsat, table3


def plot_error(plt, out: str, table3) -> None:
    ts = [row[0] for row in table3]
    measured = [row[1] for row in table3]
    predicted = [row[2] for row in table3]
    positive = [v for v in measured + predicted if v]
    floor = 10 ** math.floor(math.log10(min(positive))) / 10 if positive \
        else 1e-4
    fig, ax = plt.subplots(figsize=(6, 4))
    ax.plot(ts, predicted, marker="s",
            label=r"predicted error (mean of $(1-\hat p)^t$)")
    shown = [(t, v) for t, v in zip(ts, measured) if v]
    ax.plot([t for t, _ in shown], [v for _, v in shown], marker="o",
            label="measured error (fraction of UNSAT answers)")
    zeros = [t for t, v in zip(ts, measured) if v == 0]
    if zeros:
        ax.plot(zeros, [floor] * len(zeros), ls="none", marker="v",
                color="C1", markersize=8,
                label="measured error = 0 (drawn at the bottom)")
    ax.axhline(ERROR_TARGET, color="gray", ls=":", lw=1, label="1% error")
    ax.set_yscale("log")
    ax.set_ylim(bottom=floor / 1.5)
    ax.set_xlabel("number of tries $t$")
    ax.set_ylabel("error probability (log scale)")
    ax.set_title(rf"Experiment 3: Monte Carlo error ($n = {EXP3_N}$, "
                 rf"$\alpha = {EXP3_ALPHA}$)")
    ax.legend(fontsize=8)
    ax.grid(alpha=0.3, which="both")
    fig.tight_layout()
    fig.savefig(os.path.join(out, "exp3_error.png"), dpi=200)
    plt.close(fig)


# ---------------------------------------------------------------------------
# Table 4: summary for n = 20, alpha = 4.26
# ---------------------------------------------------------------------------
def summary_table(det, lv_runs, sat_names, unsat_names, mc_sat, mc_unsat):
    """Rows (runs, average, worst, average on SAT, average on UNSAT)."""
    det_sat = [det[name][1] for name in sat_names]
    det_unsat = [det[name][1] for name in unsat_names]
    lv = [r.flips for r in lv_runs]
    mc_s = [r.flips for r in mc_sat[EXP3_UNSAT_T]]
    mc_u = [r.flips for r in mc_unsat]
    rows = {
        "det": (det_sat + det_unsat, det_sat, det_unsat),
        "lv": (lv, lv, []),
        "mc": (mc_s + mc_u, mc_s, mc_u),
    }
    table4 = {key: (len(all_), mean_or_none(all_), max(all_, default=None),
                    mean_or_none(s), mean_or_none(u))
              for key, (all_, s, u) in rows.items()}

    heading(f"TABLE 4: summary (n = {EXP3_N}, alpha = {EXP3_ALPHA})")
    print(f"{'solver':>6} {'runs':>5} {'avg':>7} {'worst':>6} "
          f"{'avg SAT':>8} {'avg UNSAT':>9}")
    for key, (runs, avg, worst, avg_s, avg_u) in table4.items():
        print(f"{key:>6} {runs:>5} {sig(avg):>7} {exact(worst):>6} "
              f"{sig(avg_s):>8} {sig(avg_u):>9}")
    wrong = sum(r.answer == "UNSAT" for r in mc_sat[EXP3_UNSAT_T])
    print(f"Monte Carlo (t = {EXP3_UNSAT_T}) wrong UNSAT answers on "
          f"satisfiable formulas: {wrong}/{len(mc_s)}")
    print()
    return table4


# ---------------------------------------------------------------------------
# LaTeX: the four template tables, filled in, rows and columns unchanged
# ---------------------------------------------------------------------------
def latex_tables(table1, table2, table3, mc_unsat, table4) -> list[str]:
    t1 = [r"""\begin{table}[H]
\centering
\begin{tabular}{r r r rr rr}
\toprule
 & & & \multicolumn{2}{c}{tries} & \multicolumn{2}{c}{flips} \\
\cmidrule(lr){4-5}\cmidrule(lr){6-7}
$\alpha$ & formulas & runs & mean & std & mean & std \\
\midrule"""]
    for alpha, nf, nr, tm, ts, fm, fs in table1:
        t1.append(f"{alpha:<4} & {nf} & {nr} & {sig(tm)} & {sig(ts)} & "
                  f"{sig(fm)} & {sig(fs)} \\\\")
    t1.append(r"""\bottomrule
\end{tabular}
\caption{Experiment 2: Las Vegas solver on the satisfiable formulas with
$n = 20$, seeds $1, \dots, 20$.}
\end{table}""")

    t2 = [r"""\begin{table}[H]
\centering
\begin{tabular}{r r rr rr}
\toprule
 & & \multicolumn{2}{c}{backtracking nodes} & \multicolumn{2}{c}{Las Vegas flips} \\
\cmidrule(lr){3-4}\cmidrule(lr){5-6}
$\alpha$ & formulas & mean & median & mean & median \\
\midrule"""]
    for alpha, nf, bm, bmed, lm, lmed in table2:
        t2.append(f"{alpha:<4} & {nf} & {sig(bm)} & {exact(bmed)} & "
                  f"{sig(lm)} & {sig(lmed)} \\\\")
    t2.append(r"""\bottomrule
\end{tabular}
\caption{Experiment 2: work of the two solvers on the same satisfiable
formulas ($n = 20$).}
\end{table}""")

    runs = len(mc_unsat)
    answered = sum(r.answer == "UNSAT" for r in mc_unsat)
    tries = sorted({r.tries for r in mc_unsat})
    flips = sorted({r.flips for r in mc_unsat})
    # Counts are exact; if they ever differed between runs, the mean is shown.
    tries_cell = exact(tries[0]) if len(tries) == 1 else \
        sig(mean_or_none([r.tries for r in mc_unsat]))
    flips_cell = exact(flips[0]) if len(flips) == 1 else \
        sig(mean_or_none([r.flips for r in mc_unsat]))
    t3 = [r"""\begin{table}[H]
\centering
\begin{tabular}{r r r}
\toprule
$t$ & measured error & predicted error \\
\midrule"""]
    for t, measured, predicted, _, _ in table3:
        t3.append(f"{t:<3} & {sig(measured)} & {sig(predicted)} \\\\")
    t3.append(r"""\bottomrule
\end{tabular}
\hspace{1.5em}
\begin{tabular}{l r}
\toprule
\multicolumn{2}{c}{unsatisfiable formulas, $t = 100$} \\
\midrule""")
    t3.append(f"runs & {runs} \\\\")
    t3.append(r"answered \textsc{unsat} (\%) & "
              f"{sig(100.0 * answered / runs if runs else None)} \\\\")
    t3.append(f"tries per run & {tries_cell} \\\\")
    t3.append(f"flips per run & {flips_cell} \\\\")
    t3.append(r"""\bottomrule
\end{tabular}
\caption{Experiment 3: Monte Carlo solver, $n = 20$, $\alpha = 4.26$, seeds
$1001, \dots, 1020$. Left: satisfiable formulas. Right: unsatisfiable
formulas.}
\end{table}""")

    t4 = [r"""\begin{table}[H]
\centering
\small
\begin{tabular}{l c r l r r r r}
\toprule
 & always & & & \multicolumn{2}{c}{all runs} & \multicolumn{2}{c}{average work on} \\
\cmidrule(lr){5-6}\cmidrule(lr){7-8}
solver & correct? & runs & unit & avg.\ work & worst work & SAT & UNSAT \\
\midrule"""]
    labels = (("det", "deterministic", "yes", "nodes"),
              ("lv", "Las Vegas    ", "yes", "flips"),
              ("mc", "Monte Carlo  ", "no", "flips"))
    for key, name, correct, unit in labels:
        runs_k, avg, worst, avg_s, avg_u = table4[key]
        t4.append(f"{name} & {correct} & {runs_k} & {unit} & {sig(avg)} & "
                  f"{exact(worst)} & {sig(avg_s)} & {sig(avg_u)} \\\\")
    t4.append(r"""\bottomrule
\end{tabular}
\caption{Summary of the three solvers for $n = 20$, $\alpha = 4.26$.}
\end{table}""")
    return ["\n".join(t) + "\n" for t in (t1, t2, t3, t4)]


def write_tables(out: str, tables: list[str]) -> None:
    for index, text in enumerate(tables, start=1):
        with open(os.path.join(out, f"table{index}.tex"), "w") as f:
            f.write(text)
    with open(os.path.join(out, "tables.tex"), "w") as f:
        f.write("% Tables 1-4 of Cmpe300_Project3_Tables.tex, filled in by "
                "experiments.py.\n\n" + "\n".join(tables))


# ---------------------------------------------------------------------------
def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    parser.add_argument("--instances", default=os.path.join(HERE, "instances"),
                        help="folder with the .cnf files")
    parser.add_argument("--answers", default=os.path.join(HERE, "answers.csv"),
                        help="optional answers.csv for a cross-check")
    parser.add_argument("--out", default=os.path.join(HERE, "results"),
                        help="output folder")
    args = parser.parse_args()
    os.makedirs(args.out, exist_ok=True)

    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError:
        plt = None
        log("warning: matplotlib is not installed; the plots are skipped "
            "(python3 -m pip install matplotlib)")

    start = time.time()
    formulas = load_formulas(args.instances)
    log(f"loaded {len(formulas)} formulas from {args.instances}")

    det = experiment1(formulas, args.out, plt)
    if os.path.exists(args.answers):
        with open(args.answers) as f:
            truth = {row["file"]: row["answer"] for row in csv.DictReader(f)}
        compared = [name for name in det if name in truth]
        differ = [name for name in compared if truth[name] != det[name][0]]
        print(f"deterministic answers vs {os.path.basename(args.answers)}: "
              f"{len(compared) - len(differ)} of {len(compared)} agree")
        if differ:
            print(f"  differ: {differ}")
        print()

    lv_runs, p_hat, table1, table2 = experiment2(formulas, det, args.out, plt)
    sat_names, unsat_names, mc_sat, mc_unsat, table3 = experiment3(
        formulas, det, p_hat, args.out, plt)
    table4 = summary_table(det, lv_runs.get(EXP3_ALPHA, []), sat_names,
                           unsat_names, mc_sat, mc_unsat)
    write_tables(args.out, latex_tables(table1, table2, table3, mc_unsat,
                                        table4))
    log(f"finished in {time.time() - start:.1f} s; output in {args.out}")


if __name__ == "__main__":
    main()
