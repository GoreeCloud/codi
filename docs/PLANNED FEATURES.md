# Planned features

None of these exist yet. Order and gates are in [ROADMAP](ROADMAP.md).

| Feature | Depends on | Done when |
| --- | --- | --- |
| Kotlin, Swift and TypeScript bindings | C interface (done) | One library runs inside an Android and a web host |
| Calling C from Codi | A permission of its own | Foreign code can't be reached without saying so |
| Structured concurrency | Memory release | No task outlives its scope; cancellation is tested |
| Language server, debugger | Error-tolerant parser | Used daily on the compiler itself |
| Self-hosted compiler | All of the above | The compiler builds itself twice with identical output |
