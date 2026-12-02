# Marketplace Matching Simulation (GigMatch-Pro)

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Language: Java 17](https://img.shields.io/badge/Language-Java%2017-ED8B00?logo=openjdk&logoColor=white)](#tech-stack)
[![Data Structures: Indexed Max-Heap](https://img.shields.io/badge/Data%20Structures-Indexed%20Max--Heap%20%7C%20O(log%20N)-brightgreen.svg)](#tech-stack)

A freelance marketplace simulation and priority matching engine in **Java 17** that processes a stream of customer and freelancer operations. Developed for the **CMPE 250 (Data Structures and Algorithms)** curriculum at **Boğaziçi University**.

The platform models a multi-tier service marketplace where freelancers are ranked and matched dynamically using a composite scoring function incorporating skill profiles, historical ratings, cancellation reliability, and burnout penalties.

---

## Key Features

### 1. User & Access Management
- Registration of customers and freelancers with O(1) unique ID enforcement via custom open-addressing hash tables.
- Customer-specific freelancer blacklisting and platform-wide ban enforcement.

### 2. Priority-Based Matching Engine
- Freelancers partitioned into specialized service buckets (`ServiceBucket`).
- Top-$K$ candidate extraction using a custom **indexed binary max-heap** ($O(\log N)$ updates).
- Composite score evaluation combining weighted service skill vectors, incremental rating averages, reliability ratios, and burnout state.

### 3. Freelancer Lifecycle & Customer Loyalty
- Skill progression on high-rated completions and skill degradation on cancellations.
- Monthly simulation ticks updating burnout thresholds, queued price/service transitions, and customer loyalty tiers (`Bronze`, `Silver`, `Gold`, `Platinum`).

---

## Tech Stack

- **Language:** Java 17
- **Custom Data Structures (Zero `java.util` Collection Overhead):**
  - Open-addressing hash maps (`StringMap`) for $O(1)$ entity lookups
  - Dynamic resizing arrays (`ObjList`)
  - Indexed binary max-heaps (`ServiceBucket`) supporting $O(\log N)$ in-place priority key updates
- **I/O Optimization:** Custom buffered byte-stream parser (`FastScanner`) for high-volume simulation logs.

---

## Build and Run

```bash
# Clone the suite repository
git clone https://github.com/yigitsarpavci/data-structures-and-algorithms-suite.git
cd data-structures-and-algorithms-suite/02-marketplace-matching-simulation

# Compile and run
javac src/*.java -d bin
java -cp bin Main tests/sample_input.txt output.txt
diff output.txt tests/sample_output.txt   # no output means it matches
```

### Input format

One command per line, for example:

```
register_customer C1
register_freelancer F1 paint 120 80 60 50 40 70   # id, service, price, 5 skill scores (0–100)
request_job C1 paint 2                             # customer, service, top-K to list
employ_freelancer C1 F1
complete_and_rate F1 5
simulate_month
query_freelancer F1
```

Other commands: `cancel_by_customer`, `cancel_by_freelancer`, `blacklist`, `unblacklist`, `change_service`, `query_customer`, `update_skill`. Services: `paint`, `web_dev`, `graphic_design`, `data_entry`, `tutoring`, `cleaning`, `writing`, `photography`, `plumbing`, `electrical`.

---

## License

This project is licensed under the **MIT License**. See the [LICENSE](LICENSE) file for details.

---

## Related Projects

- **[MatrixNet](../01-graph-network-analyzer)**: Network analyzer with constrained Dijkstra routing and connectivity and failure checks.
- **[Aura](../03-functional-language-interpreter)**: Interpreter for a small functional language with switchable lexical and dynamic scoping.
- **[Complexity Analyzer](../04-asymptotic-complexity-analyzer)**: Closed-form and probabilistic complexity bounds checked by exhaustive enumeration.
- **[Parallel Genome Motif Analyzer](../05-parallel-genome-motif-analyzer)**: Approximate DNA motif search under three MPI communication patterns.

---

*Developed by Yiğit Sarp Avcı*
