//! Codi code that other languages call: checks what `export fn` promises, and writes the C functions and header.
//!
//! Numbers and true/false are passed as they are, and text as bytes with a length. Structs and enums stay inside: callers
//! hold a pointer to one and can only use it through exported functions, so their layout is nobody else's business.
use crate::ast::*;
use crate::gen::*;
use crate::generics::*;
use crate::lexer::*;
use std::collections::BTreeMap;
use std::fmt::Write;

pub enum Pass { Int, Float, Bool, Text, /** A struct or enum, with its name in C. */ Handle(Type, String) }
pub struct Export { /** As written in Codi. */ pub own: String, pub name: String, call: String, pub params: Vec<(String, Pass, bool)>, pub ret: Option<Pass>, fails: bool, pub text: String }
/// What to build: the library's name, and the Kotlin package if Kotlin is to use it.
pub struct Lib { pub name: String, pub kotlin: Option<String> }

/// `MyDoc.addLine` becomes `my_doc_add_line`.
fn snake(s: &str) -> String {
    let mut o = String::new(); let mut low = false;
    for c in s.chars() { if c == '.' { o.push('_'); low = false; } else if c.is_ascii_uppercase() { if low { o.push('_'); } o.push(c.to_ascii_lowercase()); low = false; } else { o.push(c); low = c != '_'; } } o
}
/// Names that C or C++ keeps for itself.
const TAKEN: &[&str] = &["alignas", "alignof", "asm", "auto", "bool", "case", "char", "class", "concept", "constexpr", "decltype", "default", "delete", "do", "double", "error", "explicit", "extern", "final", "float", "friend", "goto", "inline", "int", "long", "mutable", "namespace", "new", "noexcept", "nullptr", "operator", "override", "private", "protected", "public", "register", "requires", "restrict", "result", "short", "signed", "sizeof", "static", "switch", "template", "this", "throw", "typedef", "typeid", "typename", "typeof", "union", "unsigned", "using", "virtual", "void", "volatile", "xor", "linux", "unix"];

fn pass(g: &Gen, t: &Type, what: &str, pos: Pos) -> Res<Pass> {
    Ok(match t {
        Type::Int => Pass::Int, Type::Float => Pass::Float, Type::Bool => Pass::Bool, Type::Text => Pass::Text,
        Type::User(n) if g.insts[n].1.is_empty() => Pass::Handle(t.clone(), snake(&pretty(n))),
        Type::Secret(_) => return hint(pos, format!("{what} is a Secret, which can't leave Codi or come in from outside"), "pass ordinary text, and wrap it with `secret(...)` as the first thing inside"),
        t => return hint(pos, format!("{what} has the type {t}, which other languages can't hold"), "use Int, Float, Bool, Text, or a struct or enum of your own, with exported functions that read what is inside"),
    })
}
/// Checks every `export fn` in the main file.
fn exports(g: &Gen, m: &Module) -> Res<Vec<Export>> {
    let mut v: Vec<Export> = vec![]; let mut names: BTreeMap<String, String> = BTreeMap::new();
    for f in m.prog.funcs.iter().filter(|f| f.exported) {
        let sig = &g.funcs[&f.name];
        if !f.generics.is_empty() { return hint(f.pos, format!("`{}` has type parameters, so it can't be exported", f.name), "export a function for each real type you need"); }
        let mut params = vec![];
        for (p, (t, var)) in f.params.iter().zip(&sig.params) {
            let how = pass(g, t, &format!("`{}`", p.name), p.pos)?;
            if *var && !matches!(how, Pass::Handle(..)) { return hint(p.pos, format!("`{}` can't be `var` in an exported function", p.name), "only a struct or enum can be changed from outside; return the new value instead"); }
            params.push((if TAKEN.contains(&p.name.as_str()) { format!("{}_", p.name) } else { p.name.clone() }, how, *var));
        }
        let (r, fails) = match &sig.ret { Type::Fallible(t) => (&**t, true), t => (t, false) };
        let ret = if *r == Type::Nothing { None } else { Some(pass(g, r, "the result", f.pos)?) }; let name = snake(&f.name);
        let ps: Vec<String> = f.params.iter().zip(&sig.params).map(|(p, (t, v))| format!("{}{}: {t}", if *v { "var " } else { "" }, p.name)).collect();
        let text = format!("fn {}({}){}{}", f.name, ps.join(", "), if sig.ret == Type::Nothing { String::new() } else { format!(" -> {}", sig.ret) }, if f.uses.is_empty() { String::new() } else { format!(" uses {}", f.uses.iter().map(|u| u.0.clone()).collect::<Vec<_>>().join(", ")) });
        for h in params.iter().map(|p| &p.1).chain(&ret) { if let Pass::Handle(t, n) = h { if let Some(o) = names.insert(format!("{n}_free"), format!("the type {t}")) { if o != format!("the type {t}") { return hint(f.pos, format!("{o} and what releases {t} would both be `{n}_free` in C"), "rename one of them"); } } } }
        if let Some(o) = names.insert(name.clone(), format!("`{}`", f.name)) { return hint(f.pos, format!("`{}` and {o} would both be `{name}` in C", f.name), "rename one of them"); }
        if name == "text_free" || name == "blocks" { return hint(f.pos, format!("`{name}` is a name that every library already has"), "rename the function"); }
        v.push(Export { own: f.name.clone(), name, call: format!("fn_{}", cid(&f.name)), params, ret, fails, text });
    }
    // A type can turn up after a function that takes its name.
    let all: Vec<&String> = v.iter().map(|e| &e.name).collect();
    for f in m.prog.funcs.iter().filter(|f| f.exported) { let n = snake(&f.name); if all.iter().filter(|a| ***a == n).count() > 1 || names.get(&n).map_or(false, |o| *o != format!("`{}`", f.name)) { return hint(f.pos, format!("`{}` would be `{n}` in C, which is already taken", f.name), "rename it"); } }
    Ok(v)
}

