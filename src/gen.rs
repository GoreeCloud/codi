//! Type, permission and exhaustiveness checks plus C generation, in one pass per function.
//!
//! Ownership: a generated value is either *borrowed* (it names storage that outlives its use) or *owned*
//! (the receiver must release it). Text, lists and boxed enum values are counted. `own` turns a value into
//! an owned one; owned values that are only looked at go into a temporary that releases itself. Lists copy
//! their storage on the first change after sharing, so `let b = a` is cheap and still independent.
//!
//! A function value is a C function and a counted block with copies of the outside values it uses. It can't change
//! them, so it can never come to hold itself, and counting still misses nothing.
use crate::ast::*;
use crate::generics::*;
use crate::lexer::*;
use std::collections::{BTreeMap, BTreeSet, HashMap};
use std::fmt::Write;

/// System functions that only the standard modules may call: name, parameters, result, permission.
/// The C code is in `runtime/codi_sys.h`.
fn system(n: &str) -> Option<(&'static str, Vec<Type>, Type, &'static str)> {
    use Type::*;
    let l = |t: Type| List(Box::new(t)); let f = |t: Type| Fallible(Box::new(t));
    Some(match n {
        "rt_args" => ("rt_args", vec![], l(Text), "env"), "rt_env" => ("rt_env", vec![Text], l(Text), "env"),
        "rt_read_line" => ("rt_read_line", vec![], l(Text), "io"), "rt_read_input" => ("rt_read_input", vec![], f(Text), "io"),
        "rt_info" => ("rt_info", vec![Text, Bool], f(l(Int)), "fs.read"), "rt_list" => ("rt_list", vec![Text], f(l(Text)), "fs.read"),
        "rt_cell_seen" => ("rt_cell_seen", vec![Int], f(Int), ""), "rt_cell_end" => ("rt_cell_end", vec![Int], Bool, ""),
        "rt_sha256" => ("rt_sha256", vec![Text, Int], f(l(Text)), "fs.read"), "rt_bytes" => ("rt_bytes", vec![l(Int)], Text, ""), "rt_unhex" => ("rt_unhex", vec![Text, Int], l(Text), ""),
        "rt_char" => ("rt_char", vec![Text, Int], Int, ""), "rt_unix" => ("rt_unix", vec![], Int, "clock"), "rt_time" => ("rt_time", vec![], Int, "clock"), "rt_digest" => ("rt_digest", vec![Text], Text, ""),
        "rt_there" => ("rt_there", vec![Text], f(Bool), "fs.read"), "rt_load" => ("rt_load", vec![Text, Bool, Int], f(l(Text)), "fs.read"), "rt_replace" => ("rt_replace", vec![Text, Text], f(Nothing), "fs.write"), "rt_remove" => ("rt_remove", vec![Text], f(Bool), "fs.write"),
        "rt_folder" => ("rt_folder", vec![Text], f(Bool), "fs.write"), "rt_lock" => ("rt_lock", vec![Text], f(Int), "fs.write"), "rt_unlock" => ("rt_unlock", vec![Int], Bool, ""),
        "rt_limit" => ("rt_limit", vec![Int], Int, "clock"), "rt_unlimit" => ("rt_unlimit", vec![], Bool, "clock"), "rt_sleep" => ("rt_sleep", vec![Int], f(Nothing), "clock"), "rt_wanted" => ("rt_wanted", vec![], Bool, ""),
        "rt_connect" => ("rt_connect", vec![Text, Int, Bool], f(Int), "net.connect"), "rt_outside" => ("rt_outside", vec![Text], Bool, ""), "rt_listen" => ("rt_listen", vec![Text, Int], f(Int), "net.listen"),
        "rt_packets_to" => ("rt_packets_to", vec![Text, Int, Bool], f(Int), "net.connect"), "rt_packets_on" => ("rt_packets_on", vec![Text, Int], f(Int), "net.listen"), "rt_packet_read" => ("rt_packet_read", vec![Int, Int, Bool], f(l(Text)), ""),
        "rt_packet_send" => ("rt_packet_send", vec![Int, Text, Text], f(Nothing), ""), "rt_nearby" => ("rt_nearby", vec![Int, Text, Int, Int, Int, l(Text)], f(l(Text)), "net.connect"),
        "rt_accept" => ("rt_accept", vec![Int, Bool], f(Int), "net.listen"),
        "rt_watch" => ("rt_watch", vec![Bool], Bool, "net.listen"), "rt_port" => ("rt_port", vec![Int], Int, ""), "rt_stopping" => ("rt_stopping", vec![], Bool, ""), "rt_next" => ("rt_next", vec![Int], Bool, ""), "rt_address" => ("rt_address", vec![Int], Text, ""), "rt_close" => ("rt_close", vec![Int, Bool], Bool, ""),
        "rt_read" => ("rt_read", vec![Int, Int], f(Text), ""), "rt_line" => ("rt_line", vec![Int, Int, Bool], f(l(Text)), ""), "rt_send" => ("rt_send", vec![Int, Text], f(Nothing), ""), "rt_finish" => ("rt_finish", vec![Int], f(Nothing), ""),
        "rt_protect" => ("rt_protect", vec![Int, Text, Int, l(Text)], f(Nothing), "net.connect"), "rt_certify" => ("rt_certify", vec![Int, Text, Type::Secret(Box::new(Text))], f(Nothing), "net.listen"), "rt_greet" => ("rt_greet", vec![Int, Int], f(Nothing), ""),
        "rt_message" => ("rt_message", vec![Int, Int], f(Text), ""), "rt_scram" => ("rt_scram", vec![Type::Secret(Box::new(Text)), Text, Int, Text], f(l(Text)), ""), "rt_nonce" => ("rt_nonce", vec![Int], f(Text), ""), "rt_pack" => ("rt_pack", vec![Int, Int], Text, ""),
        // Whoever opened a database may go on using it, so making another connection to it needs nothing more.
        "rt_dial" => ("rt_connect", vec![Text, Int, Bool], f(Int), ""), "rt_dial_safe" => ("rt_protect", vec![Int, Text, Int, l(Text)], f(Nothing), ""), "rt_dial_limit" => ("rt_limit", vec![Int], Int, ""), "rt_dial_done" => ("rt_unlimit", vec![], Bool, ""), "rt_dial_pause" => ("rt_sleep", vec![Int], f(Nothing), ""),
        "rt_stock_new" => ("rt_stock_new", vec![Int], f(Int), ""), "rt_stock_take" => ("rt_stock_take", vec![Int, Int], f(Int), ""), "rt_stock_idle" => ("rt_stock_idle", vec![Int], Int, ""), "rt_stock_end" => ("rt_stock_end", vec![Int], Bool, ""),
        "rt_place_line" => ("rt_place_line", vec![Int], Int, ""), "rt_place_keep" => ("rt_place_keep", vec![Int, Int], Bool, ""), "rt_place_give" => ("rt_place_give", vec![Int, Bool], Bool, ""), "rt_place_begin" => ("rt_place_begin", vec![Int], Int, ""),
        "rt_place_clear" => ("rt_place_clear", vec![Int], Int, ""), "rt_place_next" => ("rt_place_next", vec![], Int, ""), "rt_place_mark" => ("rt_place_mark", vec![Int, Int], Int, ""), "rt_place_enter" => ("rt_place_enter", vec![Int, Int, Int], f(Nothing), ""), "rt_place_leave" => ("rt_place_leave", vec![Int, Bool], Bool, ""),
        "rt_random" => ("rt_random", vec![Int], Text, "random"), "rt_secret_len" => ("rt_secret_len", vec![Type::Secret(Box::new(Text))], Int, ""), "rt_password_hash" => ("rt_password_hash", vec![Type::Secret(Box::new(Text)), Text, Int, Int], f(Text), ""), "rt_password_check" => ("rt_password_check", vec![Type::Secret(Box::new(Text)), Text], f(Bool), ""),
        "rt_key_new" => ("rt_key_new", vec![Int], f(Type::Secret(Box::new(Text))), "random"), "rt_key_kind" => ("rt_key_kind", vec![Type::Secret(Box::new(Text))], f(Int), ""), "rt_key_public" => ("rt_key_public", vec![Type::Secret(Box::new(Text))], f(Text), ""), "rt_key_opens" => ("rt_key_opens", vec![Text], f(Int), ""),
        "rt_sign" => ("rt_sign", vec![Type::Secret(Box::new(Text)), Int, Text], f(Text), ""), "rt_signed" => ("rt_signed", vec![Text, Int, Text, Text], Bool, ""),
        "rt_seal_key" => ("rt_seal_key", vec![Type::Secret(Box::new(Text))], f(Int), ""), "rt_seal" => ("rt_seal", vec![Type::Secret(Box::new(Text)), Text, Text, Text], f(Text), ""), "rt_seal_secret" => ("rt_seal", vec![Type::Secret(Box::new(Text)), Text, Type::Secret(Box::new(Text)), Text], f(Text), ""),
        "rt_old_sha1" => ("rt_old_sha1", vec![Text], f(Text), ""), "rt_old_sha1_secret" => ("rt_old_sha1", vec![Type::Secret(Box::new(Text))], f(Type::Secret(Box::new(Text))), ""), "rt_old_aes" => ("rt_old_aes", vec![Type::Secret(Box::new(Text)), Text, Text, Bool], f(Text), ""),
        "rt_unseal" => ("rt_unseal", vec![Type::Secret(Box::new(Text)), Text, Text, Text], f(Text), ""), "rt_unseal_secret" => ("rt_unseal", vec![Type::Secret(Box::new(Text)), Text, Text, Text], f(Type::Secret(Box::new(Text))), ""),
        "rt_db_open" => ("rt_db_open", vec![Text], f(Int), "fs"), "rt_db_read" => ("rt_db_read", vec![Text], f(Int), "fs.read"), "rt_db_memory" => ("rt_db_memory", vec![], f(Int), ""), "rt_db_close" => ("rt_db_close", vec![Int], Bool, ""), "rt_db_copy" => ("rt_db_copy", vec![Int, Int, Int, Text], f(Nothing), "fs.write"),
        "rt_db_start" => ("rt_db_start", vec![Int, Int, Int, Text, Int], f(Int), ""), "rt_db_give" => ("rt_db_give", vec![Int, Int, Int, Int, Float, Text], f(Nothing), ""), "rt_db_step" => ("rt_db_step", vec![Int], f(Bool), ""),
        "rt_db_names" => ("rt_db_names", vec![Int], l(Text), ""), "rt_db_kind" => ("rt_db_kind", vec![Int, Int], Int, ""), "rt_db_int" => ("rt_db_int", vec![Int, Int], Int, ""), "rt_db_float" => ("rt_db_float", vec![Int, Int], Float, ""), "rt_db_text" => ("rt_db_text", vec![Int, Int], Text, ""),
        "rt_db_done" => ("rt_db_done", vec![Int, Bool], Int, ""), "rt_db_end" => ("rt_db_end", vec![Int], Bool, ""), "rt_db_script" => ("rt_db_script", vec![Int, Int, Int, Text], f(Nothing), ""),
        "rt_db_begin" => ("rt_db_begin", vec![Int, Int, Int], f(Int), ""), "rt_db_commit" => ("rt_db_commit", vec![Int, Int], f(Nothing), ""), "rt_db_undo" => ("rt_db_undo", vec![Int, Int], Bool, ""),
        "rt_local_connect" => ("rt_local_connect", vec![Text], f(Int), "local.connect"), "rt_local_listen" => ("rt_local_listen", vec![Text, Bool], f(Int), "local.listen"), "rt_local_accept" => ("rt_local_accept", vec![Int, Bool], f(Int), "local.listen"),
        "rt_local_watch" => ("rt_local_watch", vec![Bool], Bool, "local.listen"), "rt_local_user" => ("rt_local_user", vec![Int], Int, ""), "rt_local_me" => ("rt_local_me", vec![], Int, ""),
        "rt_kernel" => ("rt_kernel", vec![Int, Text, Int, Type::Secret(Box::new(Text))], f(l(Text)), "system.network"),
        _ => return None,
    })
}

/// What needs `runtime/codi_secure.h`.
const SECURE: &[&str] = &["rt_random", "rt_secret_len", "rt_password_hash", "rt_password_check", "rt_key_new", "rt_key_kind", "rt_key_public", "rt_key_opens", "rt_sign", "rt_signed", "rt_seal_key", "rt_seal", "rt_unseal", "rt_old_sha1", "rt_old_aes"];
/// What needs `runtime/codi_net.h`.
const NET: &[&str] = &["rt_connect", "rt_outside", "rt_listen", "rt_packets_to", "rt_packets_on", "rt_packet_read", "rt_packet_send", "rt_nearby", "rt_accept", "rt_watch", "rt_stopping", "rt_next", "rt_port", "rt_address", "rt_close", "rt_read", "rt_line", "rt_send", "rt_finish", "rt_protect", "rt_certify", "rt_greet", "rt_message", "rt_local_connect", "rt_local_listen", "rt_local_accept", "rt_local_watch", "rt_local_user", "rt_local_me"];

pub const EFFECTS: &[(&str, &str)] = &[("io", "print to the console"), ("fs.read", "read files"), ("fs.write", "write files"), ("clock", "read the time"), ("secrets", "open Secret values"),
    ("net.connect", "call other computers"), ("net.listen", "let other computers call it"), ("local.connect", "call other programs on this computer"), ("local.listen", "let other programs on this computer call it"), ("env", "read its arguments and environment"), ("random", "use random numbers"), ("process", "start other programs"), ("system.network", "change the network settings of this computer")];
/// Short names that stand for several permissions at once.
const GROUPS: &[(&str, &str)] = &[("fs", "read and write files"), ("net", "use the network"), ("local", "talk to other programs on this computer")];
/// The single permissions behind a name: `fs` gives `fs.read` and `fs.write`. Empty if there is no such name.
pub fn parts(u: &str) -> Vec<&'static str> { EFFECTS.iter().map(|e| e.0).filter(|e| *e == u || e.strip_prefix(u).map_or(false, |r| r.starts_with('.'))).collect() }

/// A question to a database. Where one is expected, text in quotes becomes one, and the values in it stay apart from it.
const QUERY: &str = "std.sql.Query";
/// The parts of text that is written out in one place, also when it is put together with `+`.
fn written(e: &Expr) -> Option<Vec<&Part>> {
    match &e.kind { Kind::Text(p) => Some(p.iter().collect()), Kind::Binary("+", a, b) => { let mut x = written(a)?; x.extend(written(b)?); Some(x) } _ => None }
}
/// What a place in a question to a database is inside of: `'`, `"`, a comment, or nothing.
fn inside(sql: &str, mut now: char) -> char {
    let c: Vec<char> = sql.chars().collect(); let mut i = 0;
    while i < c.len() {
        let (x, two) = (c[i], c.get(i + 1).copied().unwrap_or(' '));
        now = match now { ' ' => match (x, two) { ('-', '-') => { i += 1; '-' } ('/', '*') => { i += 1; '*' } ('\'' | '"' | '`', _) => x, ('[', _) => ']', _ => ' ' }, '-' => if x == '\n' { ' ' } else { '-' }, '*' => if (x, two) == ('*', '/') { i += 1; ' ' } else { '*' }, q => if x == q { ' ' } else { q } };
        i += 1;
    }
    now
}

/// `level`: how many functions without a name surround its declaration.
pub struct Var { pub c: String, pub ty: Type, pub mutable: bool, pub owned: bool, pub level: usize }
/// What working out a value may do besides giving it: nothing, stop the program, or more, such as print or change a variable.
/// C may work out the operands of an operation in any order. Two that may stop, and one that does more, are put in order first.
pub const PURE: u8 = 0; pub const STOPS: u8 = 1; pub const ACTS: u8 = 2;
/// A generated value. `place`: borrowed from existing storage (Some(true) = a local this function owns). None: owned.
pub struct V { pub code: String, pub ty: Type, pub place: Option<bool>, pub fx: u8 }
fn v(code: impl Into<String>, ty: Type) -> V { V { code: code.into(), ty, place: None, fx: PURE } }
/// A borrowed value with no storage of its own, such as text built into the program.
fn lit(code: impl Into<String>, ty: Type) -> V { V { code: code.into(), ty, place: Some(false), fx: PURE } }
/// An operand. `owned`: release after use. `take`: the result keeps it.
pub struct A { pub code: String, pub ty: Type, pub fx: u8, pub owned: bool, pub take: bool }
pub fn vfx(code: impl Into<String>, ty: Type) -> V { V { code: code.into(), ty, place: None, fx: ACTS } }

