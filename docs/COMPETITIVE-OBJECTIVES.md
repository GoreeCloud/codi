# Competitive objectives

Targets, not claims of superiority.

| Known complaint | Codi objective | State |
| --- | --- | --- |
| Slow Rust rebuilds ([survey](https://blog.rust-lang.org/2025/09/10/rust-compiler-performance-survey-2025-results)) | Rebuild after a one-line change under 1 second on a 100,000-line project | Checking 96,001 generated lines takes about 0.4 s, without the C compiler; incremental rebuilds do not exist yet |
| Verbose Go errors ([Go team](https://go.dev/blog/error-syntax)) | One word to pass an error on, and no silent drops | Implemented |
| Missing Go enums ([survey](https://go.dev/blog/survey2025)) | Enums with data and covered matching | Implemented |
| Garbage collector pauses, or lifetime rules in everyday code | Memory released at once, with nothing to write | Implemented for single-threaded programs |
| Dependencies that quietly gain powers | Permissions per package, visible in review | Function level implemented; packages planned |

Benchmarks and their sources are in [`bench/`](../bench). They compare small programs, not applications.
