# Integrations

None are implemented. A compiler has no user accounts and sends no telemetry.

| Platform | Planned role |
| --- | --- |
| GoreeCloud UI | Playground and documentation site; later, components that call Codi logic directly |
| GoreeCloud Mesh | Typed service contracts that generate clients |
| GoreeCloud Identity | `std.openid` signs people in to a website through Identity, and `std.sessions` keeps them signed in. No product uses it yet |
| GoreeCloud VPN | `std.wireguard` sets up its private connections. No product uses it yet |
| Open Sync | Optional editor and playground settings; synced data types in the library |
| Wardveil | Reads permission manifests; blocks releases that gain unapproved powers |
| GoreeShield | `Secret` and planned `Personal` types for private data |

Programs with encrypted connections use the system's OpenSSL 3 while they run, and programs with databases in a file its SQLite. `std.postgres` needs OpenSSL as well, to sign in, and so do `std.signatures` and `std.sealing`. On Android, encryption and signing in come from Android itself, and libraries with a database bring SQLite 3.55.0 along.

Third-party tools used at build time: a C compiler, clang with wasm-ld for the web, and Google's NDK for Android.
