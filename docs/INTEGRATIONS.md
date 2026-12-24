# Integrations

None are implemented. A compiler has no user accounts and sends no telemetry.

| Platform | Planned role |
| --- | --- |
| GoreeCloud UI | Playground and documentation site; later, components that call Codi logic directly |
| GoreeCloud Mesh | Typed service contracts that generate clients |
| GoreeCloud Identity | `std.tokens` checks signed tokens of the kind that Identity makes, and `std.sessions` keeps somebody signed in after that. No product uses it yet |
| Open Sync | Optional editor and playground settings; synced data types in the library |
| Wardveil | Reads permission manifests; blocks releases that gain unapproved powers |
| GoreeShield | `Secret` and planned `Personal` types for private data |

Programs with encrypted connections use the system's OpenSSL 3 while they run, and programs with databases in a file its SQLite. `std.postgres` needs OpenSSL as well, to sign in, and so does `std.signatures`. On Android, encryption and signing in come from Android itself, and libraries with a database bring SQLite 3.55.0 along.

Third-party tools used at build time: a C compiler, clang with wasm-ld for the web, and Google's NDK for Android.
