# Planned features

None of these exist yet. Order and gates are in [ROADMAP](ROADMAP.md).

| Feature | Depends on | Done when |
| --- | --- | --- |
| Swift bindings | C interface (done) | One library runs inside an iPhone app |
| Calling C from Codi | A permission of its own | Foreign code can't be reached without saying so |
| Encryption on Android | Android libraries (done) | The same tests as on Linux pass there |
| Certificates of callers | Encryption (done) | A server lets in only those that its own authority has signed for |
| `embed` for pictures and in packages | `embed` for text (done) | A program holds a PNG, and the lock file of a package covers what it builds in |
| Long answers | HTTP (done) | A file larger than memory is sent, and events reach a browser as they happen |
| SQLite on Android | Android libraries (done) | The same tests as on Linux pass there |
| Language server, debugger | Error-tolerant parser | Used daily on the compiler itself |
| Self-hosted compiler | All of the above | The compiler builds itself twice with identical output |
