#!/usr/bin/env python3
"""Check all three solvers against exhaustive search on small random formulas."""
import itertools
import os
import random
import subprocess
import sys
import tempfile

from generate_instances import formula

SAT_PY = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "sat.py")


def holds(bits, clauses) -> bool:
    return all(any(bits[abs(x) - 1] == (x > 0) for x in c) for c in clauses)


def solve(*args) -> str:
    return subprocess.run([sys.executable, SAT_PY, *args], check=True,
                          capture_output=True, text=True).stdout.splitlines()[0]


def check_model(line: str, n: int, clauses) -> None:
    values = [v == "1" for v in line.split()[1:]]
    assert len(values) == n and holds(values, clauses), f"bad assignment: {line}"


def main() -> None:
    rng = random.Random(1)
    counts = {"SAT": 0, "UNSAT": 0}
    with tempfile.TemporaryDirectory() as folder:
        path = os.path.join(folder, "f.cnf")
        for i in range(200):
            n = rng.randint(3, 10)
            clauses = formula(n, round(rng.uniform(2.0, 7.0) * n), rng)
            with open(path, "w") as f:
                f.write(f"p cnf {n} {len(clauses)}\n")
                f.writelines(f"{' '.join(map(str, c))} 0\n" for c in clauses)
            sat = any(holds(bits, clauses) for bits in
                      itertools.product((False, True), repeat=n))
            counts["SAT" if sat else "UNSAT"] += 1

            det = solve("det", path)
            assert det.startswith("SAT" if sat else "UNSAT"), f"det: {det}"
            if sat:
                check_model(det, n, clauses)
                check_model(solve("lv", path, str(i)), n, clauses)
            mc = solve("mc", path, "5", str(i))
            if mc.startswith("SAT"):  # Monte Carlo may miss, never invent
                check_model(mc, n, clauses)
    print(f"all checks passed: {counts['SAT']} SAT, {counts['UNSAT']} UNSAT")


if __name__ == "__main__":
    main()
