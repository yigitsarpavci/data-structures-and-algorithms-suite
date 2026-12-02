# Graph Network Analyzer (MatrixNet)

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Language: Java 17](https://img.shields.io/badge/Language-Java%2017-ED8B00?logo=openjdk&logoColor=white)](#technical-specifications)
[![Algorithm: Constrained Dijkstra](https://img.shields.io/badge/Algorithm-Constrained%20Dijkstra-brightgreen.svg)](#algorithmic-focus)

## Table of Contents
- [Overview](#overview)
- [Algorithmic Focus](#algorithmic-focus)
- [Key Features](#key-features)
- [Technical Specifications](#technical-specifications)
- [Installation & Usage](#installation--usage)
- [Testing](#testing)
- [License](#license)
- [Related Projects](#related-projects)

---

## Overview

**MatrixNet** is a graph-theory-based network topology analysis engine developed for the **CMPE 250 (Data Structures and Algorithms)** curriculum at **Boğaziçi University**. It simulates a changing communication network in which an operator looks for single points of failure and disconnected clusters and routes traffic around sealed links.

---

## Algorithmic Focus

- **Constrained routing:** Dijkstra over Pareto-optimal (cost, hop count) states finds the cheapest route that satisfies a minimum bandwidth and each link's firewall clearance, with an optional per-hop latency penalty and lexicographic tie-breaking.
- **Connectivity:** An explicit-stack DFS counts connected components and detects cycles in the undirected network.
- **Failure analysis:** To decide whether a host is an articulation point or a link is a bridge, it is removed and the components are recounted with BFS: $O(V + E)$ per query.

---

## Key Features

- **Dynamic network:** Hosts and links are added and links are sealed or unsealed while queries run; component results are cached until the network changes.
- **Custom Data Structures:** Array-based adjacency lists, hand-written hash maps and a custom state heap for routing.
- **Automated Validation:** A Python runner (`tests/test_runner.py`) compares output with sample cases; CI runs it.

---

## Technical Specifications

- **Language:** Java 17
- **Data Structures:** Array-based adjacency lists, explicit DFS stack, BFS queue, custom hash maps and heap.
- **Memory:** Reuses pre-allocated state arrays across queries to limit per-query allocations.

---

## Installation & Usage

```bash
# Clone the suite repository
git clone https://github.com/yigitsarpavci/data-structures-and-algorithms-suite.git
cd data-structures-and-algorithms-suite/01-graph-network-analyzer

# Compile the source
javac src/*.java -d bin

# Run the network analyzer
java -cp bin Main tests/testcases/inputs/type2_1_small.txt output.txt
```

---

## Testing

The runner expects the sources, `testcases/` and itself in one folder (this is what CI does):

```bash
mkdir work && cp -r src/*.java tests/testcases tests/test_runner.py work/
cd work && python3 test_runner.py
```

> **Note:** Stress-test inputs larger than 2 MB are not versioned to keep the repository light; `tests/test_runner.py` runs the four included sample cases.

---

## License

This project is licensed under the **MIT License**. See the [LICENSE](LICENSE) file for details.

---

## Related Projects

- **[GigMatch-Pro](../02-marketplace-matching-simulation)**: Freelance marketplace allocator built on indexed binary max-heaps and open-addressing hash tables.
- **[Aura](../03-functional-language-interpreter)**: Interpreter for a small functional language with switchable lexical and dynamic scoping.
- **[Complexity Analyzer](../04-asymptotic-complexity-analyzer)**: Closed-form and probabilistic complexity bounds checked by exhaustive enumeration.
- **[Parallel Genome Motif Analyzer](../05-parallel-genome-motif-analyzer)**: Approximate DNA motif search under three MPI communication patterns.

---

*Developed by Yiğit Sarp Avcı*
