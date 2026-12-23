# Roadmap

Phases end at gates, not dates.

1. **Stage 0: prove the core (done).** Gate: suite passes on native and web. Met on 2026-12-22, locally and in hosted CI.
2. **Usable for tools (current).** Everything in this phase is built. The 24-hour memory run is the last open item. Gate: one UCLI tool rewritten in Codi matches the Python version (met: `examples/ucli-file`, over 6,000 comparisons), and memory stays steady for 24 hours. A 60-second soak has passed; the 24-hour run is in progress.
3. **Shared libraries.** Started: functions as values, interfaces, packages, and libraries for C, the web and Android, with types for TypeScript and Kotlin, and the parser itself in `examples/goreemark`, which passes on Android in an emulator, on the web and on Linux. Still to do: a run on a real phone. Gate: the GoreeMark parser runs from one source on Android, web and Linux.
4. **Services.** Started: several tasks at once, in `std.tasks`. Still to do: networking, TLS through a qualified library, PostgreSQL and SQLite. Gate: a non-critical service runs 30 days beside its existing version.
5. **Interfaces.** Bindings that let GC UI and the approved UI frameworks call Codi logic. Those frameworks keep drawing the screens. Gate: accessibility checks pass on each platform.
6. **Self-hosting and 1.0.** Gate: reproducible bootstrap, security review, written compatibility promise.

## Decisions, 2026-12-22

- Codi is the default language beneath the interface: shared logic, command-line tools and services. Approved UI frameworks keep drawing the screens.
- Working products are not rewritten until the matching gate passes. First adopters: one UCLI tool, then the GoreeMark parser. Both exist as examples and have replaced nothing yet.
