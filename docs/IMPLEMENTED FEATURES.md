# Implemented features

Evidence: `tests/run.sh`, run on Linux x86-64 on 2026-12-22.

| Area | What works | Evidence |
| --- | --- | --- |
| Types | Int, Float, Bool, Text, List, Secret, structs, enums with data, recursive enums | `tests/language.codi` |
| Safety | Overflow, division by zero and list bounds stop the program with a line number | `tests/run.sh` "stops on" |
| Errors | `T!`, `fail`, `try`, `catch`; ignoring an error does not compile | `tests/fail/ignored_error.codi` |
| Permissions | io, fs, clock, secrets enforced through the whole call chain; `codi permissions` explains why | `tests/fail/permission*.codi` |
| Secrets | A `Secret` can't be printed, compared or put in text without `expose` | `tests/fail/secret_leak.codi` |
| Matching | Missing cases do not compile | `tests/fail/missing_case.codi` |
| Values | Copies are independent; a list can't change while a loop reads it | "lists are values", `tests/fail/loop_change.codi` |
| Memory | Released automatically on every path, including early returns and errors; `--check-memory` proves it for a run | `tests/memory.codi`, `tests/fuzz.py`, `tests/run.sh` |
| Targets | Native and web builds print identical output for the suite | "native and web agree" |

## Known limitations

- Reference counts are not safe to share between threads. Codi has no threads yet.
- A program that stops on an error, such as overflow, exits without releasing memory first. The system reclaims it.
- One file per program: no modules or packages.
- No generics, closures, concurrency, networking, maps or foreign calls.
- `net`, `env`, `random` and `process` are reserved names with no library behind them.
- Text positions are byte offsets, so slicing can split a multi-byte character.
- Very deep recursion ends with a system stack fault rather than a clear message.
- The compiler reports at most one error per function.