#[derive(Default)]
pub struct Gen {
    /// Values that are made already and wait for their place in the code.
    pub ready: Vec<Option<V>>,
    // Names: the current module, what each module may call others, and what is not shared.
    pub cur: String, pub aliases: HashMap<String, HashMap<String, String>>, pub private: BTreeSet<String>, pub hidden: BTreeSet<(String, String)>,
    // Types: definitions as written, then every struct and enum with its type arguments filled in.
    pub defs: HashMap<String, TypeInfo>, pub insts: HashMap<String, (String, Vec<Type>)>, pub structs: HashMap<String, Vec<(String, Type)>>, pub enums: HashMap<String, Vec<(String, Vec<Type>)>>,
    /// Structs that are new and still have to be followed to their end, and those that have one.
    pub fresh: Vec<String>, pub sound: BTreeSet<String>,
    pub tparams: HashMap<String, Type>, pub pcons: HashMap<String, Vec<String>>, pub depth: usize,
    // Interfaces, the functions they ask for, what each type promises, and the functions that keep those promises.
    pub interfaces: BTreeMap<String, Interface>, pub asked: HashMap<String, Sig>, pub promises: HashMap<String, Vec<String>>, pub promised: BTreeSet<String>,
    /// What `x.name()` means in generic code where the type of `x` is open: a plain function, or (None) the type's own.
    /// Decided once, when the code is checked, so filling in real types can't change it.
    picked: HashMap<(usize, usize, usize), Option<String>>,
    pub consts: HashMap<String, (Type, String)>, pub funcs: HashMap<String, Sig>,
    // What to write out: types, == and hash functions, and generic functions with real types.
    pub types: BTreeSet<Type>, pub ops: BTreeSet<(Type, bool)>, pub sys: BTreeSet<&'static str>, pub made: BTreeSet<String>, pub queue: Vec<Inst>, pub steps: usize,
    /// Functions without a name: declarations and code. While one is generated, the outside values it uses.
    pub lambdas: Vec<(String, String)>, held_by: Vec<Vec<(String, Type)>>,
    // The function being generated.
    scopes: Vec<HashMap<String, Var>>, n: usize, pub may_try: bool, /** Where a function without a known result returns without a value. */ bare: Option<Pos>, /** This is code for a `T` that stands for nothing, so there `T` has no value. */ empty: bool, pub finding: usize, pub found: HashMap<String, Type>, ret: Option<Type>, uses: Vec<String>, held: Vec<&'static str>, seen_uses: BTreeSet<&'static str>, loops: usize, frozen: Vec<String>, pub changed: Vec<String>, pub shared: BTreeSet<String>, indexed: BTreeSet<String>, pub fname: String,
    pub calls: BTreeMap<String, Vec<(String, usize)>>, pub reach: BTreeMap<String, Vec<(String, String, usize)>>,
    pub warnings: Vec<Error>,
    // Mistakes. The check goes on after each one, and what only follows from it is not reported.
    /** All that were found. */ pub errs: Vec<Error>, /** This function has one. */ dirty: bool, /** Some function had one. */ pub failed: bool,
    /// Names whose declaration has a mistake, and the full names of types that could not be put together.
    pub broken: BTreeSet<String>, pub ruined: BTreeSet<String>, /** This function asks for a permission that does not exist, so another one may seem to be missing. */ unsure: bool,
}
pub struct Output { pub c: String, /** What other languages see of a library. */ pub faces: crate::library::Faces, pub gen: Gen, pub tests: usize, pub sha: bool, /** It uses `std.sqlite`. */ pub db: bool, /** It hashes passwords. */ pub argon: bool, /** It runs several tasks, so it needs threads. */ pub tasks: bool }

pub fn cstr(s: &str) -> String {
    let mut o = String::from("\"");
    for b in s.bytes() { match b { b'"' => o.push_str("\\\""), b'\\' => o.push_str("\\\\"), b'?' => o.push_str("\\?"), 32..=126 => o.push(b as char), _ => { let _ = write!(o, "\\{b:03o}"); } } }
    o.push('"'); o
}
pub fn mangle(t: &Type) -> String {
    match t { Type::Int => "I".into(), Type::Float => "D".into(), Type::Bool => "B".into(), Type::Text => "T".into(), Type::Nothing | Type::Never => "N".into(),
        Type::List(t) => format!("L{}", mangle(t)), Type::Secret(t) => mangle(t), Type::Fallible(t) => format!("F{}", mangle(t)), Type::Func(a, r) => format!("C{}{}{}", a.len(), a.iter().map(mangle).collect::<String>(), mangle(r)), Type::User(n) | Type::Param(n) | Type::App(n, _) => format!("U{}_", cid(n)) }
}
pub fn ctype(t: &Type) -> String {
    match t { Type::Int => "int64_t".into(), Type::Float => "double".into(), Type::Bool => "bool".into(), Type::Text => "ct_text".into(), Type::Nothing | Type::Never => "ct_unit".into(),
        Type::Secret(t) => ctype(t), _ => format!("ty_{}", mangle(t)) }
}
pub fn int_lit(i: i64) -> String { if i == i64::MIN { "INT64_MIN".into() } else { format!("INT64_C({i})").replace("INT64_C(-", "(-INT64_C(") + if i < 0 { ")" } else { "" } } }

/// A number, or true or false, as C writes it.
fn number(k: &Kind) -> String { match k { Kind::Int(i) => int_lit(*i), Kind::Float(f) => format!("({f:?})"), Kind::Bool(b) => b.to_string(), _ => unreachable!() } }

/// `given`: mistakes that were found while the files were read. `broken`: names of modules that could not be.
pub fn compile(mods: &[Module], tests: bool, library: Option<&crate::library::Lib>, given: Vec<Error>, broken: Vec<String>) -> Result<Output, Vec<Error>> {
    let mut g = Gen { errs: given, ..Gen::default() }; g.broken = broken.into_iter().chain(mods.iter().flat_map(|m| m.prog.broken.iter().cloned())).collect();
    g.declare(mods);
    let p = &mods[0].prog;
    let (mut protos, mut bodies, mut test_calls, mut ntests) = (String::new(), String::new(), String::new(), 0);
    let mut find: HashMap<String, (&Func, &str)> = HashMap::new();
    let mut add = |(proto, body): (String, String)| { let _ = writeln!(protos, "static {proto};"); let _ = writeln!(bodies, "static {proto} {{\n{body}}}\n"); };
    for (i, m) in mods.iter().enumerate() {
        for f in &m.prog.funcs {
            if f.is_test && i > 0 { continue; } // `codi test` runs the tests of the file it is given
            let full = qual(&m.name, &f.name);
            if !f.is_test { find.insert(full.clone(), (f, &m.name)); }
            let cname = if f.is_test { ntests += 1; format!("test_{ntests}") } else { format!("fn_{}", cid(&full)) };
            if f.is_test { let _ = writeln!(test_calls, "  failed += ct_test({}, {cname}());", cstr(&f.name)); }
            // A generic function is checked here with its types open; code is made later, for the types in use.
            let keys = if f.is_test { vec![] } else { match g.funcs.get(&full) { Some(s) => s.keys.clone(), None if f.generics.is_empty() => vec![], None => continue } };
            let saved = if keys.is_empty() { None } else { Some((g.types.clone(), g.ops.clone(), g.sys.clone(), g.made.clone(), g.queue.len(), g.lambdas.len())) };
            match g.func(f, &cname, &m.name, keys.iter().map(|k| Type::Param(k.clone())).collect()) { Ok(x) => if keys.is_empty() { add(x) }, Err(e) => g.report(e) }
            if let Some((t, o, s, m, q, l)) = saved { g.types = t; g.ops = o; g.sys = s; g.made = m; g.queue.truncate(q); g.lambdas.truncate(l); }
        }
    }
    let mut at = 0; let warned = g.warnings.len();
    while !g.failed && g.errs.is_empty() && at < g.queue.len() {
        let i = &g.queue[at]; let ((f, m), args, name) = (find[&i.full], i.args.clone(), cid(&i.name)); g.steps = i.steps; at += 1;
        match g.func(f, &format!("fn_{name}"), m, args) { Ok(x) => add(x), Err(e) => g.report(e) }
    }
    g.warnings.truncate(warned);
    for (head, body) in &g.lambdas { protos.push_str(head); bodies.push_str(body); }
    if g.failed || !g.errs.is_empty() {
        let mut errs = std::mem::take(&mut g.errs); errs.sort_by_key(|e| (e.pos.file, e.pos.line, e.pos.col));
        if errs.is_empty() { errs.push(Error { pos: Pos { file: 0, line: 1, col: 1 }, msg: "internal error: there is a mistake in this program, but the compiler can't say where".into(), hint: Some("this is a Codi bug; please report it with the program".into()) }); }
        return Err(errs);
    }
    let (exports, faces) = crate::library::write(&mut g, &mods[0], library).map_err(|e| vec![e])?;
    let entry = if library.is_some() { exports } else if tests {
        format!("static int ct_test(const char *name, ty_FN r) {{\n  int64_t n = 0; while (name[n]) n++;\n  ct_text parts[4] = {{ r.e ? CT_T(\"FAIL  \") : CT_T(\"ok    \"), {{ name, n, 0 }}, r.e ? CT_T(\"\\n        \") : CT_T(\"\"), r.e ? *r.e : CT_T(\"\") }};\n  CT_CLEAN(drop_T) ct_text t = ct_cat(4, parts); ct_print(t); if (!r.e) return 0; CT_CLEAN(drop_T) ct_text e = ct_take_error(r.e); return 1;\n}}\n#ifdef __wasm__\n__attribute__((export_name(\"codi_main\")))\n#endif\nint main(int argc, char **argv) {{\n#ifndef __wasm__\n  ct_argc = argc; ct_argv = argv;\n#endif\n  int failed = 0;\n{test_calls}  ct_memory_report(); ct_host_exit(failed ? 1 : 0);\n}}\n")
    } else {
        let Some(m) = p.funcs.iter().find(|f| f.name == "main" && !f.is_test) else { return Err(vec![Error { pos: Pos { file: 0, line: 1, col: 1 }, msg: "this program has no `main` function".into(), hint: Some("add `fn main() uses io { ... }`".into()) }]) };
        let fall = |t: Type| Type::Fallible(Box::new(t));
        if !m.params.is_empty() || !m.generics.is_empty() || ![Type::Nothing, Type::Int, fall(Type::Nothing), fall(Type::Int)].contains(&m.ret) { return Err(vec![Error { pos: m.pos, msg: "`main` takes no parameters, and returns nothing, `Int`, `!` or `Int!`".into(), hint: Some("the Int is the exit code; read arguments with `args()`".into()) }]); }
        let code = matches!(&m.ret, Type::Int) || m.ret == fall(Type::Int);
        let run = match &m.ret { Type::Nothing => "  fn_main();\n".to_string(), Type::Int => "  code = fn_main();\n".into(),
            r => format!("  {} r = fn_main();\n  if (r.e) {{ ct_text p[3] = {{ CT_T(\"codi: error: \"), *r.e, CT_T(\"\\n\") }}; ct_text t = ct_cat(3, p); ct_host_write(2, t.p, t.len); ct_host_exit(1); }}\n{}", ctype(r), if code { "  code = r.v;\n" } else { "" }) };
        format!("static int ct_run(void) {{\n  int64_t code = 0;\n{run}  ct_memory_report(); return (int)(code & 255);\n}}\n#ifdef __wasm__\n__attribute__((export_name(\"codi_main\"))) int ct_entry(void) {{ return ct_run(); }}\n#else\nint main(int argc, char **argv) {{ ct_argc = argc; ct_argv = argv; ct_host_exit(ct_run()); }}\n#endif\n")
    };
    g.types.insert(Type::Fallible(Box::new(Type::Nothing)));
    let net = g.sys.iter().any(|s| NET.contains(s)); let db = g.sys.iter().any(|s| s.starts_with("rt_db_")); let stock = g.sys.iter().any(|s| s.starts_with("rt_stock_")); let share = g.sys.contains("rt_cell"); let lock = g.sys.contains("rt_lock"); let tasks = net || db || share || lock || g.sys.iter().any(|s| ["rt_tasks", "rt_limit", "rt_sleep", "rt_wanted"].contains(s));
    let sys = if g.sys.is_empty() { String::new() } else { g.sys.iter().filter(|s| !["rt_limit", "rt_unlimit", "rt_wanted"].contains(s)).map(|s| format!("#define CT_USE_{s}\n")).collect::<String>() + include_str!("../runtime/codi_sys.h") + &if net { include_str!("../runtime/codi_net.h").replace("#include \"codi_java.h\"\n", include_str!("../runtime/codi_java.h")) + if g.sys.iter().any(|s| s.starts_with("rt_local_")) { include_str!("../runtime/codi_local.h") } else { "" } } else { String::new() } + if share { include_str!("../runtime/codi_share.h") } else { "" } + if stock { include_str!("../runtime/codi_stock.h") } else { "" } + if db { include_str!("../runtime/codi_db.h") } else { "" } + if g.sys.iter().any(|s| SECURE.contains(s)) { include_str!("../runtime/codi_secure.h") } else { "" } + if g.sys.contains("rt_kernel") { include_str!("../runtime/codi_kernel.h") } else { "" } };
    let types = match g.emit_types() { Ok(t) => t, Err(e) => return Err(vec![e]) };
    let files: Vec<String> = mods.iter().map(|m| cstr(&m.file)).collect();
    Ok(Output { faces, c: format!("{}{}#define CT_FILES {}\n{}\n{}{types}\n{sys}\n{protos}\n{bodies}\n{entry}", library.map_or(String::new(), |l| format!("#define CT_LIBRARY \"{}\"\n", l.name)), if tasks { format!("#define CT_TASKS\n{}{}{}{}", if net { "#define CT_NET\n" } else { "" }, if db || stock || share || lock { "#define CT_HANDS\n" } else { "" }, if g.sys.contains("rt_alone") { "#ifndef __wasm__\n#define CT_POOLS\n#endif\n" } else { "" }, ["rt_limit", "rt_unlimit", "rt_wanted"].iter().filter(|s| g.sys.contains(**s)).map(|s| format!("#define CT_USE_{s}\n")).collect::<String>()) } else { String::new() }, files.join(", "), include_str!("../runtime/codi_rt.h"), if tasks { include_str!("../runtime/codi_tasks.h") } else { "" }), tasks, sha: g.sys.contains("rt_sha256") || g.sys.contains("rt_digest"), db, argon: g.sys.contains("rt_password_hash") || g.sys.contains("rt_password_check"), gen: g, tests: ntests })
}

/// After so many operators in a row, what there is so far goes into a variable. Compilers for C allow only so many brackets.
const IN_A_ROW: usize = 64;

pub const BUILTINS: &[&str] = &["print", "print_error", "clock_ms", "read_file", "write_file", "sqrt", "to_float", "to_int", "text", "secret", "expose", "wrap_add", "wrap_mul"];

