# Planned features

None of these exist yet. Order and gates are in [ROADMAP](ROADMAP.md).

| Feature | Depends on | Done when |
| --- | --- | --- |
| Automatic memory release | Ownership analysis | A 24-hour service test holds steady memory; leak checker is clean |
| Modules, packages, lockfile | Name resolution | Builds are reproducible offline from a lockfile with hashes |
| Generics and interfaces | Type checker rewrite | Standard Map, Set and Option are written in Codi |
| Kotlin, Swift, TypeScript, C and Rust bindings | Stable ABI | One library runs inside an Android and a web host |
| Structured concurrency | Memory release | No task outlives its scope; cancellation is tested |
| Formatter, language server, debugger | Error-tolerant parser | Used daily on the compiler itself |
| Per-dependency permissions | Packages | A dependency that gains a permission fails the build until approved |
| Self-hosted compiler | All of the above | The compiler builds itself twice with identical output |
