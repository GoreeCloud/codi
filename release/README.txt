Codi VERSION for Linux, on 64-bit PCs (x86_64) and 64-bit ARM (aarch64)

Install it for yourself, without an administrator:

    ./install

It goes to ~/.local. `./install --to /usr/local` chooses another folder.

Later, `codi self update <package>` takes a newer version, `codi self back`
brings the one before back, and `codi self remove` takes everything away.

To build programs, Codi needs a C compiler. On Debian, Ubuntu and Zorin:
sudo apt install gcc libc6-dev

TRACE.json    says what this package was made of, and how. Whoever builds that
              revision in the same way gets the same bytes.
SHA256SUMS    has the checksum of every file. `install` compares them first.
NOTICES.txt   has the licenses of the code from others.

Whether GoreeCloud's own build on GitHub made this package can be checked with
GitHub's program `gh`, version 2.49 or newer, before unpacking it:

    gh attestation verify codi-VERSION-linux.tar.gz --repo GoreeCloud/codi

Security problems: https://github.com/GoreeCloud/support/security/advisories/new