/// How a library looks from outside: a C header, JavaScript, types for TypeScript, and Kotlin.
#[derive(Default)]
pub struct Faces { pub c: String, pub js: String, pub ts: String, /** The file's name and its text. */ pub kt: Option<(String, String)> }

/// `add_line` becomes `addLine`, and `kit.Doc` becomes `KitDoc`.
pub fn camel(s: &str, big: bool) -> String {
    let mut o = String::new(); let mut up = big;
    for (i, c) in s.chars().enumerate() { if (c == '_' || c == '.') && i > 0 && !s[..i].chars().all(|c| c == '_') { up = true; } else if up { o.push(c.to_ascii_uppercase()); up = false; } else { o.push(c); } } o
}
/// Words that can't be the name of a parameter in TypeScript.
const JS_TAKEN: &[&str] = &["arguments", "await", "break", "case", "catch", "class", "const", "continue", "debugger", "default", "delete", "do", "else", "enum", "eval", "export", "extends", "false", "finally", "for", "function", "if", "implements", "import", "in", "instanceof", "interface", "let", "new", "null", "package", "private", "protected", "public", "return", "static", "super", "switch", "this", "throw", "true", "try", "typeof", "var", "void", "while", "with", "yield"];

pub fn class(t: &Type) -> String { camel(&t.to_string(), true) }
/// Parameters as other languages name them. Two that end up the same are told apart.
pub fn param_names(e: &Export, taken: &[&str]) -> Vec<String> {
    let mut v: Vec<String> = vec![]; for (n, _, _) in &e.params { let mut n = camel(n, false); while taken.contains(&n.as_str()) || v.contains(&n) { n.push('_'); } v.push(n); } v
}
/// Exports sorted by where they belong. One whose first parameter is its own type becomes a method, `Book.new` belongs to
/// the type, and the rest to the library. Numbers are places in the list of exports.
pub struct Groups { /** With their names in C. */ pub types: BTreeMap<String, String>, pub free: Vec<usize>, pub methods: BTreeMap<String, Vec<usize>>, pub made: BTreeMap<String, Vec<usize>> }
impl Groups {
    /// The name of an export without its type.
    pub fn last(&self, e: &Export) -> String { camel(e.own.split_once('.').filter(|x| self.types.contains_key(x.0)).map_or(&e.own, |x| x.1), false) }
    pub fn main(&self, lib: &str) -> String { let n = camel(lib, true); if self.types.contains_key(&n) { format!("{n}Library") } else { n } }
}
fn group(m: &Module, all: &[Export]) -> Res<Groups> {
    let (mut types, mut free): (BTreeMap<String, String>, Vec<usize>) = (BTreeMap::new(), vec![]);
    for e in all { for p in e.params.iter().map(|p| &p.1).chain(&e.ret) { if let Pass::Handle(t, n) = p { types.insert(class(t), n.clone()); } } }
    let (mut methods, mut made): (BTreeMap<String, Vec<usize>>, BTreeMap<String, Vec<usize>>) = Default::default(); let mut seen: BTreeMap<String, String> = types.keys().map(|t| (t.clone(), format!("the type {t}"))).collect();
    for (i, e) in all.iter().enumerate() {
        let (at, name) = match e.own.split_once('.') {
            Some((t, n)) if types.contains_key(t) => { let own = matches!(e.params.first(), Some((_, Pass::Handle(p, _), _)) if class(p) == t); if own { &mut methods } else { &mut made }.entry(t.into()).or_default().push(i); (format!("{t}{}", if own { "#" } else { "." }), camel(n, false)) }
            _ => { free.push(i); (String::new(), camel(&e.own, false)) } };
        let pos = m.prog.funcs.iter().find(|f| f.name == e.own).map_or(Pos { file: 0, line: 1, col: 1 }, |f| f.pos);
        if at.ends_with('#') && matches!(name.as_str(), "constructor" | "free") { return hint(pos, format!("`{}` would be `{name}` in JavaScript, which every object already has", e.own), "rename it"); }
        if let Some(o) = seen.insert(format!("{at}{name}"), format!("`{}`", e.own)) { return hint(pos, format!("`{}` and {o} would both be `{name}` in JavaScript", e.own), "rename one of them"); }
    }
    Ok(Groups { types, free, methods, made })
}

