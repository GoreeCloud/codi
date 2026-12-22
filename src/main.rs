mod ast; mod format; mod gen; mod generics; mod lexer; mod parser;
use ast::Module;
use lexer::{Error, Pos};
use std::path::{Path, PathBuf};
use std::process::{exit, Command};
use std::time::Instant;

const HELP: &str = concat!("Codi ", env!("CARGO_PKG_VERSION"), " (stage-0 bootstrap compiler)

  codi run <file> [-- ...]   compile and run; what follows -- goes to the program
  codi check <file>          check types, errors and permissions
  codi test <file>           run the tests in a file
  codi format <files> [--check]   tidy the layout, or only report what would change
  codi permissions <file>    show what a program is allowed to do, and why
  codi run <file> --check-memory   also prove that all memory was released
  codi build <file> [-o out] [--target native|web] [--tests]
  codi emit-c <file>         show the generated C

Set CODI_CC to choose the C compiler (default: cc; web needs clang).");

/// Standard modules, brought in with `use`.
const STD: &[(&str, &str)] = &[("std.files", include_str!("../std/files.codi")), ("std.json", include_str!("../std/json.codi"))];
/// SHA-256 from HACL*, unmodified. See third_party/README.md.
macro_rules! hacl { ($($f:literal),*) => { &[$(($f, include_str!(concat!("../third_party/hacl/", $f)))),*] } }
const HACL: &[(&str, &str)] = hacl!("Hacl_Hash_SHA2.c", "Hacl_Hash_SHA2.h", "Hacl_Streaming_Types.h", "python_hacl_namespaces.h", "internal/Hacl_Hash_SHA2.h", "internal/Hacl_Streaming_Types.h",
    "include/krml/FStar_UInt128_Verified.h", "include/krml/lowstar_endianness.h", "include/krml/FStar_UInt_8_16_32_64.h", "include/krml/fstar_uint128_struct_endianness.h", "include/krml/internal/target.h", "include/krml/internal/types.h", "include/krml/internal/compat.h");

/// The main file, the modules it uses (each one once), and the prelude.
fn load(main: &str) -> Vec<Module> {
    let read = |mods: &mut Vec<Module>, name: String, file: String, src: String| -> usize {
        let i = mods.len(); let prog = parser::parse(&src, i);
        let m = Module { name, file, src, prog: Default::default(), uses: vec![] }; mods.push(m);
        match prog { Ok(p) => mods[i].prog = p, Err(e) => { show(mods, &e, "error"); exit(1) } } i
    };
    let mut mods = vec![];
    let src = std::fs::read_to_string(main).unwrap_or_else(|e| die(&format!("can't read {main}: {e}")));
    let root = Path::new(main).parent().map(Path::to_path_buf).unwrap_or_default();
    read(&mut mods, String::new(), main.into(), src);
    read(&mut mods, generics::PRELUDE.into(), "std/prelude.codi".into(), include_str!("../std/prelude.codi").into());
    // Depth first, so that a module that leads back to itself is reported with its path.
    fn visit(i: usize, root: &Path, mods: &mut Vec<Module>, stack: &mut Vec<String>, read: &dyn Fn(&mut Vec<Module>, String, String, String) -> usize) {
        for (path, pos) in mods[i].prog.uses.clone() {
            let fail = |mods: &Vec<Module>, msg: String, hint: Option<String>| -> ! { show(mods, &Error { pos, msg, hint }, "error"); exit(1) };
            let (name, short) = (path.join("."), path[path.len() - 1].clone());
            let std = STD.iter().find(|s| s.0 == name);
            if path[0] == "std" && std.is_none() { fail(mods, format!("there is no standard module `{name}`"), Some(format!("choose from: {}", STD.iter().map(|s| s.0).collect::<Vec<_>>().join(", ")))); }
            if let Some(k) = stack.iter().position(|s| *s == name) { fail(mods, format!("`{name}` leads back to itself: {}", stack[k..].iter().chain([&name]).cloned().collect::<Vec<_>>().join(" -> ")), Some("move what they share into a third module".into())); }
            if mods[i].uses.iter().any(|u| u.0 == short) { fail(mods, format!("`{short}` is already in use here"), None); }
            mods[i].uses.push((short, name.clone()));
            if mods.iter().any(|m| m.name == name) { continue; }
            if let Some((_, text)) = std { let k = read(mods, name.clone(), format!("{}.codi", path.join("/")), text.to_string()); stack.push(name); visit(k, root, mods, stack, read); stack.pop(); continue; }
            let file = root.join(path.join("/")).with_extension("codi");
            let src = match std::fs::read_to_string(&file) { Ok(s) => s, Err(e) => fail(mods, format!("can't open the module `{name}`: {e}"), Some(format!("it should be at {}", file.display()))) };
            let k = read(mods, name.clone(), file.display().to_string(), src);
            stack.push(name); visit(k, root, mods, stack, read); stack.pop();
        }
    }
    visit(0, &root, &mut mods, &mut vec![], &read);
    mods
}
fn show(mods: &[Module], e: &Error, kind: &str) {
    let (file, src) = (&mods[e.pos.file].file, &mods[e.pos.file].src);
    let (l, c) = (e.pos.line, e.pos.col);
    eprintln!("{kind}: {}\n  --> {file}:{l}:{c}", e.msg);
    if let Some(t) = src.lines().nth(l.wrapping_sub(1)) { let pad: String = t.chars().take(c - 1).map(|x| if x == '\t' { '\t' } else { ' ' }).collect(); eprintln!("{l:4} | {t}\n     | {pad}^"); }
    if let Some(h) = &e.hint { eprintln!("     = help: {h}"); }
    eprintln!();
}
fn die(m: &str) -> ! { eprintln!("codi: {m}"); exit(2) }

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
    if !["run", "check", "test", "permissions", "build", "emit-c", "format"].contains(&cmd.as_str()) { die(&format!("unknown command `{cmd}`; try `codi help`")); }
    let Some(file) = file else { die(&format!("`codi {cmd}` needs a file")) };
    if cmd == "format" { tidy(&args[1..]); return; }
    let start = Instant::now();
    let mods = load(file);
    let prog = &mods[0].prog;
    let testing = cmd == "test" || args.iter().any(|a| a == "--tests");
    // `check` accepts files without `main`, such as libraries and test files.
    let no_main = !prog.funcs.iter().any(|f| f.name == "main" && !f.is_test);
    let out = gen::compile(&mods, testing || cmd == "check" && no_main).unwrap_or_else(|es| { for e in &es { show(&mods, e, "error"); } eprintln!("{} error(s)", es.len()); exit(1) });
    let front = start.elapsed();
    for w in &out.gen.warnings { show(&mods, w, "warning"); }
    match cmd.as_str() {
        "check" => {
            let own: Vec<&Module> = mods.iter().filter(|m| !m.name.starts_with("std.")).collect(); let files = if own.len() > 1 { format!("{} files, ", own.len()) } else { String::new() };
            println!("ok: {files}{} functions, {} lines, checked in {:.2} ms", own.iter().map(|m| m.prog.funcs.len()).sum::<usize>(), own.iter().map(|m| m.src.lines().count()).sum::<usize>(), front.as_secs_f64() * 1e3)
        }
        "emit-c" => print!("{}", out.c),
        "permissions" => permissions(&mods, &out.gen),
        _ => {
            let opt = |n: &str| args.iter().position(|a| a == n).and_then(|i| args.get(i + 1));
            let web = match opt("--target").map(String::as_str) { None | Some("native") => false, Some("web") => true, Some(t) => die(&format!("unknown target `{t}`; use native or web")) };
            let build = cmd == "build";
            let stem = Path::new(file).file_stem().unwrap().to_string_lossy().to_string();
            let dir = std::env::temp_dir().join(format!("codi-{}", std::process::id()));
            std::fs::create_dir_all(&dir).unwrap_or_else(|e| die(&format!("can't make a build folder: {e}")));
            let dest = if build { opt("-o").map(PathBuf::from).unwrap_or_else(|| PathBuf::from(if web { format!("{stem}.wasm") } else { stem })) } else { dir.join("program") };
            let c = dir.join("program.c");
            std::fs::write(&c, &out.c).unwrap_or_else(|e| die(&format!("can't write the build file: {e}")));
            let hacl = if out.sha && !web { let h = dir.join("hacl"); for (f, text) in HACL { let p = h.join(f); std::fs::create_dir_all(p.parent().unwrap()).and_then(|_| std::fs::write(&p, text)).unwrap_or_else(|e| die(&format!("can't write the build file: {e}"))); } Some(h) } else { None };
            cc(&c, &dest, web, hacl.as_deref(), args.iter().any(|a| a == "--check-memory"));
            if build {
                let _ = std::fs::remove_dir_all(&dir);
                if web { let js = dest.with_extension("mjs"); std::fs::write(&js, include_str!("../runtime/codi_web.mjs")).unwrap_or_else(|e| die(&e.to_string())); println!("built {} and {}", dest.display(), js.display()); } else { println!("built {}", dest.display()); }
            } else {
                let s = Command::new(&dest).args(&pass).status(); let _ = std::fs::remove_dir_all(&dir);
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
        if let Err(e) = parser::parse(&src, 0) { show(&[Module { name: String::new(), file: f.clone(), src, prog: Default::default(), uses: vec![] }], &e, "error"); bad = true; continue; }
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

fn cc(src: &Path, dest: &Path, web: bool, hacl: Option<&Path>, check_memory: bool) {
    let name = std::env::var("CODI_CC").unwrap_or_else(|_| if web { "clang".into() } else { "cc".into() });
    let mut c = Command::new(&name);
    c.args(["-std=gnu11", "-O2", "-w", "-fno-strict-aliasing"]);
    if web { c.args(["--target=wasm32", "-ffreestanding", "-nostdlib", "-mbulk-memory", "-Wl,--no-entry", "-Wl,-z,stack-size=1048576"]); }
    if check_memory { c.arg("-DCT_CHECK_MEMORY"); }
    if let Ok(f) = std::env::var("CODI_CFLAGS") { c.args(f.split_whitespace()); }
    if let Some(h) = hacl { c.arg("-I").arg(h).arg("-I").arg(h.join("include")).arg(h.join("Hacl_Hash_SHA2.c")); }
    c.arg(src).arg("-o").arg(dest);
    if !web { c.arg("-lm"); }
    match c.output() {
        Ok(o) if o.status.success() => {}
        Ok(o) => { eprintln!("{}", String::from_utf8_lossy(&o.stderr)); die("internal error: the generated C did not compile. This is a Codi bug, not yours.") }
        Err(e) => die(&format!("can't start the C compiler `{name}`: {e}")),
    }
}

fn permissions(mods: &[Module], g: &gen::Gen) {
    let (file, prog) = (&mods[0].file, &mods[0].prog);
    let Some(m) = prog.funcs.iter().find(|f| f.name == "main" && !f.is_test) else { die("this file has no `main`, so it has no permissions of its own") };
    println!("{file} is allowed to:");
    let mut held: Vec<&str> = vec![]; for (u, _) in &m.uses { for p in gen::parts(u) { if !held.contains(&p) { held.push(p); } } }
    if held.is_empty() { println!("  nothing outside its own memory"); }
    for u in &held {
        println!("  {u:<8} {}", gen::EFFECTS.iter().find(|e| e.0 == *u).unwrap().1);
        // Shortest path from main to a built-in that needs this permission.
        let (mut queue, mut seen, mut found) = (std::collections::VecDeque::from([vec!["main".to_string()]]), std::collections::BTreeSet::new(), false);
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
