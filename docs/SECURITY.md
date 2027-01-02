# What Codi guarantees, and what it does not

A language can promise much. This page says what is really ensured, by what, and which test shows it. `tests/security.py` checks that every test named here exists, and tries attacks of its own. Something that no test shows does not belong in these tables.

There are three kinds of promises, and they are not equally strong:

- **Before the program starts:** the compiler refuses the program. Nothing has to happen at run time.
- **While it runs:** the program stops, or gets an error, before harm is done.
- **Your part:** nobody but you can see to it.

Codi is a stage-0 compiler that has not been released. Its author has reviewed it. Nobody independent has.

## Before the program starts

| What is ensured | Shown by |
| --- | --- |
| Every value has the type that the code says, and nothing is ever `null`. What may be missing is an `Option`, and has to be looked at. | [reference.py](../tests/reference.py) `FAIL`, [forge.py](../tests/forge.py) `native` |
| A `match` has an answer for every case. | [missing_case.codi](../tests/fail/missing_case.codi) `expect` |
| An error can't be overlooked. It is passed on, dealt with, or the program is refused. | [ignored_error.codi](../tests/fail/ignored_error.codi) `expect` |
| A function that reads files, opens connections, looks at the clock or does anything else outside of itself says so with `uses`. So does everybody who calls it. | [permission_chain.codi](../tests/fail/permission_chain.codi) `expect`, [security.py](../tests/security.py) `permissions` |
| The same holds for functions that are stored in a value or handed on: whoever makes one needs the permission. | [fn_uses_inside.codi](../tests/fail/fn_uses_inside.codi) `expect`, [security.py](../tests/security.py) `permissions` |
| A package gets only the permissions that the program allows it, and only the code that was locked is built. | [packages.py](../tests/packages.py) `damaged`, [security.py](../tests/security.py) `a package` |
| A `Secret` can't be printed, compared, turned into text or put into an error message without `uses secrets`. | [secret_leak.codi](../tests/fail/secret_leak.codi) `expect`, [security.py](../tests/security.py) `secrets` |
| A value in a question to a database is sent apart from the question, so it can't become a part of it. | [sql_variable.codi](../tests/fail/sql_variable.codi) `expect`, [database.py](../tests/database.py) `script` |
| Tasks that run at the same time can't change a value under each other. | [tasks.py](../tests/tasks.py) `thread` |
| Nobody changes the network settings of this computer without `uses system.network`. `net` does not include it. | [system_network_permission.codi](../tests/fail/system_network_permission.codi) `expect` |
| Nobody gets at the programs of this computer through a file without `uses local.connect`. `net` does not include it. | [local_permission.codi](../tests/fail/local_permission.codi) `expect` |
| Code can't hide behind characters that nobody sees. | [hidden_direction.codi](../tests/fail/hidden_direction.codi) `expect`, [security.py](../tests/security.py) `hidden` |

## While it runs

