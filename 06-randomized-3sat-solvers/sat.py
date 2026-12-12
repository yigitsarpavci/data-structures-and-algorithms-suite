#!/usr/bin/env python3
"""CMPE 300 Project 3: deterministic, Las Vegas and Monte Carlo 3-SAT solvers.

Usage:
    python3 sat.py det <file.cnf>
    python3 sat.py lv  <file.cnf> <seed>
    python3 sat.py mc  <file.cnf> <tries> <seed>

Exactly two lines are written to standard output:
    line 1: "SAT v1 v2 ... vn", "UNSAT", or "UNKNOWN" (lv only)
    line 2: "WORK nodes=<count>" (det) or "WORK tries=<count> flips=<count>"
Warnings and errors go to standard error. Only the standard library is used.
"""

from __future__ import annotations

import random
import sys
from typing import NoReturn, Optional

LV_MAX_TRIES = 10_000  # safety limit of the Las Vegas solver

Clause = list[int]
Assignment = list[int]  # a[i] is the value of x_i; index 0 is unused


# ---------------------------------------------------------------------------
# Input
# ---------------------------------------------------------------------------
def read_dimacs(path: str) -> tuple[int, list[Clause]]:
    """Parse a DIMACS CNF file and return (n, clauses).

    A clause is a list of non-zero integers: i stands for x_i and -i for
    the negation of x_i. A clause may span several lines and ends with 0.
    Lines starting with 'c' are comments; a line starting with '%' ends the
    input (some benchmark files use it). Inconsistencies with the header are
    reported on standard error but are not fatal, so that a slightly
    malformed file still gets an answer.
    """
    n: Optional[int] = None
    m: Optional[int] = None
    clauses: list[Clause] = []
    current: Clause = []
    with open(path) as f:
        for raw in f:
            line = raw.strip()
            if not line or line.startswith("c"):
                continue
            if line.startswith("%"):
                break
            if line.startswith("p"):
                fields = line.split()
                if len(fields) != 4 or fields[1] != "cnf":
                    raise ValueError(f"malformed problem line: {line!r}")
                n, m = int(fields[2]), int(fields[3])
                continue
            for token in line.split():
                literal = int(token)
                if literal == 0:
                    clauses.append(current)
                    current = []
                else:
                    current.append(literal)
    if current:  # the last clause was not terminated by 0
        clauses.append(current)

    max_var = max((abs(lit) for clause in clauses for lit in clause),
                  default=0)
    if n is None:
        _warn("missing 'p cnf' line; n is taken from the largest variable")
        n = max_var
    if m is not None and m != len(clauses):
        _warn(f"header announces {m} clauses, {len(clauses)} were read")
    if max_var > n:
        _warn(f"variable {max_var} exceeds n = {n}; n is raised to {max_var}")
        n = max_var
    return n, clauses


def _warn(message: str) -> None:
    sys.stderr.write(f"warning: {message}\n")


def literal_is_true(literal: int, a: Assignment) -> bool:
    """Value of a literal under a complete 0/1 assignment."""
    return a[literal] == 1 if literal > 0 else a[-literal] == 0


# ---------------------------------------------------------------------------
# Helper shared by the Las Vegas and the Monte Carlo solver
# ---------------------------------------------------------------------------
def satisfies(a: Assignment, clauses: list[Clause]) -> bool:
    """Return True iff every clause has at least one true literal: O(m)."""
    return all(any(literal_is_true(lit, a) for lit in clause)
               for clause in clauses)


# ---------------------------------------------------------------------------
# Part A: deterministic backtracking solver (Algorithm 1)
# ---------------------------------------------------------------------------
UNASSIGNED = -1


