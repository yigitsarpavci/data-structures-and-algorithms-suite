# Parallel Genome Motif Analyzer (MPI)

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Language: Python 3](https://img.shields.io/badge/Language-Python%203.8%2B-3776AB?logo=python&logoColor=white)](#installation--usage)
[![MPI: mpi4py + OpenMPI](https://img.shields.io/badge/MPI-mpi4py%20%7C%20OpenMPI-brightgreen.svg)](#communication-patterns)
[![Course: CMPE 300](https://img.shields.io/badge/Course-CMPE%20300%20Boğaziçi-purple.svg)](#overview)

## Table of Contents
- [Overview](#overview)
- [Analysis Pipeline](#analysis-pipeline)
- [Communication Patterns](#communication-patterns)
- [Verification & Running Time](#verification--running-time)
- [Design Decisions & Limitations](#design-decisions--limitations)
- [Project Structure](#project-structure)
- [Installation & Usage](#installation--usage)
- [Full Technical Report](#full-technical-report)
- [License](#license)
- [Related Projects](#related-projects)

---

## Overview

A parallel DNA motif search written with **mpi4py** for the **CMPE 300 (Analysis of Algorithms)** course at **Boğaziçi University**, as a pair project with Mehmet Doğukan Sungu.

The program cleans raw DNA sequences, counts approximate occurrences of each target motif (Hamming distance $\le 1$) and reports two metrics per motif: the **Total Motif Frequency** (sum of matches over all organisms) and the **Sequence Prevalence** (number of organisms with at least one match). The same analysis runs under three MPI communication patterns, built only from blocking point-to-point `send`/`recv` and `MPI.Status`: no collectives and no non-blocking calls.

---

## Analysis Pipeline

For every organism line `<SEQ_ID> <RAW_DNA>`:

1. **Preprocess:** drop the ID, upper-case the string and keep only `A`, `C`, `G`, `T` (removes spaces, punctuation and unknown bases such as `N`).
2. **Match:** slide a window of length $L$ over the clean sequence and count windows with $d_H(X, Y) = \sum_{r} \mathbb{I}(X[r] \neq Y[r]) \le 1$, stopping each comparison as soon as the second mismatch appears. The counts for all $M$ motifs form the fingerprint vector $\mathbf{V}_i$.
3. **Aggregate:** $\text{TMF}[j] = \sum_i \mathbf{V}_i[j]$ and $\text{SP}[j] = \sum_i \mathbb{I}(\mathbf{V}_i[j] > 0)$. Both are sums over organisms, so partial results from disjoint groups of organisms can be merged by plain addition.

Matching costs $O(|S| \cdot L)$ per motif in the worst case, so it is almost all of the work; preprocessing and aggregation are linear and cheap.

---

## Communication Patterns

| Pattern | Ranks (`-n`) | How the work is split | Where the parallelism comes from |
| :-- | :-- | :-- | :-- |
| **1. Dynamic Task Pool** | $\ge 3$ | Manager hands out one sequence at a time; a worker gets the next one as soon as it returns a fingerprint vector | Every worker does full matching; load balances itself across uneven sequence lengths |
| **2. 3-Stage Linear Pipeline** | exactly 4 | Manager → Preprocessor → Matcher → Aggregator, packets of $\lceil N/10 \rceil$ sequences | Stages overlap on consecutive packets |
| **3. Parallel Pipelines** | $1 + 3i,\ i \ge 2$ | $N/i$ sequences per pipeline, each block cut into micro-chunks of $\lceil B/10 \rceil$ and sent round-robin | $i$ independent pipelines, partial TMF/SP merged by the Manager |

Termination works without any collective: in Pattern 1 the Manager sends exactly one `STOP` tag to each worker, and in the pipelines a `STOP` sentinel travels down each chain behind the last packet. Messages only flow forward in the pipelines, so no cycle of blocking calls can deadlock.

---

## Verification & Running Time

`tools/verify_patterns.py` runs every pattern with several process counts (including more workers than sequences and four pipelines) and compares the output byte-for-byte with an independently written sequential implementation. CI runs it on every push.

Wall-clock time for the sample sequences repeated 20 times ($N = 2400$), best of three runs on an Apple M2 (4 performance + 4 efficiency cores). The analysis functions alone in a plain loop take about 3.3 s:

| Pattern | `-n` | Ranks doing matching | Time |
| :-- | :-: | :-: | :-: |
| 1. Task Pool | 3 | 2 | 2.5 s |
| 1. Task Pool | 5 | 4 | **1.9 s** |
| 1. Task Pool | 8 | 7 | 2.6 s |
| 2. Linear Pipeline | 4 | 1 | 4.2 s |
| 3. Parallel Pipelines | 7 | 2 | 3.3 s |
| 3. Parallel Pipelines | 10 | 3 | 2.3 s |

- The linear pipeline is not faster than the sequential loop: matching dominates, so the single Matcher sets the pace and the other stages wait. A pipeline only pays off when its stages cost about the same.
- Parallel pipelines scale with the number of Matchers, at the price of three ranks per Matcher.
- The task pool is fastest, but going from 4 to 7 workers got slower on this machine, most likely because the extra workers land on efficiency cores.

---

## Design Decisions & Limitations

- **Analysis separate from communication:** the three patterns call the same analysis functions, so any disagreement between patterns can only come from the communication code. The stage functions are shared by Patterns 2 and 3.
- **Manager does both splits in Pattern 3:** the specification says each stage receives a micro-chunk from the previous stage, and for the Preprocessor that is the Manager.
- **Pickle-based messages:** lower-case `comm.send`/`comm.recv` serialize Python objects, which keeps the code simple but costs more than buffer-based `Send`/`Recv`. With packets of a few dozen sequences this overhead is small next to matching.
- **Single host only:** the running times above come from one laptop and are meant to show trends, not precise speed-ups.

---

## Project Structure

```text
05-parallel-genome-motif-analyzer/
├── genom_analyzer.py        # Analysis functions, the three MPI patterns and the CLI
├── sequences.txt            # Sample input: 120 organisms with noisy DNA strings
├── motifs.txt               # Sample input: 8 motifs of length 6
├── LICENSE                  # MIT License
├── README.md                # This file
├── tools/
│   └── verify_patterns.py   # Sequential cross-check for all patterns and an optional timing run
└── report/
    ├── report.pdf           # 9-page report: design, test runs, running time, work sharing
    └── report.tex           # LaTeX source of the report
```

---

## Installation & Usage

Requires **Python 3.8+**, an MPI implementation (OpenMPI or MPICH) and **mpi4py**.

```bash
# macOS: brew install open-mpi    Ubuntu: sudo apt-get install openmpi-bin libopenmpi-dev
python3 -m pip install mpi4py

git clone https://github.com/yigitsarpavci/data-structures-and-algorithms-suite.git
cd data-structures-and-algorithms-suite/05-parallel-genome-motif-analyzer

# Pattern 1 with 4 workers, Pattern 2, Pattern 3 with 2 pipelines
mpiexec -n 5 python3 genom_analyzer.py --seq sequences.txt --motifs motifs.txt --pattern 1
mpiexec -n 4 python3 genom_analyzer.py --seq sequences.txt --motifs motifs.txt --pattern 2
mpiexec -n 7 python3 genom_analyzer.py --seq sequences.txt --motifs motifs.txt --pattern 3

# Check every pattern against the sequential reference (add --bench 20 for timings)
python3 tools/verify_patterns.py --oversubscribe
```

Expected output on the sample input:

```text
Total Motif Frequency (TMF)
TATAAA: 642
CGTACG: 771
GGCCAA: 590
ATGCAT: 497
TTAGGG: 619
CGCGAT: 861
ACGTAC: 744
GCTAGC: 627

Sequence Prevalence (SP)
TATAAA: 118
CGTACG: 120
GGCCAA: 114
ATGCAT: 114
TTAGGG: 118
CGCGAT: 120
ACGTAC: 118
GCTAGC: 120
```

---

## Full Technical Report

The 9-page report, with the design of each pattern, the deadlock argument, all test runs and the running-time discussion, is in [`report/report.pdf`](report/report.pdf).

---

## License

This project is licensed under the **MIT License**. See the [LICENSE](LICENSE) file for details.

---

## Related Projects

- **[MatrixNet](../01-graph-network-analyzer)**: Network analyzer with constrained Dijkstra routing and connectivity/failure checks.
- **[GigMatch-Pro](../02-marketplace-matching-simulation)**: Dynamic freelance marketplace allocator powered by indexed binary max-heaps.
- **[Aura](../03-functional-language-interpreter)**: Custom functional programming language interpreter with dual lexical and dynamic scoping.
- **[Complexity Analyzer](../04-asymptotic-complexity-analyzer)**: Closed-form and probabilistic complexity bounds checked by exhaustive enumeration.

---

*Developed by Yiğit Sarp Avcı and Mehmet Doğukan Sungu*
