<img src="docs/icon.svg" width="96" height="96" alt="Codi's icon: a curly brace, then a play triangle">

# Codi

**One language. Every GoreeCloud surface. Nothing hidden.**

Codi is GoreeCloud's planned default programming language: statically typed, compiled to native code and WebAssembly, with permissions and secrets checked by the compiler.

> **Status: 0.0.35, stage-0 bootstrap compiler.** It runs real programs, but it is not ready for production. The language will change without notice.

```codi
fn load(path: Text) -> Text! uses fs.read = read_file(path)

fn main() -> ! uses io, fs.read {
    let notes = load("notes.txt") catch problem {
        print("starting empty: {problem}")
        ""
    }
    print("{notes.len} bytes")
}
```

A program can use several files, and types can be filled in later:

```codi
use shop

fn main() uses io {
    var ages: Map[Text, Int] = Map.new()
    ages.set("Ada", 36)
    print("{ages.get("Ada").otherwise(0)} {shop.title()}")
}
```

[Modules and generics](docs/MODULES-AND-GENERICS.md) explains both. Functions are values too, as in `people.sorted_by(fn(a, b) = a.age < b.age)`. See [Functions as values](docs/FUNCTIONS-AS-VALUES.md). A type can promise what it does, as in `struct Circle: Shape`. See [Interfaces](docs/INTERFACES.md).

Several tasks can run at once, as in `try tasks.map(files, count)`. The answer is always the one that doing them one after another would give. See [Several tasks at once](docs/TASKS.md).

Programs can call other computers and serve them, as in `try net.serve(net.on(7070), answer, trouble)`. Connections always close, every wait can have a limit, and calls to other computers are encrypted unless you ask for a plain one. See [Connections](docs/NETWORKING.md).

They can answer a browser, as in `try http.serve(http.on(8080), page, trouble)`, and ask web servers, as in `try http.get("https://example.com/")`. A request that could be read in two ways is refused. See [Web pages and web services](docs/HTTP.md).

They can keep data in a database, as in `try db.run("insert into notes (text) values ({text})")`. What looks like the classic mistake is safe here: the value goes to the database on its own, and text from elsewhere can't become a command. See [Databases in a file](docs/SQLITE.md). The same questions work with [PostgreSQL](docs/POSTGRES.md).

Text can hold any bytes, and turns into numbers and back exactly. See [Text and numbers](docs/TEXT-AND-NUMBERS.md).

Code can be shared as a [package](docs/PACKAGES.md): a folder that is pinned by hash, and gets only the permissions you agree to.

C, C++, Python, web pages, Android apps and others can call Codi code built as a [library](docs/LIBRARIES.md). TypeScript and Kotlin get full types. A mistake in it comes back as an error and never ends their program.

## Try it

On Linux, published packages are on the [page of releases](https://github.com/GoreeCloud/codi/releases). Run `install` in one, as [Installing Codi](docs/INSTALLING.md) says. If the page is empty, nothing has been published yet, and you build Codi from its source. For that, you need Rust (tested with 1.97), a C compiler (`cc`), and clang with `wasm-ld` for the web target. There are no other dependencies.

```sh
cargo build --release
target/release/codi run examples/tour.codi
target/release/codi test tests/language.codi
target/release/codi format --check examples/*.codi
target/release/codi permissions examples/private_notes.codi
target/release/codi build examples/tour.codi --target web && node tour.mjs
target/release/codi run examples/tour.codi --check-memory
tests/run.sh
```

## Supported platforms

Tested: Linux on x86-64 and 64-bit ARM, and WebAssembly under Node.js 22 and in Chrome. Libraries also run on Android, in emulators and on a real phone. Everything else is planned and untested. See [IMPLEMENTED FEATURES](docs/IMPLEMENTED%20FEATURES.md), [ROADMAP](docs/ROADMAP.md) and [PLANNED FEATURES](docs/PLANNED%20FEATURES.md).

## Command-line tools

[`examples/ucli-file`](examples/ucli-file) is a real tool: the read-only file commands of UCLI Tools, rewritten in Codi. Its output matched the Python version in more than 6,000 comparisons, and it starts about 100 times faster.

- Its only file permission is `fs.read`, so it does not compile if any part of it tries to write. `codi permissions` shows this.
- `args()`, `read_line()` and `read_input()` read what a program is given. `main` can return an exit code.
- `use std.openid` signs people in to a website through GoreeCloud Identity, `std.sessions` keeps them signed in, `std.guesses` slows down whoever guesses passwords, and forged requests are refused. See [Signing in on a website](docs/SIGNING-IN.md).
- `use std.random`, `std.passwords`, `std.signatures` and `std.tokens` are for signing people in. See [Random values, passwords, signatures and tokens](docs/PASSWORDS-AND-SIGNATURES.md).
- `use std.sealing` locks data with a key before it is stored, and notices every change. See [Locking data](docs/SEALING.md). For old devices that ask for them, `std.outdated` has SHA-1 and AES-128-CBC.
- `use std.net` also connects programs on the same computer, and each side knows for sure which user the other one is. See [Networking](docs/NETWORKING.md#programs-on-the-same-computer).
- `use std.wireguard` sets up private connections between computers with the WireGuard that Linux has. It needs a permission of its own, `system.network`. See [Private connections with WireGuard](docs/WIREGUARD.md).
- `use std.files` looks at files and folders, hashes them, and replaces them in one step. `use std.time` and `use std.hash` are there too. See [Building a service](docs/SERVICES.md). `use std.json` reads and writes JSON.
- The compiler shows all mistakes of a program at once. Each message has a number, and `codi explain C301` says more, without a network. See [Messages](docs/MESSAGES.md).
- What is ensured, by what, and what is up to you is on one page, and each promise names its test. See [What Codi guarantees](docs/SECURITY.md).
- All rules of the language are written down, each with an example of what works and what is refused. See [The Codi language](docs/REFERENCE.md).
- Every change is tried with new random programs, in every build. See [Codi Forge](docs/FORGE.md).
- `codi format` gives all code one layout. It never changes what a program does.
- `codi self` installs Codi from a package, updates it, goes back to the version before, and removes it. Whoever builds a package again gets the same bytes. See [Installing Codi](docs/INSTALLING.md).

## Memory

Codi releases memory by itself, as soon as the last value using it goes away. There is no garbage collector, no pauses, and nothing to write in your code. Copying a list is cheap: the storage is shared until one copy changes. Values can't refer back to themselves, so nothing is ever missed. `--check-memory` proves it for a run by counting every allocation.

## Safety note

Reading and writing files are separate permissions: `fs.read` and `fs.write`. `fs` means both, and the compiler points out when one would do.

`uses` permissions are checked at compile time. They are not a sandbox: they do not protect against a modified compiler, or against C code once foreign calls exist.

## License

[Apache-2.0 WITH LLVM-exception](LICENSE). The exception means programs you compile with Codi carry no attribution duty for the embedded runtime. Codi itself is original code with no package dependencies. The compiler, and programs that hash files, also include SHA-256 from [HACL*](third_party/README.md), under the MIT license, whose notice has to be kept. Programs that hash passwords include [Argon2](third_party/README.md), under CC0. Libraries for Android with a database include [SQLite](third_party/README.md), which is in the public domain. Codi's icon belongs to GoreeCloud and is not covered by these licenses.