def backtrack(n: int,
              clauses: list[Clause]) -> tuple[bool, Optional[Assignment], int]:
    """Algorithm 1. Return (True, assignment, nodes) or (False, None, nodes).

    Variables are assigned in the order x_1, x_2, ..., x_n, value 0 before
    value 1. nodes is the number of calls to Search, the root call included.
    """
    a: list[int] = [UNASSIGNED] * (n + 1)

    # clauses_of[v] holds every clause that contains x_v, each clause once.
    # dict.fromkeys removes a repeated variable while keeping the file order.
    clauses_of: list[list[Clause]] = [[] for _ in range(n + 1)]
    for clause in clauses:
        for v in dict.fromkeys(abs(lit) for lit in clause):
            clauses_of[v].append(clause)

    # An empty clause (impossible in 3-CNF) is false under every assignment
    # but contains no variable, so the per-variable check below would never
    # see it. The root call alone decides such a formula.
    if any(not clause for clause in clauses):
        return False, None, 1

    nodes = 0

    def has_conflict(v: int) -> bool:
        """True iff a clause containing x_v has all literals assigned and
        false. Only these clauses can have become false by assigning x_v."""
        for clause in clauses_of[v]:
            for lit in clause:
                value = a[abs(lit)]
                if value == UNASSIGNED or (value == 1) == (lit > 0):
                    break  # an unassigned or true literal: no conflict here
            else:
                return True
        return False

    def search(v: int) -> bool:
        nonlocal nodes
        nodes += 1  # work count: one node of the search tree
        if v > n:
            return True  # every variable assigned without a conflict
        for value in (0, 1):
            a[v] = value
            if not has_conflict(v) and search(v + 1):
                return True
        a[v] = UNASSIGNED
        return False

    # The recursion depth is n + 1; the limit is raised only for large n.
    old_limit = sys.getrecursionlimit()
    sys.setrecursionlimit(max(old_limit, n + 100))
    try:
        found = search(1)
    finally:
        sys.setrecursionlimit(old_limit)
    return (True, a, nodes) if found else (False, None, nodes)


# ---------------------------------------------------------------------------
# Parts B and C: Schoening's random walk (Algorithm 2)
# ---------------------------------------------------------------------------
class RandomWalk:
    """Runs tries of Schoening's random walk (Algorithm 2) on one formula.

    State kept during a try, so that a step costs O(1) plus the number of
    occurrences of the flipped variable:
      true_count[c]  number of true literals of clause c;
      unsat          indices of the unsatisfied clauses;
      position[c]    index of clause c in unsat, or -1 if c is satisfied.
    A uniformly random unsatisfied clause is unsat[randrange(len(unsat))].
    A clause that becomes satisfied is removed in O(1) by moving the last
    element of unsat into its slot.
    """

    def __init__(self, n: int, clauses: list[Clause]) -> None:
        self.n = n
        self.clauses = clauses
        # Distinct variables of each clause, in literal order; line 8 of
        # Algorithm 2 picks one of them uniformly at random.
        self.variables = [tuple(dict.fromkeys(abs(lit) for lit in clause))
                          for clause in clauses]
        # occurrences[x]: (clause index, literal is positive) for every
        # occurrence of the variable x.
        self.occurrences: list[list[tuple[int, bool]]] = [
            [] for _ in range(n + 1)]
        for index, clause in enumerate(clauses):
            for lit in clause:
                self.occurrences[abs(lit)].append((index, lit > 0))
        # An empty clause can never be satisfied and has no variable to flip.
        self.has_empty_clause = any(not clause for clause in clauses)
        self.flips = 0  # shared by all tries of one run

    def try_once(self, rng: random.Random) -> Optional[Assignment]:
        """One try (Algorithm 2): a satisfying assignment, or None (fail)."""
        n, clauses = self.n, self.clauses
        m = len(clauses)

        # Line 2: a uniformly random assignment.
        a: Assignment = [0] * (n + 1)
        for i in range(1, n + 1):
            a[i] = rng.getrandbits(1)

        true_count = [0] * m
        position = [-1] * m
        unsat: list[int] = []
        for index, clause in enumerate(clauses):
            count = sum(1 for lit in clause if literal_is_true(lit, a))
            true_count[index] = count
            if count == 0:
                position[index] = len(unsat)
                unsat.append(index)

        if self.has_empty_clause:
            return None

        for _ in range(3 * n):  # line 3
            if not unsat:  # line 4: a satisfies F
                return a
            # Line 7: an unsatisfied clause, uniformly at random.
            chosen = unsat[rng.randrange(len(unsat))]
            # Line 8: one of its variables, uniformly at random.
            variables = self.variables[chosen]
            x = variables[rng.randrange(len(variables))]
            # Line 9: flip x and count the flip.
            a[x] ^= 1
            self.flips += 1
            self._update_after_flip(x, a[x] == 1, true_count, position, unsat)

        return a if not unsat else None  # lines 11-14

    def _update_after_flip(self, x: int, x_is_true: bool,
                           true_count: list[int], position: list[int],
                           unsat: list[int]) -> None:
        """Update the clause counters and the unsat list after flipping x."""
        for index, positive in self.occurrences[x]:
            if positive == x_is_true:  # this literal has become true
                true_count[index] += 1
                if true_count[index] == 1:  # the clause is now satisfied
                    slot = position[index]
                    last = unsat.pop()
                    if last != index:
                        unsat[slot] = last
                        position[last] = slot
                    position[index] = -1
            else:  # this literal has become false
                true_count[index] -= 1
                if true_count[index] == 0:  # the clause is now unsatisfied
                    position[index] = len(unsat)
                    unsat.append(index)


