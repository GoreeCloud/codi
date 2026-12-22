mod ast; mod gen; mod generics; mod lexer; mod parser;
use ast::Module;
use lexer::{Error, Pos};
use std::path::{Path, PathBuf};
use std::process::{exit, Command};
use std::time::Instant;

const HELP: &str = "Codi 0.0.3 (stage-0 bootstrap compiler)

  codi run <file>            compile and run
  codi check <file>          check types, errors and permissions
  codi test <file>           run the tests in a file
  codi permissions <file>    show what a program is allowed to do, and why
  codi run <file> --check-memory   also prove that all memory was released
  codi build <file> [-o out] [--target native|web] [--tests]
  codi emit-c <file>         show the generated C

Set CODI_CC to choose the C compiler (default: cc; web needs clang).";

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
            if path[0] == "std" { fail(mods, "there are no `std` modules to add yet".into(), Some("Option, Map, Set and list functions are always available".into())); }
            if let Some(k) = stack.iter().position(|s| *s == name) { fail(mods, format!("`{name}` leads back to itself: {}", stack[k..].iter().chain([&name]).cloned().collect::<Vec<_>>().join(" -> ")), Some("move what they share into a third module".into())); }
            if mods[i].uses.iter().any(|u| u.0 == short) { fail(mods, format!("`{short}` is already in use here"), None); }
            mods[i].uses.push((short, name.clone()));
            if mods.iter().any(|m| m.name == name) { continue; }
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
    let args: Vec<String> = std::env::args().skip(1).collect();
    let (Some(cmd), file) = (args.first(), args.get(1)) else { println!("{HELP}"); return };
    if matches!(cmd.as_str(), "help" | "--help" | "-h") { println!("{HELP}"); return; }
    if matches!(cmd.as_str(), "version" | "--version") { println!("codi 0.0.3 stage-0"); return; }
    if !["run", "check", "test", "permissions", "build", "emit-c"].contains(&cmd.as_str()) { die(&format!("unknown command `{cmd}`; try `codi help`")); }
    let Some(file) = file else { die(&format!("`codi {cmd}` needs a file")) };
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
            let own: Vec<&Module> = mods.iter().filter(|m| m.name != generics::PRELUDE).collect(); let files = if own.len() > 1 { format!("{} files, ", own.len()) } else { String::new() };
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
            cc(&c, &dest, web, args.iter().any(|a| a == "--check-memory"));
            if build {
                let _ = std::fs::remove_dir_all(&dir);
                if web { let js = dest.with_extension("mjs"); std::fs::write(&js, include_str!("../runtime/codi_web.mjs")).unwrap_or_else(|e| die(&e.to_string())); println!("built {} and {}", dest.display(), js.display()); } else { println!("built {}", dest.display()); }
            } else {
                let s = Command::new(&dest).status(); let _ = std::fs::remove_dir_all(&dir);
                match s { Ok(s) => { if testing { println!("{} test(s) run", out.tests); } match s.code() { Some(c) => exit(c), None => die("the program was stopped by the system (possibly too much recursion)") } } Err(e) => die(&e.to_string()) }
            }
        }
    }
}

fn cc(src: &Path, dest: &Path, web: bool, check_memory: bool) {
    let name = std::env::var("CODI_CC").unwrap_or_else(|_| if web { "clang".into() } else { "cc".into() });
    let mut c = Command::new(&name);
    c.args(["-std=gnu11", "-O2", "-w", "-fno-strict-aliasing"]);
    if web { c.args(["--target=wasm32", "-ffreestanding", "-nostdlib", "-mbulk-memory", "-Wl,--no-entry", "-Wl,-z,stack-size=1048576"]); }
    if check_memory { c.arg("-DCT_CHECK_MEMORY"); }
    if let Ok(f) = std::env::var("CODI_CFLAGS") { c.args(f.split_whitespace()); }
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
    if m.uses.is_empty() { println!("  nothing outside its own memory"); }
    for (u, _) in &m.uses {
        println!("  {u:<8} {}", gen::EFFECTS.iter().find(|e| e.0 == u).unwrap().1);
        // Shortest path from main to a built-in that needs this permission.
        let (mut queue, mut seen) = (std::collections::VecDeque::from([vec!["main".to_string()]]), std::collections::BTreeSet::new());
        while let Some(p) = queue.pop_front() {
            let at = p.last().unwrap();
            if let Some(r) = g.reach.get(at).and_then(|r| r.iter().find(|r| r.0 == *u)) { let at = Pos { file: r.2 >> 20, line: r.2 & 0xfffff, col: 0 }; let from = if at.file == 0 { String::new() } else { format!("{}, ", mods[at.file].file) }; println!("           because {} -> {} ({from}line {})", p.join(" -> "), r.1, at.line); break; }
            if seen.insert(at.clone()) { for (n, _) in g.calls.get(at).into_iter().flatten() { let mut q = p.clone(); q.push(n.clone()); queue.push_back(q); } }
        }
    }
    let no: Vec<&str> = gen::EFFECTS.iter().map(|e| e.0).filter(|e| !m.uses.iter().any(|u| u.0 == *e)).collect();
    println!("It cannot use: {}", no.join(", "));
}
