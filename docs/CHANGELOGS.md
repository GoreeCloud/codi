# Changelogs

## Unreleased: 0.0.36

- **Security:** `std.guesses` stopped the request when it was given something with a colon that is no address, for example from a damaged header of the program in front. Now all of those share one limit. Five hours of random requests to [GoreeCloud Support](https://github.com/GoreeCloud/support) found it.
- A server can show a certificate for each name, with `with_certificate_for(names, chain, key)`, and exchange all of them while it runs, with `l.exchange(server)`. See [Several certificates](NETWORKING.md#several-certificates-and-new-ones-while-it-runs).
- `c.asked()` and `r.asked` tell a server which name a caller asked for when the encryption began, so that it can refuse a request for another one.
- `http.ask(...).adding_nothing()` sends no headers of its own, for programs that pass requests on.

## 0.0.35, published 2027-01-02

- **Security:** a loop that never ends and only calculates keeps running. With clang, on Android and in the browser, it was removed, and the program ran on into code that was not meant to come next. The random programs of the hosted tests found it.
- `release/publish.sh` and [`publish.yml`](../.github/workflows/publish.yml) publish a version by hand, from what `main` has tested and signed. A number is used once. What is published is on the [page of releases](https://github.com/GoreeCloud/codi/releases), with its record and its signature.
- `http.ask(...).outside_only()` never asks this computer or one in a private network, as `net` could already.
- `http.ask(...).for_host(name)` tells a server another name than the one in the address, for programs that pass requests on. Whom to call, and whose certificate has to fit, still comes from the address.
- There is a package for Linux, for 64-bit PCs and 64-bit ARM in one file. `install` in it needs no administrator. See [Installing Codi](INSTALLING.md).
- `codi self` updates from a package, goes back to the version before, shows and checks what is installed, repairs it, and removes it. The change happens in one step, so there is always a version that runs.
- Every change is built twice for each kind of processor, on different computers. The packages have to be the same byte by byte. What is on `main` is signed by GitHub after all tests have passed.
- `TRACE.json` in the package names the source, the build environment, the tools, the settings, the code from others and every file.
- The compiler hands out its memory itself, because the C library in the package is slow at that. Checking a large program is a fifth faster than before, and takes 1.6 times the memory.
- The test on Android waits for the device to come back when the connection to it breaks off.

## Unreleased: 0.0.34, 2026-12-26

- Security problems are reported to GoreeCloud Support, in private. [How to report](../SECURITY.md).
- [What Codi guarantees, and what it does not](SECURITY.md) says what is ensured before a program starts, what while it runs, and what is up to you. Each promise names a test that shows it.
- The compiler and the runtime were reviewed. What follows was found that way.
- **Security:** a path with a zero byte in it opens no file any more. The system stopped reading at that byte, so `"secret.txt\0.jpg"` ended with `.jpg` and opened `secret.txt`.
- **Security:** programs are built in a new folder that only you can open, with a name that nobody can guess. Before, it was `/tmp/codi-` and a number. Somebody else on the same computer could have put a folder of their own there, and changed what was built. The folder is also gone if a build fails or is stopped.
- **Security:** `x.body` of `http.serve_calls` puts a body together without copying it again for each piece. 2.4 MB in tiny pieces kept a server busy for 6 seconds, and now for a quarter of one.
- **Security:** a question to PostgreSQL can have 1 GB in all. Only each value had that limit, and beyond 4 GB a part of a value could have passed for a question of its own.
- **Security:** programs and libraries get stack protection, checked C functions, stack that is touched in small steps, and tables that can't be changed, from every C compiler. Ubuntu's gcc did most of that by itself, and others did not. The benchmarks take as long as before.
- **Changed:** characters that can't be seen, but change how code looks, are refused in every file: `C122` and rule 112. In a text, write their number, as in `\u{202e}`. That works for every character. Rule 108.
- **Fixed:** programs that use `std.net` can be built with clang on Linux.
- **Fixed:** the written grammar took `fn() = 1 < 2 < 3`, which the compiler refuses. A comparison is never followed by another one.
- A weekly job on GitHub opens an issue when SQLite, Argon2 or the SHA-2 code that Codi has copied has a newer version, or SQLite a vulnerability that is repaired.
- Two tests on Android that failed now and then without a fault in Codi are steadier. They ask for as much as before.
- `std.wireguard` sets up private connections between computers with the WireGuard that Linux has: interfaces, addresses, keys and peers. `keep_only` makes the peers exactly those of a list, and leaves the connections of the others alone. See [WireGuard](WIREGUARD.md).
- The permission `system.network` lets a program change the network settings of this computer. `net` does not include it.
- Programs on the same computer talk through a file, with `net.connect_local` and `net.serve_local`. Both sides know from the system which user the other one is. This needs the permissions `local.connect` and `local.listen`, which `net` does not include. See [Networking](NETWORKING.md#programs-on-the-same-computer).
- `net.nearby(port).ask(question)` finds devices: it asks everybody in the networks of this computer and collects the answers. See [Devices nearby](NETWORKING.md#devices-nearby).
- `std.outdated` has SHA-1 and AES-128-CBC from OpenSSL, only for devices whose login asks for them. See [Outdated methods](SEALING.md#outdated-methods-that-some-devices-ask-for).
- Bytes from PostgreSQL (`bytea`) are read in one step, without a list of numbers in between. That took eight times the memory of the bytes themselves.

## Unreleased: 0.0.33, 2026-12-26

- `net.to(host, port).outside_only()` refuses to call this computer and private networks, whatever a name leads to. It is for names that somebody else typed. `net.is_outside(address)` answers the same question for one address. See [Names that somebody else typed](NETWORKING.md#names-that-somebody-else-typed).
- The field `limit` of a target says how long it may take until a connection is there and encrypted. The time that is spent with the connection afterwards doesn't count.

## Unreleased: 0.0.32, 2026-12-26

- [The Codi language](REFERENCE.md) describes every rule of the language, with a number that stays, an example that works and one that is refused, and the grammar.
- New tests: every example in it is run, natively and on the web. A second reader that knows only the grammar is compared with the compiler. And every kind of expression is put in every place where one can stand.
- **Changed:** `Nothing` can only stand right after `->`. It was accepted as the type of a parameter, a field or a list, where no value could ever be. Rule 309.
- **Changed:** between two fields, variants or functions of an interface stands a comma, `;` or a new line. Without one they were accepted. `pub test` is refused. Rules 304, 305 and 806, and the grammar.
- **Fixed:** `save() catch { "a" + "b" }` was accepted if `save` gives nothing back, and then the C compiler stopped. The value is never used, so it is refused.
- **Fixed:** the same happened with `fn() = if a { "b" } else { return }`. One way gives a value and the other does not, so it is refused.
- **Fixed:** a type could not use a function of its own named `push` or `pop` on a value that does not change.
- **Fixed:** `to_int` stopped the program for -9223372036854775808.0, which fits in an Int.

## 0.0.31, not released, 2026-12-25

- `http.serve_calls` hands over a request before its body has come. `x.pieces` reads the body, and `x.stream` sends an answer, both bit by bit. So files larger than memory pass, and news reach a browser as they happen. `serve` works as before.
- `q.open` and `q.open_sending` do the same for the one that asks. Together they pass requests and answers on to another server.
- `net.stopping()` says that the program was asked to stop, for answers that have no end of their own. `c.read_some(most)` reads what is there, up to a limit, and `c.next()` waits for the other side to go on, or for the end of the program.
- A program that is asked to stop no longer waits for connections that rest between two requests. Before, one of them could hold up the end for as long as `idle` says.
- See [Bit by bit](HTTP.md#bit-by-bit).

## 0.0.30, not released, 2026-12-25

- The compiler shows all mistakes of a program at once, in every file, instead of the first one in each function. What only follows from another mistake is left out, and the same mistake in several lines is shown once.
- Every message has a number, such as `C301`. `codi explain C301` says more about it, with an example of what is refused and what works. It needs no network. [Messages](MESSAGES.md) lists them all.
- `codi check file --json` gives the messages to editors and other programs.
- For a name that does not exist, the compiler suggests a similar one. For a bracket that is still open, it names the line where it was opened.
- **Changed:** messages start with `error C301:` and `warning C951:` instead of `error:` and `warning:`.
- **Fixed:** a struct that contains itself was only refused if no other type had used it before. Otherwise the C compiler stopped.
- **Fixed:** a mistake in the type of a field is shown at that field, and not at the start of the struct. A value that is missing at the end of a line is no longer looked for in the next one.
- **Fixed:** the compiler crashed if the function `show` or `before` of a type did not take the type itself, and a text or a comparison made use of it. Only builds of 0.0.30 from before December 26 do that.

0.0.27 is another change that is not finished yet.

## 0.0.29, not released, 2026-12-25

- `std.sealing` locks data with a key before it is stored, such as passwords for other services. It notices every change, and opens data only for what it was sealed for. A key can be locked with another one, so each person can have a key of their own. See [Locking data](SEALING.md).

## 0.0.28, not released, 2026-12-25

- **Fixed:** programs with more than about 250 operators, `else if` or calls in a row did not build for the web, for Android or with clang. The compiler said it was fine, and then the C compiler stopped.
- **Fixed:** decimal numbers could differ between a computer, a phone and a browser. `0.1 * 10.0 - 1.0` was `0.0` on one and `5.551115123125783e-17` on another, because some of them round `a * b + c` only once. Every step is now rounded, everywhere.
- **Fixed:** when two parts of a calculation would both stop the program, such as a sum that is too large and a division by zero, C chose which one was reported. Now it is always the one that stands first.
- **Fixed:** checking a very long sum took time that grew with its square. A sum of 100,000 numbers now takes 0.1 seconds instead of 33.
- **Faster:** a table of 5,000 texts is built in 0.1 seconds instead of 9 with gcc and 45 with clang.
- **Changed:** over 500 calls, fields and indexes in a row are refused with a message, and so are more than 200 `not` or `?` in a row.
- New: [Codi Forge](FORGE.md) gives the compiler random programs at every change, builds each one in several ways, and makes a fault that it finds small.

## 0.0.26, not released, 2026-12-25

- `std.guesses` slows down whoever guesses passwords or codes, for each person and for each address. It works in memory, in SQLite and in PostgreSQL. See [Slowing down guesses](SIGNING-IN.md#slowing-down-guesses).

## 0.0.25, not released, 2026-12-24

- `std.openid` signs people in to a website through a sign-in service such as GoreeCloud Identity, and signs them out here when they are signed out there. The website proves who it is with a key, and no password is ever sent.
- `tokens.list_keys` and `tokens.key_name` write down public keys for others. `hash.sha256_bytes` gives a hash as bytes. `r.param_all` gives all values with one name in an address.
- See [Through GoreeCloud Identity](SIGNING-IN.md#through-goreecloud-identity).

## 0.0.24, not released, 2026-12-24

- `std.sessions` keeps people signed in on a website, with the sessions in memory, in SQLite or in PostgreSQL. It lists where somebody is signed in, and signs out one place or all of them.
- **Changed:** `std.http` refuses requests from other websites, unless they are `GET`, `HEAD` or `OPTIONS`. `how.guests` names those that may send some.
- **Changed:** web pages can't be shown inside those of other websites, unless they say so themselves.
- `std.http` reads and sets cookies, and reads forms with files and with several values of one name.
- See [Signing in on a website](SIGNING-IN.md).

## 0.0.23, not released, 2026-12-24

- `std.random` gives values that nobody can guess, for sessions, links and keys. It needs the permission `random`, which so far had nothing behind it.
- `std.passwords` keeps passwords as Argon2id hashes and checks them.
- `std.signatures` signs data and checks signatures, with Ed25519, ECDSA on P-256, and RSA. The system's OpenSSL does the work.
- `std.tokens` checks and makes signed tokens (JSON Web Tokens), and reads the list of keys that a sign-in service publishes.
- `std.base64` writes bytes as plain letters and digits, and reads them back strictly.
- See [Random values, passwords, signatures and tokens](PASSWORDS-AND-SIGNATURES.md).

## 0.0.22, not released, 2026-12-24

- `std.sqlite` works on Android. Libraries for Android bring SQLite 3.55.0 along, hidden inside, so it can't be mixed up with another one in the same app. Elsewhere, Codi still uses the SQLite of the system.
- The compiler is about 10 MB larger, because the source of SQLite is in it.

## 0.0.21, not released, 2026-12-24

- Encrypted connections work on Android, and so does signing in to PostgreSQL with a password. The library uses the encryption that Android itself brings, so nothing has to be packed into the app or updated with it. It needs the Kotlin file that `--kotlin` writes.
- Codi refuses the same certificates there as on Linux, for the same reasons.

## 0.0.20, not released, 2026-12-23

- `tasks.share` holds a value that running tasks can read and change. No change is lost, and no task can get stuck.
- `tasks.alone` keeps a mistake such as an overflow to one piece of work.
- `std.files` replaces files in one step that survives power cuts, reads a file together with what kind it is, makes private folders, removes files, and locks.
- `std.time` and `std.hash` are new.
- `embed` builds a text file into the program.
- Fixed: the formatter refused a file with a text such as `"{a}}"`.
- `docs/SERVICES.md` explains all of it.

## 0.0.19, not released, 2026-12-23

- `std.postgres` works with PostgreSQL. Questions are written as for `std.sqlite`. Connections are encrypted, both sides prove that they know the password, and each task gets a connection of its own.
- A change that collides with another one is done again, up to 20 times.
- Changed: `sql.Value` has `Bool`. SQLite still keeps 0 and 1.
- A connection can't be encrypted any more after something came in on it, because nobody knows who sent that.
- `docs/POSTGRES.md` explains it.

## 0.0.18, not released, 2026-12-23

- `std.sqlite` keeps data in a file, through the SQLite of the system. `db.change` does all or nothing, `db.upgrade` brings tables up to date, and `db.copy_to` makes a whole copy while the database is in use.
- Where a question to a database is expected, text in quotes becomes one, and every `{value}` in it stays apart from the command. Text from a variable, a value inside quotes, and a `Secret` are refused by the compiler.
- `codi permissions` gives the reason for permissions that come together, such as `fs.read` and `fs.write`.
- `docs/SQLITE.md` explains databases.
- Codi has an icon, and the README shows it.

## 0.0.17, not released, 2026-12-23

- `std.http` answers browsers and other programs, and asks web servers. A request that could be read in two ways is refused, so that nobody can hide a second one inside.
- A server that only this computer can reach answers only to names such as `localhost`, so that a web page from elsewhere can't have its own name lead there.
- After a crash in one connection, a server gives back the memory that it held. Before, somebody who found a way to cause crashes could use it all up.
- `Connection.read_strict_line` and `Listener.serve_long` are new in `std.net`.
- Calling a server that does not encrypt with `net.to` now says so, instead of "wrong version number".
- `docs/HTTP.md` explains web pages and services.
- Libraries have run on a real phone for the first time, a OnePlus N200 with Android 17. The GoreeMark parser gives the same pages there as on Linux and the web, which ends phase 3.

## 0.0.16, not released, 2026-12-23

- Connections are encrypted with TLS 1.3 or 1.2, through the OpenSSL 3 of the system. The other side has to prove who it is.
- Changed: `net.connect(host, port, work)` is now `net.connect(net.to(host, port), work)`, which encrypts, or `net.connect(net.plain(host, port), work)`, which does not. `net.listen` takes a `net.on(...)`, and `l.serve` no longer does.
- `net.to(...).trusting(certificates)` trusts your own authority, or one certificate, instead of the system's list.
- `net.on(...).with_certificate(chain, key)` serves with encryption. A server for other computers without a certificate has to say `plain`.

## 0.0.15, not released, 2026-12-23

- `std.net` calls other computers and serves them, over plain TCP. A connection is always closed when the function that got it ends.
- `net.serve` lets in only programs on the same computer unless told otherwise, limits how many it serves at once and for how long, survives a crash in one connection, and finishes its work when asked to stop.
- Changed: the permission `net` is now two, `net.connect` and `net.listen`. `net` still means both.
- `fn() -> !` fits where a function that gives back any `T!` is asked for, as in `tasks.within(100, fn() -> ! { ... })`.
- A task that fails no longer wakes other tasks when there is nobody after it to cancel.
- `docs/NETWORKING.md` explains connections.
- The 24-hour memory run ended well: 15.4 billion lines, everything released, and never more than 13 MB in use.

## 0.0.14, not released, 2026-12-23

- `std.tasks` runs several tasks at once: `map`, `map_at_most`, `each`, `both`, `within`, `sleep`, `wanted` and `check`. The answer, or the error, is always the one that doing them one after another gives.
- A task that fails cancels those after it, and no task goes on after the call that started it.
- `fn(x) = 2 * try f(x)` works where a function that may fail is asked for, without writing its type.
- `docs/TASKS.md` explains tasks.

## 0.0.13, not released, 2026-12-23

- `examples/goreemark` holds the GoreeMark parser and HTML writer, written in Codi. One source runs on Linux, on the web and on Android.
- Hosted tests compare it with GoreeMark's Rust version and with every example of the CommonMark specification.

## 0.0.12, not released, 2026-12-22

- `"2.5".parse_float()` turns text into a `Float`, with the same answer natively and on the web.
- `Text.from_bytes([72, 105])` makes text from any bytes, for example to write a binary file.
- Fixed: a native library used wrong numbers inside a program set to a language that writes 1,5 for 1.5. `std.json` read `2.75` as `2.0` without any message, and text such as `1,5.0` came out. 0.0.9 to 0.0.11 had this. Libraries have to be built again. Codi's own programs and the web were not affected.
- Fixed: native programs printed some numbers differently from web ones, such as `1e-07` instead of `1e-7`. Both now print the shortest digits that give back the same number.
- Changed: `std.json` refuses a number such as `1e400`, which it read as infinity before. It writes `null` for a `Float` that is infinite or not a number, because JSON has no word for it.
- Turning a `Float` into text takes about a third of the time.
- `docs/TEXT-AND-NUMBERS.md` explains text and numbers.

## 0.0.11, not released, 2026-12-22

- Kotlin: `codi build <file> --library --kotlin com.example.greet` also writes a Kotlin file with ordinary classes and functions.
- Android: `--target android` builds the library for ARM and Intel processors, for Android 7.0 and later.
- On Android, what a library prints goes to the system log.
- Codi itself now builds and runs on 64-bit ARM Linux. Before, it failed while linking.
- Fixed: two parameters such as `a_b` and `aB` got the same name in TypeScript.

## 0.0.10, not released, 2026-12-22

- Web libraries: `codi build <file> --library --target web` makes a `.wasm` file, a `.mjs` file and types for TypeScript. They work in browsers and in Node.
- `read_line()` and `read_input()` work in web builds. `runCodi` has an `input` option, and `node app.mjs` reads what is typed or piped in.
- Too much recursion in a web build is reported, and no longer writes over the program's own data.
- `docs/LIBRARIES.md` explains web libraries too.

## 0.0.9, not released, 2026-12-22

- Libraries: `export fn` and `codi build <file> --library` make a shared library, a static library and a C header.
- In a library, a mistake such as an overflow comes back as an error. It does not end the program that called it.
- Exported functions can be called from any thread, one call at a time.
- `codi permissions` works for libraries.
- `docs/LIBRARIES.md` explains all of it.

## 0.0.8, not released, 2026-12-22

- Packages: a folder with a `codi.package` file can be used by other programs, as in `use kit from "../kit"`.
- `codi lock` records every package by hash in `codi.lock`. A changed package stops the build until it is locked again.
- A package gets only the permissions listed after `allow`. One that starts to need more stops the build.
- `codi permissions` lists what each package needs.
- The compiler itself now contains SHA-256 from HACL*, to check locked packages.
- `docs/PACKAGES.md` explains all of it.
- Fixed: when GCC built the program, a map could lose its first key without any message. It happened if that key was a whole number, true or false, or a struct or list starting with one, and nothing had been hashed before. Text keys and sets were not affected. Every version since 0.0.3 had this.

## 0.0.7, not released, 2026-12-22

- Interfaces: `interface Shape { fn area(self) -> Float }`, promised with `struct Circle: Shape` and asked for with `[T: Shape]`.
- Permissions are part of a promise. A type can't need more than its interface allows.
- Types can promise `Show` to be used in text, and `Order` to be compared with `<` and sorted.
- Fixed: in generic code, `x.name()` could be checked as one function and then call another, if the real type had its own function of that name. It now always means what was checked.
- `docs/INTERFACES.md` explains all of it.

## 0.0.6, not released, 2026-12-22

- Functions are values. They can be written in place, as in `fn(a, b) = a < b`, stored, passed on and given back.
- Whoever makes or names a function value needs its permissions, so none can be hidden from `main`.
- New list functions: `sorted_by`, `map`, `filter`, `find`, `any`, `all` and `fold`. `Option` has `map`.
- The result of any expression can be called, as in `steps[0](x)`.
- `docs/FUNCTIONS-AS-VALUES.md` explains all of it.

## 0.0.5, not released, 2026-12-22

- `fs` is now two permissions, `fs.read` and `fs.write`. `fs` still means both, so existing code compiles unchanged.
- New warnings: a function that asks for `fs` but needs only one half, and a permission listed twice.
- `codi permissions` shows reading and writing separately.
- `std.files` and `examples/ucli-file` ask only for `fs.read`.
- Fixed: a generic function that kept calling itself with bigger types took about 19 seconds to be refused. It now takes milliseconds.
- Fixed: the compiler could hang on structs that hold the same type twice, many levels deep.
- New test: `tests/broken.py` damages real files at random and checks that the compiler neither crashes, hangs nor writes C that does not compile.

## 0.0.4, not released, 2026-12-22

- `codi format` tidies the layout of code, and `--check` reports what would change.
- Programs can read arguments, typed input and environment variables, print to the error output, and return an exit code.
- `std.files`: file details, folder listings and SHA-256. `std.json`: strict JSON reading and writing.
- Text helpers: `chars`, `contains`, `starts_with`, `ends_with`.
- `catch { ... }` works without naming the error.
- First real tool: `examples/ucli-file`, compared with the Python version.
- SHA-256 comes from HACL*, added under `third_party/`.

## 0.0.3, not released, 2026-12-22

- Modules: `use shapes.circle` brings in `shapes/circle.codi`. Names are private unless marked `pub`.
- Generic structs, enums and functions, with `Equal`, `Order`, `Key` and `Show` to say what a type must support.
- `Option`, `Map`, `Set` and list helpers, written in Codi and always available. `Text?` means a value that may be missing.
- Functions that belong to a type, as in `fn Point.moved(...)`, and `var` parameters that change the caller's value.
- `==` works on lists, structs and enums.
- Messages from a stopped program name the file as well as the line.

## 0.0.2, not released, 2026-12-22

- Memory is released automatically through reference counting. Lists share storage until one copy changes.
- `--check-memory` reports allocations, peak use and leaks, and fails a run that leaks.
- `text += more` grows in place, so building text in a loop no longer slows down as it gets longer.
- Long chains and deep trees are released without using a deep stack.
- New error: a position that changes the list it points into is rejected.
- New tests: `tests/memory.codi`, a random program fuzzer (`tests/fuzz.py`), and address sanitizer runs.

## 0.0.1, not released (stage 0), 2026-12-22

- First compiler: lexer, parser, checker and C generator in Rust, with no dependencies.
- Native (Linux x86-64) and web (WebAssembly) targets.
- Compile-time permissions (`uses`), `Secret[T]`, value-semantic lists, checked errors, covered `match`.
- Commands: `run`, `check`, `test`, `build`, `permissions`, `emit-c`.
