# Third-party code

## hacl/ - SHA-2 from HACL*

- **What:** SHA-256 for `files.sha256`. It is compiled into the compiler itself, which checks locked packages with it, and into programs that use `files.sha256`.
- **Why:** Codi does not write its own cryptography. HACL* is formally verified, and Python's `hashlib` uses the same files.
- **Source:** [HACL*](https://github.com/hacl-star/hacl-star) revision `504c2987452f87fe44bce9b9f12e19d6e051761f`, as packaged in [CPython](https://github.com/python/cpython) `Modules/_hacl` at `6df65997fd9727d4943e994f9a617c7e2d65cc2b`, copied on 2026-12-22.
- **License:** MIT, or Apache-2.0 and MIT, as stated at the top of each file.
- **Changes:** none to the HACL* files. `python_hacl_namespaces.h` was written for Codi and is empty; CPython's version only renames functions.
- **Updating:** copy the same files from a newer revision, record it here, and run `tests/run.sh`.

## OpenSSL 3 - used from the system, not copied

- **What:** TLS for `std.net`, and the cryptography for signing in to PostgreSQL. Programs open `libssl.so.3` and `libcrypto.so.3` when they first need them. Nothing of OpenSSL is in this repository or in the programs that Codi builds.
- **Why this one:** it is already on GoreeCloud's servers and gets its repairs through their normal updates, which then reach every Codi program at once. Version 3.5 is supported until April 2030.
- **Looked at, not taken:** Mbed TLS, which could have been built in and would also cover Android. Every repair would have meant building every program again. In October 2026 its maintainers announced that they stop work on its TLS part in April 2027, and Linaro, NXP and Espressif are taking over. It stays an option for Android once that has settled.
- **License:** Apache-2.0.
- **How it is used:** `runtime/codi_net.h` names the functions and numbers that it needs. `tests/net/openssl.c` compares the numbers with OpenSSL's header files.

## SQLite - used from the system, not copied

- **What:** databases for `std.sqlite`. Programs open `libsqlite3.so.0` when they first need it. Nothing of SQLite is in this repository or in the programs that Codi builds.
- **License:** SQLite is in the public domain.
- **Why:** it is on both GoreeCloud servers, and among the best tested software there is. Its repairs come with the updates of the system, so no Codi program has to be built again. Building it in would have made every such program about 1.5 MB larger and left the repairs to us.
- **How it is used:** `runtime/codi_db.h` names the functions and numbers that it needs. `tests/sqlite/sqlite.c` compares the numbers with SQLite's header file. Version 3.37 or newer is needed.
