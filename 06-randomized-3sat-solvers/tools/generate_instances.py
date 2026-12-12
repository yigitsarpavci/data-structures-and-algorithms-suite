#!/usr/bin/env python3
"""Write the random 3-CNF formulas the experiments run on.

Same grid and file names as the study: n in {10, 15, 20, 30}, seven clause
ratios and 50 formulas per point (1,400 files), from a fixed seed.
"""
import argparse
import os
import random

SIZES = (10, 15, 20, 30)
RATIOS = ("3.0", "3.5", "4.0", "4.26", "4.5", "5.0", "6.0")
PER_POINT = 50


def formula(n: int, m: int, rng: random.Random) -> list[list[int]]:
    """m clauses, each over 3 distinct variables negated with probability 1/2."""
    return [[v if rng.random() < 0.5 else -v
             for v in rng.sample(range(1, n + 1), 3)] for _ in range(m)]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", default="instances")
    parser.add_argument("--seed", type=int, default=300)
    args = parser.parse_args()
    os.makedirs(args.out, exist_ok=True)
    rng = random.Random(args.seed)
    for n in SIZES:
        for ratio in RATIOS:
            m = round(float(ratio) * n)
            for i in range(1, PER_POINT + 1):
                path = os.path.join(args.out, f"n{n}_a{ratio}_{i:03}.cnf")
                with open(path, "w") as f:
                    f.write(f"p cnf {n} {m}\n")
                    for clause in formula(n, m, rng):
                        f.write(f"{' '.join(map(str, clause))} 0\n")


if __name__ == "__main__":
    main()