impl Gen {
    /// Does this type hold counted storage?
    pub fn managed(&self, t: &Type) -> bool { self.managed_in(t, &mut BTreeSet::new()) }
    /// `seen`: types already searched. Without it, a struct that holds the same type twice doubles the work at every level.
    fn managed_in<'a>(&'a self, t: &'a Type, seen: &mut BTreeSet<&'a str>) -> bool {
        match t { Type::Text | Type::List(_) | Type::Param(_) | Type::Func(..) => true, Type::Secret(t) => self.managed_in(t, seen),
            Type::User(n) => seen.insert(n) && match self.structs.get(n) { Some(f) => f.iter().any(|(_, t)| self.managed_in(t, seen)), None => self.enums.get(n).map_or(false, |vs| vs.iter().any(|(_, ts)| ts.iter().any(|t| self.boxed(t, n) || self.managed_in(t, seen)))) }, _ => false }
    }
    pub fn holds_list(&self, t: &Type, seen: &mut BTreeSet<String>) -> bool {
        match t { Type::List(_) | Type::Param(_) | Type::Func(..) => true, Type::Secret(t) | Type::Fallible(t) => self.holds_list(t, seen),
            Type::User(n) => seen.insert(n.clone()) && (self.structs.get(n).map_or(false, |f| f.iter().any(|(_, t)| self.holds_list(t, seen))) || self.enums.get(n).map_or(false, |vs| vs.iter().any(|(_, ts)| ts.iter().any(|t| self.holds_list(t, seen))))), _ => false }
    }
    fn dup(&mut self, code: &str, t: &Type) -> String {
        if !self.managed(t) { return code.into(); }
        self.shared.insert(code.into()); format!("dup_{}({code})", mangle(t))
    }
    fn own(&mut self, x: &V) -> String { if x.place.is_some() { self.dup(&x.code, &x.ty) } else { x.code.clone() } }
    pub fn look(&self, x: &V) -> A { A { code: x.code.clone(), ty: x.ty.clone(), fx: x.fx, owned: x.place.is_none() && self.managed(&x.ty), take: false } }
    pub fn give(&mut self, x: &V) -> A { A { code: self.own(x), ty: x.ty.clone(), fx: x.fx, owned: false, take: self.managed(&x.ty) } }
    /// Declares a variable that releases its value when it goes out of scope.
    fn decl(&self, t: &Type) -> String { if self.managed(t) { format!("CT_CLEAN(drop_{}) {}", mangle(t), ctype(t)) } else { ctype(t) } }
    /// If anything generated since `mark` changes the variable that `x` borrows from, hold on to `x` first.
    pub fn guard(&mut self, e: &Expr, x: &mut V, mark: usize) {
        if x.place.is_none() || !self.managed(&x.ty) { return; }
        if let Some(r) = self.root(e) { if self.changed[mark..].contains(&r) { *x = vfx(self.dup(&x.code.clone(), &x.ty.clone()), x.ty.clone()); } }
    }
    /// Uniqueness checks on a local list are only needed if its storage may be shared; that is known at the end.
    fn settle(&self, body: &str) -> String {
        let mut o = String::with_capacity(body.len()); let mut rest = body;
        while let Some(i) = rest.find(['\u{1}', '\u{2}']) {
            let at_use = rest.as_bytes()[i] == 1; o.push_str(&rest[..i]); rest = &rest[i + 1..];
            let j = rest.find('\u{3}').unwrap(); let k = rest.find('\u{4}').unwrap(); let v = &rest[..j];
            if if at_use { self.shared.contains(v) } else { !self.shared.contains(v) && self.indexed.contains(v) } { o.push_str(&rest[j + 1..k]); }
            rest = &rest[k + 1..];
        }
        o.push_str(rest); o
    }
    // ---- after a mistake ----
    /// Notes a mistake, unless it only follows from one that has been noted.
    pub fn report(&mut self, e: Error) {
        self.dirty = true; self.failed = true;
        let follows = e.msg.is_empty() || e.msg.split('`').skip(1).step_by(2).any(|n| self.broken.contains(n) || n.split_once('.').is_some_and(|(a, _)| self.broken.contains(a)) || n.rsplit_once('.').is_some_and(|(_, b)| self.broken.contains(b)));
        if !follows && !self.errs.iter().any(|x| x.pos == e.pos && x.msg == e.msg) { self.errs.push(e); }
    }
    pub fn tell(&mut self, r: Res<()>) { if let Err(e) = r { self.report(e); } }
    /// Does something. If there is a mistake in it, that is noted, and everything around it goes on.
    pub fn soft<T>(&mut self, f: impl FnOnce(&mut Self) -> Res<T>) -> Option<T> {
        let (s, l, z) = (self.scopes.len(), self.loops, self.frozen.len());
        match f(self) { Ok(x) => Some(x), Err(e) => { self.scopes.truncate(s); self.loops = l; self.frozen.truncate(z); self.report(e); None } }
    }
    /// A name that would exist if there was no mistake. Nobody hears of what uses it.
    fn lose(&mut self, n: &str) { let level = self.held_by.len(); if n != "_" { self.scopes.last_mut().unwrap().insert(n.into(), Var { c: "lost".into(), ty: Type::Never, mutable: true, owned: true, level }); } }
    fn lost(&self, n: &str) -> bool { self.var(n).is_some_and(|v| v.ty == Type::Never) }
    pub fn is_ruined(&self, t: &Type) -> bool { matches!(t, Type::User(n) if self.insts.get(n).is_some_and(|i| self.ruined.contains(&i.0))) }
    /// Help for a name that does not exist: the one that was probably meant.
    pub fn near<'a>(n: &str, all: impl Iterator<Item = &'a str>) -> Option<String> {
        let far = |a: &str, b: &str| { // How many letters have to change. Two that are swapped count as one.
            let (a, b): (Vec<char>, Vec<char>) = (a.to_lowercase().chars().collect(), b.to_lowercase().chars().collect()); let mut rows = vec![(0..=b.len()).collect::<Vec<usize>>()];
            for i in 1..=a.len() { let mut r = vec![i]; for j in 1..=b.len() { let mut x = (rows[i - 1][j] + 1).min(r[j - 1] + 1).min(rows[i - 1][j - 1] + (a[i - 1] != b[j - 1]) as usize); if i > 1 && j > 1 && a[i - 1] == b[j - 2] && a[i - 2] == b[j - 1] { x = x.min(rows[i - 2][j - 2] + 1); } r.push(x); } rows.push(r); }
            rows[a.len()][b.len()]
        };
        let most = match n.chars().count() { 0..=2 => 0, 3..=5 => 1, _ => 2 };
        all.filter(|x| *x != n && x.len().abs_diff(n.len()) <= most).map(|x| (far(n, x), x)).filter(|x| x.0 <= most).min().map(|x| x.1.to_string())
    }
    /// Names of functions, constants or types that can be used here, without a dot.
    fn around<'a, T>(&'a self, all: &'a HashMap<String, T>) -> Vec<&'a str> {
        let own = if self.cur.is_empty() { String::new() } else { format!("{}.", self.cur) }; let std = format!("{PRELUDE}.");
        all.keys().filter_map(|k| k.strip_prefix(&own).filter(|r| !r.contains('.')).or_else(|| k.strip_prefix(&std).filter(|r| !r.contains('.') && !self.private.contains(k)))).collect()
    }
    fn no_such<T>(&self, pos: Pos, what: &str, n: &str, all: Vec<&str>) -> Res<T> {
        // Among thousands of names, looking for a similar one takes a while, so after many mistakes nobody does.
        let m = format!("there is no {what} named `{n}`"); let near = if self.errs.len() < 100 { Self::near(n, all.into_iter()) } else { None };
        match near { Some(x) => hint(pos, m, format!("did you mean `{x}`?")), None => err(pos, m) }
    }
    pub fn no_type<T>(&self, n: &str, pos: Pos) -> Res<T> { self.no_such(pos, "type", n, self.around(&self.defs).into_iter().chain(["Int", "Float", "Bool", "Text", "List", "Secret", "Nothing"]).collect()) }
    fn no_variable<T>(&self, n: &str, pos: Pos) -> Res<T> { self.no_such(pos, "variable", n, self.scopes.iter().flat_map(|s| s.iter().filter(|v| v.1.ty != Type::Never).map(|v| v.0.as_str())).chain(self.around(&self.consts)).collect()) }

    fn tmp(&mut self) -> String { self.n += 1; format!("t{}", self.n) }

    // ---- layout ----
    fn reaches(&self, t: &Type, target: &str, seen: &mut BTreeSet<String>) -> bool {
        match t { Type::Secret(t) => self.reaches(t, target, seen),
            Type::User(n) => n == target || seen.insert(n.clone()) && (self.structs.get(n).map_or(false, |f| f.iter().any(|(_, t)| self.reaches(t, target, seen))) || self.enums.get(n).map_or(false, |vs| vs.iter().any(|(_, ts)| ts.iter().any(|t| self.reaches(t, target, seen))))),
            _ => false }
    }
    pub fn boxed(&self, t: &Type, owner: &str) -> bool { self.reaches(t, owner, &mut BTreeSet::new()) }
    fn emit_types(&mut self) -> Res<String> {
        let (mut fwd, mut defs, mut fns) = (String::new(), String::new(), String::new());
        let all: Vec<Type> = self.types.iter().filter(|t| matches!(t, Type::List(_) | Type::Fallible(_) | Type::User(_) | Type::Func(..))).cloned().collect();
        for t in &all { let c = ctype(t); let _ = writeln!(fwd, "typedef struct {c} {c};"); if let Type::User(_) = t { let m = mangle(t); let _ = writeln!(fwd, "typedef struct box_{m} box_{m};"); } }
        let mut done = BTreeSet::new();
        for t in &all { self.define(t, &mut done, &mut defs); }
        for t in &all { if let Type::User(_) = t { let _ = writeln!(defs, "struct box_{0} {{ int64_t rc; {1} v; }};", mangle(t), ctype(t)); } }
        for t in &all { if self.managed(t) { let _ = writeln!(fns, "static {0} dup_{1}({0} v);\nstatic void drop_{1}({0} *v);", ctype(t), mangle(t)); } }
        for t in &all {
            let (c, m) = (ctype(t), mangle(t));
            match t {
                Type::List(e) => {
                    let (ec, em, deep) = (ctype(e), mangle(e), self.managed(e));
                    let one = if deep { format!("dup_{em}(l->d[i])") } else { "l->d[i]".into() };
                    let _ = writeln!(fns, "static {c} new_{m}(int64_t cap, int l) {{ if (!cap) return ({c}){{ 0 }}; {ec} *d = ({ec} *)((char *)ct_alloc(ct_count(cap, sizeof({ec}), l) + 16) + 16); CT_RC(d) = 1; return ({c}){{ d, 0, cap }}; }}");
                    let _ = writeln!(fns, "static inline {c} dup_{m}({c} v) {{ if (v.d) CT_UP(CT_RC(v.d)); return v; }}");
                    let _ = writeln!(fns, "static void kill_{m}(void *p, int64_t len) {{ {}ct_free((char *)p - 16); }}", if deep { format!("{ec} *d = p; for (int64_t i = 0; i < len; i++) drop_{em}(&d[i]); ") } else { String::new() });
                    let _ = writeln!(fns, "static inline void drop_{m}({c} *l) {{ if (l->d && CT_LAST(CT_RC(l->d))) {}; }}", if deep { format!("ct_kill(kill_{m}, l->d, l->len)") } else { format!("kill_{m}(l->d, 0)") });
                    let _ = writeln!(fns, "static __attribute__((noinline)) void split_{m}({c} *l) {{ {c} r = new_{m}(l->len, 0); for (int64_t i = 0; i < l->len; i++) r.d[i] = {one}; r.len = l->len; drop_{m}(l); *l = r; }}");
                    let _ = writeln!(fns, "static inline void uniq_{m}({c} *l) {{ if (l->d && __builtin_expect(!CT_ONLY(CT_RC(l->d)), 0)) split_{m}(l); }}");
                    let _ = writeln!(fns, "static ct_unit push_{m}({c} *l, {ec} x) {{ uniq_{m}(l); if (l->len == l->cap) {{ int64_t cap = l->cap ? l->cap * 2 : 4, n = ct_count(cap, sizeof({ec}), 0) + 16; char *b = ct_realloc(l->d ? (char *)l->d - 16 : NULL, n); if (!l->d) *(int64_t *)b = 1; l->d = ({ec} *)(b + 16); l->cap = cap; }} l->d[l->len++] = x; return 0; }}");
                }
                Type::Func(..) => {
                    let _ = writeln!(fns, "static inline {c} dup_{m}({c} v) {{ if (v.env) CT_UP(v.env->rc); return v; }}");
                    let _ = writeln!(fns, "static inline void drop_{m}({c} *v) {{ if (v->env && CT_LAST(v->env->rc)) ct_kill(v->env->kill, v->env, 0); }}");
                }
                Type::User(n) => {
                    let deep = self.managed(t);
                    let _ = writeln!(fns, "static box_{m} *mk_{m}({c} v) {{ box_{m} *p = ct_alloc(sizeof *p); p->rc = 1; p->v = v; return p; }}");
                    let _ = writeln!(fns, "static void killbox_{m}(void *p, int64_t len) {{ {}ct_free(p); }}", if deep { format!("drop_{m}(&((box_{m} *)p)->v); ") } else { String::new() });
                    let _ = writeln!(fns, "static inline void unbox_{m}(box_{m} *p) {{ if (p && CT_LAST(p->rc)) ct_kill(killbox_{m}, p, 0); }}");
                    if !deep { continue; }
                    let (mut up, mut down) = (String::new(), String::new());
                    if let Some(f) = self.structs.get(n) {
                        for (f, ft) in f { if self.managed(ft) { let fm = mangle(ft); let _ = write!(up, " dup_{fm}(v.f_{f});"); let _ = write!(down, " drop_{fm}(&v->f_{f});"); } }
                    } else {
                        for (i, (_, ts)) in self.enums[n].iter().enumerate() {
                            let (mut u, mut d) = (String::new(), String::new());
                            for (k, ft) in ts.iter().enumerate() {
                                let fm = mangle(ft);
                                if self.boxed(ft, n) { let _ = write!(u, " if (v.u.v{i}.a{k}) CT_UP(v.u.v{i}.a{k}->rc);"); let _ = write!(d, " unbox_{fm}(v->u.v{i}.a{k});"); }
                                else if self.managed(ft) { let _ = write!(u, " dup_{fm}(v.u.v{i}.a{k});"); let _ = write!(d, " drop_{fm}(&v->u.v{i}.a{k});"); }
                            }
                            if !u.is_empty() { let _ = write!(up, " if (v.tag == {i}) {{{u} }}"); let _ = write!(down, " if (v->tag == {i}) {{{d} }}"); }
                        }
                    }
                    let _ = writeln!(fns, "static {c} dup_{m}({c} v) {{{up} return v; }}\nstatic void drop_{m}({c} *v) {{{down} }}");
                }
                _ => {}
            }
        }
        if self.types.contains(&Type::List(Box::new(Type::Text))) {
            fns.push_str("static ty_LT ct_split(ct_text t, ct_text s, int l) { ty_LT r = { 0 }; if (!s.len) ct_trap(\"cannot split on empty text\", l); int64_t a = 0; for (int64_t i = 0; i + s.len <= t.len;) { if (memcmp(t.p + i, s.p, (size_t)s.len) == 0) { push_LT(&r, dup_T((ct_text){ t.p + a, i - a, t.o })); i += s.len; a = i; } else i++; } push_LT(&r, dup_T((ct_text){ t.p + a, t.len - a, t.o })); return r; }\n");
            fns.push_str("static ct_text ct_join(ty_LT v, ct_text s) { int64_t n = 0, k = 0; for (int64_t i = 0; i < v.len; i++) n += v.d[i].len + (i ? s.len : 0); ct_text r = ct_new_text(n, n); char *p = r.o->d; for (int64_t i = 0; i < v.len; i++) { if (i) { memcpy(p + k, s.p, (size_t)s.len); k += s.len; } memcpy(p + k, v.d[i].p, (size_t)v.d[i].len); k += v.d[i].len; } return r; }\n");
        }
        if self.sys.contains("rt_cell") { self.emit_copies(&all, &mut fns); }
        fns += &self.emit_ops();
        Ok(format!("{fwd}{defs}{fns}"))
    }
    fn define(&self, t: &Type, done: &mut BTreeSet<Type>, out: &mut String) {
        if !done.insert(t.clone()) { return; }
        let c = ctype(t);
        let body = match t {
            Type::List(e) => format!("{} *d; int64_t len, cap;", ctype(e)),
            // Only pointers, so the types it mentions may still be incomplete here.
            Type::Func(a, r) => format!("{} (*call)(void *env{}); ct_env *env;", ctype(r), a.iter().map(|t| format!(", {}", ctype(t))).collect::<String>()),
            Type::Fallible(e) => { self.define(&plain(e), done, out); format!("{} v; ct_text *e;", ctype(e)) }
            Type::User(n) => if let Some(f) = self.structs.get(n) {
                for (_, t) in f { self.define(&plain(t), done, out); }
                f.iter().map(|(n, t)| format!("{} f_{n};", ctype(t))).collect::<Vec<_>>().join(" ") + if f.is_empty() { "char none;" } else { "" }
            } else {
                let vs = &self.enums[n];
                for (_, ts) in vs { for t in ts { if !self.boxed(t, n) { self.define(&plain(t), done, out); } } }
                let mut s = String::from("int32_t tag;");
                if vs.iter().any(|v| !v.1.is_empty()) {
                    s += " union {";
                    for (i, (_, ts)) in vs.iter().enumerate() { if !ts.is_empty() { let _ = write!(s, " struct {{ {} }} v{i};", ts.iter().enumerate().map(|(k, t)| if self.boxed(t, n) { format!("box_{} *a{k};", mangle(t)) } else { format!("{} a{k};", ctype(t)) }).collect::<Vec<_>>().join(" ")); } }
                    s += " } u;";
                }
                s
            },
            _ => return,
        };
        let _ = writeln!(out, "struct {c} {{ {body} }};");
    }

    // ---- functions ----
    fn func(&mut self, f: &Func, cname: &str, module: &str, targs: Vec<Type>) -> Res<(String, String)> {
        self.cur = module.into(); self.depth = 0; self.empty = targs.contains(&Type::Nothing); self.tparams = f.generics.iter().map(|g| g.0.clone()).zip(targs).collect();
        self.dirty = false; self.unsure = false;
        let ret = self.globalize(&f.ret, f.pos)?; self.know(&ret);
        for (u, pos) in &f.uses { if parts(u).is_empty() { self.unsure = true; self.tell(hint(*pos, format!("there is no permission named `{u}`"), format!("choose from: {}. `fs` means both `fs.read` and `fs.write`, and `net` both `net.connect` and `net.listen`", EFFECTS.iter().map(|e| e.0).collect::<Vec<_>>().join(", ")))); } }
        self.scopes = vec![HashMap::new()]; self.loops = 0; self.frozen.clear(); self.changed.clear(); self.shared.clear(); self.indexed.clear(); self.seen_uses.clear();
        self.ret = Some(ret.clone()); self.uses = f.uses.iter().map(|u| u.0.clone()).collect(); self.held = f.uses.iter().flat_map(|u| parts(&u.0)).collect();
        self.fname = if f.is_test { format!("test \"{}\"", f.name) } else { pretty(&qual(module, &f.name)) };
        let mut ps = vec![];
        for p in &f.params {
            let Some((t, c)) = self.soft(|g| { let t = g.globalize(&p.ty, p.pos)?; let c = g.bind(&p.name, t.clone(), p.var, false, p.pos)?; Ok((t, c)) }) else { self.lose(&p.name); continue };
            ps.push(format!("{} {}{c}", ctype(&t), if p.var { "*" } else { "" }));
            // The caller's list may be shared, so changes through a `var` parameter always check.
            if p.var { let at = format!("(*{c})"); self.shared.insert(at.clone()); if let Some(v) = self.scopes[0].get_mut(&p.name) { v.c = at; } }
        }
        let (mut body, t) = self.stmts(&f.body, None, None)?;
        if t != Type::Never {
            self.finish(&mut body, &ret, &format!("`{}`", f.name), f.pos)?;
        }
        for (i, (u, pos)) in f.uses.iter().enumerate() {
            let all = parts(u); let used: Vec<&str> = all.iter().copied().filter(|p| self.seen_uses.contains(p)).collect();
            let wider = f.uses.iter().enumerate().find(|(j, o)| { let o = parts(&o.0); *j != i && all.iter().all(|p| o.contains(p)) && (*j < i || o.len() > all.len()) });
            let (msg, help) = if let Some((_, (o, _))) = wider { (if o == u { format!("`{}` lists `{u}` twice", self.fname) } else { format!("`{}` asks for `{u}`, but `{o}` already includes it", self.fname) }, if o == u { "remove one of them".to_string() } else { format!("keep `{o}`, or list only the parts you need") }) }
                else if used.is_empty() { (format!("`{}` asks for `{u}` but never needs it", self.fname), format!("remove `{u}` so the function holds fewer permissions")) }
                else if used.len() < all.len() { (format!("`{}` asks for `{u}` but only needs `{}`", self.fname, used.join("`, `")), format!("write `{}` instead of `{u}` so the function holds fewer permissions", used.join(", "))) }
                else { continue };
            self.warnings.push(Error { pos: *pos, msg, hint: Some(help) });
        }
        Ok((format!("{} {cname}({})", ctype(&ret), if ps.is_empty() { "void".into() } else { ps.join(", ") }), self.settle(&body)))
    }
    /// Ends a body whose last line can be passed.
    fn finish(&self, body: &mut String, ret: &Type, who: &str, pos: Pos) -> Res<()> {
        if self.dirty { return Ok(()); } // The line with the mistake may be the one that returns.
        match ret {
            Type::Nothing => body.push_str("return 0;\n"),
            Type::Fallible(x) if **x == Type::Nothing => { let _ = writeln!(body, "return ({}){{ 0 }};", ctype(ret)); }
            r => return hint(pos, format!("{who} can finish without returning a value of type {r}"), "every path needs a `return`, `fail`, or a covered `match`"),
        }
        Ok(())
    }
    fn bind(&mut self, n: &str, ty: Type, mutable: bool, owned: bool, pos: Pos) -> Res<String> {
        if n == "_" { self.n += 1; return Ok(format!("unused_{}", self.n)); }
        if self.scopes.last().unwrap().contains_key(n) { return err(pos, format!("`{n}` already exists here")); }
        self.know(&ty);
        self.n += 1; let c = format!("v_{n}_{}", self.n);
        self.scopes.last_mut().unwrap().insert(n.into(), Var { c: c.clone(), ty, mutable, owned, level: self.held_by.len() }); Ok(c)
    }
    pub fn var(&self, n: &str) -> Option<&Var> { self.scopes.iter().rev().find_map(|s| s.get(n)) }
    pub fn need(&mut self, u: &str, who: &str, pos: Pos) -> Res<()> {
        let all = parts(u); self.seen_uses.extend(all.iter().copied());
        let missing: Vec<&str> = all.iter().copied().filter(|p| !self.held.contains(p)).collect();
        if !missing.is_empty() && !self.unsure {
            // All of a group is asked for by its short name, and part of it by the part.
            let whole = missing.len() == all.len(); let u = if whole { u.to_string() } else { missing.join(", ") };
            let what = GROUPS.iter().find(|g| whole && g.0 == u).map_or_else(|| missing.iter().map(|m| EFFECTS.iter().find(|e| e.0 == *m).unwrap().1).collect::<Vec<_>>().join(" and "), |g| g.1.to_string());
            return hint(pos, format!("`{who}` needs permission to {what}, but `{}` does not declare it", self.fname), format!("add `uses {}` to the signature of `{}`, or remove this call", self.uses.iter().map(String::as_str).chain([u.as_str()]).collect::<Vec<_>>().join(", "), self.fname));
        }
        Ok(())
    }

    // ---- statements ----
    /// Generates a block. With `result`, the last expression is stored there and its type returned.
    fn stmts(&mut self, b: &[Stmt], result: Option<&str>, want: Option<&Type>) -> Res<(String, Type)> {
        self.scopes.push(HashMap::new());
        let r = self.stmts_in(b, result, want);
        self.scopes.pop(); r
    }
    fn stmts_in(&mut self, b: &[Stmt], result: Option<&str>, want: Option<&Type>) -> Res<(String, Type)> {
        let (mut o, mut last, mut told) = (String::new(), Type::Nothing, false);
        for (i, s) in b.iter().enumerate() {
            if last == Type::Never && !told { told = true; self.tell(hint(s.pos, "this line can never run", "it comes after a return, fail, break or endless loop")); }
            let end = i + 1 == b.len(); let r = result.filter(|_| end);
            if let Some(t) = self.soft(|g| g.one(s, r, want, &mut o)) { last = t; continue; }
            last = Type::Nothing;
            match &s.kind { StmtKind::Let { name, .. } => self.lose(name), StmtKind::Bad(names, blocks) if blocks.is_empty() => for n in names { self.lose(n) }, _ => {} }
            if r.is_some() { return known(s.pos); }
        }
        Ok((o, last))
    }
    /// One statement. With `result`, it is the last one and gives the value of its block.
    fn one(&mut self, s: &Stmt, result: Option<&str>, want: Option<&Type>, o: &mut String) -> Res<Type> {
        let (StmtKind::Expr(e), Some(r)) = (&s.kind, result) else { return self.stmt(s, o) };
        let x = self.expr(e, want)?; self.handled(&x, e.pos)?;
        if matches!(x.ty, Type::Nothing | Type::Never) { let _ = writeln!(o, "{};", x.code); } else {
            // A local that ends with this block hands its value over instead of sharing it.
            let last_use = x.place == Some(true) && self.managed(&x.ty) && matches!(&e.kind, Kind::Name(n) if self.scopes.last().unwrap().contains_key(n));
            let c = if last_use { format!("CT_MOVE({})", x.code) } else { self.own(&x) };
            let _ = writeln!(o, "{r} = {c};");
        }
        Ok(x.ty)
    }
    fn handled(&self, x: &V, pos: Pos) -> Res<()> { if let Type::Fallible(_) = x.ty { hint(pos, "this can fail, and the error is not handled", "put `try` in front to pass the error up, or add `catch` with a fallback") } else { Ok(()) } }
    pub fn value(&mut self, e: &Expr, want: Option<&Type>) -> Res<V> {
        let x = self.expr(e, want)?; self.handled(&x, e.pos)?;
        if matches!(x.ty, Type::Nothing | Type::Never) && !(self.empty && x.ty == Type::Nothing) { return err(e.pos, "this does not produce a value"); }
        if let Some(w) = want { self.fit(&x.ty, w, e.pos)?; }
        Ok(x)
    }
    pub fn fit(&self, t: &Type, w: &Type, pos: Pos) -> Res<()> {
        if t == w { return Ok(()); }
        let m = format!("expected {w}, found {t}");
        match (t, w) { (Type::Int, Type::Float) => hint(pos, m, "use to_float(...), or write the number with a decimal point"), (Type::Float, Type::Int) => hint(pos, m, "use to_int(...) to drop the fraction"),
            (Type::Secret(_), _) => hint(pos, m, "a Secret stays closed until `expose`, which needs `uses secrets`"), (_, Type::Text) => hint(pos, m, "use text(...) or \"{value}\""), (Type::Text, Type::User(q)) if q == QUERY => hint(pos, "a question to a database is written out here, in quotes, with values as `{value}`", "that way nobody can slip in a command. For text that your program made itself, there is `sql.raw(text)`"), _ => err(pos, m) }
    }
    fn stmt(&mut self, s: &Stmt, o: &mut String) -> Res<Type> {
        let line = s.pos.line;
        match &s.kind {
            StmtKind::Bad(names, blocks) => {
                for b in blocks { self.soft(|g| { g.scopes.push(HashMap::new()); for n in names { g.lose(n); } g.loops += 1; let r = g.stmts(b, None, None); g.loops -= 1; g.scopes.pop(); r }); }
                return known(s.pos);
            }
            StmtKind::Let { name, mutable, ty, value } => {
                let ty = match ty { Some(t) => Some(self.globalize(t, s.pos)?), None => None };
                let x = self.value(value, ty.as_ref())?;
                let code = self.own(&x);
                let c = self.bind(name, x.ty.clone(), *mutable, true, s.pos)?;
                let _ = writeln!(o, "{} {c} = {code}; (void){c};", self.decl(&x.ty));
                if *mutable { if let Type::List(_) = x.ty { let _ = writeln!(o, "\u{2}{c}\u{3}uniq_{}(&{c});\u{4}", mangle(&x.ty)); } }
            }
            StmtKind::Assign(t, op, e) => {
                let (lv, ty) = self.target(t)?;
                let x = self.value(e, Some(&ty))?;
                let (c, m, k, p) = (ctype(&ty), mangle(&ty), self.tmp(), self.tmp());
                let _ = match op {
                    None if !self.managed(&ty) => if matches!(t.kind, Kind::Name(_)) { writeln!(o, "{lv} = {};", x.code) } else { writeln!(o, "{{ {c} {k} = {}; {lv} = {k}; }}", x.code) },
                    // The new value is ready before the old one is released, because it may be made from it.
                    None => { let own = self.own(&x); let r = writeln!(o, "{{ {} {k} = {own}; {c} *{p} = &{lv}; {c} old = *{p}; *{p} = CT_MOVE({k}); drop_{m}(&old); }}", self.decl(&ty)); if let (Kind::Name(_), Type::List(_)) = (&t.kind, &ty) { let _ = writeln!(o, "\u{2}{lv}\u{3}uniq_{m}(&{lv});\u{4}"); } r }
                    Some("+") if ty == Type::Text => { let d = if x.place.is_none() { self.decl(&ty) } else { c }; writeln!(o, "{{ {d} {k} = {}; ct_append(&{lv}, {k}); }}", x.code) }
                    Some(op) => { let r = self.arith(op, &v(format!("(*{p})"), ty.clone()), &v(k.clone(), ty.clone()), s.pos)?; writeln!(o, "{{ {c} {k} = {}; {c} *{p} = &{lv}; *{p} = {}; }}", x.code, r.code) }
                };
            }
            StmtKind::Expr(e) => {
                match &e.kind {
                    Kind::If(c, a, b) => { let (code, t) = self.gen_if(c, a, b.as_deref(), None, None)?; o.push_str(&code); return Ok(t); }
                    Kind::Match(x, arms) => { let (code, t) = self.gen_match(x, arms, None, None, e.pos)?; o.push_str(&code); return Ok(t); }
                    Kind::Block(b) => { let (code, t) = self.stmts(b, None, None)?; let _ = writeln!(o, "{{\n{code}}}"); return Ok(t); }
                    _ => {}
                }
                let x = self.expr(e, None)?; self.handled(&x, e.pos)?;
                if x.ty != Type::Nothing && !matches!(e.kind, Kind::Call(..) | Kind::Apply(..) | Kind::Method(..) | Kind::Catch(..) | Kind::Try(..)) { return hint(e.pos, "this value is never used", "store it with `let`, or return it"); }
                if x.place.is_none() && self.managed(&x.ty) { let k = self.tmp(); let _ = writeln!(o, "{{ {} {k} = {}; (void){k}; }}", self.decl(&x.ty), x.code); } else { let _ = writeln!(o, "(void){};", x.code); }
            }
            StmtKind::Return(e) => {
                let Some(ret) = self.ret.clone() else {
                    if e.is_some() { return hint(s.pos, "this function does not say what it returns", "write it down, as in `fn(x: Int) -> Int { ... }`"); }
                    self.bare.get_or_insert(s.pos); let _ = writeln!(o, "return 0;"); return Ok(Type::Never);
                };
                let (inner, fall) = match &ret { Type::Fallible(t) => ((**t).clone(), true), t => (t.clone(), false) };
                let rc = ctype(&ret);
                match e {
                    None => { if inner != Type::Nothing { return err(s.pos, format!("`{}` must return a value of type {inner}", self.fname)); } let _ = writeln!(o, "return {};", if fall { format!("({rc}){{ 0 }}") } else { "0".into() }); }
                    Some(e) => {
                        let x = self.expr(e, Some(&inner))?;
                        if fall && x.ty == ret { let _ = writeln!(o, "return {};", x.code); return Ok(Type::Never); }
                        self.handled(&x, e.pos)?; self.fit(&x.ty, &inner, e.pos)?;
                        let code = if x.place == Some(true) && matches!(e.kind, Kind::Name(_)) { if self.managed(&x.ty) { format!("CT_MOVE({})", x.code) } else { x.code } } else { self.own(&x) };
                        let _ = if fall { writeln!(o, "return ({rc}){{ .v = {code} }};") } else { writeln!(o, "return {code};") };
                    }
                }
                return Ok(Type::Never);
            }
            StmtKind::Fail(e) => { let c = self.fallible_ret(s.pos, "fail")?; let x = self.value(e, Some(&Type::Text))?; let _ = writeln!(o, "return ({c}){{ .e = ct_fail({}) }};", self.own(&x)); return Ok(Type::Never); }
            StmtKind::Expect(e, text) => { let c = self.fallible_ret(s.pos, "expect")?; let x = self.value(e, Some(&Type::Bool))?; let _ = writeln!(o, "if (!({})) return ({c}){{ .e = ct_fail(CT_T({})) }};", x.code, cstr(&format!("line {line}: expected {text}"))); }
            StmtKind::While(c, b) => {
                let x = self.condition(c);
                self.loops += 1; let r = self.stmts(b, None, None); self.loops -= 1;
                // C may take for granted that a loop with a condition ends, and clang then removes one that never does, and runs on into
                // whatever code comes next. It may not with a loop that has no condition.
                let _ = writeln!(o, "for (;;) {{\nif (!({x})) break;\n{}}}", r?.0);
                if matches!(c.kind, Kind::Bool(true)) && !has_break(b) { return Ok(Type::Never); }
            }
            StmtKind::ForRange(n, a, b, body) => {
                let [a, b] = [a, b].map(|x| self.soft(|g| g.value(x, Some(&Type::Int))).unwrap_or_else(|| v("0", Type::Int)));
                let (i, end) = (self.tmp(), self.tmp());
                self.scopes.push(HashMap::new());
                let c = self.bind(n, Type::Int, false, true, s.pos)?;
                self.loops += 1; let r = self.stmts(body, None, None); self.loops -= 1; self.scopes.pop();
                let _ = writeln!(o, "{{ int64_t {i} = {}; const int64_t {end} = {}; for (; {i} < {end}; {i}++) {{ const int64_t {c} = {i}; (void){c};\n{}}} }}", a.code, b.code, r?.0);
            }
            StmtKind::ForEach(n, l, body) => {
                let x = self.soft(|g| { let x = g.value(l, None)?; if let Type::List(_) = x.ty { Ok(x) } else { hint(l.pos, format!("can't loop over {}", x.ty), "loop over a List, or a range such as 0..10") } });
                let Some(x) = x else { self.scopes.push(HashMap::new()); self.lose(n); self.loops += 1; self.stmts(body, None, None)?; self.loops -= 1; self.scopes.pop(); return known(s.pos) };
                let Type::List(et) = &x.ty else { unreachable!() };
                let (l2, i) = (self.tmp(), self.tmp());
                let root = self.root(l); let froze = root.is_some(); if let Some(r) = root { self.frozen.push(r); }
                self.scopes.push(HashMap::new());
                let c = self.bind(n, (**et).clone(), false, false, s.pos)?;
                self.loops += 1; let r = self.stmts(body, None, None); self.loops -= 1; self.scopes.pop(); if froze { self.frozen.pop(); }
                let hold = if x.place.is_none() { self.decl(&x.ty) } else { ctype(&x.ty) };
                let _ = writeln!(o, "{{ {hold} {l2} = {}; for (int64_t {i} = 0; {i} < {l2}.len; {i}++) {{ const {} {c} = {l2}.d[{i}]; (void){c};\n{}}} }}", x.code, ctype(et), r?.0);
            }
            StmtKind::Break | StmtKind::Continue => {
                let w = if matches!(s.kind, StmtKind::Break) { "break" } else { "continue" };
                if self.loops == 0 { return err(s.pos, format!("`{w}` only works inside a loop")); }
                let _ = writeln!(o, "{w};"); return Ok(Type::Never);
            }
        }
        Ok(Type::Nothing)
    }
    fn fallible_ret(&self, pos: Pos, w: &str) -> Res<String> {
        match &self.ret { Some(t @ Type::Fallible(_)) => Ok(ctype(t)), Some(t) => hint(pos, format!("`{w}` needs a function that can fail, but `{}` can't", self.fname), format!("write its result as `-> {}`", if *t == Type::Nothing { "!".into() } else { format!("{t}!") })), None => hint(pos, format!("`{w}` needs a function that can fail, and this one does not say what it returns"), "write it down, as in `fn(x: Int) -> Int! { ... }`") }
    }
    pub fn root(&self, e: &Expr) -> Option<String> { match &e.kind { Kind::Name(n) => self.var(n).map(|v| v.c.clone()), Kind::Field(a, _) | Kind::Index(a, _) => self.root(a), _ => None } }
    /// A place that can be changed.
    pub fn target(&mut self, e: &Expr) -> Res<(String, Type)> {
        match &e.kind {
            Kind::Name(n) => {
                if self.lost(n) { return known(e.pos); }
                let Some(x) = self.var(n) else { return self.no_variable(n, e.pos) };
                if x.level < self.held_by.len() { return hint(e.pos, format!("`{n}` can't be changed here, because this function holds its own copy of it"), "return the new value instead, or use a loop"); }
                if !x.mutable { return hint(e.pos, format!("`{n}` can't be changed"), if x.owned { format!("declare it with `var {n}` to allow changes") } else { format!("make a changeable copy first: `var my_{n} = {n}`. To change the caller's value, declare a parameter as `var {n}: ...`") }); }
                if self.frozen.contains(&x.c) { return hint(e.pos, format!("`{n}` can't change while a loop is reading it"), "collect the changes in a new list, then assign it after the loop"); }
                let r = (x.c.clone(), x.ty.clone()); self.changed.push(r.0.clone()); Ok(r)
            }
            Kind::Field(a, f) => { let (c, t) = self.target(a)?; let ft = self.field(&t, f, e.pos)?; Ok((format!("{c}.f_{f}"), ft)) }
            Kind::Index(a, i) => {
                let (c, t) = self.target(a)?; let Type::List(et) = t else { return err(e.pos, format!("{t} can't be changed by position")) };
                let mark = self.changed.len(); let ie = i;
                let i = self.value(i, Some(&Type::Int))?; let k = self.tmp();
                if self.root(a).map_or(false, |r| self.changed[mark..].contains(&r)) { return hint(ie.pos, "this position changes the list it points into", "work out the position first, and store it with `let`"); }
                let lt = Type::List(et.clone()); let mut u = format!("uniq_{}({k});", mangle(&lt));
                if let Kind::Name(_) = a.kind { self.indexed.insert(c.clone()); u = format!("\u{1}{c}\u{3}{u}\u{4}"); }
                Ok((format!("(*({{ {} *{k} = &{c}; {u} &{k}->d[ct_ix({}, {k}->len, {})]; }}))", ctype(&lt), i.code, e.pos.code()), *et))
            }
            _ => err(e.pos, "this can't be assigned to"),
        }
    }

    // ---- branches ----
    fn condition(&mut self, c: &Expr) -> String { self.soft(|g| g.value(c, Some(&Type::Bool))).map_or("0".into(), |x| x.code) }
    fn gen_if(&mut self, c: &Expr, a: &[Stmt], b: Option<&[Stmt]>, r: Option<&str>, want: Option<&Type>) -> Res<(String, Type)> {
        // `else if` goes on in the same chain, so a long one is neither nested in C nor copied at every step.
        let (mut c, mut a, mut b, mut want) = (c, a, b, want.cloned()); let (mut o, mut before, mut lost) = (String::new(), vec![], false);
        // A branch without a known value does not keep the others from being checked.
        let branch = |g: &mut Self, b: &[Stmt], want: &Option<Type>, lost: &mut bool| g.soft(|g| g.stmts(b, r, want.as_ref())).unwrap_or_else(|| { *lost = true; (String::new(), Type::Never) });
        let mut t = loop {
            let x = self.condition(c); let (ac, at) = branch(self, a, &want, &mut lost);
            let _ = write!(o, "if ({x}) {{\n{ac}}}");
            let Some(other) = b else { if r.is_some() && !matches!(at, Type::Nothing | Type::Never) { return hint(c.pos, "this `if` has no `else`, so it may not produce a value", "add an `else` branch"); } break Type::Nothing };
            if r.is_some() && at != Type::Never { want = Some(at.clone()); }
            before.push((at, other.last().map_or(c.pos, |s| s.pos))); o.push_str(" else ");
            if let [Stmt { kind: StmtKind::Expr(Expr { kind: Kind::If(c2, a2, b2), .. }), .. }] = other { (c, a, b) = (c2, a2, b2.as_deref()); continue; }
            let (bc, bt) = branch(self, other, &want, &mut lost); let _ = write!(o, "{{\n{bc}}}"); break bt;
        };
        if lost { return known(c.pos); }
        o.push('\n'); for (at, pos) in before.into_iter().rev() { t = self.join(at, t, r.is_some(), pos)?; }
        Ok((o, t))
    }
    fn join(&self, a: Type, b: Type, value: bool, pos: Pos) -> Res<Type> {
        match (a, b) { (Type::Never, t) | (t, Type::Never) => Ok(t), (a, b) if a == b || !value => Ok(if value { a } else { Type::Nothing }), (a, b) => err(pos, format!("the branches disagree: one gives {a}, another gives {b}")) }
    }
    fn gen_match(&mut self, s: &Expr, arms: &[(Pattern, Pos, Vec<Stmt>)], r: Option<&str>, want: Option<&Type>, pos: Pos) -> Res<(String, Type)> {
        let x = self.soft(|g| { let x = g.value(s, None)?; if matches!(x.ty, Type::Int | Type::Text | Type::Bool) || matches!(&x.ty, Type::User(n) if g.enums.contains_key(n)) { Ok(x) } else { err(s.pos, format!("can't match on {}", x.ty)) } }); let mark = self.changed.len();
        let Some(mut x) = x else { for (p, _, body) in arms { self.lost_arm(p, body, r.is_some(), want); } return known(s.pos) };
        let m = self.tmp();
        let mut o = String::new();
        let variants = if let Type::User(n) = &x.ty { self.enums.get(n).cloned() } else { None };
        let mut lost = false; let (mut seen, mut wild, mut ty, mut want) = (BTreeSet::new(), false, Type::Never, want.cloned());
        for (i, (p, ppos, body)) in arms.iter().enumerate() {
            if wild { self.tell(err(*ppos, "this arm can never run, because `_` above it catches everything")); }
            self.scopes.push(HashMap::new());
            let mut binds = String::new();
            let fits = self.soft(|g| Ok(match (p, &x.ty) {
                (Pattern::Bad(_), _) => return known(*ppos),
                (Pattern::Wild, _) => { wild = true; ("1".to_string(), "_".to_string()) }
                (Pattern::Int(k), Type::Int) => (format!("{m} == {}", int_lit(*k)), k.to_string()),
                (Pattern::Bool(k), Type::Bool) => (format!("{m} == {k}"), k.to_string()),
                (Pattern::Text(k), Type::Text) => (format!("ct_text_eq({m}, CT_T({}))", cstr(k)), format!("{k:?}")),
                (Pattern::Variant(n, names), Type::User(en)) if variants.is_some() => {
                    let vs = variants.as_ref().unwrap();
                    let Some(k) = vs.iter().position(|v| v.0 == *n) else { return hint(*ppos, format!("{} has no variant `{n}`", x.ty), format!("its variants are: {}", vs.iter().map(|v| v.0.as_str()).collect::<Vec<_>>().join(", "))) };
                    let tys = vs[k].1.clone();
                    if names.len() != tys.len() { return err(*ppos, format!("`{n}` holds {} value(s), but this pattern names {}", tys.len(), names.len())); }
                    for (j, (nm, t)) in names.iter().zip(&tys).enumerate() { if nm == "_" { continue; } let c = g.bind(nm, t.clone(), false, false, *ppos)?; let _ = writeln!(binds, "const {} {c} = {m}.u.v{k}.a{j}{}; (void){c};", ctype(t), if g.boxed(t, en) { "->v" } else { "" }); }
                    (format!("{m}.tag == {k}"), n.clone())
                }
                _ => return err(*ppos, format!("this pattern does not fit a value of type {}", x.ty)),
            }));
            let Some((cond, key)) = fits else { self.scopes.pop(); lost = true; self.lost_arm(p, body, r.is_some(), want.as_ref()); continue };
            if !seen.insert(key.clone()) && !(wild && key == "_") { self.tell(err(*ppos, format!("`{key}` is already covered above"))); }
            let Some((bc, bt)) = self.soft(|g| g.stmts(body, r, want.as_ref())) else { self.scopes.pop(); lost = true; continue };
            self.scopes.pop();
            if r.is_some() && !matches!(bt, Type::Never) && want.is_none() { want = Some(bt.clone()); }
            ty = if i == 0 { bt } else { match self.join(ty.clone(), bt, r.is_some(), *ppos) { Ok(t) => t, Err(e) => { self.report(e); lost = true; ty } } };
            let _ = writeln!(o, "{}if ({cond}) {{\n{binds}{bc}}}", if i > 0 { "else " } else { "" });
        }
        if lost { return known(pos); }
        let missing: Vec<String> = if wild { vec![] } else if let Some(vs) = &variants { vs.iter().filter(|v| !seen.contains(&v.0)).map(|v| v.0.clone()).collect() } else if x.ty == Type::Bool { ["true", "false"].iter().filter(|b| !seen.contains(**b)).map(|b| b.to_string()).collect() } else { vec!["every other value".into()] };
        if !missing.is_empty() { return hint(pos, format!("this `match` does not cover: {}", missing.join(", ")), "add the missing cases, or `_ =>` for everything else"); }
        o.push_str("else __builtin_unreachable();\n}\n");
        self.guard(s, &mut x, mark);
        o.insert_str(0, &format!("{{ {} {m} = {}; (void){m};\n", if x.place.is_none() { self.decl(&x.ty) } else { ctype(&x.ty) }, x.code));
        Ok((o, ty))
    }
    /// What an arm does, when its pattern or the value to match has a mistake.
    fn lost_arm(&mut self, p: &Pattern, body: &[Stmt], value: bool, want: Option<&Type>) {
        let names = match p { Pattern::Variant(_, n) | Pattern::Bad(n) => &n[..], _ => &[] }; self.scopes.push(HashMap::new()); for n in names { self.lose(n); }
        // Where its last line gives the value, that line is checked only if the type of the value is known.
        if !value || want.is_some() { let r = value.then_some("lost"); self.soft(|g| g.stmts(body, r, want)); } else { let b = match body { [b @ .., Stmt { kind: StmtKind::Expr(_), .. }] => b, b => b }; self.soft(|g| g.stmts(b, None, None)); }
        self.scopes.pop();
    }
    fn branch_value(&mut self, e: &Expr, want: Option<&Type>) -> Res<V> {
        let t = self.tmp();
        let (code, ty) = match &e.kind { Kind::If(c, a, b) => self.gen_if(c, a, b.as_deref(), Some(&t), want)?, Kind::Match(x, arms) => self.gen_match(x, arms, Some(&t), want, e.pos)?, Kind::Block(b) => { let (c, ty) = self.stmts(b, Some(&t), want)?; (format!("{{\n{c}}}\n"), ty) } _ => unreachable!() };
        Ok(vfx(if matches!(ty, Type::Nothing | Type::Never) { format!("({{ {code} (ct_unit)0; }})") } else { format!("({{ {} {t};\n{code} {t}; }})", ctype(&ty)) }, ty))
    }

    // ---- expressions ----
    /// Joins operands left to right. Temporaries appear when order could be observed or something needs releasing.
    pub fn seq(&mut self, args: &[A], f: impl Fn(&[String]) -> String) -> (String, u8) {
        let fx = args.iter().fold(PURE, |x, a| x.max(a.fx)); let order = fx == ACTS && args.len() > 1 || args.iter().filter(|a| a.fx > PURE).count() > 1;
        if !args.iter().any(|a| a.owned) && !order { return (f(&args.iter().map(|a| a.code.clone()).collect::<Vec<_>>()), fx); }
        let (mut pre, mut names) = (String::new(), vec![]);
        for a in args {
            let k = self.tmp();
            let _ = write!(pre, "{} {k} = {}; ", if a.owned || a.take { self.decl(&a.ty) } else { ctype(&a.ty) }, a.code);
            names.push(if a.take { format!("CT_MOVE({k})") } else { k });
        }
        (format!("({{ {pre}{}; }})", f(&names)), fx)
    }
    fn arith(&mut self, op: &str, a: &V, b: &V, pos: Pos) -> Res<V> {
        let l = pos.code();
        if a.ty != b.ty { return if matches!((&a.ty, &b.ty), (Type::Int, Type::Float) | (Type::Float, Type::Int)) { hint(pos, format!("`{op}` can't mix Int and Float"), "convert one side with to_float(...) or to_int(...)") } else { let m = format!("`{op}` can't combine {} and {}", a.ty, b.ty); if op == "+" && (a.ty == Type::Text || b.ty == Type::Text) { hint(pos, m, "build text with \"{value}\"") } else { err(pos, m) } }; }
        let args = [self.look(a), self.look(b)];
        let cmp = matches!(op, "==" | "!=" | "<" | "<=" | ">" | ">=");
        let (ty, f): (Type, Box<dyn Fn(&[String]) -> String>) = match (&a.ty, op) {
            (Type::Int, "+" | "-" | "*" | "/" | "%" | "<<" | ">>") => { let n = match op { "+" => "add", "-" => "sub", "*" => "mul", "/" => "div", "%" => "mod", "<<" => "shl", _ => "shr" }; (Type::Int, Box::new(move |x| format!("ct_{n}({}, {}, {l})", x[0], x[1]))) }
            (Type::Int, "&" | "|" | "^") | (Type::Float, "+" | "-" | "*" | "/") => { let op = op.to_string(); (a.ty.clone(), Box::new(move |x| format!("({} {op} {})", x[0], x[1]))) }
            (Type::Text, "+") => (Type::Text, Box::new(|x| format!("ct_cat(2, (ct_text[]){{ {}, {} }})", x[0], x[1]))),
            (Type::Param(_), _) if cmp && self.supports(&a.ty, if matches!(op, "==" | "!=") { "Equal" } else { "Order" }, &mut BTreeSet::new()) => (Type::Bool, Box::new(|_| "0".into())),
            (Type::Param(p), _) if cmp => { let eq = matches!(op, "==" | "!="); return hint(pos, format!("`{op}` may not work on `{}`, which could be anything", pretty(p)), format!("write `{}: {}` where it is declared", pretty(p), if eq { "Equal" } else { "Order" })); }
            (Type::Int | Type::Float, _) if cmp => { let op = op.to_string(); (Type::Bool, Box::new(move |x| format!("({} {op} {})", x[0], x[1]))) }
            (Type::Bool, "==" | "!=") => { let op = op.to_string(); (Type::Bool, Box::new(move |x| format!("({} {op} {})", x[0], x[1]))) }
            (Type::Text, "==") => (Type::Bool, Box::new(|x| format!("ct_text_eq({}, {})", x[0], x[1]))),
            (Type::Text, "!=") => (Type::Bool, Box::new(|x| format!("(!ct_text_eq({}, {}))", x[0], x[1]))),
            (Type::Text, _) if cmp => { let op = op.to_string(); (Type::Bool, Box::new(move |x| format!("(ct_text_cmp({}, {}) {op} 0)", x[0], x[1]))) }
            (Type::User(_) | Type::List(_), "==" | "!=") if self.supports(&a.ty, "Equal", &mut BTreeSet::new()) => { let c = self.eq_code(&a.ty, "@1", "@2"); let not = if op == "!=" { "!" } else { "" }; (Type::Bool, Box::new(move |x| format!("({not}{})", c.replace("@1", &x[0]).replace("@2", &x[1])))) }
            // a > b is b < a, and a <= b is "not b < a".
            (Type::User(_), "<" | "<=" | ">" | ">=") if self.supports(&a.ty, "Order", &mut BTreeSet::new()) => {
                let f = self.kept(&a.ty, "before", pos)?; let (swap, not) = (matches!(op, ">" | "<="), if matches!(op, "<=" | ">=") { "!" } else { "" });
                let (code, _) = self.seq(&args, |x| if swap { format!("({not}{f}({}, {}))", x[1], x[0]) } else { format!("({not}{f}({}, {}))", x[0], x[1]) }); return Ok(vfx(code, Type::Bool));
            }
            (Type::User(n), "<" | "<=" | ">" | ">=") => { let n = pretty(&self.insts[n].0); return hint(pos, format!("{} values have no order", a.ty), format!("write `: Order` after the name `{n}` where it is declared, and add `fn {n}.before(self: {0}, other: {0}) -> Bool`", a.ty)); }
            (Type::Secret(_), _) => return hint(pos, "a Secret can't be used in an expression", "open it with `expose`, which needs `uses secrets`"),
            (Type::User(_), "==" | "!=") => return err(pos, format!("{} values can't be compared, because something inside them can't be", a.ty)),
            _ => return err(pos, format!("`{op}` does not work on {}", a.ty)),
        };
        let (code, fx) = self.seq(&args, f); let stops = a.ty == Type::Int && matches!(op, "+" | "-" | "*" | "/" | "%" | "<<" | ">>");
        Ok(V { code, ty, place: None, fx: if stops { fx.max(STOPS) } else { fx } })
    }
    fn to_text(&mut self, x: V, pos: Pos) -> Res<V> {
        let f = match &x.ty { Type::Text => return Ok(x), Type::Int => "int", Type::Float => "float", Type::Bool => "bool",
            Type::Secret(_) => return hint(pos, "a Secret can't be turned into text", "this keeps passwords and private data out of logs; open it with `expose`, which needs `uses secrets`"),
            Type::Param(p) if self.supports(&x.ty, "Show", &mut BTreeSet::new()) => { let _ = p; "any" }
            Type::Param(p) => return hint(pos, format!("`{}` could be anything, so it may not turn into text", pretty(p)), format!("write `{}: Show` where it is declared", pretty(p))),
            Type::User(_) if self.supports(&x.ty, "Show", &mut BTreeSet::new()) => { let f = self.kept(&x.ty.clone(), "show", pos)?; let (c, _) = self.seq(&[self.look(&x)], |y| format!("{f}({})", y[0])); return Ok(vfx(c, Type::Text)); }
            Type::User(n) => { let n = pretty(&self.insts[n].0); return hint(pos, format!("{} can't be turned into text", x.ty), format!("write `: Show` after the name `{n}` where it is declared, and add `fn {n}.show(self: {}) -> Text`", x.ty)); }
            t => return err(pos, format!("{t} can't be turned into text yet")) };
        Ok(V { code: format!("ct_{f}_text({})", x.code), ty: Type::Text, place: None, fx: x.fx })
    }
    /// Text that is written where a question to a database is expected. Every value in it goes its own way.
    fn query(&mut self, ps: Vec<&Part>, pos: Pos) -> Res<V> {
        let at = |kind| Expr { pos, kind }; let (mut pieces, mut values, mut now) = (vec![String::new()], vec![], ' ');
        for p in ps { match p {
            Part::Lit(s) => { now = inside(s, now); pieces.last_mut().unwrap().push_str(s); }
            Part::Expr(e) => {
                if now != ' ' { return hint(e.pos, if "-*".contains(now) { "this value stands in a comment" } else { "this value stands inside quotes" }, if "-*".contains(now) { "take it out of there" } else { "leave out the quotes around it: a value in `{ }` is handed over on its own, whatever is in it" }); }
                let x = self.value(e, None)?; let x = self.as_value(x, e)?; self.ready.push(Some(x)); values.push(at(Kind::Ready(self.ready.len() - 1))); pieces.push(String::new());
            }
        } }
        let args = [at(Kind::List(pieces.into_iter().map(|s| at(Kind::Text(vec![Part::Lit(s)]))).collect())), at(Kind::List(values))];
        self.call_fn("std.sql.written", None, &args, None, pos)
    }
    fn as_value(&mut self, x: V, e: &Expr) -> Res<V> {
        let value = Type::User("std.sql.Value".into()); if x.ty == value { return Ok(x); } let mark = self.changed.len();
        let plain = |t: &Type| Some(match t { Type::Int => "int", Type::Float => "float", Type::Bool => "bool", Type::Text => "text", t if *t == value => "value", _ => return None });
        let f = match &x.ty {
            t if plain(t).is_some() => format!("std.sql.of_{}", plain(t).unwrap()),
            Type::User(n) if self.insts[n].0 == "std.prelude.Option" && plain(&self.insts[n].1[0]).is_some() => format!("std.sql.of_maybe_{}", plain(&self.insts[n].1[0]).unwrap()),
            Type::User(_) => match self.find_method(&x.ty, "to_sql", e.pos)? { Some(f) if self.funcs[&f].params.len() == 1 && self.funcs[&f].ret == value => f, _ => return hint(e.pos, format!("a database can't hold a value of type {}", x.ty), format!("take out what it needs, or write `fn {}.to_sql(...) -> sql.Value`", x.ty)) },
            Type::Secret(_) => return hint(e.pos, "a Secret can't go into a database as it is", "a stored password should be hashed; for anything else, `expose` opens it, which needs `uses secrets`"),
            t => return hint(e.pos, format!("a database can't hold a value of type {t}"), "whole numbers, fractions, text, true and false fit, and an Option of these"),
        };
        self.call_fn(&f, Some((x, e, mark)), &[], None, e.pos)
    }
    fn expr(&mut self, e: &Expr, want: Option<&Type>) -> Res<V> { let x = self.expr_in(e, want)?; if self.is_ruined(&x.ty) { return known(e.pos); } Ok(x) }
    fn expr_in(&mut self, e: &Expr, want: Option<&Type>) -> Res<V> {
        let (pos, line) = (e.pos, e.pos.code());
        Ok(match &e.kind {
            Kind::Int(_) => v(number(&e.kind), Type::Int),
            Kind::Float(_) => v(number(&e.kind), Type::Float),
            Kind::Bool(_) => v(number(&e.kind), Type::Bool),
            Kind::Text(_) | Kind::Binary("+", ..) if want.map_or(false, |w| *w == Type::User(QUERY.into())) && written(e).is_some() => return self.query(written(e).unwrap(), pos),
            Kind::Ready(i) => return Ok(self.ready[*i].take().unwrap()),
            Kind::Text(ps) => {
                if let [Part::Lit(s)] = &ps[..] { return Ok(lit(format!("CT_T({})", cstr(s)), Type::Text)); }
                let mut vs = vec![];
                for p in ps { vs.push(match p { Part::Lit(s) => (lit(format!("CT_T({})", cstr(s)), Type::Text), None, 0), Part::Expr(e) => { let x = self.value(e, None)?; (self.to_text(x, e.pos)?, Some(e), self.changed.len()) } }); }
                for (x, e, mark) in vs.iter_mut() { if let Some(e) = e { self.guard(e, x, *mark); } }
                let a: Vec<A> = vs.iter().map(|x| self.look(&x.0)).collect();
                let n = a.len(); let (code, fx) = self.seq(&a, |x| format!("ct_cat({n}, (ct_text[]){{ {} }})", x.join(", ")));
                V { code, ty: Type::Text, place: None, fx }
            }
            Kind::Name(n) | Kind::Call(n, _) if self.lost(n) => return known(pos),
            Kind::Name(n) => {
                if let Some(t) = self.var(n).filter(|x| x.level < self.held_by.len()).map(|x| x.ty.clone()) {
                    let held = self.held_by.last_mut().unwrap(); if !held.iter().any(|h| h.0 == *n) { held.push((n.clone(), t.clone())); }
                    return Ok(V { code: format!("self_->c_{n}"), ty: t, place: Some(false), fx: PURE });
                }
                if let Some(x) = self.var(n) { return Ok(V { code: x.c.clone(), ty: x.ty.clone(), place: Some(x.owned), fx: PURE }); }
                if let Some(f) = self.resolve(n, pos, |g, f| g.consts.contains_key(f))? { let (t, c) = &self.consts[&f]; return Ok(lit(c.clone(), t.clone())); }
                if let Some(f) = self.resolve(n, pos, |g, f| g.funcs.contains_key(f))? { return self.func_value(&f, want, pos); }
                if self.resolve(n, pos, |g, f| g.interfaces.contains_key(f))?.is_some() { return hint(pos, format!("`{n}` is an interface, not a value"), "call its functions on a value, as in `x.area()`"); }
                if BUILTINS.contains(&n.as_str()) { return hint(pos, format!("`{n}` is built in, so it can't be used as a value"), format!("wrap it, as in `fn(x: Text) = {n}(x)`")); }
                if self.is_module(n) { return hint(pos, format!("`{n}` is a module, not a value"), format!("name something inside it, as in `{n}.something`")); }
                return self.no_variable(n, pos);
            }
            Kind::List(items) => {
                let mut et = match want { Some(Type::List(t)) => Some((**t).clone()), _ => None };
                let mut a = vec![];
                let mut lost = false; for i in items { let Some(x) = self.soft(|g| g.value(i, et.as_ref())) else { lost = true; continue }; a.push((self.own(&x), x.fx)); et = Some(x.ty); } if lost { return known(pos); }
                let Some(et) = et else { return hint(pos, "the type of this empty list is unknown", "write it down, as in `var names: List[Text] = []`") };
                let t = Type::List(Box::new(et.clone())); self.know(&t);
                let (c, m, k) = (ctype(&t), mangle(&t), self.tmp());
                if a.is_empty() { return Ok(v(format!("({c}){{ 0 }}"), t)); }
                // A table of plain values is copied in one piece. C compilers take seconds for a few thousand single steps.
                if let (true, Some(d)) = (items.len() > 8, items.iter().map(|i| match &i.kind { Kind::Int(_) | Kind::Float(_) | Kind::Bool(_) => Some(number(&i.kind)), Kind::Text(p) => match &p[..] { [Part::Lit(s)] if et == Type::Text => Some(format!("{{ {}, {}, 0 }}", cstr(s), s.len())), _ => None }, _ => None }).collect::<Option<Vec<String>>>()) {
                    return Ok(v(format!("({{ static const {} all_{k}[] = {{ {} }}; {} {k} = new_{m}({}, {line}); memcpy({k}.d, all_{k}, sizeof all_{k}); {k}.len = {}; CT_MOVE({k}); }})", ctype(&et), d.join(", "), self.decl(&t), a.len(), a.len()), t));
                }
                let fx = a.iter().fold(PURE, |f, x| f.max(x.1));
                let body: String = a.iter().enumerate().map(|(i, x)| format!("{k}.d[{i}] = {}; {k}.len = {}; ", x.0, i + 1)).collect();
                V { code: format!("({{ {} {k} = new_{m}({}, {line}); {body}CT_MOVE({k}); }})", self.decl(&t), a.len()), ty: t, place: None, fx }
            }
            Kind::Repeat(x, n) => {
                let w = match want { Some(Type::List(t)) => Some((**t).clone()), _ => None };
                let x = self.value(x, w.as_ref())?; let n = self.value(n, Some(&Type::Int))?;
                let t = Type::List(Box::new(x.ty.clone())); self.know(&t);
                let (k, i, s, c0) = (self.tmp(), self.tmp(), self.tmp(), self.own(&x));
                let one = self.dup(&s, &x.ty);
                V { code: format!("({{ {} {s} = {c0}; const int64_t n{i} = {}; {} {k} = new_{}(n{i}, {line}); for (int64_t {i} = 0; {i} < n{i}; {i}++) {k}.d[{i}] = {one}; {k}.len = n{i}; CT_MOVE({k}); }})", self.decl(&x.ty), n.code, self.decl(&t), mangle(&t)), ty: t, place: None, fx: x.fx.max(n.fx).max(STOPS) }
            }
            Kind::Struct(n, fields) => self.make(n, fields, want, pos)?,
            Kind::Var(_) => return hint(pos, "`var` does not belong here", "it goes in front of an argument that a function may change"),
            Kind::Unary("not", a) => { let x = self.value(a, Some(&Type::Bool))?; V { code: format!("(!{})", x.code), ty: Type::Bool, place: None, fx: x.fx } }
            Kind::Unary(_, a) => { let x = self.value(a, None)?; match x.ty { Type::Int => V { code: format!("ct_sub(0, {}, {line})", x.code), ty: Type::Int, place: None, fx: x.fx.max(STOPS) }, Type::Float => V { code: format!("(-{})", x.code), ty: Type::Float, place: None, fx: x.fx }, t => return err(pos, format!("`-` does not work on {t}")) } }
            Kind::Binary(op @ ("and" | "or"), ..) => {
                let (mut at, mut parts) = (e, vec![]); while let Kind::Binary(o, a, b) = &at.kind { if o != op { break; } parts.push(&**b); at = a; } parts.push(at);
                let c = if *op == "and" { "&&" } else { "||" }; let (mut pre, mut code, mut fx) = (String::new(), String::new(), PURE);
                for (k, p) in parts.into_iter().rev().enumerate() {
                    if k > 0 && k % IN_A_ROW == 0 { let t = self.tmp(); let _ = write!(pre, "bool {t} = {code}; "); code = t; }
                    let x = self.value(p, Some(&Type::Bool))?; fx = fx.max(x.fx); if k > 0 { let _ = write!(code, " {c} "); } code += &x.code;
                }
                V { code: if pre.is_empty() { format!("({code})") } else { format!("({{ {pre}{code}; }})") }, ty: Type::Bool, place: None, fx }
            }
            Kind::Binary(..) => {
                // From the left, without going deeper for every operator. What a long one has so far is put aside now and then.
                let (mut at, mut steps) = (e, vec![]); while let Kind::Binary(op, a, b) = &at.kind { if matches!(*op, "and" | "or") { break; } steps.push((*op, &**a, &**b, at.pos)); at = a; }
                let mut x = self.value(at, None)?; let (mut pre, mut fx) = (String::new(), PURE);
                for (k, (op, a, b, pos)) in steps.into_iter().rev().enumerate() {
                    if k > 0 && k % IN_A_ROW == 0 { let t = self.tmp(); let _ = write!(pre, "{} {t} = {}; ", self.decl(&x.ty), x.code); fx = fx.max(x.fx); x = if self.managed(&x.ty) { vfx(format!("CT_MOVE({t})"), x.ty) } else { v(t, x.ty) }; }
                    let mark = self.changed.len();
                    // In a comparison the left side says what an empty list or `Option.None` on the right means.
                    let hint = if matches!(op, "==" | "!=") && matches!(x.ty, Type::List(_) | Type::User(_)) { Some(x.ty.clone()) } else { None };
                    let y = self.expr(b, hint.as_ref())?; self.handled(&y, b.pos)?; if matches!(y.ty, Type::Nothing | Type::Never) { return err(b.pos, "this does not produce a value"); }
                    self.guard(a, &mut x, mark); x = self.arith(op, &x, &y, pos)?;
                }
                if !pre.is_empty() { x = V { code: format!("({{ {pre}{}; }})", x.code), fx: fx.max(x.fx), ..x }; } x
            }
            Kind::If(..) | Kind::Match(..) | Kind::Block(_) => self.branch_value(e, want)?,
            Kind::Index(a, i) => {
                let mut x = self.value(a, None)?; let mark = self.changed.len(); let i = self.value(i, Some(&Type::Int))?;
                let Type::List(et) = x.ty.clone() else { return if x.ty == Type::Text { hint(pos, "Text can't be read with [ ]", "use .slice(start, end) or .byte(i)") } else { err(pos, format!("{} can't be read with [ ]", x.ty)) } };
                self.guard(a, &mut x, mark);
                // An element of a list that is about to be released has to be held on its own.
                let (temp, dup) = (x.place.is_none(), if x.place.is_none() && self.managed(&et) { format!("dup_{}", mangle(&et)) } else { String::new() });
                let (code, fx) = self.seq(&[self.look(&x), self.look(&i)], |y| format!("{dup}({0}.d[ct_ix({1}, {0}.len, {line})])", y[0], y[1]));
                V { code, ty: *et, place: if temp { None } else { Some(false) }, fx: fx.max(STOPS) }
            }
            Kind::Field(a, f) => {
                if let Some(p) = self.path(a) {
                    if let Some(t) = self.resolve(&p, pos, |g, f| g.defs.contains_key(f))? { if let Shape::Enum(_) = self.defs[&t].def.shape { return self.variant(&t, f, &[], want, pos); } }
                    if let Some(c) = self.resolve(&format!("{p}.{f}"), pos, |g, f| g.consts.contains_key(f))? { let (t, c) = &self.consts[&c]; return Ok(lit(c.clone(), t.clone())); }
                    if let Some(x) = self.resolve(&format!("{p}.{f}"), pos, |g, f| g.funcs.contains_key(f))? { return self.func_value(&x, want, pos); }
                    if self.is_module(&p) { return err(pos, format!("the module `{p}` has no shared constant or function named `{f}`")); }
                }
                let x = self.value(a, None)?;
                if f == "len" && matches!(x.ty, Type::List(_) | Type::Text) { let (code, fx) = self.seq(&[self.look(&x)], |y| format!("{}.len", y[0])); return Ok(V { code, ty: Type::Int, place: None, fx }); }
                if f == "len" { if let Type::User(n) = &x.ty { let m = format!("{}.len", self.insts[n].0); if self.funcs.contains_key(&m) && !self.structs.get(n).map_or(false, |s| s.iter().any(|x| x.0 == "len")) { let mark = self.changed.len(); return self.call_fn(&m, Some((x, a, mark)), &[], want, pos); } } }
                self.take_field(x, f, pos)?
            }
            Kind::Try(a) => {
                let x = self.expr(a, want)?; let Type::Fallible(t) = &x.ty else { return hint(pos, "`try` is not needed here", "this can't fail") };
                let c = self.fallible_ret(pos, "try")?; let k = self.tmp();
                vfx(format!("({{ {} {k} = {}; if (__builtin_expect(!!{k}.e, 0)) return ({c}){{ .e = {k}.e }}; {k}.v; }})", ctype(&x.ty), x.code), (**t).clone())
            }
            Kind::Catch(a, h) => {
                let x = self.expr(a, want)?; let Type::Fallible(t) = &x.ty else { return hint(pos, "`catch` is not needed here", "this can't fail") };
                let (k, r, t) = (self.tmp(), self.tmp(), (**t).clone());
                let (hc, ht) = match h {
                    Handler::Value(d) => { let d = self.value(d, Some(&t))?; (format!("{{ CT_CLEAN(drop_T) ct_text ignored = ct_take_error({k}.e); }}\n{r} = {};\n", self.own(&d)), t.clone()) }
                    Handler::Block(n, b) => { self.scopes.push(HashMap::new()); let c = self.bind(n, Type::Text, false, true, pos)?; let q = if t == Type::Nothing { self.stmts(b, None, None) } else { self.stmts(b, Some(&r), Some(&t)) }; self.scopes.pop(); let (bc, bt) = q?; (format!("CT_CLEAN(drop_T) ct_text {c} = ct_take_error({k}.e); (void){c};\n{bc}"), bt) }
                };
                if ht != Type::Never { if ht == Type::Nothing && t != Type::Nothing { return hint(pos, format!("this `catch` must give a value of type {t}"), "end the block with a fallback value, or leave with return, fail or break"); } if t != Type::Nothing { self.fit(&ht, &t, pos)?; } }
                vfx(format!("({{ {} {k} = {}; {} {r} = {k}.v;\nif (__builtin_expect(!!{k}.e, 0)) {{\n{hc}}}\n{r}; }})", ctype(&x.ty), x.code, ctype(&t)), t)
            }
            Kind::Method(a, m, args) => {
                if let Some(p) = self.path(a) {
                    let t = self.resolve(&p, pos, |g, f| g.defs.contains_key(f))?;
                    if let Some(Shape::Enum(v)) = t.as_ref().map(|t| &self.defs[t].def.shape) { if v.iter().any(|v| v.0 == *m) { return self.variant(&t.unwrap(), m, args, want, pos); } }
                    if let Some(f) = self.resolve(&format!("{p}.{m}"), pos, |g, f| g.funcs.contains_key(f))? { return self.call_fn(&f, None, args, want, pos); }
                    if let Some(t) = t { return if let Shape::Enum(_) = self.defs[&t].def.shape { self.variant(&t, m, args, want, pos) } else { err(pos, format!("`{p}` has no function named `{m}`")) }; }
                    if self.is_module(&p) { return err(pos, format!("the module `{p}` has no shared function named `{m}`")); }
                }
                let mut fixed = None;
                if m == "push" || m == "pop" { match self.target(a) {
                    // A type of one's own may have a `push` that changes nothing. Below, it turns out whether this is a list.
                    Err(e) => fixed = Some(e),
                    Ok((lv, t)) => if let Type::List(et) = &t {
                        if args.len() != (m == "push") as usize { return err(pos, format!("`{m}` takes {} value(s)", (m == "push") as usize)); }
                        let (c, k) = (ctype(&t), self.tmp());
                        if m == "pop" { return Ok(vfx(format!("({{ {c} *{k} = &{lv}; uniq_{}({k}); {k}->d[{k}->len = ct_ix({k}->len - 1, {k}->len, {line})]; }})", mangle(&t)), (**et).clone())); }
                        let x = self.value(&args[0], Some(et))?;
                        return Ok(vfx(format!("({{ {} {k} = {}; push_{}(&{lv}, CT_MOVE({k})); }})", self.decl(et), self.own(&x), mangle(&t)), Type::Nothing));
                    }
                } }
                let mut x = self.value(a, None)?; let mark = self.changed.len();
                if let (Some(e), Type::List(_)) = (fixed, &x.ty) { return Err(e); }
                let here = (pos.file, pos.line, pos.col);
                if let Type::Param(k) = &x.ty {
                    let asks: Vec<String> = self.pcons.get(k).into_iter().flatten().filter(|c| self.asked.contains_key(&format!("{c}.{m}"))).cloned().collect();
                    if let [a, b, ..] = &asks[..] { return hint(pos, format!("both `{}` and `{}` ask for `{m}`, so it is not clear which is meant", pretty(a), pretty(b)), "give one of them another name"); }
                    if let [c] = &asks[..] { self.picked.insert(here, None); return self.call_fn(&format!("{c}.{m}"), Some((x, a, mark)), args, want, pos); }
                    let Some(f) = self.find_method(&x.ty, m, pos)? else { return hint(pos, format!("`{}` could be anything, so it may not have `{m}`", x.ty), format!("ask for an interface that has `{m}`, as in `{}: Shape`", x.ty)) };
                    self.picked.insert(here, Some(f));
                } else if let Some(p) = self.picked.get(&here).cloned() {
                    let f = match (p, &x.ty) { (Some(f), _) => f, (None, Type::User(n)) => format!("{}.{m}", self.insts[n].0), _ => unreachable!() };
                    return self.call_fn(&f, Some((x, a, mark)), args, want, pos);
                }
                // A function kept in a field, unless the type has a function of its own by that name.
                if let Type::User(n) = &x.ty { if self.structs.get(n).map_or(false, |s| s.iter().any(|f| f.0 == *m && matches!(f.1, Type::Func(..)))) && !self.funcs.contains_key(&format!("{}.{m}", self.insts[n].0)) { let f = self.take_field(x, m, pos)?; return self.call_value(f, a, mark, args, m, pos); } }
                let sig: Option<(&[Type], Type, &str)> = match (&x.ty, m.as_str()) {
                    (Type::Text, "slice") => Some((&[Type::Int, Type::Int], Type::Text, "ct_slice(@, L)")), (Type::Text, "byte") => Some((&[Type::Int], Type::Int, "ct_byte(@, L)")),
                    (Type::Text, "trim") => Some((&[], Type::Text, "ct_trim(@)")), (Type::Text, "find") => Some((&[Type::Text], Type::Int, "ct_find(@)")),
                    (Type::Text, "split") => Some((&[Type::Text], Type::List(Box::new(Type::Text)), "ct_split(@, L)")),
                    (Type::Text, "parse_int") => Some((&[], Type::Fallible(Box::new(Type::Int)), "({ ty_FI q = { 0 }; ct_text m = ct_parse_int(@, &q.v); if (m.len) q.e = ct_fail(m); q; })")),
                    (Type::Text, "parse_float") => Some((&[], Type::Fallible(Box::new(Type::Float)), "({ ty_FD q = { 0 }; ct_text m = ct_parse_float(@, &q.v); if (m.len) q.e = ct_fail(m); q; })")),
                    (Type::List(t), "join") if **t == Type::Text => Some((&[Type::Text], Type::Text, "ct_join(@)")),
                    _ => None,
                };
                if let Some((ps, ret, tpl)) = sig {
                    if args.len() != ps.len() { return err(pos, format!("`{m}` takes {} value(s), but got {}", ps.len(), args.len())); }
                    self.know(&ret);
                    let mut ys = vec![];
                    for (a, t) in args.iter().zip(ps) { ys.push((self.value(a, Some(t))?, self.changed.len())); }
                    for (e, (y, mark)) in args.iter().zip(ys.iter_mut()) { self.guard(e, y, *mark); }
                    self.guard(a, &mut x, mark);
                    let l: Vec<A> = std::iter::once(&x).chain(ys.iter().map(|y| &y.0)).map(|y| self.look(y)).collect();
                    let (code, fx) = self.seq(&l, |y| tpl.replace("L)", &format!("{line})")).replace('@', &y.join(", ")));
                    return Ok(V { code, ty: ret, place: None, fx: if tpl.contains("L)") { fx.max(STOPS) } else { fx } });
                }
                let Some(f) = self.find_method(&x.ty, m, pos)? else {
                    let base = format!("{}.", match &x.ty { Type::User(n) => self.insts[n].0.clone(), Type::List(_) => qual(PRELUDE, "List"), Type::Text => qual(PRELUDE, "Text"), _ => "?".into() });
                    let more: &[&str] = match &x.ty { Type::Text => &["slice", "byte", "trim", "find", "split", "parse_int", "parse_float"], Type::List(_) => &["push", "pop", "join"], _ => &[] };
                    let msg = format!("{} has no method `{m}`", x.ty); return match Self::near(m, self.funcs.keys().filter_map(|k| k.strip_prefix(&base)).chain(more.iter().copied())) { Some(x) => hint(pos, msg, format!("did you mean `{x}`?")), None => err(pos, msg) };
                };
                self.call_fn(&f, Some((x, a, mark)), args, want, pos)?
            }
            Kind::Call(n, args) if matches!(self.var(n), Some(Var { ty: Type::Func(..), .. })) => {
                let f = Expr { pos, kind: Kind::Name(n.clone()) }; let x = self.expr(&f, None)?; let mark = self.changed.len(); self.call_value(x, &f, mark, args, n, pos)?
            }
            Kind::Call(n, args) => self.call(n, args, want, pos)?,
            Kind::Apply(f, args) => {
                let x = self.value(f, None)?; if !matches!(x.ty, Type::Func(..)) { return err(pos, format!("{} is not a function, so it can't be called", x.ty)); }
                let mark = self.changed.len(); self.call_value(x, f, mark, args, "this function", pos)?
            }
            Kind::Lambda { .. } => self.lambda(e, match want { Some(Type::Func(a, r)) => Some((a.iter().cloned().map(Some).collect(), Some((**r).clone()))), _ => None })?,
        })
    }
    fn take_field(&mut self, x: V, f: &str, pos: Pos) -> Res<V> {
        let t = self.field(&x.ty, f, pos)?;
        let dup = if x.place.is_none() && self.managed(&t) { format!("dup_{}", mangle(&t)) } else { String::new() };
        let (code, fx) = self.seq(&[self.look(&x)], |y| if dup.is_empty() { format!("{}.f_{f}", y[0]) } else { format!("{dup}({}.f_{f})", y[0]) });
        Ok(V { code, ty: t, place: if x.place.is_some() { Some(false) } else { None }, fx })
    }

    // ---- functions as values ----
    /// Calls a function value. `e` is where it came from, in case an argument changes that variable.
    fn call_value(&mut self, mut x: V, e: &Expr, mark: usize, args: &[Expr], who: &str, pos: Pos) -> Res<V> {
        let Type::Func(ps, r) = x.ty.clone() else { unreachable!() };
        if args.len() != ps.len() { return err(pos, format!("`{who}` takes {} value(s), but got {}", ps.len(), args.len())); }
        let mut ys = vec![];
        for (a, t) in args.iter().zip(&ps) {
            if let Kind::Var(_) = a.kind { return hint(a.pos, format!("`{who}` does not change this value"), "remove `var`"); }
            ys.push((self.value(a, Some(t))?, self.changed.len()));
        }
        for (a, (y, m)) in args.iter().zip(ys.iter_mut()) { self.guard(a, y, *m); }
        self.guard(e, &mut x, mark);
        // The result may keep storage that an argument lent it.
        if self.holds_list(&r, &mut BTreeSet::new()) { for (y, _) in &ys { self.shared.insert(y.code.clone()); } }
        let l: Vec<A> = std::iter::once(&x).chain(ys.iter().map(|y| &y.0)).map(|y| self.look(y)).collect(); let (c, k) = (ctype(&x.ty), self.tmp());
        let (code, _) = self.seq(&l, |y| format!("({{ {c} {k} = {}; {k}.call({}); }})", y[0], std::iter::once(format!("{k}.env")).chain(y[1..].iter().cloned()).collect::<Vec<_>>().join(", ")));
        Ok(vfx(code, *r))
    }
    /// `rt_alone(work)`: does it as a task of its own, so that a mistake which would stop the program comes back as an error.
    fn alone(&mut self, args: &[Expr], pos: Pos) -> Res<V> {
        let [f] = args else { return err(pos, "`rt_alone` takes 1 value") }; let f = self.value(f, None)?;
        let Type::Func(ps, r) = &f.ty else { return err(pos, "`rt_alone` takes a function") }; if !ps.is_empty() || !matches!(**r, Type::Fallible(_)) { return err(pos, "`rt_alone` takes a function that may fail") }
        let ret = (**r).clone(); self.know(&ret); self.sys.insert("rt_tasks"); self.sys.insert("rt_alone"); self.n += 1; let id = self.n; let (cf, cr) = (ctype(&f.ty), ctype(&ret)); let Type::Fallible(gives) = &ret else { unreachable!() }; let keeps = self.managed(gives);
        self.lambdas.push((format!("static {cr} alone_{id}({cf} f);\n"), format!("struct by_{id} {{ {cf} f; {cr} r; }};
static int one_{id}(void *all, int64_t i) {{ struct by_{id} *x = all; (void)i; x->r = x->f.call(x->f.env); return x->r.e != NULL; }}
static {cr} alone_{id}({cf} f) {{
  struct by_{id} x = {{ f }}; ct_end end = {{ 0 }};
#ifdef CT_POOLS
  ct_pool pool; ct_pool_start(&pool); ct_run_tasks(1, 1, one_{id}, &x, &end); bool crashed = end.state == CT_TRAPPED; if (crashed) x.r = ({cr}){{ 0 }}; x.r.e = ct_pool_end(&pool, crashed, {keeps}, x.r.e);
#else
  ct_run_tasks(1, 1, one_{id}, &x, &end);
#endif
  if (end.state == CT_TRAPPED) {{ {cr} r = {{ 0 }}; r.e = ct_stop_text(end); return r; }} return x.r;
}}
")));
        let a = [self.look(&f)]; let (code, _) = self.seq(&a, |x| format!("alone_{id}({})", x.join(", "))); Ok(vfx(code, ret))
    }
    /// Values that tasks share: `rt_cell_new(value)`, `rt_cell_get(id, [])` with an empty list of the same type, and `rt_cell_set(id, value,
    /// seen)`, which does nothing and says so if the value has been changed since `seen`, unless that is 0. `rt_cell_look(id, [], work)`
    /// lends the value to `work` without a copy. Only what `work` gives back is copied.
    fn cell(&mut self, n: &str, args: &[Expr], pos: Pos) -> Res<V> {
        let int = Some(&Type::Int); self.sys.insert("rt_cell"); self.n += 1; let id = self.n; let fail = |t: Type| Type::Fallible(Box::new(t)); let mut work = None;
        let (a, t, ret) = match (n, args) {
            ("rt_cell_new", [x]) => { let x = self.value(x, None)?; (vec![self.give(&x)], x.ty.clone(), fail(Type::Int)) }
            ("rt_cell_get", [c, none]) => { let (c, l) = (self.value(c, int)?, self.value(none, None)?); let Type::List(t) = l.ty.clone() else { return err(pos, "`rt_cell_get` takes a number and a list") }; (vec![self.look(&c), self.look(&l)], (*t).clone(), fail(*t)) }
            ("rt_cell_set", [c, x, seen]) => { let (c, x, s) = (self.value(c, int)?, self.value(x, None)?, self.value(seen, int)?); (vec![self.look(&c), self.give(&x), self.look(&s)], x.ty.clone(), fail(Type::Bool)) }
            ("rt_cell_look", [c, none, f]) => {
                let (c, l, f) = (self.value(c, int)?, self.value(none, None)?, self.value(f, None)?); let Type::List(t) = l.ty.clone() else { return err(pos, "`rt_cell_look` takes a number, a list and a function") };
                let Type::Func(ps, r) = f.ty.clone() else { return err(pos, "`rt_cell_look` takes a function") }; if ps.len() != 1 || ps[0] != *t || !matches!(*r, Type::Fallible(_)) { return err(pos, "`rt_cell_look` takes a function of this value that may fail") }
                if self.holds_func(&r, &mut BTreeSet::new()) { let Type::Fallible(g) = &*r else { unreachable!() }; return hint(pos, format!("tasks can't share {g}, because it holds a function"), "give back the values that the function needs instead"); }
                work = Some(ctype(&f.ty)); (vec![self.look(&c), self.look(&l), self.look(&f)], (*t).clone(), (*r).clone())
            }
            _ => return err(pos, format!("there is no `{n}` like this")),
        };
        if self.holds_func(&t, &mut BTreeSet::new()) { return hint(pos, format!("tasks can't share {t}, because it holds a function"), "share the values that the function needs instead"); }
        self.know(&t); self.know(&ret); let (c, m, cr, deep) = (ctype(&t), mangle(&t), ctype(&ret), self.managed(&t));
        // Where the program goes on after a crash, everybody works with copies of their own, because nobody could tell what a task that has
        // crashed had a count on.
        let (drop, dup, apart) = if deep { (format!("drop_{m}(v); "), format!("dup_{m}(*(({c} *)x->value))"), format!("#ifdef CT_POOLS\n  {{ ct_pool *in = ct_pool_now; ct_pool_now = &CT_VIEWED(p)->blocks; {c} mine = copy_{m}(v); ct_pool_now = in; drop_{m}(&v); v = mine; }}\n#endif\n")) }
            else { (String::new(), format!("*(({c} *)x->value)"), String::new()) };
        let head = match n { "rt_cell_new" => format!("static {cr} cell_{id}({c} v)"), "rt_cell_get" => format!("static {cr} cell_{id}(int64_t id, ty_L{m} none)"), "rt_cell_look" => format!("static {cr} cell_{id}(int64_t id, ty_L{m} none, {} f)", work.clone().unwrap_or_default()), _ => format!("static {cr} cell_{id}(int64_t id, {c} v, int64_t seen)") };
        let kill = format!("static void killcell_{id}(void *p) {{ {c} *v = p; {drop}(void)v; ct_raw_free(CT_VIEWED(p)); }}\n"); let fresh = format!("  {c} *p = ct_cell_room_for(sizeof *p, killcell_{id});\n{apart}  *p = v;");
        let body = match n {
            "rt_cell_new" => format!("{kill}{head} {{\n  {cr} r = {{ 0 }};\n{fresh} r.v = ct_cell_new(p); if (!r.v) {{ ct_cell_leave(p); r.e = ct_fail(CT_T(\"there are too many shared values\")); }} return r;\n}}\n"),
            "rt_cell_look" => {
                let Type::Fallible(gives) = &ret else { unreachable!() }; let g = mangle(gives); let own = if self.managed(gives) { format!("if (!r.e) {{ {} mine = copy_{g}(r.v); drop_{g}(&r.v); r.v = mine; }} ", ctype(gives)) } else { String::new() };
                format!("{head} {{\n  {cr} r = {{ 0 }}; {c} *v = NULL; (void)none; CT_CELLS(ct_cell *x = ct_cell_of(id); if (x) {{ v = x->value; __atomic_add_fetch(&CT_VIEWED(v)->users, 1, __ATOMIC_RELAXED); }});\n  if (!v) {{ r.e = ct_fail(CT_OVER); return r; }}\n#if defined(CT_HANDS) && !defined(__wasm__)\n  ct_hold *h = ct_take_hold(ct_look_back, v, NULL);\n#endif\n  r = f.call(f.env, *v);\n#ifdef CT_POOLS\n  {own}if (r.e) {{ ct_text t = ct_take_error(r.e); r.e = ct_fail(copy_T(t)); drop_T(&t); }}\n#endif\n#if defined(CT_HANDS) && !defined(__wasm__)\n  ct_put_back(h);\n#else\n  ct_cell_leave(v);\n#endif\n  return r;\n}}\n")
            }
            "rt_cell_get" => {
                let count = format!("CT_CELLS(ct_cell *x = ct_cell_of(id); if (x) {{ there = true; r.v = {dup}; }});\n");
                let take = if deep { format!("#ifdef CT_POOLS\n  void *v = NULL; CT_CELLS(ct_cell *x = ct_cell_of(id); if (x) {{ v = x->value; __atomic_add_fetch(&CT_VIEWED(v)->users, 1, __ATOMIC_RELAXED); }});\n  if (v) {{ there = true; ct_hold *h = ct_take_hold(ct_look_back, v, NULL); r.v = copy_{m}(*({c} *)v); ct_put_back(h); }}\n#else\n  {count}#endif\n") } else { format!("  {count}") };
                format!("{head} {{\n  {cr} r = {{ 0 }}; bool there = false; (void)none;\n{take}  if (!there) r.e = ct_fail(CT_OVER); return r;\n}}\n")
            }
            _ => format!("{kill}{head} {{\n  {cr} r = {{ 0 }}; bool there = false;\n{fresh} void *old = p; CT_CELLS(ct_cell *x = ct_cell_of(id); if (x) {{ there = true; if (!seen || x->seen == seen) {{ old = x->value; x->value = p; x->seen++; r.v = true; }} }}); ct_cell_leave(old); if (!there) r.e = ct_fail(CT_OVER); return r;\n}}\n"),
        };
        self.lambdas.push((format!("{head};\n"), body)); if let Type::User(_) | Type::Int | Type::Float | Type::Bool | Type::Text | Type::List(_) | Type::Secret(_) = t { self.know(&Type::List(Box::new(t))); }
        let (code, _) = self.seq(&a, |x| format!("cell_{id}({})", x.join(", "))); Ok(vfx(code, ret))
    }
    fn holds_func(&self, t: &Type, seen: &mut BTreeSet<String>) -> bool {
        match t { Type::Func(..) => true, Type::List(t) | Type::Secret(t) | Type::Fallible(t) => self.holds_func(t, seen),
            Type::User(n) => seen.insert(n.clone()) && (self.structs.get(n).map_or(false, |f| f.iter().any(|(_, t)| self.holds_func(t, seen))) || self.enums.get(n).map_or(false, |vs| vs.iter().any(|(_, ts)| ts.iter().any(|t| self.holds_func(t, seen))))), _ => false }
    }
    /// Functions that copy a value with everything it holds.
    fn emit_copies(&self, all: &[Type], fns: &mut String) {
        fns.push_str("#ifdef CT_POOLS\nstatic inline ct_text copy_T(ct_text v) { return v.o ? ct_copy_text(v.p, v.len) : v; }\n");
        let all: Vec<&Type> = all.iter().filter(|t| matches!(t, Type::List(_) | Type::User(_)) && self.managed(t) && !self.holds_func(t, &mut BTreeSet::new())).collect();
        for t in &all { let _ = writeln!(fns, "static {0} copy_{1}({0} v);", ctype(t), mangle(t)); }
        for t in &all {
            let (c, m, mut s) = (ctype(t), mangle(t), String::new());
            match t {
                Type::List(e) => { let one = if self.managed(e) { format!("copy_{}(v.d[i])", mangle(e)) } else { "v.d[i]".into() }; let _ = write!(s, " {c} r = new_{m}(v.len, 0); for (int64_t i = 0; i < v.len; i++) r.d[i] = {one}; r.len = v.len; v = r;"); }
                Type::User(n) => if let Some(f) = self.structs.get(n) { for (f, ft) in f { if self.managed(ft) { let _ = write!(s, " v.f_{f} = copy_{}(v.f_{f});", mangle(ft)); } } } else {
                    for (i, (_, ts)) in self.enums[n].iter().enumerate() { for (k, ft) in ts.iter().enumerate() {
                        let (fm, at) = (mangle(ft), format!("v.u.v{i}.a{k}")); let deep = |x: String| if self.managed(ft) { format!("copy_{fm}({x})") } else { x };
                        if self.boxed(ft, n) { let _ = write!(s, " if (v.tag == {i} && {at}) {at} = mk_{fm}({});", deep(format!("{at}->v"))); } else if self.managed(ft) { let _ = write!(s, " if (v.tag == {i}) {at} = {};", deep(at.clone())); }
                    } }
                },
                _ => {}
            }
            let _ = writeln!(fns, "static {c} copy_{m}({c} v) {{{s} return v; }}");
        }
        fns.push_str("#endif\n");
    }
    /// `rt_tasks(values, most, work)`: does the work for every value, several at once. The engine is in `runtime/codi_tasks.h`.
    fn tasks(&mut self, args: &[Expr], pos: Pos) -> Res<V> {
        let [l, most, f] = args else { return err(pos, "`rt_tasks` takes 3 values") }; let (l, most, f) = (self.value(l, None)?, self.value(most, Some(&Type::Int))?, self.value(f, None)?);
        let (Type::List(t), Type::Func(_, r)) = (&l.ty, &f.ty) else { return err(pos, "`rt_tasks` takes a list and a function") }; let Type::Fallible(u) = &**r else { return err(pos, "`rt_tasks` takes a function that may fail") };
        let (t, u) = ((**t).clone(), (**u).clone()); let lu = Type::List(Box::new(u.clone())); let ret = Type::Fallible(Box::new(lu.clone())); self.know(&lu); self.know(&ret); self.sys.insert("rt_tasks"); self.n += 1; let id = self.n;
        let (cu, cr, cret, mlu) = (ctype(&u), ctype(r), ctype(&ret), mangle(&lu)); let gone = if self.managed(&u) { format!("drop_{}(&x.out[i].v);", mangle(&u)) } else { "(void)0;".into() };
        let head = format!("static {cret} tasks_{id}({} l, int64_t most, {} f)", ctype(&Type::List(Box::new(t))), ctype(&f.ty));
        self.lambdas.push((format!("{head};\n"), format!("struct all_{id} {{ {} l; {} f; struct {{ {cu} v; ct_text *e; }} *out; }};
static int one_{id}(void *all, int64_t i) {{ struct all_{id} *x = all; {cr} r = x->f.call(x->f.env, x->l.d[i]); x->out[i].v = r.v; x->out[i].e = r.e; return r.e != NULL; }}
{head} {{
  {cret} r = {{ 0 }}; if (!l.len) return r;
  struct all_{id} x = {{ l, f, ct_alloc(ct_count(l.len, sizeof *x.out, 0)) }}; ct_end *ends = ct_alloc(ct_count(l.len, sizeof *ends, 0)); for (int64_t i = 0; i < l.len; i++) ends[i].state = CT_SKIPPED;
  int64_t first = ct_run_tasks(l.len, most, one_{id}, &x, ends);
  if (first == l.len) {{ r.v = new_{mlu}(l.len, 0); for (int64_t i = 0; i < l.len; i++) r.v.d[i] = x.out[i].v; r.v.len = l.len; }}
  else {{
    for (int64_t i = 0; i < l.len; i++) {{ if (ends[i].state == CT_DONE) {{ {gone} }} if (ends[i].state == CT_FAILED && i != first) {{ ct_text t = ct_take_error(x.out[i].e); drop_T(&t); }} }}
    if (ends[first].state == CT_TRAPPED) ct_trap(ends[first].what, ends[first].at);
    r.e = x.out[first].e;
  }}
  ct_free(x.out); ct_free(ends); return r;
}}
", ctype(&l.ty), ctype(&f.ty))));
        // What comes back may be part of what went in.
        self.shared.insert(l.code.clone());
        let a = [self.look(&l), self.look(&most), self.look(&f)]; let (code, _) = self.seq(&a, |x| format!("tasks_{id}({})", x.join(", "))); Ok(vfx(code, ret))
    }
    /// A value that calls a named function.
    pub fn wrap_fn(&mut self, cname: &str, t: Type) -> V {
        let Type::Func(ps, r) = &t else { unreachable!() }; self.know(&t); self.n += 1; let name = format!("lam_{}", self.n);
        let head = format!("static {} {name}(void *env{})", ctype(r), ps.iter().enumerate().map(|(i, t)| format!(", {} a{i}", ctype(t))).collect::<String>());
        self.lambdas.push((format!("{head};\n"), format!("{head} {{ (void)env; return fn_{cname}({}); }}\n\n", (0..ps.len()).map(|i| format!("a{i}")).collect::<Vec<_>>().join(", "))));
        v(format!("(({}){{ {name}, 0 }})", ctype(&t)), t)
    }
    /// A function without a name. `want`: the types its place asks for, where they are known.
    pub fn lambda(&mut self, e: &Expr, want: Option<(Vec<Option<Type>>, Option<Type>)>) -> Res<V> {
        let Kind::Lambda { params, ret, body, short } = &e.kind else { unreachable!() }; let pos = e.pos; let may_try = std::mem::take(&mut self.may_try);
        if let Some((w, _)) = &want { if w.len() != params.len() { return err(pos, format!("this function should take {} value(s), but it takes {}", w.len(), params.len())); } }
        let mut ps = vec![];
        for (i, p) in params.iter().enumerate() {
            ps.push(match (&p.ty, want.as_ref().and_then(|w| w.0[i].clone())) { (Some(t), _) => self.globalize(t, p.pos)?, (None, Some(t)) => t, _ => return hint(p.pos, format!("can't tell what type `{}` has here", p.name), format!("write it down, as in `fn({}: Int)`", p.name)) });
        }
        let mut ret = match ret { Some(t) => Some(self.globalize(t, pos)?), None => want.as_ref().and_then(|w| w.1.clone()) };
        if !short && ret.is_none() && want.is_some() { return hint(pos, "this function does not say what it returns", "write it down, as in `fn(x) -> Int { ... }`"); }
        // Its body starts afresh, but still sees the variables around it.
        let inside = if may_try && ret.is_none() { Some(Type::Fallible(Box::new(Type::Nothing))) } else { ret.clone() };
        let (loops, frozen, outer) = (std::mem::take(&mut self.loops), std::mem::take(&mut self.frozen), std::mem::replace(&mut self.ret, inside)); let bare = self.bare.take();
        self.held_by.push(vec![]); self.scopes.push(HashMap::new());
        let r = (|| {
            let mut cs = String::new(); for (p, t) in params.iter().zip(&ps) { let c = self.bind(&p.name, t.clone(), false, false, p.pos)?; let _ = write!(cs, ", {} {c}", ctype(t)); }
            let code = match (&body[..], &ret) {
                ([Stmt { kind: StmtKind::Expr(b), .. }], None) if *short => {
                    let x = self.expr(b, None)?; if let (Some(p), false) = (self.bare, matches!(x.ty, Type::Never | Type::Nothing)) { return hint(p, "this function does not say what it returns", format!("in one place it gives {}, and here nothing; give a value here as well", x.ty)); }
                    let code = match &x.ty {
                        Type::Never => return hint(b.pos, "this function does not say what it returns", "write it down, as in `fn(x: Int) -> Int = ...`"),
                        Type::Nothing => format!("{};\nreturn 0;\n", x.code), Type::Fallible(_) => format!("return {};\n", x.code), _ => format!("return {};\n", self.own(&x)) };
                    ret = Some(x.ty); code
                }
                _ => {
                    let b = match &body[..] { [Stmt { pos, kind: StmtKind::Expr(b) }] if *short && ret != Some(Type::Nothing) => vec![Stmt { pos: *pos, kind: StmtKind::Return(Some(b.clone())) }], b => b.to_vec() };
                    let (mut code, t) = self.stmts(&b, None, None)?; let r = ret.get_or_insert(Type::Nothing).clone();
                    if t != Type::Never { self.finish(&mut code, &r, "this function", pos)?; } code
                }
            };
            Ok((cs, code))
        })();
        self.scopes.pop(); let held = self.held_by.pop().unwrap(); self.loops = loops; self.frozen = frozen; self.ret = outer; self.bare = bare;
        let ((cs, code), ret) = (r?, ret.unwrap()); let code = self.settle(&code);
        let t = Type::Func(ps, Box::new(ret.clone())); self.know(&t); self.n += 1; let id = self.n;
        let head = format!("static {} lam_{id}(void *env{cs})", ctype(&ret));
        if held.is_empty() { self.lambdas.push((format!("{head};\n"), format!("{head} {{\n(void)env;\n{code}}}\n\n"))); return Ok(v(format!("(({}){{ lam_{id}, 0 }})", ctype(&t)), t)); }
        // It holds a copy of each outside value it uses, taken now.
        let k = self.tmp(); let (mut fields, mut drops, mut fill) = (String::new(), String::new(), String::new());
        for (n, t) in &held {
            let x = self.expr(&Expr { pos, kind: Kind::Name(n.clone()) }, None)?; let _ = write!(fill, "{k}->c_{n} = {}; ", self.own(&x));
            let _ = write!(fields, " {} c_{n};", ctype(t)); if self.managed(t) { let _ = write!(drops, "drop_{}(&e->c_{n}); ", mangle(t)); }
        }
        self.lambdas.push((format!("struct env_{id} {{ ct_env h;{fields} }};\nstatic void killenv_{id}(void *p, int64_t len) {{ struct env_{id} *e = p; (void)len; {drops}ct_free(e); }}\n{head};\n"),
            format!("{head} {{\nstruct env_{id} *self_ = (struct env_{id} *)env;\n{code}}}\n\n")));
        Ok(vfx(format!("({{ struct env_{id} *{k} = ct_alloc(sizeof *{k}); {k}->h = (ct_env){{ 1, killenv_{id} }}; {fill}({}){{ lam_{id}, &{k}->h }}; }})", ctype(&t)), t))
    }
    fn call(&mut self, n: &str, args: &[Expr], want: Option<&Type>, pos: Pos) -> Res<V> {
        let line = pos.code(); let me = self.fname.clone();
        if n == "hash" && self.cur.starts_with("std.") {
            let [e] = args else { return err(pos, "`hash` takes 1 value") }; let x = self.value(e, None)?;
            if !self.supports(&x.ty, "Key", &mut BTreeSet::new()) { return err(pos, format!("{} can't be used as a key", x.ty)); }
            let h = self.hash_code(&x.ty, "@1"); let (code, fx) = self.seq(&[self.look(&x)], |y| h.replace("@1", &y[0])); return Ok(V { code, ty: Type::Int, place: None, fx });
        }
        if n == "rt_tasks" && self.cur.starts_with("std.") { return self.tasks(args, pos); }
        if n == "rt_alone" && self.cur.starts_with("std.") { return self.alone(args, pos); }
        if n.starts_with("rt_cell_") && system(n).is_none() && self.cur.starts_with("std.") { return self.cell(n, args, pos); }
        if let (Some((c, ps, ret, eff)), true) = (system(n), self.cur.starts_with("std.")) {
            if args.len() != ps.len() { return err(pos, format!("`{n}` takes {} value(s)", ps.len())); }
            if !eff.is_empty() { self.need(eff, n, pos)?; for one in parts(eff) { self.reach.entry(me.clone()).or_default().push((one.into(), n.into(), line)); } }
            let mut a = vec![]; for (x, t) in args.iter().zip(&ps) { let y = self.value(x, Some(t))?; a.push(self.look(&y)); }
            self.know(&ret); for p in &ps { self.know(p); } self.sys.insert(c);
            let (code, fx) = self.seq(&a, |x| format!("{c}({})", x.join(", "))); return Ok(V { code, ty: ret, place: None, fx: if eff.is_empty() { fx.max(STOPS) } else { ACTS } });
        }
        if BUILTINS.contains(&n) {
            let count = match n { "clock_ms" => 0, "write_file" | "wrap_add" | "wrap_mul" => 2, _ => 1 };
            if args.len() != count { return err(pos, format!("`{n}` takes {count} value(s), but got {}", args.len())); }
            let eff = match n { "print" | "print_error" => "io", "clock_ms" => "clock", "read_file" => "fs.read", "write_file" => "fs.write", "expose" => "secrets", _ => "" };
            if !eff.is_empty() { self.need(eff, n, pos)?; self.reach.entry(me).or_default().push((eff.into(), n.into(), line)); }
            let need = match n { "read_file" | "write_file" => Some(Type::Text), "sqrt" | "to_int" => Some(Type::Float), "to_float" | "wrap_add" | "wrap_mul" => Some(Type::Int), _ => None };
            let (mut a, mut marks) = (vec![], vec![]); for x in args { a.push(self.value(x, need.as_ref())?); marks.push(self.changed.len()); }
            for (i, e) in args.iter().enumerate() { self.guard(e, &mut a[i], marks[i]); }
            let ft = Type::Fallible(Box::new(if n == "read_file" { Type::Text } else { Type::Nothing }));
            return Ok(match n {
                "print" | "print_error" => { let t = self.to_text(a.remove(0), args[0].pos)?; let (c, _) = self.seq(&[self.look(&t)], |x| format!("ct_{n}({})", x[0])); vfx(c, Type::Nothing) }
                "clock_ms" => vfx("ct_clock()", Type::Int),
                "read_file" => { self.know(&ft); let (c, _) = self.seq(&[self.look(&a[0])], |x| format!("({{ ty_FT q = {{ 0 }}; ct_text m = ct_read_file({}, &q.v); if (m.len) q.e = ct_fail(m); q; }})", x[0])); vfx(c, ft) }
                "write_file" => { self.know(&ft); let l = [self.look(&a[0]), self.look(&a[1])]; let (c, _) = self.seq(&l, |x| format!("({{ ty_FN q = {{ 0 }}; ct_text m = ct_write_file({}, {}); if (m.len) q.e = ct_fail(m); q; }})", x[0], x[1])); vfx(c, ft) }
                "sqrt" => V { code: format!("ct_sqrt({})", a[0].code), ty: Type::Float, place: None, fx: a[0].fx },
                "to_float" => V { code: format!("((double){})", a[0].code), ty: Type::Float, place: None, fx: a[0].fx },
                "to_int" => V { code: format!("ct_f2i({}, {line})", a[0].code), ty: Type::Int, place: None, fx: a[0].fx.max(STOPS) },
                "text" => self.to_text(a.remove(0), args[0].pos)?,
                "secret" => V { code: self.own(&a[0]), ty: Type::Secret(Box::new(a[0].ty.clone())), place: None, fx: a[0].fx },
                "expose" => { let Type::Secret(t) = &a[0].ty else { return err(pos, format!("`expose` opens a Secret, but this is {}", a[0].ty)) }; V { code: a[0].code.clone(), ty: (**t).clone(), place: a[0].place.map(|_| false), fx: a[0].fx } }
                _ => { let op = if n == "wrap_add" { "+" } else { "*" }; let l = [self.look(&a[0]), self.look(&a[1])]; let (code, fx) = self.seq(&l, |x| format!("((int64_t)((uint64_t){} {op} (uint64_t){}))", x[0], x[1])); V { code, ty: Type::Int, place: None, fx } }
            });
        }
        let Some(f) = self.resolve(n, pos, |g, f| g.funcs.contains_key(f))? else { if n == "embed" { return hint(pos, "`embed` can only be the whole value of a constant", "write `const PAGE = embed(\"page.html\")` outside functions, and use `PAGE` here"); } return self.no_such(pos, "function", n, self.around(&self.funcs).into_iter().chain(BUILTINS.iter().copied()).collect()) };
        self.call_fn(&f, None, args, want, pos)
    }
}
pub fn plain(t: &Type) -> Type { match t { Type::Secret(t) => plain(t), Type::List(t) => Type::List(Box::new(plain(t))), Type::Fallible(t) => Type::Fallible(Box::new(plain(t))), Type::Func(a, r) => Type::Func(a.iter().map(plain).collect(), Box::new(plain(r))), t => t.clone() } }
fn has_break(b: &[Stmt]) -> bool {
    fn ex(e: &Expr) -> bool { match &e.kind { Kind::If(_, a, b) => has_break(a) || b.as_ref().map_or(false, |b| has_break(b)), Kind::Match(_, arms) => arms.iter().any(|a| has_break(&a.2)), Kind::Block(b) => has_break(b), Kind::Catch(a, h) => ex(a) || matches!(h, Handler::Block(_, b) if has_break(b)), Kind::Try(a) => ex(a), _ => false } }
    b.iter().any(|s| match &s.kind { StmtKind::Break => true, StmtKind::Expr(e) | StmtKind::Let { value: e, .. } | StmtKind::Assign(_, _, e) => ex(e), _ => false })
}
