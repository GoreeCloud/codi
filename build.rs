//! Compiles SHA-256 from HACL* (see third_party/README.md), which the compiler uses to check locked packages.
use std::{env, path::Path, process::Command};

fn main() {
    let dir = "third_party/hacl"; let obj = Path::new(&env::var("OUT_DIR").unwrap()).join("sha2.o");
    println!("cargo:rerun-if-changed={dir}"); println!("cargo:rerun-if-env-changed=CC");
    let cc = env::var("CC").unwrap_or_else(|_| "cc".into());
    let ok = Command::new(&cc).args(["-std=gnu11", "-O2", "-fPIC", "-w", "-c", &format!("{dir}/Hacl_Hash_SHA2.c"), "-I", dir, "-I", &format!("{dir}/include"), "-o"]).arg(&obj).status();
    if !ok.map_or(false, |s| s.success()) { panic!("`{cc}` could not compile {dir}/Hacl_Hash_SHA2.c; Codi needs a C compiler"); }
    println!("cargo:rustc-link-arg-bins={}", obj.display());
    // This comes after the C library on the command line, so what it needs from there is named again. ARM needs that.
    println!("cargo:rustc-link-arg-bins=-lc");
}