/// JavaScript and TypeScript for the web build.
fn script(lib: &str, all: &[Export], g: &Groups) -> (String, String) {
    let Groups { types, free, methods, made } = g; let last = |e: &Export| g.last(e);
    let kind = |p: &Pass| match p { Pass::Int => "'int'".to_string(), Pass::Float => "'float'".into(), Pass::Bool => "'bool'".into(), Pass::Text => "'text'".into(), Pass::Handle(t, _) => class(t) };
    let ty = |p: &Pass, into: bool| match p { Pass::Int => if into { "Int".to_string() } else { "bigint".into() }, Pass::Float => "number".into(), Pass::Bool => "boolean".into(), Pass::Text => "string".into(), Pass::Handle(t, _) => class(t) };
    let call = |e: &Export| format!("c.fn('{lib}_{}', [{}], {})", e.name, e.params.iter().map(|(n, p, _)| format!("['{n}', {}]", kind(p))).collect::<Vec<_>>().join(", "), e.ret.as_ref().map_or("null".into(), kind));
    let sig = |e: &Export, skip: usize| format!("  /** `{}` */\n  {}({}): {};\n", e.text.replace("*/", "* /"), if last(e) == "new" { "\"new\"".into() } else { last(e) } /* bare, TypeScript reads it as a constructor */, e.params.iter().zip(param_names(e, JS_TAKEN)).skip(skip).map(|((_, p, _), n)| format!("{n}: {}", ty(p, true))).collect::<Vec<_>>().join(", "), e.ret.as_ref().map_or("void".into(), |r| ty(r, false)));
    let main = g.main(lib);
    let mut js = format!("// {lib}.mjs - written by Codi {}. Do not edit.\n{}{}\n/** Loads {lib}.wasm, which is expected beside this file unless `source` says otherwise. */\nexport async function load(source, options) {{\n  const c = await codiLibrary(new URL('./{lib}.wasm', import.meta.url), source, options);\n", env!("CARGO_PKG_VERSION"), include_str!("../runtime/codi_host.mjs"), include_str!("../runtime/codi_lib.mjs"));
    let mut ts = format!("// {lib}.d.mts - written by Codi {}. Do not edit.\n\n/** A whole number of 64 bits. Codi gives back a bigint, and also takes a number if it is whole and below 2^53. */\nexport type Int = bigint | number;\n\n/** A failure that Codi code reported, or (with `stopped`) a mistake that it ran into, such as an overflow. */\nexport declare class CodiError extends Error {{\n  readonly stopped: boolean;\n}}\n", env!("CARGO_PKG_VERSION"));
    for (t, n) in types { let _ = writeln!(js, "  const {t} = c.type('{t}', '{lib}_{n}_free');"); }
    for (t, _) in types {
        let own: Vec<&Export> = methods.get(t).into_iter().flatten().map(|i| &all[*i]).collect();
        if !own.is_empty() { let _ = writeln!(js, "  {t}.methods({{\n{}  }});", own.iter().map(|e| format!("    {}: {},\n", last(e), call(e))).collect::<String>()); }
        let _ = write!(ts, "\n/** Lives in Codi's memory. Call `free` when done; if you forget, it is released some time after the last use. */\nexport interface {t} {{\n{}  free(): void;\n}}\n", own.iter().map(|e| sig(e, 1)).collect::<String>());
    }
    js += "  return Object.freeze({\n"; let _ = write!(ts, "\nexport interface {main} {{\n");
    for i in free { let e = &all[*i]; let _ = writeln!(js, "    {}: {},", last(e), call(e)); ts += &sig(e, 0); }
    for (t, is) in made {
        let _ = writeln!(js, "    {t}: Object.freeze({{\n{}    }}),", is.iter().map(|i| format!("      {}: {},\n", last(&all[*i]), call(&all[*i]))).collect::<String>());
        let _ = write!(ts, "  readonly {t}: {{\n{}  }};\n", is.iter().map(|i| sig(&all[*i], 0).lines().map(|l| format!("  {l}\n")).collect::<String>()).collect::<String>());
    }
    js += "  });\n}\n"; let _ = write!(ts, "}}\n\nexport interface Options {{\n  /** Receives each line that Codi prints. The console, unless given. */\n  print?: (text: string, isError: boolean) => void;\n  /** What Codi reads as typed input. */\n  input?: string | Uint8Array | (() => string | Uint8Array);\n}}\n\n/** Loads {lib}.wasm, which is expected beside {lib}.mjs unless `source` says otherwise. */\nexport function load(source?: string | URL | ArrayBuffer | Uint8Array | WebAssembly.Module | Response, options?: Options): Promise<{main}>;\n");
    (js, ts)
}

