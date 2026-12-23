# Planned features

None of these exist yet. Order and gates are in [ROADMAP](ROADMAP.md).

| Feature | Depends on | Done when |
| --- | --- | --- |
| Swift bindings | C interface (done) | One library runs inside an iPhone app |
| Calling C from Codi | A permission of its own | Foreign code can't be reached without saying so |
| Encrypted connections (TLS) | Connections (done), a qualified TLS library | It refuses every certificate that it should, in tests against another implementation |
| HTTP | Connections (done) | A service answers a browser, and damaged requests are refused |
| Language server, debugger | Error-tolerant parser | Used daily on the compiler itself |
| Self-hosted compiler | All of the above | The compiler builds itself twice with identical output |
