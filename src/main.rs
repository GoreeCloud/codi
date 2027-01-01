#[global_allocator] static MEMORY: memory::Pieces = memory::Pieces;
mod memory; mod ast; mod format; mod gen; mod generics; mod kotlin; mod lexer; mod library; mod messages; mod package; mod parser;
#[cfg(unix)] mod setup;
use ast::Module;
use lexer::{Error, Pos};
use messages::{show, show_all, stop};
use package::{Graph, Trouble};
use std::path::{Path, PathBuf};
use std::process::{exit, Command};
use std::time::Instant;

const HELP: &str = concat!("Codi ", env!("CARGO_PKG_VERSION"), " (stage-0 bootstrap compiler)

  codi run <file> [-- ...]   compile and run; what follows -- goes to the program
  codi check <file> [--json] check types, errors and permissions; --json is for other programs
  codi explain [number]      say more about a message, such as `codi explain C301`
  codi test <file>           run the tests in a file
  codi format <files> [--check]   tidy the layout, or only report what would change
  codi lock [folder] [--check]    record the exact packages in use, or check them
  codi permissions <file>    show what a program is allowed to do, and why
  codi run <file> --check-memory   also prove that all memory was released
  codi build <file> [-o out] [--target native|web] [--tests]
  codi build <file> --library [-o folder] [--target native|web|android] [--kotlin package]
                             make a library that C, JavaScript, TypeScript or Kotlin can call
  codi emit-c <file>         show the generated C
  codi self                  install Codi, update it, go back, or remove it

Set CODI_CC to choose the C compiler (default: cc; web needs clang). Android needs Google's NDK.");

/// Standard modules, brought in with `use`.
const STD: &[(&str, &str)] = &[("std.files", include_str!("../std/files.codi")), ("std.json", include_str!("../std/json.codi")), ("std.time", include_str!("../std/time.codi")), ("std.hash", include_str!("../std/hash.codi")), ("std.tasks", include_str!("../std/tasks.codi")), ("std.net", include_str!("../std/net.codi")), ("std.http", include_str!("../std/http.codi")), ("std.sql", include_str!("../std/sql.codi")), ("std.sqlite", include_str!("../std/sqlite.codi")), ("std.postgres", include_str!("../std/postgres.codi")), ("std.base64", include_str!("../std/base64.codi")), ("std.random", include_str!("../std/random.codi")), ("std.passwords", include_str!("../std/passwords.codi")), ("std.signatures", include_str!("../std/signatures.codi")), ("std.tokens", include_str!("../std/tokens.codi")), ("std.sessions", include_str!("../std/sessions.codi")), ("std.openid", include_str!("../std/openid.codi")), ("std.guesses", include_str!("../std/guesses.codi")), ("std.sealing", include_str!("../std/sealing.codi")), ("std.wireguard", include_str!("../std/wireguard.codi")), ("std.outdated", include_str!("../std/outdated.codi"))];
/// SHA-256 from HACL*, unmodified. See third_party/README.md.
macro_rules! hacl { ($($f:literal),*) => { &[$(($f, include_str!(concat!("../third_party/hacl/", $f)))),*] } }
const HACL: &[(&str, &str)] = hacl!("Hacl_Hash_SHA2.c", "Hacl_Hash_SHA2.h", "Hacl_Streaming_Types.h", "python_hacl_namespaces.h", "internal/Hacl_Hash_SHA2.h", "internal/Hacl_Streaming_Types.h",
    "include/krml/FStar_UInt128_Verified.h", "include/krml/lowstar_endianness.h", "include/krml/FStar_UInt_8_16_32_64.h", "include/krml/fstar_uint128_struct_endianness.h", "include/krml/internal/target.h", "include/krml/internal/types.h", "include/krml/internal/compat.h");

/// Argon2, unmodified. See third_party/README.md.
macro_rules! argon { ($($f:literal),*) => { &[$(($f, include_str!(concat!("../third_party/argon2/", $f)))),*] } }
const ARGON: &[(&str, &str)] = argon!("include/argon2.h", "src/argon2.c", "src/core.c", "src/core.h", "src/encoding.c", "src/encoding.h", "src/ref.c", "src/thread.h", "src/blake2/blake2.h", "src/blake2/blake2b.c", "src/blake2/blake2-impl.h", "src/blake2/blamka-round-ref.h");
/// What Argon2 shows to the outside. Each library gets names of its own, so that two of them fit into one program.
const ARGON_NAMES: &[&str] = &["FLAG_clear_internal_memory", "allocate_memory", "argon2_ctx", "argon2_encodedlen", "argon2_error_message", "argon2_hash", "argon2_type2string", "argon2_verify", "argon2_verify_ctx", "argon2d_ctx", "argon2d_hash_encoded", "argon2d_hash_raw", "argon2d_verify",
    "argon2d_verify_ctx", "argon2i_ctx", "argon2i_hash_encoded", "argon2i_hash_raw", "argon2i_verify", "argon2i_verify_ctx", "argon2id_ctx", "argon2id_hash_encoded", "argon2id_hash_raw", "argon2id_verify", "argon2id_verify_ctx", "b64len", "blake2b", "blake2b_final", "blake2b_init", "blake2b_init_key",
    "blake2b_init_param", "blake2b_long", "blake2b_update", "clear_internal_memory", "copy_block", "decode_string", "encode_string", "fill_first_blocks", "fill_memory_blocks", "fill_segment", "finalize", "free_memory", "index_alpha", "init_block_value", "initial_hash", "initialize", "numlen", "secure_wipe_memory",
    "validate_inputs", "xor_block"];

/// SQLite, unmodified. See third_party/README.md.
const SQLITE: &str = include_str!("../third_party/sqlite/sqlite3.c");
/// How it is built: for several tasks, strict, without what is old or lets others in, and with search in texts.
const SQLITE_FLAGS: &[&str] = &["-DSQLITE_THREADSAFE=1", "-DSQLITE_DQS=0", "-DSQLITE_DEFAULT_MEMSTATUS=0", "-DSQLITE_TRUSTED_SCHEMA=0", "-DSQLITE_TEMP_STORE=3", "-DSQLITE_MAX_MMAP_SIZE=0", "-DSQLITE_USE_URI=0", "-DSQLITE_OMIT_LOAD_EXTENSION",
    "-DSQLITE_OMIT_DEPRECATED", "-DSQLITE_OMIT_SHARED_CACHE", "-DSQLITE_ENABLE_FTS5", "-DSQLITE_ENABLE_MATH_FUNCTIONS", "-DHAVE_LOCALTIME_R=1"];

/// A program's modules. `owner` says which package each one belongs to; it is empty for the program's own files
/// when there is no package, and for the standard modules.
/// `errs`: mistakes found while the files were read. `broken`: modules that could not be.
struct Program { mods: Vec<Module>, owner: Vec<String>, graph: Option<Graph>, root: PathBuf, errs: Vec<Error>, broken: Vec<String> }

/// The folder of the package that a file belongs to: its own folder or one above it.
fn package_of(dir: &Path, main: Option<&Path>) -> Option<PathBuf> {
    let real = |p: &Path| std::fs::canonicalize(if p.as_os_str().is_empty() { Path::new(".") } else { p }).ok(); let mut d = dir.to_path_buf();
    loop {
        let f = d.join(package::FILE);
        if f.is_file() {
            // Someone else's package file further up, such as one left in /tmp, must not decide what this program loads.
            #[cfg(unix)] if let (Ok(a), Some(Ok(b))) = (std::fs::metadata(&f), main.map(std::fs::metadata)) { use std::os::unix::fs::MetadataExt; if a.uid() != b.uid() { stop(&format!("{} belongs to someone else, so it was not used", f.display()), "move your program, or remove that file"); } }
            #[cfg(not(unix))] let _ = main;
            return Some(d);
        }
        real(&d)?.parent()?; d = d.join("..");
    }
}
fn trouble(t: Trouble) -> ! {
    match t { Trouble::At { file, src, error } => { show(&[Module { name: String::new(), file, src, prog: Default::default(), uses: vec![] }], &error, "error"); messages::fail() } Trouble::Plain(m, h) => stop(&m, &h) }
}

/// The main file, the modules it uses (each one once), and the prelude.
fn load(main: &str) -> Program {
    let src = std::fs::read_to_string(main).unwrap_or_else(|e| die(&format!("can't read {main}: {e}")));
    let dir = Path::new(main).parent().map(Path::to_path_buf).unwrap_or_default();
    let (graph, root) = match package_of(&dir, Some(Path::new(main))) { Some(d) => { let g = package::graph(&d).unwrap_or_else(|t| trouble(t)); g.check_lock().unwrap_or_else(|t| trouble(t)); (Some(g), d) } None => (None, dir) };
    let own = graph.as_ref().map_or(String::new(), |g| g.root.clone()); let mut p = Program { mods: vec![], owner: vec![], graph, root, errs: vec![], broken: vec![] };
    p.read(String::new(), main.into(), src, own);
    p.read(generics::PRELUDE.into(), "std/prelude.codi".into(), include_str!("../std/prelude.codi").into(), String::new());
    p.visit(0, &mut vec![]); p.check_allowed(); p
}
impl Program {
    fn read(&mut self, name: String, file: String, src: String, owner: String) -> usize {
        let i = self.mods.len(); let (prog, mut errs) = parser::parse_all(&src, i);
        self.mods.push(Module { name, file, src, prog, uses: vec![] }); self.owner.push(owner); self.errs.append(&mut errs);
        self.embed(i); i
    }
    /// `const PAGE = embed("page.html")` builds a file next to the module into the program. The path stays inside that folder, and a
    /// package can't do it yet, because the lock file would not cover what it reads.
    fn embed(&mut self, i: usize) {
        use ast::{Kind, Part}; const MOST: usize = 16 << 20;
        for k in 0..self.mods[i].prog.consts.len() {
            let (_, e, _, _) = &self.mods[i].prog.consts[k]; let Kind::Call(f, args) = &e.kind else { continue }; if f != "embed" { continue; } let pos = e.pos;
            // The constant exists all the same, so that whoever uses it is not blamed.
            macro_rules! fail { ($p:expr, $m:expr, $h:expr) => { { $p.errs.push(Error { pos, msg: $m, hint: Some($h.into()) }); $p.mods[i].prog.consts[k].1.kind = Kind::Text(vec![Part::Lit(String::new())]); continue } } }
            let path = match &args[..] { [ast::Expr { kind: Kind::Text(t), .. }] => match &t[..] { [Part::Lit(s)] => s.clone(), _ => String::new() }, _ => String::new() };
            if path.is_empty() || path.contains(['\\', '\0']) || !Path::new(&path).components().all(|c| matches!(c, std::path::Component::Normal(_))) { fail!(self, "`embed` takes the path of a file next to this one, or in a folder below".into(), "write it as in `const PAGE = embed(\"pages/start.html\")`"); }
            if self.graph.as_ref().map_or(false, |g| g.root != self.owner[i]) { fail!(self, "a package can't use `embed` yet".into(), "its lock file covers only Codi files, so a change would go unnoticed"); }
            let file = Path::new(&self.mods[i].file).parent().map(Path::to_path_buf).unwrap_or_default().join(&path);
            let data = match std::fs::read(&file) { Ok(d) => d, Err(e) => fail!(self, format!("can't read {}: {e}", file.display()), "the path starts at the folder of this module") };
            if data.len() > MOST { fail!(self, format!("{} is too large to build in", file.display()), "16 MB is the most"); }
            let Ok(text) = String::from_utf8(data) else { fail!(self, format!("{} is not text", file.display()), "only text can be built in, encoded as UTF-8") };
            self.mods[i].prog.consts[k].1.kind = Kind::Text(vec![Part::Lit(text)]);
        }
    }
    /// Loads what a module uses. Depth first, so that a module that leads back to itself is reported with its path.
    fn visit(&mut self, i: usize, stack: &mut Vec<String>) {
        for (path, pos) in self.mods[i].prog.uses.clone() {
            // What uses a module that can't be loaded is not to blame.
            macro_rules! fail { ($p:expr, $m:expr, $h:expr) => { { $p.errs.push(Error { pos, msg: $m, hint: $h }); $p.broken.push(path[path.len() - 1].clone()); continue } } }
            let (written, short) = (path.join("."), path[path.len() - 1].clone());
            let std = STD.iter().find(|s| s.0 == written);
            if path[0] == "std" && std.is_none() { fail!(self, format!("there is no standard module `{written}`"), Some(format!("choose from: {}", STD.iter().map(|s| s.0).collect::<Vec<_>>().join(", ")))); }
            // Where it comes from: its package, its path in there, and its full name.
            let (owner, rel, name) = if std.is_some() { (String::new(), path.clone(), written.clone()) } else { match self.locate(i, &path) { Ok(x) => x, Err((m, h)) => fail!(self, m, Some(h)) } };
            if let Some(k) = stack.iter().position(|s| *s == name) { fail!(self, format!("`{name}` leads back to itself: {}", stack[k..].iter().chain([&name]).cloned().collect::<Vec<_>>().join(" -> ")), Some("move what they share into a third module".into())); }
            if self.mods[i].uses.iter().any(|u| u.0 == short) { fail!(self, format!("`{short}` is already in use here"), None); }
            self.mods[i].uses.push((short, name.clone()));
            if self.mods.iter().any(|m| m.name == name) { continue; }
            let inside = format!("{}.codi", rel.join("/"));
            let (file, src) = if let Some((_, text)) = std { (inside, text.to_string()) }
                else if let Some(p) = self.graph.as_ref().filter(|g| g.root != owner).map(|g| &g.all[&owner]) {
                    match p.files.get(&inside) { Some(s) => (format!("{owner}/{inside}"), s.clone()), None => { let all: Vec<String> = p.files.keys().filter_map(|f| f.strip_suffix(".codi")).map(|f| if f == owner { owner.clone() } else { format!("{owner}.{}", f.replace('/', ".")) }).collect(); fail!(self, format!("the package `{owner}` has no module `{written}`"), Some(format!("it has: {}", all.join(", ")))) } }
                } else {
                    let file = self.root.join(&inside); let or = if self.graph.is_some() { format!(", or be a package listed in {}", package::FILE) } else { String::new() };
                    match std::fs::read_to_string(&file) { Ok(s) => (file.display().to_string(), s), Err(e) => fail!(self, format!("can't open the module `{written}`: {e}"), Some(format!("it should be at {}{or}", file.display()))) }
                };
            let k = self.read(name.clone(), file, src, owner);
            stack.push(name); self.visit(k, stack); stack.pop();
        }
    }
    /// What `use a.b` means in module `i`: a file of its own package, or one of a package it lists.
    fn locate(&self, i: usize, path: &[String]) -> Result<(String, Vec<String>, String), (String, String)> {
        let Some(g) = &self.graph else { return Ok((String::new(), path.to_vec(), path.join("."))) };
        let me = &g.all[&self.owner[i]]; let first = &path[0];
        let other = me.deps.iter().any(|d| d.name == *first);
        if other && (if me.name == g.root { self.root.join(format!("{first}.codi")).exists() || self.root.join(first).exists() } else { me.files.keys().any(|f| *f == format!("{first}.codi") || f.starts_with(&format!("{first}/"))) }) { return Err((format!("`{first}` is both a package and a file or folder of `{}`", me.name), "rename the file or folder".into())); }
        let (owner, mut rel) = if other || *first == me.name { (first.clone(), path[1..].to_vec()) } else { (me.name.clone(), path.to_vec()) };
        // The module named like its package is the package's front door: `use kit` opens kit/kit.codi.
        if rel.is_empty() || rel[..] == [owner.clone()] { rel = vec![owner.clone()]; let n = owner.clone(); return Ok((owner, rel, n)); }
        let name = format!("{owner}.{}", rel.join(".")); Ok((owner, rel, name))
    }
    /// What each package needs, counting the packages it uses itself, and one function that needs it.
    fn needs(&self) -> std::collections::BTreeMap<String, std::collections::BTreeMap<&'static str, String>> {
        let Some(g) = &self.graph else { return Default::default() }; let mut n: std::collections::BTreeMap<String, std::collections::BTreeMap<&'static str, String>> = g.all.keys().map(|k| (k.clone(), Default::default())).collect();
        for (m, o) in self.mods.iter().zip(&self.owner) { let Some(mine) = n.get_mut(o) else { continue }; for f in m.prog.funcs.iter().filter(|f| !f.is_test) { for (u, pos) in &f.uses { for p in gen::parts(u) { mine.entry(p).or_insert_with(|| format!("`{}` in {}, line {}", generics::qual(&m.name, &f.name), m.file, pos.line)); } } } }
        fn add(g: &Graph, k: &str, n: &mut std::collections::BTreeMap<String, std::collections::BTreeMap<&'static str, String>>) { for d in &g.all[k].deps { add(g, &d.name, n); let more = n[&d.name].clone(); for (p, w) in more { n.get_mut(k).unwrap().entry(p).or_insert(w); } } }
        add(g, &g.root, &mut n); n
    }
    /// A package gets only the permissions that the packages using it have agreed to.
    fn check_allowed(&self) {
        let Some(g) = &self.graph else { return }; let needs = self.needs(); let mut bad = false;
        for p in g.all.values() { for d in &p.deps {
            let may: Vec<&str> = d.allow.iter().flat_map(|a| gen::parts(a)).collect(); let extra: Vec<(&&str, &String)> = needs[&d.name].iter().filter(|(n, _)| !may.contains(*n)).collect(); if extra.is_empty() { continue; }
            let list = |v: Vec<String>| v.join(", "); let mut all = d.allow.clone(); all.extend(extra.iter().map(|x| x.0.to_string()));
            let msg = format!("the package `{}` needs {}, which `{}` has not allowed", d.name, list(extra.iter().map(|x| format!("`{}`", x.0)).collect()), p.name);
            let help = format!("it is needed by {}. If that is right, write: use {} from {:?} allow {}", list(extra.iter().map(|x| x.1.clone()).collect()), d.name, d.path, all.join(", "));
            show(&[Module { name: String::new(), file: p.file.clone(), src: p.src.clone(), prog: Default::default(), uses: vec![] }], &Error { pos: d.pos, msg, hint: Some(help) }, "error"); bad = true;
        } }
        if bad { messages::fail() }
    }
}
/// `codi lock`: records the packages in use. With `--check` it only says whether the file is up to date.
fn lock(args: &[String]) {
    let check = args.iter().any(|a| a == "--check"); let at = args.iter().find(|a| *a != "--check").map_or(".", String::as_str); let at = Path::new(at);
    let dir = if at.is_dir() { at.to_path_buf() } else if at.exists() { at.parent().map(Path::to_path_buf).unwrap_or_default() } else { die(&format!("can't find {}", at.display())) };
    let Some(d) = package_of(&dir, None) else { stop(&format!("there is no {} here or in a folder above", package::FILE), "create one that starts with `package name \"1.0.0\"`") };
    let g = package::graph(&d).unwrap_or_else(|t| trouble(t));
    if check { g.check_lock().unwrap_or_else(|t| trouble(t)); println!("{} is up to date", package::LOCK); return; }
    // A file that can't be read is replaced: the new one is made from the packages themselves.
    let old = g.locked().ok().flatten().unwrap_or_default(); let text = g.lock_text(); let f = g.lock_file();
    if std::fs::read_to_string(&f).ok().as_ref() == Some(&text) { println!("{} is up to date", package::LOCK); return; }
    let tmp = f.with_extension("lock-tmp"); if let Err(e) = std::fs::write(&tmp, &text).and_then(|_| std::fs::rename(&tmp, &f)) { let _ = std::fs::remove_file(&tmp); die(&format!("can't write {}: {e}", f.display())); }
    for p in g.others() { match old.get(&p.name) { None => println!("added    {} {}", p.name, p.version), Some((v, h)) if *h != p.hash => println!("changed  {} {}", p.name, if *v == p.version { format!("{v}, same version but different code") } else { format!("{v} -> {}", p.version) }), _ => {} } }
    for n in old.keys().filter(|n| !g.all.contains_key(*n)) { println!("removed  {n}"); }
    println!("wrote {} with {} package(s)", package::LOCK, g.others().count());
}
fn die(m: &str) -> ! { eprintln!("codi: {m}"); clear(); exit(2) }

/// The folder that this build works in, once there is one.
static WORK: std::sync::OnceLock<PathBuf> = std::sync::OnceLock::new();
fn clear() { if let Some(d) = WORK.get() { let _ = std::fs::remove_dir_all(d); } }
/// A new folder that only this user can open, with a name that nobody can guess. On a computer with several people, somebody else
/// could otherwise have made it before, and put code of their own into the program that is built there.
fn work() -> PathBuf {
    use std::hash::{BuildHasher, Hasher};
    let d = std::env::temp_dir().join(format!("codi-{}-{:016x}", std::process::id(), std::collections::hash_map::RandomState::new().build_hasher().finish()));
    let mut b = std::fs::DirBuilder::new(); #[cfg(unix)] std::os::unix::fs::DirBuilderExt::mode(&mut b, 0o700);
    b.create(&d).unwrap_or_else(|e| die(&format!("can't make a build folder: {e}"))); let _ = WORK.set(d.clone()); d
}

fn main() {
    // Checking recurses with the source, so give it room.
    std::thread::Builder::new().stack_size(256 << 20).spawn(cli).expect("start compiler thread").join().unwrap_or_else(|_| exit(2));
}

fn cli() {
    let mut args: Vec<String> = std::env::args().skip(1).collect();
    // Everything after `--` belongs to the program being run.
    let pass = match args.iter().position(|a| a == "--") { Some(i) => { let p = args.split_off(i + 1); args.pop(); p } None => vec![] };
    let (Some(cmd), file) = (args.first(), args.get(1)) else { println!("{HELP}"); return };
    if matches!(cmd.as_str(), "help" | "--help" | "-h") { println!("{HELP}"); return; }
    if matches!(cmd.as_str(), "version" | "--version") { println!("codi {} stage-0", env!("CARGO_PKG_VERSION")); return; }
    #[cfg(unix)] if cmd == "self" { match setup::run(&args[1..]) { Ok(m) => { if !m.is_empty() { println!("{m}"); } } Err(e) => die(&e) } return; }
    if cmd == "explain" { messages::explain(file.map(String::as_str)); return; }
    if !["run", "check", "test", "permissions", "build", "emit-c", "format", "lock"].contains(&cmd.as_str()) { die(&format!("unknown command `{cmd}`; try `codi help`")); }
    if cmd == "lock" { lock(&args[1..]); return; }
    let Some(file) = file else { die(&format!("`codi {cmd}` needs a file")) };
    if cmd == "format" { tidy(&args[1..]); return; }
    if args.iter().any(|a| a == "--json") { if cmd != "check" { die("`--json` goes with `codi check`"); } messages::as_json(); }
    let start = Instant::now();
    let mut program = load(file); let (errs, broken) = (std::mem::take(&mut program.errs), std::mem::take(&mut program.broken)); let mods = &program.mods;
    let prog = &mods[0].prog;
    let testing = cmd == "test" || args.iter().any(|a| a == "--tests");
    // `check` accepts files without `main`, such as libraries and test files.
    let no_main = !prog.funcs.iter().any(|f| f.name == "main" && !f.is_test);
    let library = args.iter().any(|a| a == "--library").then(|| {
        if !matches!(cmd.as_str(), "build" | "emit-c") || testing { die("`--library` goes with `codi build`, without `--tests`"); }
        let n = Path::new(file).file_stem().unwrap().to_string_lossy().to_string(); if !n.starts_with(|c: char| c.is_ascii_lowercase()) || !n.chars().all(|c| c.is_ascii_lowercase() || c.is_ascii_digit() || c == '_') { stop(&format!("a library can't be called `{n}`"), "name the file with small letters, digits and _, because C functions will start with it"); }
        let kotlin = args.iter().position(|a| a == "--kotlin").map(|i| args.get(i + 1).cloned().unwrap_or_else(|| die("`--kotlin` needs the name of a package, such as com.example.notes")));
        if let Some(p) = &kotlin { if let Err(e) = kotlin::check_package(p) { stop(&e, "use names of letters and digits with dots between them, such as com.example.notes"); } }
        library::Lib { name: n, kotlin }
    });
    let out = gen::compile(mods, library.is_none() && (testing || matches!(cmd.as_str(), "check" | "permissions") && no_main), library.as_ref(), errs, broken).unwrap_or_else(|es| { show_all(mods, &es); messages::fail() });
    let front = start.elapsed();
    for w in &out.gen.warnings { show(mods, w, "warning"); }
    match cmd.as_str() {
        "check" if messages::done() => {}
        "check" => {
            let own: Vec<&Module> = mods.iter().filter(|m| !m.name.starts_with("std.")).collect(); let files = if own.len() > 1 { format!("{} files, ", own.len()) } else { String::new() };
            println!("ok: {files}{} functions, {} lines, checked in {:.2} ms", own.iter().map(|m| m.prog.funcs.len()).sum::<usize>(), own.iter().map(|m| m.src.lines().count()).sum::<usize>(), front.as_secs_f64() * 1e3)
        }
        "emit-c" => print!("{}", out.c),
        "permissions" => { permissions(mods, &out.gen); let needs = program.needs(); if let Some(g) = program.graph.as_ref().filter(|g| g.others().next().is_some()) { println!("Packages:"); for p in g.others() { println!("  {} {} needs {}", p.name, p.version, if needs[&p.name].is_empty() { "nothing".to_string() } else { needs[&p.name].keys().copied().collect::<Vec<_>>().join(", ") }); } } }
        _ => {
            let opt = |n: &str| args.iter().position(|a| a == n).and_then(|i| args.get(i + 1));
            let target = opt("--target").map_or("native", String::as_str); let web = match target { "native" => false, "web" => true, "android" if library.is_some() => false, "android" => die("`--target android` goes with `--library`; an Android app calls Codi code through one"), t => die(&format!("unknown target `{t}`; use native, web or android")) };
            if args.iter().any(|a| a == "--kotlin") && (web || library.is_none()) { die("`--kotlin` goes with `--library`, for native or android") }
            let build = cmd == "build";
            let stem = Path::new(file).file_stem().unwrap().to_string_lossy().to_string();
            let dir = work();
            let dest = if build { opt("-o").map(PathBuf::from).unwrap_or_else(|| PathBuf::from(if web { format!("{stem}.wasm") } else { stem })) } else { dir.join("program") };
            let c = dir.join("program.c");
            std::fs::write(&c, &out.c).unwrap_or_else(|e| die(&format!("can't write the build file: {e}")));
            if let Some(l) = &library { let r = if web { make_web_library } else if target == "android" { make_android_library } else { make_library }(&l.name, &dir, &out, opt("-o").map_or(".", String::as_str), args.iter().any(|a| a == "--check-memory")); clear(); r.unwrap_or_else(|e| die(&e)); return; }
            let hacl = if out.sha && !web { let h = dir.join("hacl"); for (f, text) in HACL { let p = h.join(f); std::fs::create_dir_all(p.parent().unwrap()).and_then(|_| std::fs::write(&p, text)).unwrap_or_else(|e| die(&format!("can't write the build file: {e}"))); } Some(h) } else { None };
            cc(&c, &dest, web, hacl.as_deref(), args.iter().any(|a| a == "--check-memory"), &out);
            if build {
                clear();
                if web { let js = dest.with_extension("mjs"); std::fs::write(&js, concat!(include_str!("../runtime/codi_host.mjs"), include_str!("../runtime/codi_web.mjs"))).unwrap_or_else(|e| die(&e.to_string())); println!("built {} and {}", dest.display(), js.display()); } else { println!("built {}", dest.display()); }
            } else {
                // Once it runs, nothing needs the folder. So nothing is left behind if somebody stops both.
                let s = Command::new(&dest).args(&pass).spawn(); clear(); let s = s.and_then(|mut p| p.wait());
                match s { Ok(s) => { if testing { println!("{} test(s) run", out.tests); } match s.code() { Some(c) => exit(c), None => die("the program was stopped by the system (possibly too much recursion)") } } Err(e) => die(&e.to_string()) }
            }
        }
    }
}

fn tidy(args: &[String]) {
    let check = args.iter().any(|a| a == "--check"); let (mut changed, mut bad) = (0, false);
    for f in args.iter().filter(|a| *a != "--check") {
        let src = std::fs::read_to_string(f).unwrap_or_else(|e| die(&format!("can't read {f}: {e}")));
        // Only code that parses is touched.
        let (_, errs) = parser::parse_all(&src, 0); if !errs.is_empty() { show_all(&[Module { name: String::new(), file: f.clone(), src, prog: Default::default(), uses: vec![] }], &errs); bad = true; continue; }
        let new = match format::format(&src) { Ok(n) if parser::parse(&n, 0).is_ok() => n, Ok(_) => { eprintln!("codi: internal error: formatting {f} would break it, so it was left alone"); bad = true; continue } Err(e) => { eprintln!("codi: internal error: {f} was left alone: {e}"); bad = true; continue } };
        if new == src { continue; }
        changed += 1; println!("{} {f}", if check { "would change" } else { "tidied" });
        if check { continue; }
        // A link keeps pointing at its file.
        let real = std::fs::canonicalize(f).unwrap_or_else(|_| PathBuf::from(f)); let f = &real.display().to_string();
        // Written beside the original and then swapped in, so a crash never leaves half a file.
        let tmp = format!("{f}.codi-tmp"); let keep = std::fs::metadata(f).map(|m| m.permissions());
        let r = std::fs::write(&tmp, &new).and_then(|_| if let Ok(p) = keep { std::fs::set_permissions(&tmp, p) } else { Ok(()) }).and_then(|_| std::fs::rename(&tmp, f));
        if let Err(e) = r { let _ = std::fs::remove_file(&tmp); die(&format!("can't write {f}: {e}")); }
    }
    if bad || check && changed > 0 { exit(1) }
}

/// What the C compiler and the system can add against mistakes in the C code that nobody has found yet: a mark that shows when a text on
/// the stack was written past its end, checks in functions of the C library, and stack that is touched page by page, so that calls that
/// go too deep always hit the end of it, and never jump over into something else.
const HARDEN: &[&str] = &["-fstack-protector-strong", "-U_FORTIFY_SOURCE", "-D_FORTIFY_SOURCE=3", "-fstack-clash-protection"];
/// The program starts at another address each time, and what the system fills in at the start can't be changed after it.
const HARDEN_LINK: &[&str] = &["-Wl,-z,relro,-z,now,-z,noexecstack"];

/// Every program is compiled with `-ffp-contract=off`: otherwise `a * b + c` is rounded once where the processor can do that, or the
/// compiler can work it out ahead, and twice elsewhere, so a phone, a computer and a browser would give different numbers.
fn cc(src: &Path, dest: &Path, web: bool, hacl: Option<&Path>, check_memory: bool, out: &gen::Output) {
    let name = std::env::var("CODI_CC").unwrap_or_else(|_| if web { "clang".into() } else { "cc".into() });
    let mut c = Command::new(&name);
    c.args(["-std=gnu11", "-O2", "-w", "-fno-strict-aliasing", "-ffp-contract=off"]);
    if web { c.args(["--target=wasm32", "-ffreestanding", "-nostdlib", "-mbulk-memory", "-Wl,--no-entry", "-Wl,-z,stack-size=1048576", "-Wl,--stack-first"]); } else { c.args(HARDEN); if cfg!(target_os = "linux") { c.args(HARDEN_LINK).args(["-fPIE", "-pie"]); } }
    if check_memory { c.arg("-DCT_CHECK_MEMORY"); }
    if let Ok(f) = std::env::var("CODI_CFLAGS") { c.args(f.split_whitespace()); }
    if let Some(h) = hacl { c.arg("-I").arg(h).arg("-I").arg(h.join("include")).arg(h.join("Hacl_Hash_SHA2.c")); }
    let flags = std::env::var("CODI_CFLAGS").unwrap_or_default();
    if out.argon && !web { c.arg(argon("", src.parent().unwrap(), Path::new(&name), &flags.split_whitespace().collect::<Vec<_>>()).unwrap_or_else(|e| die(&e))); }
    if out.db && !web && own_sqlite() {
        let o = sqlite(src.parent().unwrap(), Path::new(&name), &flags.split_whitespace().collect::<Vec<_>>()).unwrap_or_else(|e| die(&e)); c.arg("-DCT_OWN_SQLITE").arg(o);
    }
    c.arg(src).arg("-o").arg(dest);
    if !web { c.arg("-lm"); if out.tasks || out.argon { c.arg("-pthread"); } }
    match built(&mut c) {
        Ok(o) if o.status.success() => {}
        Ok(o) => { eprintln!("{}", String::from_utf8_lossy(&o.stderr)); die("internal error: the generated C did not compile. This is a Codi bug, not yours.") }
        Err(e) => die(&format!("can't start the C compiler `{name}`: {e}")),
    }
}

/// Runs a C compiler. Clang stops at 256 brackets inside one another unless it is told more, and gcc does not know that option.
fn built(c: &mut Command) -> std::io::Result<std::process::Output> {
    let o = c.output()?; if !o.status.success() && String::from_utf8_lossy(&o.stderr).contains("-fbracket-depth") { return c.arg("-fbracket-depth=8192").output(); } Ok(o)
}
fn folder(p: &Path) -> Result<(), String> { std::fs::create_dir_all(p).map_err(|e| format!("can't make the folder {}: {e}", p.display())) }
fn put(p: &Path, text: &str) -> Result<(), String> { std::fs::write(p, text).map_err(|e| format!("can't write {}: {e}", p.display())) }
fn run(mut c: Command, what: &str) -> Result<(), String> {
    match built(&mut c) { Ok(o) if o.status.success() => Ok(()), Ok(o) => Err(format!("{}\n{what} failed", String::from_utf8_lossy(&o.stderr))), Err(e) => Err(format!("can't start `{}`: {e}", c.get_program().to_string_lossy())) }
}
/// The Kotlin file, if there is one.
fn put_kotlin(out: &gen::Output, to: &Path) -> Result<String, String> {
    let Some((name, text)) = &out.faces.kt else { return Ok(String::new()) }; let p = to.join(name); put(&p, text)?; Ok(format!(" and {}", p.display()))
}

/// Compiles Argon2. `name` is that of the library, or empty.
fn argon(name: &str, dir: &Path, cc: &Path, flags: &[&str]) -> Result<PathBuf, String> {
    let bad = |e: std::io::Error| format!("can't write the build file: {e}"); let at = dir.join("argon2"); for (f, text) in ARGON { let p = at.join(f); std::fs::create_dir_all(p.parent().unwrap()).and_then(|_| std::fs::write(&p, text)).map_err(bad)?; }
    let mut all = String::from("#define ARGON2_NO_THREADS\n"); if !name.is_empty() { for n in ARGON_NAMES { all += &format!("#define {n} {name}_argon_{n}\n"); } } for f in ["argon2.c", "core.c", "encoding.c", "ref.c", "blake2/blake2b.c"] { all += &format!("#include \"{f}\"\n"); }
    let (src, o) = (at.join("src/all.c"), dir.join("argon2.o")); std::fs::write(&src, all).map_err(bad)?;
    let mut c = Command::new(cc); c.args(["-std=gnu11", "-O3", "-w", "-fPIC", "-fvisibility=hidden"]).args(HARDEN).args(flags).arg("-I").arg(at.join("include")).arg("-c").arg(&src).arg("-o").arg(&o); run(c, "compiling Argon2")?; Ok(o)
}
/// Elsewhere than on Android, the SQLite of the system is used. The tests ask for the other one, to compare both.
/// Where Codi keeps what takes long to make.
fn cache() -> Option<PathBuf> { std::env::var_os("XDG_CACHE_HOME").map(PathBuf::from).filter(|p| p.is_absolute()).or_else(|| std::env::var_os("HOME").filter(|h| !h.is_empty()).map(|h| PathBuf::from(h).join(".cache"))).map(|p| p.join("codi")) }
fn own_sqlite() -> bool { std::env::var("CODI_SQLITE").is_ok_and(|v| v == "own") }

/// Compiles SQLite, which takes half a minute. So it is kept for next time, under a name that says exactly what it was made from.
fn sqlite(dir: &Path, cc: &Path, flags: &[&str]) -> Result<PathBuf, String> {
    let bad = |e: std::io::Error| format!("can't write the build file: {e}"); let of = Command::new(cc).args(flags).arg("-v").output().map_err(|e| format!("can't start `{}`: {e}", cc.display()))?;
    let args: Vec<&str> = ["-std=gnu11", "-O2", "-w", "-fPIC", "-fvisibility=hidden"].iter().chain(HARDEN).chain(SQLITE_FLAGS).copied().chain(flags.iter().copied()).collect();
    let id = package::sha256(format!("{}\n{}\n{}\n{}", package::sha256(SQLITE.as_bytes()), cc.display(), args.join("\n"), String::from_utf8_lossy(&of.stderr)).as_bytes());
    let keep = cache(); let kept = keep.as_ref().map(|k| k.join(format!("sqlite-{id}.o")));
    if let Some(k) = kept.as_ref().filter(|k| k.is_file()) { return Ok(k.clone()); }
    let (src, o) = (dir.join("sqlite3.c"), dir.join(format!("sqlite-{id}.o"))); std::fs::write(&src, SQLITE).map_err(bad)?; eprintln!("compiling SQLite for the first time; this takes a minute");
    let mut c = Command::new(cc); c.args(&args).arg("-c").arg(&src).arg("-o").arg(&o); run(c, "compiling SQLite")?;
    // Swapped in whole, so that two builds at once never see half of it. Without a place to keep it, it is only made again.
    if let (Some(d), Some(k)) = (&keep, &kept) { let part = d.join(format!("sqlite-{id}.{}", std::process::id())); if std::fs::create_dir_all(d).and_then(|_| std::fs::copy(&o, &part)).and_then(|_| std::fs::File::open(&part)?.sync_all()).and_then(|_| std::fs::rename(&part, k)).is_err() { let _ = std::fs::remove_file(&part); } }
    Ok(o)
}

/// Compiles a library to object files with a C compiler and its flags. Only exported functions can be seen from outside.
fn objects(name: &str, dir: &Path, out: &gen::Output, cc: &Path, flags: &[&str], check_memory: bool, own_sqlite: bool) -> Result<Vec<PathBuf>, String> {
    let bad = |e: std::io::Error| format!("can't write the build file: {e}");
    let compile = |src: &Path, obj: &Path, more: &[&Path]| { let mut c = Command::new(cc); c.args(["-std=gnu11", "-O2", "-w", "-fno-strict-aliasing", "-ffp-contract=off", "-fPIC", "-fvisibility=hidden"]).args(HARDEN).args(flags); if check_memory { c.arg("-DCT_CHECK_MEMORY"); } if out.db && own_sqlite { c.arg("-DCT_OWN_SQLITE"); } if out.argon { for n in ["argon2id_hash_encoded", "argon2id_verify"] { c.arg(format!("-D{n}={name}_argon_{n}")); } } for m in more { c.arg("-I").arg(m); } c.arg("-c").arg(src).arg("-o").arg(obj); run(c, "compiling the library") };
    let mut objs = vec![dir.join(format!("{name}.o"))]; let h = dir.join("hacl"); let inc = h.join("include");
    if out.sha {
        for (f, text) in HACL { let p = h.join(f); std::fs::create_dir_all(p.parent().unwrap()).and_then(|_| std::fs::write(&p, text)).map_err(bad)?; }
        // Each library has a copy under names of its own. HACL* leaves this file open for that.
        let mut names = String::new(); for b in ["224", "256", "384", "512"] { for f in ["malloc", "copy", "reset", "update", "digest", "free", "hash"] { names += &format!("#define Hacl_Hash_SHA2_{f}_{b} {name}_hacl_{f}_{b}\n"); } for f in ["init", "update_nblocks", "update_last", "finish"] { names += &format!("#define Hacl_Hash_SHA2_sha{b}_{f} {name}_hacl_sha{b}_{f}\n"); } }
        std::fs::write(h.join("python_hacl_namespaces.h"), names).map_err(bad)?; let o = dir.join(format!("{name}_sha2.o")); compile(&h.join("Hacl_Hash_SHA2.c"), &o, &[&h, &inc])?; objs.push(o);
    }
    if out.argon { objs.push(argon(name, dir, cc, flags)?); }
    let own = out.db && own_sqlite; if own { objs.push(sqlite(dir, cc, flags)?); }
    let more: Vec<&Path> = if out.sha { vec![&h, &inc] } else { vec![] }; compile(&dir.join("program.c"), &objs[0], &more)?; Ok(objs)
}

/// Builds libNAME.so, libNAME.a and NAME.h, and NAME.kt if asked.
fn make_library(name: &str, dir: &Path, out: &gen::Output, to: &str, check_memory: bool) -> Result<(), String> {
    let to = Path::new(to); folder(to)?; let cc = std::env::var("CODI_CC").unwrap_or_else(|_| "cc".into()); let ar = std::env::var("CODI_AR").unwrap_or_else(|_| "ar".into()); let flags = std::env::var("CODI_CFLAGS").unwrap_or_default(); let flags: Vec<&str> = flags.split_whitespace().collect();
    let objs = objects(name, dir, out, Path::new(&cc), &flags, check_memory, own_sqlite())?; let (so, a, head) = (to.join(format!("lib{name}.so")), to.join(format!("lib{name}.a")), to.join(format!("{name}.h")));
    let mut c = Command::new(&cc); c.arg("-shared").args(&flags); if !cfg!(target_os = "macos") { c.arg(format!("-Wl,-soname,lib{name}.so")).args(HARDEN_LINK); } c.args(&objs).arg("-o").arg(&so).args(["-lm", "-pthread"]); run(c, "linking the library")?;
    let _ = std::fs::remove_file(&a); let mut c = Command::new(&ar); c.arg("rcs").arg(&a).args(&objs); run(c, "packing the library")?;
    put(&head, &out.faces.c)?; let kt = put_kotlin(out, to)?; println!("built {}, {}{} {}{kt}", so.display(), a.display(), if kt.is_empty() { " and" } else { "," }, head.display()); Ok(())
}

/// The oldest Android that the library starts on: 7.0.
const ANDROID: u32 = 24;
/// Folder names that Android expects, with the compiler's name for each processor.
const ABIS: &[(&str, &str)] = &[("arm64-v8a", "aarch64-linux-android"), ("x86_64", "x86_64-linux-android")];

/// Finds clang in the Android NDK: where the usual variables say, or the newest one in the Android SDK.
fn ndk() -> Result<PathBuf, String> {
    let var = |n: &str| std::env::var_os(n).filter(|v| !v.is_empty()).map(PathBuf::from); let clang = |ndk: &Path| std::fs::read_dir(ndk.join("toolchains/llvm/prebuilt")).ok()?.flatten().map(|d| d.path().join("bin/clang")).find(|p| p.is_file());
    for n in ["ANDROID_NDK_HOME", "ANDROID_NDK_ROOT", "ANDROID_NDK"] { if let Some(p) = var(n) { return clang(&p).ok_or(format!("{n} is {}, but there is no NDK with clang in it", p.display())) } }
    let mut sdks: Vec<PathBuf> = ["ANDROID_HOME", "ANDROID_SDK_ROOT"].iter().filter_map(|n| var(n)).collect(); if let Some(h) = var("HOME") { sdks.push(h.join("Android/Sdk")); sdks.push(h.join("Library/Android/sdk")); }
    for s in sdks {
        let mut all: Vec<(Vec<u64>, PathBuf)> = std::fs::read_dir(s.join("ndk")).into_iter().flatten().flatten().map(|d| (d.file_name().to_string_lossy().split('.').map(|x| x.parse().unwrap_or(0)).collect(), d.path())).collect(); all.sort();
        if let Some(c) = all.iter().rev().find_map(|x| clang(&x.1)) { return Ok(c) }
    }
    Err("can't find the Android NDK, which holds the C compiler for Android\nhelp: install it with Android Studio's SDK Manager, or set ANDROID_NDK_HOME to its folder".into())
}

/// Builds jniLibs/ABI/libNAME.so for phones and the emulator, NAME.h, and NAME.kt if asked.
fn make_android_library(name: &str, dir: &Path, out: &gen::Output, to: &str, check_memory: bool) -> Result<(), String> {
    let cc = ndk()?; let to = Path::new(to); let mut made = vec![]; let more = std::env::var("CODI_CFLAGS").unwrap_or_default();
    for (abi, cpu) in ABIS {
        let at = to.join("jniLibs").join(abi); folder(&at)?; let so = at.join(format!("lib{name}.so")); let target = format!("--target={cpu}{ANDROID}"); let mut flags = vec![target.as_str()]; flags.extend(more.split_whitespace());
        let objs = objects(name, dir, out, &cc, &flags, check_memory, true)?;
        // Newer phones use memory pages of 16 KB, and refuse a library that is laid out for smaller ones.
        let mut c = Command::new(&cc); c.args(&flags).arg("-shared").arg(format!("-Wl,-soname,lib{name}.so")).args(["-Wl,-z,max-page-size=16384", "-Wl,--no-undefined", "-Wl,--exclude-libs,ALL", "-Wl,-s"]).args(HARDEN_LINK).args(&objs).arg("-o").arg(&so).args(["-lm", "-llog"]); run(c, "linking the library")?; made.push(so.display().to_string());
    }
    let head = to.join(format!("{name}.h")); put(&head, &out.faces.c)?; let kt = put_kotlin(out, to)?; println!("built {}{} {}{kt}", made.join(", "), if kt.is_empty() { " and" } else { "," }, head.display()); Ok(())
}

/// Builds NAME.wasm, NAME.mjs and NAME.d.mts, for browsers and Node.
fn make_web_library(name: &str, dir: &Path, out: &gen::Output, to: &str, check_memory: bool) -> Result<(), String> {
    let to = Path::new(to); folder(to)?;
    let cc = std::env::var("CODI_CC").unwrap_or_else(|_| "clang".into()); let file = |e: &str| to.join(format!("{name}.{e}")); let mut c = Command::new(&cc);
    // The stack comes first in memory, so one that grows too large hits the edge instead of the program's data.
    c.args(["-std=gnu11", "-O2", "-w", "-fno-strict-aliasing", "-ffp-contract=off", "--target=wasm32", "-ffreestanding", "-nostdlib", "-mbulk-memory", "-fvisibility=hidden", "-Wl,--no-entry", "-Wl,--export-dynamic", "-Wl,--export=__stack_pointer", "-Wl,-z,stack-size=1048576", "-Wl,--stack-first"]);
    if check_memory { c.arg("-DCT_CHECK_MEMORY"); } c.args(std::env::var("CODI_CFLAGS").unwrap_or_default().split_whitespace()).arg(dir.join("program.c")).arg("-o").arg(file("wasm"));
    match built(&mut c) { Ok(o) if o.status.success() => {} Ok(o) => return Err(format!("{}\ncompiling the library failed", String::from_utf8_lossy(&o.stderr))), Err(e) => return Err(format!("can't start `{cc}`: {e}")) }
    for (e, text) in [("mjs", &out.faces.js), ("d.mts", &out.faces.ts)] { put(&file(e), text)?; }
    println!("built {}, {} and {}", file("wasm").display(), file("mjs").display(), file("d.mts").display()); Ok(())
}

fn permissions(mods: &[Module], g: &gen::Gen) {
    let (file, prog) = (&mods[0].file, &mods[0].prog);
    // A program starts at `main`, and a library at each function it exports.
    let mut start: Vec<&ast::Func> = prog.funcs.iter().filter(|f| f.name == "main" && !f.is_test).collect(); let library = start.is_empty();
    if library { start = prog.funcs.iter().filter(|f| f.exported).collect(); if start.is_empty() { die("this file has no `main` and exports nothing, so it has no permissions of its own") } }
    println!("{file}{} is allowed to:", if library { ", as a library," } else { "" });
    let mut held: Vec<&str> = vec![]; for (u, _) in start.iter().flat_map(|f| &f.uses) { for p in gen::parts(u) { if !held.contains(&p) { held.push(p); } } }
    if held.is_empty() { println!("  nothing outside its own memory"); }
    for u in &held {
        println!("  {u:<11} {}", gen::EFFECTS.iter().find(|e| e.0 == *u).unwrap().1);
        // Shortest path from main to a built-in that needs this permission.
        let (mut queue, mut seen, mut found) = (start.iter().map(|f| vec![f.name.clone()]).collect::<std::collections::VecDeque<_>>(), std::collections::BTreeSet::new(), false);
        while let Some(p) = queue.pop_front() {
            let at = p.last().unwrap();
            if let Some(r) = g.reach.get(at).and_then(|r| r.iter().find(|r| r.0 == *u)) { // A standard function is named by the line that calls it, not by its insides.
                let (p, r) = match p.split_last() { Some((last, rest)) if r.1.starts_with("rt_") && !rest.is_empty() => { let line = g.calls.get(rest.last().unwrap()).and_then(|c| c.iter().find(|c| c.0 == *last)).map_or(0, |c| c.1); (rest.to_vec(), (String::new(), last.clone(), line)) } _ => (p, r.clone()) };
                let at = Pos { file: r.2 >> 20, line: r.2 & 0xfffff, col: 0 }; let from = if at.file == 0 { String::new() } else { format!("{}, ", mods[at.file].file) }; println!("           because {} -> {} ({from}line {})", p.join(" -> "), r.1, at.line); found = true; break; }
            if seen.insert(at.clone()) { for (n, _) in g.calls.get(at).into_iter().flatten() { let mut q = p.clone(); q.push(n.clone()); queue.push_back(q); } }
        }
        if !found { println!("           but nothing it does needs this"); }
    }
    let no: Vec<&str> = gen::EFFECTS.iter().map(|e| e.0).filter(|e| !held.contains(e)).collect();
    println!("It cannot use: {}", no.join(", "));
}
