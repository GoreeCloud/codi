# Third-party code

## hacl/ - SHA-2 from HACL*

- **What:** SHA-256 for `files.sha256`. It is compiled into the compiler itself, which checks locked packages with it, and into programs that use `files.sha256`.
- **Why:** Codi does not write its own cryptography. HACL* is formally verified, and Python's `hashlib` uses the same files.
- **Source:** [HACL*](https://github.com/hacl-star/hacl-star) revision `504c2987452f87fe44bce9b9f12e19d6e051761f`, as packaged in [CPython](https://github.com/python/cpython) `Modules/_hacl` at `6df65997fd9727d4943e994f9a617c7e2d65cc2b`, copied on 2026-12-22.
- **License:** MIT, or Apache-2.0 and MIT, as stated at the top of each file.
- **Changes:** none to the HACL* files. `python_hacl_namespaces.h` was written for Codi and is empty; CPython's version only renames functions.
- **Updating:** copy the same files from a newer revision, record it here, and run `tests/run.sh`.

## argon2/ - Argon2, for passwords

- **What:** the reference implementation of Argon2. It is compiled into programs that use `std.passwords`, and into nothing else.
- **Why:** Codi does not write its own cryptography. Argon2id is the method that RFC 9106 and OWASP recommend, and Keycloak writes it too. OpenSSL has it only from version 3.2 on, which not all of GoreeCloud's systems have, and Android has none for apps.
- **Source:** [phc-winner-argon2](https://github.com/P-H-C/phc-winner-argon2), release `20190702`, revision `62358ba2123abd17fccf2a108a301d4b52c01a7c`, copied on 2026-12-24. It is the newest release. What came after it only concerns Windows.
- **License:** CC0 1.0, or Apache-2.0. See `argon2/LICENSE`.
- **Changes:** none. Only the files that are needed are here. It is built without threads.
- **Updating:** copy the same files from a newer release, record it here, and run `tests/run.sh`.

## OpenSSL 3 - used from the system, not copied

- **What:** TLS for `std.net`, the cryptography for signing in to PostgreSQL, `std.signatures` and `std.sealing`. Programs open `libssl.so.3` and `libcrypto.so.3` when they first need them. Nothing of OpenSSL is in this repository or in the programs that Codi builds.
- **Why this one:** it is already on GoreeCloud's servers and gets its repairs through their normal updates, which then reach every Codi program at once. Version 3.5 is supported until April 2030.
- **Looked at, not taken:** Mbed TLS, which could have been built in and would also cover Android. Every repair would have meant building every program again. In October 2026 its maintainers announced that they stop work on its TLS part in April 2027, and Linaro, NXP and Espressif are taking over. It stays an option for Android once that has settled.
- **License:** Apache-2.0.
- **How it is used:** `runtime/codi_net.h` names the functions and numbers that it needs. `tests/net/openssl.c` compares the numbers with OpenSSL's header files. `runtime/codi_secure.h` and `tests/secure/openssl.c` do the same for signatures and sealing.

## sqlite/ - SQLite, for Android only

- **What:** databases for `std.sqlite`. Everywhere but on Android, programs open the system's `libsqlite3.so.0` when they first need it, and nothing of SQLite is in them. Libraries for Android are built with the copy here.
- **Why the system's:** it is on both GoreeCloud servers, and among the best tested software there is. Its repairs come with the updates of the system, so no Codi program has to be built again.
- **Why a copy for Android:** apps can't reach the one of the phone from C. Through Java they could, but Android 7 has version 3.9, and `std.sqlite` needs 3.37.
- **Source:** `sqlite3.c` from [sqlite-amalgamation-3550000.zip](https://sqlite.org/2026/sqlite-amalgamation-3550000.zip), version 3.55.0 of 2026-12-07, copied on 2026-12-24. The SHA3-256 of the zip is the one on SQLite's download page, `d1ae05ff834bde94ce8d795034d3727ea12fae09711b96703539ba580b824214`. The SHA-256 of the file is `d16663a4682aed21b2e595c68d94758b94c1efba655636093cf18f12b4c1df5a`.
- **License:** SQLite is in the public domain.
- **Changes:** none. `SQLITE_FLAGS` in `src/main.rs` says how it is built.
- **How it is used:** `runtime/codi_db.h` names the functions and numbers that it needs. `tests/sqlite/sqlite.c` compares the numbers with SQLite's header files. `CODI_SQLITE=own` builds any program with the copy, and `tests/database.py` runs with both.
- **Updating:** `tests/watch.py` looks once a week, and opens an issue. By hand, look at SQLite's [list of vulnerabilities](https://sqlite.org/cves.html) and [releases](https://sqlite.org/chronology.html). Apps don't get repairs by themselves, so a repair here means a new version of Codi, and every app with a database has to be built again. Copy the new file, change the versions and checksums here, in `docs/SQLITE.md` and in `docs/INTEGRATIONS.md`, and run `tests/run.sh`, which compares the checksum.

## musl and the standard library of Rust - only in the package

- **What:** the compiler in the package for Linux has them built in, so that it runs on every Linux. They come with the build environment that `release/build.sh` pins: Rust 1.97.0, with musl 1.2.5.
- **License:** musl is under MIT, and `release/musl.txt` is its notice, copied from the release `musl-1.2.5.tar.gz`. The notices of Rust's library are taken from the build environment. `release/package.py` puts them all into `NOTICES.txt`.
- **Updating:** change the image in `release/build.sh`, and the version of musl next to it. To find that out, look for `1.2.` in the `libc.a` of the image.

## Wycheproof - only for tests

- **What:** `tests/secure/vectors.txt` holds signatures and sealed data that programs have got wrong before, right ones and wrong ones.
- **Source and license:** [Wycheproof](https://github.com/C2SP/wycheproof) revision `cb2308fa39a7451e03405ef4796d62dc9924d82d`, under Apache-2.0, (c) the Wycheproof authors. `tests/secure/vectors.py` wrote it in a shorter form. Nothing of it is in Codi or in programs.
