# Planned features

None of these exist yet. Order and gates are in [ROADMAP](ROADMAP.md).

| Feature | Depends on | Done when |
| --- | --- | --- |
| Packages, lockfile | A package format | Builds are reproducible offline from a lockfile with hashes |
| Interfaces and closures | Generics (done) | A type can promise its own behavior, and `sorted` accepts any rule |
| Kotlin, Swift, TypeScript, C and Rust bindings | Stable ABI | One library runs inside an Android and a web host |
| Structured concurrency | Memory release | No task outlives its scope; cancellation is tested |
| Separate permissions for reading and writing files | None | A read-only tool fails to compile if it writes |
| Language server, debugger | Error-tolerant parser | Used daily on the compiler itself |
| Per-dependency permissions | Packages | A dependency that gains a permission fails the build until approved |
| Self-hosted compiler | All of the above | The compiler builds itself twice with identical output |
