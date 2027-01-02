# Implemented features

Evidence: `tests/run.sh`, run on Linux x86-64 and 64-bit ARM on 2026-12-24. `tests/android.py` runs on Android in hosted tests.

| Area | What works | Evidence |
| --- | --- | --- |
| Types | Int, Float, Bool, Text, List, Secret, structs, enums with data, recursive enums | `tests/language.codi` |
| Safety | Overflow, division by zero and list bounds stop the program with a line number | `tests/run.sh` "stops on" |
| Guarantees | [One page](SECURITY.md) says what is ensured, by what, and what is not. Every promise names its test | `tests/security.py` |
| Hardened builds | Stack protection, checked C functions, moving addresses and fixed tables, with gcc and clang; builds in a folder of their own | `tests/security.py` |
| Package | One file for both kinds of processor, the same bytes from two builds, with a record of what it was made of; signed on `main` | `.github/workflows/ci.yml`, `release/` |
| Installing | Install, update, go back, repair and remove, without an administrator; an update that is stopped changes nothing | `tests/setup.py`, `tests/systems.sh` |
| Code from others | A weekly job tells when SQLite, Argon2 or HACL* has something newer | `tests/watch.py`, `.github/workflows/watch.yml` |
| Errors | `T!`, `fail`, `try`, `catch`; ignoring an error does not compile | `tests/fail/ignored_error.codi` |
| Permissions | io, fs.read, fs.write, net.connect, net.listen, clock, env, secrets enforced through the whole call chain; `fs` and `net` mean both of theirs; `codi permissions` explains why | `tests/fail/permission*.codi` |
| Secrets | A `Secret` can't be printed, compared or put in text without `expose` | `tests/fail/secret_leak.codi` |
| Matching | Missing cases do not compile | `tests/fail/missing_case.codi` |
| Values | Copies are independent; a list can't change while a loop reads it | "lists are values", `tests/fail/loop_change.codi` |
| Modules | Several files, private by default, loops between modules reported | `tests/modules/`, `tests/fail/module_*.codi` |
| Generics | Checked where they are written; each use becomes its own fast code | `tests/generics.codi`, `tests/fail/generic_*.codi` |
| Collections | Option, Map and Set, plus sorting by any rule, searching and changing lists | `std/prelude.codi`, `tests/generics.codi` |
| Text and numbers | Text holds any bytes; `Float` to text and back is exact, and the same natively and on the web | `tests/floats.py`, which compares with Python |
| Libraries | C, C++, Python, JavaScript, TypeScript and Kotlin can call `export fn`; mistakes come back as errors; safe from any thread | `tests/library.py`, `tests/android.py`, `tests/fail/export_*.codi` |
| Packages | Folders pinned by hash, with permissions that need agreement; repeatable builds; no network | `tests/packages.py` |
| Interfaces | Promised by a type, checked there, and asked for by generic code; permissions included | `tests/interfaces/`, `tests/fail/if_*.codi`, `tests/fuzz.py` |
| Functions as values | Written in place or named; they copy what they use, and can't hide a permission | `tests/closures.codi`, `tests/fail/fn_*.codi`, `tests/fuzz.py` |
| Several tasks at once | Same answer as one after another, whatever fails or stops; tasks are cancelled, limited in time, and never outlive the call that started them; one after another on the web | `tests/tasks/`, `tests/tasks.py`, `tests/android.py`, `tests/fail/tasks_*.codi` |
| Encryption | TLS 1.3 and 1.2 through the system's OpenSSL 3; refuses certificates that are expired, for another name, from a stranger, forged or weak; refuses old versions and weak ciphers; notices changed and missing data | `tests/tls.py`, `tests/net/peer`, `tests/net/secure.codi`, `tests/net/openssl.c` |
| Certificates by name | A server shows the one that fits the name that a caller asks for, also with a star, turns away who asks for another one, and exchanges all of them while it runs | `tests/certificates.py`, `tests/net/names.codi` |
| Web pages and services | HTTP/1.1 as a server and as the one that asks; refuses requests that could be read in two ways; limited in time and size; answers only to its own names; a mistake costs one answer and no memory | `tests/web.py`, `tests/http/`, `tests/net/peer/http.go`, `tests/fail/http_*.codi` |
| Bodies that pass bit by bit | Requests and answers larger than memory, news that go out as they happen, and passing both on to another server, over HTTP/1.1. An end that is missing is never hidden; slow and stopped callers are let go; ends when the program is asked to | `tests/streams.py`, `tests/http/flow.codi` |
| Signing in on a website | Sessions in memory, SQLite and PostgreSQL that end by time, one by one or all at once, of which only a hash is kept; cookies; forms with files; refuses requests that another website sends in somebody's name | `tests/sessions.py`, `tests/http/members.codi`, `tests/net/peer/forms.go`, `tests/net/peer/forged.go` |
| Slowing down guesses | Counts wrong passwords and codes for each person and each address, and makes further ones wait up to 15 minutes; also when many come at once; in memory, SQLite and PostgreSQL | `tests/guesses.py`, `tests/http/guessing.codi` |
| Signing in through GoreeCloud Identity | OpenID Connect with PKCE and a signed proof instead of a password; signs out when the service says so; refuses answers that are forged, changed, used, old, or meant for somebody else | `tests/openid.py`, `tests/identity.py`, `tests/http/entry.codi` |
| Databases in a file | SQLite from the system, and on Android SQLite 3.55.0 inside the library; values can't become commands, checked by the compiler; a change happens whole or not at all, also when the program is killed, the disk is full or the power fails | `tests/database.py`, `tests/android.py`, `tests/sqlite/`, `tests/fail/sql_*.codi` |
| PostgreSQL | The same questions as for a database in a file; encrypted; both sides prove that they know the password; several tasks at once; changes that collide are done again | `tests/postgres.py`, `tests/postgres/` |
| Sealing data | AES-256-GCM from OpenSSL. Refuses what was changed, sealed with another key, or sealed for something else. Next to Go, and 66 cases that programs have got wrong before | `tests/secure.py`, `tests/secure/` |
| Outdated methods for old devices | SHA-1 and AES-128-CBC from OpenSSL, in a module that says not to use them for anything new. Next to Go, and 72 cases that programs have got wrong before | `tests/secure.py` |
| Random values, passwords, signatures, tokens | From the system, Argon2 and OpenSSL. Next to Go, another Argon2, and about 1,200 signatures that programs have got wrong before | `tests/secure.py`, `tests/secure/` |
| Encryption on Android | The encryption that Android brings and updates, held to the same rules as on Linux; signing in to PostgreSQL with a password | `tests/safety.py`, `tests/android.py`, `tests/net/safe.codi` |
| Connections | Calling and serving over TCP; can refuse this computer and private networks; always closed, limited in time and size; a server survives crashes, rude callers and too few open files, and ends its work when asked to stop | `tests/net/`, `tests/net.py`, `tests/android.py`, `tests/fail/net_*.codi` |
| Connections on the same computer | Through a file, on Linux. Both sides know from the system which user the other one is, and strangers are kept out. Survives crashes, and pushes nobody aside. Needs the permission `local` | `tests/local.py`, `tests/local/`, `tests/fail/local_*.codi` |
| Private connections | Sets up WireGuard in the Linux kernel: interfaces, addresses, keys and peers. Needs the permission `system.network`. Next to `ip` and `wg`, with a real message through it, and thousands of damaged answers. See [WireGuard](WIREGUARD.md) | `tests/wireguard.py`, `tests/wireguard/`, `tests/fail/wireguard_*.codi` |
| Parts for services | Values that tasks share without losing changes; going on after a crash without losing memory; files that are replaced whole, also when killed or out of room; locks; time; hashes; files built into the program | `tests/service.py`, `tests/service/`, `tests/fail/embed_*.codi` |
| Formatter | One layout for all code; checks its own result before writing | `tests/format/`, `tests/fuzz.py` |
| Command line | Arguments, typed input, error output, exit codes | `tests/run.sh`, `examples/ucli-file` |
| A real parser | The GoreeMark parser in Codi gives the same pages as the Rust version, on Linux, the web and Android | `tests/goreemark.py`, `tests/android.py` |
| Standard modules | `std.files`, `std.json`, `std.time`, `std.hash`, `std.tasks`, `std.net` (connections, packets over UDP, and finding devices nearby, both on Linux), `std.http`, `std.sql`, `std.sqlite`, `std.postgres`, `std.base64`, `std.random`, `std.passwords`, `std.signatures`, `std.tokens`, `std.sessions`, `std.openid`, `std.guesses`, `std.sealing`, `std.wireguard` and `std.outdated` | `tests/files.codi`, `tests/json.codi`, `tests/ucli.py`, `tests/tasks.py`, `tests/net.py`, `tests/tls.py`, `tests/web.py`, `tests/database.py`, `tests/postgres.py` |
| Damaged input | Random damage to real files is refused with a message, without a crash or a hang | `tests/broken.py`, `tests/forge.py` |
| Messages | All mistakes of a program at once, without those that only follow. Each has a number, an explanation in `codi explain`, and examples that are tested. `codi check --json` for other programs. See [Messages](MESSAGES.md) | `tests/messages.py` |
| Language reference | All 93 rules with examples that are tested, what is always there, and the grammar, which a second reader compares with the compiler. See [The Codi language](REFERENCE.md) | `tests/reference.py`, `tests/grammar.py`, `tests/combine.py` |
| Codi Forge | Random programs at every change: very long, very deep, with a known answer, and damaged. gcc, clang and the web give the same result, with and without optimizing. Faults are made small. See [Codi Forge](FORGE.md) | `tests/forge.py` |
| Memory | Released automatically on every path, including early returns and errors; `--check-memory` proves it for a run | `tests/memory.codi`, `tests/fuzz.py`, `tests/run.sh` |
| Targets | Native and web builds print identical output for the suite | "native and web agree" |

