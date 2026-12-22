# Codi

**One language. Every GoreeCloud surface. Nothing hidden.**

Codi is GoreeCloud's planned default programming language: statically typed, compiled to native code and WebAssembly, with permissions and secrets checked by the compiler.

> **Status: 0.0.1, stage-0 bootstrap compiler.** It runs real programs, but it is not ready for production. The language will change without notice. Memory is not freed until a program exits, so do not use it for long-running services yet.

```codi
fn load(path: Text) -> Text! uses fs = read_file(path)

fn main() -> ! uses io, fs {
    let notes = load("notes.txt") catch problem {
        print("starting empty: {problem}")
        ""
    }
    print("{notes.len} bytes")
}
```

## Try it

You need Rust (tested with 1.97), a C compiler (`cc`), and clang with `wasm-ld` for the web target. There are no other dependencies.

```sh
cargo build --release
target/release/codi run examples/tour.codi
target/release/codi test tests/language.codi
target/release/codi permissions examples/private_notes.codi
target/release/codi build examples/tour.codi --target web && node tour.mjs
tests/run.sh
```

## Supported platforms

Tested: Linux x86-64, and WebAssembly under Node.js 22. Everything else is planned and untested. See [IMPLEMENTED FEATURES](docs/IMPLEMENTED%20FEATURES.md), [ROADMAP](docs/ROADMAP.md) and [PLANNED FEATURES](docs/PLANNED%20FEATURES.md).

## Safety note

`uses` permissions are checked at compile time. They are not a sandbox: they do not protect against a modified compiler, or against C code once foreign calls exist.

## License

[Apache-2.0 WITH LLVM-exception](LICENSE). The exception means programs you compile with Codi carry no attribution duty for the embedded runtime. All code is original; there are no third-party dependencies.
