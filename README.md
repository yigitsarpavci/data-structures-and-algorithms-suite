# Data Structures & Algorithms Suite

[![CI](https://github.com/yigitsarpavci/data-structures-and-algorithms-suite/actions/workflows/ci.yml/badge.svg)](https://github.com/yigitsarpavci/data-structures-and-algorithms-suite/actions/workflows/ci.yml)
[![Security: CodeQL](https://img.shields.io/badge/security-CodeQL%20%7C%20Dependabot-success?logo=github)](https://github.com/yigitsarpavci/data-structures-and-algorithms-suite/security)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

Six algorithm projects in Java 17 and Python 3: graph routing and failure analysis, a heap-based marketplace allocator, an interpreter for a small functional language, verified complexity analysis, parallel DNA motif search with MPI, and randomized 3-SAT solvers.

---

## Quick Start

```bash
python3 03-functional-language-interpreter/interpreter.py 03-functional-language-interpreter/examples/recursion.txt --scope static
python3 04-asymptotic-complexity-analyzer/complexity_analyzer.py --verify
mpiexec -n 5 python3 05-parallel-genome-motif-analyzer/genom_analyzer.py --seq 05-parallel-genome-motif-analyzer/sequences.txt --motifs 05-parallel-genome-motif-analyzer/motifs.txt --pattern 1
python3 06-randomized-3sat-solvers/tools/verify_solvers.py
```

---

## Suite Overview

| Module | Core Problem Domain | Key Algorithm / Data Structure | Time / Space Complexity |
|---|---|---|---|
| **[01. Graph Network Analyzer](./01-graph-network-analyzer)** | Routing and failure analysis in a communication network | **Multi-criteria Dijkstra** (Pareto pruning), remove-and-recount articulation-point / bridge checks | **$O(V + E)$** per connectivity or failure query |
| **[02. Dynamic Marketplace Allocator](./02-marketplace-matching-simulation)** | Freelancer-to-order matching by a multi-factor composite score | **Custom Binary Max-Heap**, Open-Addressing Hash Tables, Top-$K$ Queries | **$O(\log N)$** Insertion/Extraction |
| **[03. Functional Language Interpreter](./03-functional-language-interpreter)** | Custom functional language execution & scope evaluation | **AST Tree Traversal**, Dual Lexical/Dynamic Scoping, Closures | Recursive AST Evaluation |
| **[04. Asymptotic Complexity Analyzer](./04-asymptotic-complexity-analyzer)** | Closed-form asymptotic & probabilistic complexity verification | **Exact Operation Counting**, Indicator RVs, Monte Carlo & $3^n$ Verification | **$\Theta(n \log n)$** Best · **$\Theta(n^2)$** Avg · **$\Theta(n^3)$** Worst |
| **[05. Parallel Genome Motif Analyzer](./05-parallel-genome-motif-analyzer)** | Approximate DNA motif search across many organisms with MPI | **Dynamic Task Pool**, **3-Stage Pipeline**, **Parallel Pipelines** (blocking point-to-point only) | $O(\lvert S \rvert \cdot L)$ per motif · 1.7× faster with 4 workers |
| **[06. Randomized 3-SAT Solvers](./06-randomized-3sat-solvers)** | Exact vs. randomized satisfiability and the phase transition | **Backtracking**, **Schöning's Random Walk** (Las Vegas and Monte Carlo) | $O(1)$ unsatisfied-clause pick · exponential overall |

---

## Module Details

### 1. Graph Network Analyzer (`01-graph-network-analyzer`)
- **Problem Statement:** Answer routing and failure queries on a changing network of hosts and sealable links.
- **Implementation:**
  - Finds the lowest-latency route under minimum-bandwidth and firewall-clearance constraints, with an optional per-hop penalty, using Dijkstra over Pareto-optimal (cost, hops) states on a custom heap.
  - Counts components and detects cycles with an explicit-stack DFS; tests whether a host is an articulation point or a link is a bridge by removing it and recounting components with BFS.
  - Uses custom array-based adjacency lists and hash maps; a Python runner compares output with four sample cases in CI.

### 2. Marketplace Matching Simulation (`02-marketplace-matching-simulation`)
- **Problem Statement:** Dynamically match incoming service orders to optimal freelancers based on real-time composite score functions (skill compatibility, rating history, reliability, and burnout penalties).
- **Implementation:**
  - Built on a **custom binary max-heap** with indexed element tracking, guaranteeing $O(\log N)$ priority extractions and dynamic in-place key updates.
  - Custom open-addressing hash maps and dynamically resizing array structures for fast attribute lookups.
  - Encapsulates blacklist rules, service-tier categorization, and top-$K$ candidate queries.

### 3. Functional Language Interpreter (`03-functional-language-interpreter`)
- **Problem Statement:** Build an interpreter for a custom-designed functional programming language supporting first-class functions, closures, dynamic lists, and dual scoping mechanics.
- **Implementation:**
  - Implements recursive Abstract Syntax Tree (AST) evaluation with errors reported by line and column.
  - Features toggleable lexical (static) and dynamic scoping resolution via isolated environment chains.
  - Includes recursion depth guards, test suites, and zero external runtime dependencies.

### 4. Asymptotic Complexity Analyzer (`04-asymptotic-complexity-analyzer`)
- **Problem Statement:** Derive and empirically verify exact best-case, worst-case, and average-case complexity bounds for a multi-branch string-processing algorithm with state-dependent nested loops.
- **Implementation:**
  - Derives exact closed-form operation counts $B_k(n)$, $W_k(n)$, and $A_k(n)$ across four basic-operation sets using indicator random variables and geometric series expectations.
  - Validates theoretical formulas with zero discrepancy against an instrumented counter engine, exhaustive $3^n$ state-space enumeration ($n \le 9$), and 2,000-trial Monte Carlo simulations.
  - Benchmarks counter-free wall-clock execution across $n \in [1, 400]$, confirming $\Theta(n \log n)$ best-case, $\Theta(n^2)$ average-case, and $\Theta(n^3)$ worst-case scaling.

### 5. Parallel Genome Motif Analyzer (`05-parallel-genome-motif-analyzer`)
- **Problem Statement:** Clean noisy DNA strings and count motif occurrences with at most one mismatch, reporting per-motif total frequency and prevalence, under three MPI communication patterns that use only blocking `send`/`recv`.
- **Implementation:**
  - **Dynamic task pool** (`ANY_SOURCE` + `MPI.Status`), a **3-stage pipeline** (preprocess → match → aggregate) and **independent parallel pipelines** with two-level data partitioning and round-robin dispatch.
  - Deadlock-free shutdown through per-worker `STOP` tags and sentinels that travel down each pipeline; all patterns share the same analysis functions.
  - A cross-check tool compares every pattern and process count byte-for-byte with an independent sequential implementation (run in CI); timing shows why the linear pipeline is bound by its Matcher stage.

### 6. Randomized 3-SAT Solvers (`06-randomized-3sat-solvers`)
- **Problem Statement:** Decide whether a 3-CNF formula is satisfiable, exactly and with random search, and compare the work each approach needs.
- **Implementation:**
  - Backtracking with per-variable clause lists, and Schöning's random walk as a **Las Vegas** and a **Monte Carlo** solver with incrementally maintained unsatisfied clauses.
  - Seeded, repeatable experiments show the phase transition and a Monte Carlo error that falls from 73% to 0.6%, close to the predicted curve.
  - A cross-check against exhaustive search on 200 random formulas runs in CI.

---

## Build & Execution

Modules 01–02 compile with standard Java (JDK 17+) and read your own input file (module 01 has sample inputs under `tests/testcases/inputs/`). Modules 03–05 run on Python 3.8+ and module 06 on Python 3.10+; module 05 also needs an MPI implementation and `mpi4py`.

```bash
# Clone the repository
git clone https://github.com/yigitsarpavci/data-structures-and-algorithms-suite.git
cd data-structures-and-algorithms-suite

# 1. Compile & run Graph Network Analyzer
cd 01-graph-network-analyzer
javac src/*.java -d bin
java -cp bin Main tests/testcases/inputs/type2_1_small.txt output.txt

# 2. Compile & run Marketplace Matching Simulation
cd ../02-marketplace-matching-simulation
javac src/*.java -d bin
java -cp bin Main tests/sample_input.txt output.txt

# 3. Run Functional Language Interpreter
cd ../03-functional-language-interpreter
python3 interpreter.py examples/recursion.txt --scope static

# 4. Run Asymptotic Complexity Analyzer & Empirical Verification
cd ../04-asymptotic-complexity-analyzer
python3 complexity_analyzer.py --verify
python3 complexity_analyzer.py --count aabcbba

# 5. Run Parallel Genome Motif Analyzer (Pattern 1/2/3) & cross-check all patterns
cd ../05-parallel-genome-motif-analyzer
mpiexec -n 5 python3 genom_analyzer.py --seq sequences.txt --motifs motifs.txt --pattern 1
python3 tools/verify_patterns.py --oversubscribe

# 6. Run the 3-SAT solvers' cross-check
cd ../06-randomized-3sat-solvers
python3 tools/verify_solvers.py
```

---

## License

[MIT](LICENSE) · Yiğit Sarp Avcı · [GitHub](https://github.com/yigitsarpavci) · [LinkedIn](https://www.linkedin.com/in/yigitsarpavci)
