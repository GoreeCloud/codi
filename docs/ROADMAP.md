# Roadmap

Phases end at gates, not dates.

1. **Stage 0: prove the core (done).** Gate: suite passes on native and web. Met on 2026-12-22, locally and in hosted CI.
2. **Usable for tools (done).** Gate: one UCLI tool rewritten in Codi matches the Python version (met: `examples/ucli-file`, over 6,000 comparisons), and memory stays steady for 24 hours (met on 2026-12-23: 9 to 13 MB from start to finish, everything released).
3. **Shared libraries (done).** Functions as values, interfaces, packages, and libraries for C, the web and Android, with types for TypeScript and Kotlin. Gate: the GoreeMark parser runs from one source on Android, web and Linux. Met on 2026-12-23: `examples/goreemark` gives the same pages on a real phone, on the web and on Linux.
4. **Services (current).** Started: several tasks at once in `std.tasks`, connections with encryption in `std.net`, also on Android, web pages and services in `std.http`, databases in a file in `std.sqlite`, also on Android, PostgreSQL in `std.postgres`, and what signing in needs in `std.random`, `std.passwords`, `std.signatures`, `std.tokens`, `std.sessions`, `std.openid`, `std.guesses` and `std.sealing`. The first service is the one of [Overview](https://github.com/GoreeCloud/overview), which gives the same answers as the version in Go in its tests. Gate: a non-critical service runs beside its existing version with the same results, every difference is explained, and restart and the way back are tested. No fixed number of days is required.
5. **Interfaces.** Bindings that let GC UI and the approved UI frameworks call Codi logic. Those frameworks keep drawing the screens. Gate: accessibility checks pass on each platform.
6. **Self-hosting and 1.0.** Gate: reproducible bootstrap, security review, written compatibility promise.

## What a Candidate needs

Approved by the founder on 2026-12-24. Once Codi is a Candidate, every GoreeCloud product needs it to become Stable. None of these is met yet.

1. **Services:** the gate of phase 4 has passed. The founder removed the 30-day wait on 2026-12-25: a Candidate waits for evidence, never for a number of days.
2. **No product is stuck:** what products wait for in [planned features](PLANNED%20FEATURES.md) is built, or the founder agreed that it can wait.
3. **A real app:** one GoreeCloud app runs Codi code inside an installed Android app on a real phone, and one does so in the browser.
4. **Settled language:** a written reference, which exists since 2026-12-26: [The Codi language](REFERENCE.md). What compiles with the Candidate also compiles with Stable.
5. **Security:** a review of the compiler and the runtime with nothing serious left open, and a notice when SQLite has a repair. Reviewed on 2026-12-26 by its author, with nothing serious left open: [what Codi guarantees](SECURITY.md). A weekly job gives the notice. What is added to the runtime later has to be reviewed as well.
6. **Release:** a package with checksums that can be installed, updated and taken back, built twice with the same result. Built on 2026-12-27: [Installing Codi](INSTALLING.md). A version is published by hand, and is then on the [page of releases](https://github.com/GoreeCloud/codi/releases).
7. **Platforms:** Linux on x86-64 and ARM, Android 7 and later, and the web. iPhone is left out until it can be tested.

Codi may become Candidate and Stable with its compiler written in Rust. A compiler written in Codi is part of phase 6.

## Decisions, 2026-12-22

- Codi is the default language beneath the interface: shared logic, command-line tools and services. Approved UI frameworks keep drawing the screens.
- Working products are not rewritten until the matching gate passes. First adopters: one UCLI tool, then the GoreeMark parser. Both exist as examples and have replaced nothing yet.
