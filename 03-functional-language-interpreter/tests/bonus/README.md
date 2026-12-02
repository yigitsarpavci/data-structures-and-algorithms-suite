# Bonus Feature Tests

These tests cover the four optional language extensions (B1–B4) on top of the core interpreter:

| Feature | What it adds |
|---------|--------------|
| B1 strings | String literals with `\n \t \\ \"` escapes, concatenation and `length(...)` |
| B2 while | `while ... do ... end` loops |
| B3 lists | List literals `[a, b]`, indexing `lst[i]` and `append(...)` |
| B4 dual scoping | Static and dynamic scoping, chosen with `--scope static\|dynamic` |

## Filename convention

Tests are grouped by filename prefix and (for B4) suffix:

```
b1_*.txt           B1 strings
b2_*.txt           B2 while
b3_*.txt           B3 lists
b4_*_static.txt    B4, run with --scope static
b4_*_dynamic.txt   B4, run with --scope dynamic
```

Paired `_static` / `_dynamic` files contain the **same source code** but expect different output depending on the scoping rule.

## Running

`../../run_tests.sh` runs all of them together with the core tests. To run one by hand from the interpreter folder:

```bash
python3 interpreter.py tests/bonus/b1_concat.txt
python3 interpreter.py --scope static  tests/bonus/b4_basic_static.txt
python3 interpreter.py --scope dynamic tests/bonus/b4_basic_dynamic.txt

# Compare with the expected output
diff <(python3 interpreter.py tests/bonus/b1_concat.txt) tests/bonus/b1_concat.expected
```

The keywords `while`, `do`, `length` and `append` are reserved in every program, whether or not a bonus feature is used.