## Known limitations

- Cancelling a task is a request. A calculation that never looks can't be ended, and `within` waits for it.
- Tasks can share values, but they can't wait for each other to change one.
- `embed` holds text only, and packages can't use it.
- Calls into a library take turns, also when each of them runs tasks.
- A program that stops on an error, such as overflow, exits without releasing memory first. The system reclaims it.
- Packages are folders on this computer. Nothing is downloaded, and there is no choosing between versions.
- No certificates of callers, and no check for withdrawn certificates. On Android, a server shows one certificate, and not several by name.
- Encryption on Android has not been tried inside an installed app yet, only in programs that run on the device. Android 7 does not end encrypted connections properly.
- PostgreSQL has been tried with version 16 only, and not through a program in between, such as PgBouncer.
- No SQLite on the web. One task at a time uses a database. On Android it has not been tried inside an installed app yet, and its repairs only come with a new build of the app.
- `std.wireguard` works on Linux only, and knows no keys that two peers share in addition. It sets no other routes and no firewall.
- No HTTP/2, WebSocket or compression. A question sends its whole body before it reads the answer.
- `net.connect` covers every computer; it can't be limited to one.
- Looking up the name of a computer can't be cut short.
- Each connection that is served takes a thread, 250 at most.
- Other languages can call Codi, but Codi can't call them.
- Libraries are tested on Linux, Node 22, Chrome, desktop Java, Android 7 and 16 in emulators, and one real phone (OnePlus N200, Android 17) only. Very deep recursion in a native one ends the whole program.
- File permissions cover all files. They can't be limited to one folder.
- `std.files` does not work on the web target, and has only been tested on Linux.
- `codi test` runs the tests in the file it is given, not in the modules that file uses.
- A function that is handed another one can do what that one does, and its own signature does not say so.
- A list can't mix different types that keep to the same interface.
- `sorted()` needs Int, Float, Text or a type that promises `Order`; `sorted_by` works for anything. `sorted()` takes about 5.5 times as long as Rust's.
- `process` is a reserved name with no library behind it.
- Signatures and tokens only work on Linux, and passwords everywhere but on the web.
- Text positions are byte offsets, so slicing can split a multi-byte character.
- Very deep recursion ends with a system stack fault rather than a clear message.
- The compiler shows one mistake in the layout per line. If a function has a mistake in its result type, its body is only checked once that is repaired. When several values of one call are wrong, and the function works with open types, only the first one is shown.
- A text with a thousand values in `{ }`, or a hundred calls that give text in a row, takes clang several seconds to build. A struct with 25,000 fields takes 5 seconds to check.