def random_walk_solver(
        n: int, clauses: list[Clause], max_tries: int,
        rng: random.Random) -> tuple[Optional[Assignment], int, int]:
    """Loop shared by Algorithms 3 and 4: call Try until one succeeds or
    max_tries tries have been made. Return (assignment or None, tries,
    flips). A returned assignment has been verified with satisfies()."""
    walk = RandomWalk(n, clauses)
    tries = 0
    for _ in range(max_tries):
        tries += 1
        result = walk.try_once(rng)
        if result is not None:
            if not satisfies(result, clauses):  # guards the incremental code
                raise AssertionError("random walk returned a non-solution")
            return result, tries, walk.flips
    return None, tries, walk.flips


def las_vegas(n: int, clauses: list[Clause], seed: int,
              max_tries: int = LV_MAX_TRIES
              ) -> tuple[str, Optional[Assignment], int, int]:
    """Algorithm 3. Return ("SAT", a, tries, flips), or
    ("UNKNOWN", None, tries, flips) when all max_tries tries failed."""
    rng = random.Random(seed)
    a, tries, flips = random_walk_solver(n, clauses, max_tries, rng)
    return ("SAT" if a is not None else "UNKNOWN"), a, tries, flips


def monte_carlo(n: int, clauses: list[Clause], t: int, seed: int
                ) -> tuple[str, Optional[Assignment], int, int]:
    """Algorithm 4. Return ("SAT", a, tries, flips), or
    ("UNSAT", None, tries, flips); an UNSAT answer may be wrong."""
    rng = random.Random(seed)
    a, tries, flips = random_walk_solver(n, clauses, t, rng)
    return ("SAT" if a is not None else "UNSAT"), a, tries, flips


# ---------------------------------------------------------------------------
# Command line interface
# ---------------------------------------------------------------------------
def format_sat(a: Assignment, n: int) -> str:
    """'SAT v1 ... vn' with single spaces and no trailing space."""
    return " ".join(["SAT"] + ["1" if a[i] == 1 else "0"
                               for i in range(1, n + 1)])


def _fail(message: str, show_usage: bool = True) -> NoReturn:
    sys.stderr.write(f"error: {message}\n")
    if show_usage:
        sys.stderr.write(__doc__)
    sys.exit(2 if show_usage else 1)


def _parse_int(text: str, name: str) -> int:
    try:
        return int(text)
    except ValueError:
        _fail(f"{name} must be an integer, got {text!r}")


def main(argv: list[str]) -> None:
    arg_count = {"det": 3, "lv": 4, "mc": 5}
    if len(argv) < 2 or argv[1] not in arg_count:
        _fail("the mode must be one of det, lv, mc")
    mode = argv[1]
    if len(argv) != arg_count[mode]:
        _fail(f"wrong number of arguments for mode '{mode}'")

    # Validate the numeric arguments before doing any work.
    if mode == "lv":
        seed = _parse_int(argv[3], "seed")
    elif mode == "mc":
        t = _parse_int(argv[3], "tries")
        if t < 0:
            _fail("tries must be non-negative")
        seed = _parse_int(argv[4], "seed")

    try:
        n, clauses = read_dimacs(argv[2])
    except (OSError, ValueError) as exc:
        _fail(f"cannot read {argv[2]}: {exc}", show_usage=False)

    if mode == "det":
        found, a, nodes = backtrack(n, clauses)
        answer = format_sat(a, n) if found else "UNSAT"
        work = f"WORK nodes={nodes}"
    else:
        if mode == "lv":
            result, a, tries, flips = las_vegas(n, clauses, seed)
        else:
            result, a, tries, flips = monte_carlo(n, clauses, t, seed)
        answer = format_sat(a, n) if result == "SAT" else result
        work = f"WORK tries={tries} flips={flips}"

    sys.stdout.write(f"{answer}\n{work}\n")


if __name__ == "__main__":
    main(sys.argv)