/// The C functions and what other languages see. With no name it only checks.
pub fn write(g: &mut Gen, m: &Module, lib: Option<&Lib>) -> Res<(String, Faces)> {
    let all = exports(g, m)?; let Some(Lib { name: lib, kotlin }) = lib else { return Ok(Default::default()) };
    let safe = ["rt_protect", "rt_certify", "rt_nonce", "rt_scram"].iter().any(|s| g.sys.contains(s));
    if all.is_empty() { return hint(Pos { file: 0, line: 1, col: 1 }, "this file exports nothing, so it can't be a library", "write `export` in front of the functions that other languages may call"); }
    let mut handles: BTreeMap<String, Type> = BTreeMap::new();
    for e in &all { for p in e.params.iter().map(|p| &p.1).chain(&e.ret) { if let Pass::Handle(t, n) = p { handles.insert(n.clone(), t.clone()); g.know(t); } } }
    let up = lib.to_uppercase(); let mut c = String::from(include_str!("../runtime/codi_lib.h"));
    let mut h = format!("/* {lib}.h - written by Codi {}. Do not edit.\n\n   Every function returns CODI_OK, CODI_ERROR when Codi reports a failure, or CODI_STOPPED when the code had to stop,\n   for example because of a number overflow. If it is not CODI_OK, `error` says why and there is no result. `error` may be\n   NULL. After CODI_STOPPED a value that was being changed may be half changed, and some memory is not given back.\n\n   Text is UTF-8 with a length and no zero byte at the end. Text that you pass in is copied. Text that you get back is\n   yours: release it with {lib}_text_free. Everything here can be called from any thread, one call at a time. */\n#ifndef {up}_H\n#define {up}_H\n#include <stdbool.h>\n#include <stdint.h>\n#ifdef __cplusplus\nextern \"C\" {{\n#endif\n#ifndef CODI_TYPES\n#define CODI_TYPES\n/* To pass text in, set `data` and `len`, and leave `owner` NULL. */\ntypedef struct {{ const char *data; int64_t len; void *owner; }} codi_text;\nenum {{ CODI_OK = 0, CODI_ERROR = 1, CODI_STOPPED = 2 }};\n#endif\n\nvoid {lib}_text_free(codi_text *text);\n", env!("CARGO_PKG_VERSION"));
    let _ = writeln!(c, "CT_EXPORT void {lib}_text_free(codi_text *t) {{ if (!t) return; ct_give_back(t); }}\n#ifdef CT_CHECK_MEMORY\nCT_EXPORT int64_t {lib}_blocks(void) {{ return ct_live; }}\n#endif");
    for (n, t) in &handles {
        let b = mangle(t); let _ = writeln!(h, "\n/* {t}: made and used only by the functions below. */\ntypedef struct {lib}_{n} {lib}_{n};\nvoid {lib}_{n}_free({lib}_{n} *value);");
        let _ = writeln!(c, "typedef struct {lib}_{n} {lib}_{n};\nCT_EXPORT void {lib}_{n}_free({lib}_{n} *p) {{ if (!p) return; CT_LOCK(); if (!CT_CAUGHT()) unbox_{b}((box_{b} *)p); else ct_depth = 0; CT_UNLOCK(); }}");
    }
    for e in &all {
        let ty = |p: &Pass| match p { Pass::Int => "int64_t ".to_string(), Pass::Float => "double ".into(), Pass::Bool => "bool ".into(), Pass::Text => "codi_text ".into(), Pass::Handle(_, n) => format!("{lib}_{n} *") };
        let mut ps: Vec<String> = e.params.iter().map(|(n, p, var)| format!("{}{}{n}", if matches!(p, Pass::Handle(..)) && !var { "const " } else { "" }, ty(p))).collect();
        if let Some(r) = &e.ret { ps.push(format!("{}*result", ty(r))); } ps.push("codi_text *error".into());
        let head = format!("int {lib}_{}({})", e.name, ps.join(", ")); let _ = writeln!(h, "\n/* {} */\n{head};", e.text.replace("*/", "* /"));
        let (mut pre, mut vals) = (String::new(), vec![]); let changes: Vec<&String> = e.params.iter().filter(|p| p.2).map(|p| &p.0).collect();
        // Inside Codi one value can't be read and changed in the same call. From outside it can, so that is dealt with here.
        for (i, a) in changes.iter().enumerate() { for b in &changes[i + 1..] { let _ = writeln!(pre, "    if ((const void *){a} == (const void *){b}) ct_trap(\"{a} and {b} are the same value, and both would be changed\", 0);"); } }
        for (i, (n, p, var)) in e.params.iter().enumerate() {
            vals.push(match p {
                Pass::Text => { let _ = writeln!(pre, "    CT_CLEAN(drop_T) ct_text p{i} = ct_text_in({n});"); format!("p{i}") }
                Pass::Handle(t, _) => { let _ = writeln!(pre, "    if (!{n}) ct_trap(\"a value is missing: {n} is NULL\", 0);"); let b = mangle(t);
                    if !changes.is_empty() && !var && g.managed(t) { let _ = writeln!(pre, "    CT_CLEAN(drop_{b}) {} p{i} = dup_{b}(((const box_{b} *){n})->v);", ctype(t)); format!("p{i}") } else if *var { format!("&((box_{b} *){n})->v") } else { format!("((const box_{b} *){n})->v") } }
                Pass::Bool => format!("({n} ? true : false)"), _ => n.clone() });
        }
        let call = format!("{}({})", e.call, vals.join(", ")); let give = |x: &str| match &e.ret { None => String::new(), Some(Pass::Text) => format!("*result = ct_text_out({x});"), Some(Pass::Handle(t, n)) => format!("*result = ({lib}_{n} *)mk_{}({x});", mangle(t)), Some(_) => format!("*result = {x};") };
        let zero = match &e.ret { None => String::new(), Some(Pass::Text) => "  if (result) *result = (codi_text){ 0 };\n".into(), Some(_) => "  if (result) *result = 0;\n".into() };
        let need = if e.ret.is_some() { "    if (!result) ct_trap(\"there is no place for the result: result is NULL\", 0);\n" } else { "" };
        let rt = match (&e.ret, e.fails) { (_, true) => { let t = match &e.ret { None => Type::Nothing, Some(Pass::Int) => Type::Int, Some(Pass::Float) => Type::Float, Some(Pass::Bool) => Type::Bool, Some(Pass::Text) => Type::Text, Some(Pass::Handle(t, _)) => t.clone() }; ctype(&Type::Fallible(Box::new(t))) } _ => String::new() };
        let body = if e.fails { format!("    {rt} r = {call};\n    if (r.e) code = ct_failed(r.e, error); {}\n", if e.ret.is_some() { format!("else {{ {} }}", give("r.v")) } else { String::new() }) } else if e.ret.is_some() { format!("    __auto_type r = {call};\n    {}\n", give("r")) } else { format!("    {call};\n") };
        let _ = writeln!(c, "CT_EXPORT {head} {{\n  if (error) *error = (codi_text){{ 0 }};\n{zero}  CT_LOCK(); if (CT_CAUGHT()) return ct_stopped(error);\n  int code = CODI_OK;\n  {{\n{need}{pre}{body}  }}\n  CT_UNLOCK(); return code;\n}}");
    }
    h += "\n#ifdef __cplusplus\n}\n#endif\n#endif\n"; let g = group(m, &all)?; let (js, ts) = script(lib, &all, &g); let mut kt = None;
    if let Some(p) = kotlin { let (k, more) = crate::kotlin::write(m, lib, p, &all, &g, safe)?; kt = Some((format!("{}.kt", g.main(lib)), k)); c += &more; } Ok((c, Faces { c: h, js, ts, kt }))
}
