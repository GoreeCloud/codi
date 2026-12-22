# Changelogs

## Unreleased: 0.0.2, 2026-12-22

- Memory is released automatically through reference counting. Lists share storage until one copy changes.
- `--check-memory` reports allocations, peak use and leaks, and fails a run that leaks.
- `text += more` grows in place, so building text in a loop no longer slows down as it gets longer.
- Long chains and deep trees are released without using a deep stack.
- New error: a position that changes the list it points into is rejected.
- New tests: `tests/memory.codi`, a random program fuzzer (`tests/fuzz.py`), and address sanitizer runs.

## 0.0.1, not released (stage 0), 2026-12-22

- First compiler: lexer, parser, checker and C generator in Rust, with no dependencies.
- Native (Linux x86-64) and web (WebAssembly) targets.
- Compile-time permissions (`uses`), `Secret[T]`, value-semantic lists, checked errors, covered `match`.
- Commands: `run`, `check`, `test`, `build`, `permissions`, `emit-c`.
