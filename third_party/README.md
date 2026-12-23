# Third-party code

## hacl/ - SHA-2 from HACL*

- **What:** SHA-256 for `files.sha256`. It is compiled into the compiler itself, which checks locked packages with it, and into programs that use `files.sha256`.
- **Why:** Codi does not write its own cryptography. HACL* is formally verified, and Python's `hashlib` uses the same files.
- **Source:** [HACL*](https://github.com/hacl-star/hacl-star) revision `504c2987452f87fe44bce9b9f12e19d6e051761f`, as packaged in [CPython](https://github.com/python/cpython) `Modules/_hacl` at `6df65997fd9727d4943e994f9a617c7e2d65cc2b`, copied on 2026-12-22.
- **License:** MIT, or Apache-2.0 and MIT, as stated at the top of each file.
- **Changes:** none to the HACL* files. `python_hacl_namespaces.h` was written for Codi and is empty; CPython's version only renames functions.
- **Updating:** copy the same files from a newer revision, record it here, and run `tests/run.sh`.
