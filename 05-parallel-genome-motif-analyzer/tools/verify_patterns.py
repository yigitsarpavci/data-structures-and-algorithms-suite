"""
Cross-checks genom_analyzer.py against an independent sequential implementation.

For every (pattern, process count) pair it runs the MPI program with mpiexec and
compares its stdout byte-for-byte with the output of a plain single-process
loop. The reference is written separately on purpose (regex cleaning, zip-based
Hamming distance) so that a bug in the shared analysis functions would not be
hidden by comparing the program with itself.

Usage (from the module folder):
    python3 tools/verify_patterns.py                    # sample input, all patterns
    python3 tools/verify_patterns.py --bench 20         # also time a 20x larger input
    python3 tools/verify_patterns.py --oversubscribe    # allow more ranks than cores
"""

import argparse
import os
import re
import subprocess
import sys
import tempfile
import time

MODULE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PROGRAM = os.path.join(MODULE_DIR, "genom_analyzer.py")

# (pattern, -n) pairs: the required runs plus a few edge cases
# (more workers than sequences, four pipelines).
CONFIGS = [(1, 3), (1, 5), (1, 8), (2, 4), (3, 7), (3, 10), (3, 13)]


def reference_output(seq_path, motifs_path):
    """Compute TMF and SP in one process and format them like the MPI program."""
    with open(seq_path, encoding="utf-8") as seq_file:
        sequences = [line.split(None, 1) for line in seq_file if line.strip()]
    raw_dna = [parts[1] if len(parts) > 1 else "" for parts in sequences]
    with open(motifs_path, encoding="utf-8") as motif_file:
        motifs = [line.strip().upper() for line in motif_file if line.strip()]

    tmf = [0] * len(motifs)
    sp = [0] * len(motifs)
    for raw in raw_dna:
        clean = re.sub("[^ACGT]", "", raw.upper())
        for j, motif in enumerate(motifs):
            windows = (clean[i:i + len(motif)] for i in range(len(clean) - len(motif) + 1))
            count = sum(1 for w in windows if sum(a != b for a, b in zip(w, motif)) <= 1)
            tmf[j] += count
            sp[j] += count > 0

    lines = ["Total Motif Frequency (TMF)"]
    lines += [f"{m}: {t}" for m, t in zip(motifs, tmf)]
    lines += ["", "Sequence Prevalence (SP)"]
    lines += [f"{m}: {s}" for m, s in zip(motifs, sp)]
    return "\n".join(lines) + "\n"


def run_program(pattern, procs, seq_path, motifs_path, oversubscribe):
    """Run genom_analyzer.py under mpiexec and return (stdout, seconds)."""
    command = ["mpiexec"]
    if oversubscribe:
        command.append("--oversubscribe")
    command += ["-n", str(procs), sys.executable, PROGRAM,
                "--seq", seq_path, "--motifs", motifs_path, "--pattern", str(pattern)]
    start = time.perf_counter()
    result = subprocess.run(command, capture_output=True, text=True, timeout=600)
    elapsed = time.perf_counter() - start
    if result.returncode != 0:
        raise RuntimeError(f"pattern {pattern}, -n {procs} failed:\n{result.stderr}")
    return result.stdout, elapsed


def check(seq_path, motifs_path, oversubscribe):
    expected = reference_output(seq_path, motifs_path)
    failures = 0
    for pattern, procs in CONFIGS:
        output, _ = run_program(pattern, procs, seq_path, motifs_path, oversubscribe)
        ok = output == expected
        failures += not ok
        print(f"{'OK  ' if ok else 'FAIL'} pattern {pattern}, -n {procs}")
    return failures


def bench(factor, motifs_path, oversubscribe):
    """Time every configuration on the sample input repeated `factor` times."""
    sample = os.path.join(MODULE_DIR, "sequences.txt")
    with open(sample, encoding="utf-8") as seq_file:
        rows = [line for line in seq_file if line.strip()]
    with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False) as big:
        for copy in range(factor):
            for row in rows:
                big.write(f"R{copy}_{row.rstrip()}\n")
    try:
        print(f"\nWall-clock time for {len(rows) * factor} sequences (best of 3):")
        for pattern, procs in CONFIGS:
            best = min(run_program(pattern, procs, big.name, motifs_path, oversubscribe)[1]
                       for _ in range(3))
            print(f"  pattern {pattern}, -n {procs:>2}: {best:.2f} s")
    finally:
        os.remove(big.name)


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[1])
    parser.add_argument("--seq", default=os.path.join(MODULE_DIR, "sequences.txt"))
    parser.add_argument("--motifs", default=os.path.join(MODULE_DIR, "motifs.txt"))
    parser.add_argument("--oversubscribe", action="store_true",
                        help="pass --oversubscribe to OpenMPI (needed for -n 10 and 13 on small machines)")
    parser.add_argument("--bench", type=int, metavar="FACTOR",
                        help="also time all configurations on the sample input repeated FACTOR times")
    args = parser.parse_args()

    failures = check(args.seq, args.motifs, args.oversubscribe)
    if args.bench:
        bench(args.bench, args.motifs, args.oversubscribe)
    if failures:
        sys.exit(f"{failures} configuration(s) differ from the sequential reference")
    print("All configurations match the sequential reference.")


if __name__ == "__main__":
    main()
