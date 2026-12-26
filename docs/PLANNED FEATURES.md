# Planned features

None of these exist yet. Order and gates are in [ROADMAP](ROADMAP.md).

| Feature | Depends on | Done when |
| --- | --- | --- |
| Swift bindings | C interface (done) | One library runs inside an iPhone app |
| Calling C from Codi | A permission of its own | Foreign code can't be reached without saying so |
| Certificates of callers | Encryption (done) | A server lets in only those that its own authority has signed for |
| `embed` for pictures and in packages | `embed` for text (done) | A program holds a PNG, and the lock file of a package covers what it builds in |
| Long answers | HTTP (done) | A file larger than memory is sent, and events reach a browser as they happen |
| Sealing on Android | Sealing (done) | The same tests as on Linux pass there |
| Signatures on Android | Signatures (done) | The same tests as on Linux pass there |
| Notice of a newer SQLite | SQLite on Android (done) | A weekly job says when SQLite has a repair that Codi's copy lacks |
| Repairs that the compiler makes itself | Messages (done) | `codi check --fix` adds a missing `uses` or removes one that is not needed, and nothing changes that could be wrong |
| Language server, debugger | Error-tolerant parser and messages as JSON (done) | Used daily on the compiler itself |
| Self-hosted compiler | All of the above | The compiler builds itself twice with identical output |
