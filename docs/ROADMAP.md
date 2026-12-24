# Roadmap

Phases end at gates, not dates.

1. **Stage 0: prove the core (done).** Gate: suite passes on native and web. Met on 2026-12-22, locally and in hosted CI.
2. **Usable for tools (done).** Gate: one UCLI tool rewritten in Codi matches the Python version (met: `examples/ucli-file`, over 6,000 comparisons), and memory stays steady for 24 hours (met on 2026-12-23: 9 to 13 MB from start to finish, everything released).
3. **Shared libraries (done).** Functions as values, interfaces, packages, and libraries for C, the web and Android, with types for TypeScript and Kotlin. Gate: the GoreeMark parser runs from one source on Android, web and Linux. Met on 2026-12-23: `examples/goreemark` gives the same pages on a real phone, on the web and on Linux.
4. **Services (current).** Started: several tasks at once in `std.tasks`, connections with encryption in `std.net`, also on Android, web pages and services in `std.http`, databases in a file in `std.sqlite`, also on Android, and PostgreSQL in `std.postgres`. The first service is the one of [Overview](https://github.com/GoreeCloud/overview), which gives the same answers as the version in Go in its tests. Gate: a non-critical service runs 30 days beside its existing version.
5. **Interfaces.** Bindings that let GC UI and the approved UI frameworks call Codi logic. Those frameworks keep drawing the screens. Gate: accessibility checks pass on each platform.
6. **Self-hosting and 1.0.** Gate: reproducible bootstrap, security review, written compatibility promise.

## Decisions, 2026-12-22

- Codi is the default language beneath the interface: shared logic, command-line tools and services. Approved UI frameworks keep drawing the screens.
- Working products are not rewritten until the matching gate passes. First adopters: one UCLI tool, then the GoreeMark parser. Both exist as examples and have replaced nothing yet.