| What is ensured | How | Shown by |
| --- | --- | --- |
| Whole numbers don't overflow, and nothing is divided by zero. | The program stops with the line, or `tasks.alone` gives an error. | [forge.py](../tests/forge.py) `native`, [run.sh](../tests/run.sh) `integer overflow` |
| Nothing is read or written outside of a list or a text. | The same. | [run.sh](../tests/run.sh) `index outside the list`, [run.sh](../tests/run.sh) `fsanitize=address` |
| Memory is given back once, and not used after that. | The compiler writes the code that counts who still needs a value. The C code below is tested with sanitizers, not proven. | [forge.py](../tests/forge.py) `all released`, [run.sh](../tests/run.sh) `fsanitize=address` |
| Calls that go too deep end the program, and never reach other data. | The system stops the program. The stack is touched in small steps on the way, so the guard behind it can't be jumped over. On the web, the browser stops it. | [security.py](../tests/security.py) `too deep` |
| What comes after a loop that never ends is never reached. | The C code has such loops in a form that no C compiler may remove. | [security.py](../tests/security.py) `keeps running` |
| A path with a zero byte in it opens no file. Otherwise `"secret.txt\0.jpg"` would look like a picture and open something else. | It counts as a file that does not exist. | [security.py](../tests/security.py) `zero byte` |
| `std.net` and `std.http` connect with encryption, to whoever proves the name that was asked for. | OpenSSL 3, or Android's own. Without encryption only if the code says `plain`. | [tls.py](../tests/tls.py) `CERTIFICATES`, [safety.py](../tests/safety.py) `CERTIFICATES` |
| With `outside_only`, a name that somebody else typed can't lead to this computer or a private network. | The addresses are checked after the name was looked up, and just those are called. | [net.py](../tests/net.py) `outside` |
| A request that can be read in two ways is refused, and so is one that leads out of a folder or comes from another website. | `std.http` | [web.py](../tests/web.py) `BAD` |
| Somebody who sends little, slowly or in tiny pieces can't keep a server busy for long. | Limits on time and size. What they cost grows with what they send, and not faster. | [streams.py](../tests/streams.py) `cut off`, [security.py](../tests/security.py) `tiny pieces` |
| Nobody can guess what `std.random` gives. | Random values from the system or the browser. | [secure.py](../tests/secure.py) `random` |
| Passwords are kept as Argon2id. Sealed data shows every change. A token is believed only with the right signature, maker, audience and time. | Argon2 and OpenSSL. None of the cryptography is Codi's own. | [secure.py](../tests/secure.py) `vectors` |
| `std.wireguard` gives nobody the private key of an interface, or the keys that peers share, and leaves no copy of them in memory besides the one that the program holds. | The answer of the system is wiped before Codi code gets it. | [wireguard.py](../tests/wireguard.py) `copies` |
| On the same computer, no program of another user gets in, and none can pretend to be the one that serves, unless you name that user. | Linux says who is on the other side. | [local.py](../tests/local.py) `several` |
| A damaged answer of the system about the network is refused, and harms nothing. | Every length is checked, in C and again in Codi. | [wireguard.py](../tests/wireguard.py) `damaged` |
| A session in a store that somebody has stolen can't be used to sign in. | Only a hash of the code is kept. | [sessions.py](../tests/sessions.py) `hash` |

## A second line of defense

The runtime below every program is about 2,600 lines of C. That is the only part of Codi where a mistake could break memory. If there is one that nobody has found, these make it harder to use:

- Programs and libraries are built with stack protection, checked C functions (`_FORTIFY_SOURCE`), stack that is touched in small steps, addresses that differ each time, and tables that can't be changed after the start. `CODI_CFLAGS` comes after these, so it can turn them off. A static library (`.a`) gets the last two from the program that it is linked into.
- On the web, a program can't leave its own memory.
- A build happens in a new folder that only you can open, with a name that can't be guessed. It is gone afterwards.
- `tests/run.sh` runs the runtime under the address, undefined behavior and thread sanitizers.

`tests/security.py` looks at finished programs from gcc and clang to see that all of this is really in them.

The package of Codi is protected as well:

- It is built twice for each kind of processor, without a network, and has to be the same byte by byte. So a computer that adds something to it is noticed, unless both do the same.
- GitHub signs it only after every test has passed, and only from `main`.
- Only a package that `main` has tested and signed can be published, unchanged, and only by hand. A version number is used once.
- `codi self` compares every file with its checksum before and after it copies it, refuses packages that would write anywhere else, and refuses an older version.

## Your part

