# How Codi manages memory

**Rule:** every value is released when its last holder goes away. Programmers write nothing for this.

- **Counted storage:** text buffers, list storage and enum values nested inside other enum values carry a count. Numbers, Bool, and structs made of them have no cost.
- **Copy on change:** copying a list adds one to its count. The first change to a shared list copies the storage, so both copies stay independent.
- **Borrowing:** function arguments, loop items and `match` names borrow without touching a count. The compiler holds a value first if the same expression, or a `match` arm, changes what it came from.
- **Every exit:** release runs on normal exit, `return`, `fail`, `try`, `break` and `continue`, using the C compiler's cleanup attribute. gcc and clang both support it.
- **No cycles:** values never contain references to themselves, so counting can't miss a loop. A future feature that adds shared references must keep this true or add a cycle collector.
- **Fewer checks:** a change by position skips the sharing check when the compiler can see that a local list is never shared.
- **Deep structures:** past 64 levels, release continues from a queue instead of the stack.

## Measured on 2026-12-22

Two-core 2.3 GHz Xeon, best of seven runs. The smallest amount this method can show is about 13 MB.

| Program | 0.0.1 time | 0.0.2 time | 0.0.1 peak | 0.0.2 peak |
| --- | --- | --- | --- | --- |
| Recursion | 1.05 s | 1.08 s | 13 MB | 13 MB |
| Prime sieve | 0.21 s | 0.19 s | 49 MB | 13 MB |
| Five-body physics | 0.22 s | 0.22 s | 13 MB | 13 MB |
| Trees | 0.70 s | 0.64 s | 801 MB | 13 MB |
| Text building | Ran out of memory | 0.04 s | Over 6 GB | 13 MB |

`bench/soak.codi` parsed, stored and discarded 261 million lines in 60 seconds. Its memory stayed at 12 MB. The same program then ran for 24 hours, until 2026-12-23: 15.4 billion lines and 90 billion pieces of memory, all of them released, with 9 to 13 MB in use in every one of 144 samples.

## Several tasks at once

With [`std.tasks`](TASKS.md), a value can be used by several tasks at the same time. While tasks run, its count is changed in a way that is safe between threads. Before and after that, and in programs without tasks, the plain and faster way is used.

## Not done yet

- Reusing storage in place when a value is about to be rebuilt.