- **`uses` is no sandbox.** It shows what the code of a program can do, and the compiler holds everybody to it. It does not lock in a program that is already built, and `uses fs.read` covers every file that the user may read, not a folder. For that, use what the system has, such as systemd's `ProtectSystem` or a container.
- **A path from somebody else is still a path.** `..` and links lead elsewhere. `std.http` refuses `..` in an address. Everything else you have to check, and `files.info` can look at a link without following it.
- **A name from somebody else can lead into your own network.** Call it with `outside_only`, see [Networking](NETWORKING.md#names-that-somebody-else-typed).
- **Text from somebody else in a web page** has to go through `http.escape`.
- **`plain`** switches encryption off, and `"*"` in `names` or `guests` switches off a protection of the web server.
- **Packets (UDP) are not encrypted**, and their sender can be made up. Don't believe an address, and don't answer with much more than was asked.
- **Whoever answers `net.nearby` can lie** about what it is. Everybody in the network hears the question and can answer it.
- **Whom you name in `with_users`** can send anything to your program, and the administrator (root) always gets in. What a caller may ask for, your program has to decide.
- **`expose`** opens a secret. After that it is an ordinary text, and can end up in a log.
- **Who may do what** in your program is a question that no compiler can answer.
- **Keys and passwords** do not belong in the code.

## What is not ensured

- **Secrets stay in memory** until something else is written there. Codi does not wipe them. Whoever can read the memory of the program, a crash dump or the swap space can find them.
- **A small piece of a text keeps the whole text in memory.** Copy it if the whole one was large.
- **`write_file` follows links**, and others may be able to read a new file, as the system's `umask` says. `files.replace` does neither.
- **`read_file` has no limit.** A file that never ends, such as `/dev/zero`, fills the memory. `files.read` takes a limit.
- **Memory can run out.** The program then stops. There is no limit for one task.
- **A calculation that never ends** is not stopped, unless it looks at `tasks.wanted()`.
- **Time gives things away.** Codi code is not written to take equally long for every secret. Argon2 and OpenSSL are.
- **C code that uses a library** made with Codi can break its memory like any other C code.
- **The C compiler, OpenSSL, SQLite and the system** are trusted.
- **A program is not the same, byte by byte, from every C compiler.** The package of the compiler itself is, see [Installing Codi](INSTALLING.md#build-the-same-package-again).
- **`codi self update` does not check who made a package.** It shows the checksum, and [`gh` checks the signature](INSTALLING.md#is-it-genuine).
- **The compiler has unsafe code of its own** in one place, `src/memory.rs`: 40 lines that hand out its memory.

## If you find a problem

Tell GoreeCloud Support about it, in private. [Here is how](../SECURITY.md).

## Code from others

SQLite (only for Android), Argon2 and SHA-2 from HACL* are copied into Codi. Nobody updates a copy by itself. So [a job on GitHub](../.github/workflows/watch.yml) asks every Monday whether there is a newer version or a known vulnerability, and opens an issue. If a page can't be read, it fails, because silence would look like good news. GitHub switches such jobs off when nothing has happened in a repository for 60 days. OpenSSL, and SQLite everywhere else, are the ones of the system, and get their repairs from there. [third_party/README.md](../third_party/README.md) has the versions.

## The review of December 26, 2026

The whole runtime, the parts of the standard library that touch files, connections, keys or passwords, and the parts of the compiler that load, build and start programs were read, line by line, by the same author who wrote them. Found and repaired:

| Found | How bad |
| --- | --- |
| A path was cut at a zero byte, so a check of its end could be tricked. | Serious, for programs that take file names from others |
| The build folder had a name that could be guessed, such as `/tmp/codi-1234`, and was used even if it was there already. Somebody else on the same computer could have changed the program that was built. | Serious, on computers with several users |
| `Call.body` copied what it had for each piece. 2.4 MB in tiny pieces took 6 seconds of work. | Medium. Now it takes a quarter of a second. |
| Characters that turn the direction of writing were accepted, so code could look different from what it does. | Medium, for packages from others |
| With clang, or on systems other than Ubuntu, programs were built without stack protection and some other defenses. | Low, as it needs another mistake |
| With clang, no program that uses `std.net` could be built. A function of the system was used without its declaration. | No danger, but Android and the web use clang |
| A question to PostgreSQL says in 4 bytes how long it is, and only each value had a limit. With several values of up to 1 GB each, the length could have started again at zero, and a part of a value could have passed for a question of its own. | Low. It takes more than 4 GB from outside, and `std.http` takes 1 MB unless told otherwise. |
| Two places in the C code trusted that their callers had checked a length. They had. Now both check for themselves. | None today |

On December 27, 2026, the [random programs](../tests/forge.py) found another one, which the review had missed:

| Found | How bad |
| --- | --- |
| With clang, on Android and in the browser, a loop that never ends and does nothing that can be seen was removed, because C allows that. The program then ran on into code that was not meant to come next. | Serious. It broke what this page promises, although no such program is known. Repaired in 0.0.35. |

On January 1, 2027, the code that came into 0.0.35 for bytes from PostgreSQL, and `outside_only` and `for_host` of `std.http`, was read as well, by an assistant that works for its author. Nothing was found there. The same was done on January 2, 2027 for certificates by name, `asked` and `adding_nothing` in 0.0.36. A caller can't make the server choose a certificate again later on, because renegotiation is off, and no session is taken up again for another name.

What came in on the same day, `outside_only` and packets over UDP, was read as well before it was put together with this. Nothing was found there.

`std.wireguard` came in later that day, and its author read it before that. A search of the memory of a running program found a private key that stayed on the stack after the first call. It was repaired before the code came in.

Nothing serious that was found is still open.
