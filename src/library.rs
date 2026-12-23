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

enum Pass { Int, Float, Bool, Text, /** A struct or enum, with its name in C. */ Handle(Type, String) }
struct Export { name: String, call: String, params: Vec<(String, Pass, bool)>, ret: Option<Pass>, fails: bool, text: String }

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
        v.push(Export { name, call: format!("fn_{}", cid(&f.name)), params, ret, fails, text });
    }
    // A type can turn up after a function that takes its name.
    let all: Vec<&String> = v.iter().map(|e| &e.name).collect();
    for f in m.prog.funcs.iter().filter(|f| f.exported) { let n = snake(&f.name); if all.iter().filter(|a| ***a == n).count() > 1 || names.get(&n).map_or(false, |o| *o != format!("`{}`", f.name)) { return hint(f.pos, format!("`{}` would be `{n}` in C, which is already taken", f.name), "rename it"); } }
    Ok(v)
}

/// The C functions and the header. With no name it only checks.
pub fn write(g: &mut Gen, m: &Module, lib: Option<&str>) -> Res<(String, String)> {
    let all = exports(g, m)?; let Some(lib) = lib else { return Ok(Default::default()) };
    if all.is_empty() { return hint(Pos { file: 0, line: 1, col: 1 }, "this file exports nothing, so it can't be a library", "write `export` in front of the functions that other languages may call"); }
    let mut handles: BTreeMap<String, Type> = BTreeMap::new();
    for e in &all { for p in e.params.iter().map(|p| &p.1).chain(&e.ret) { if let Pass::Handle(t, n) = p { handles.insert(n.clone(), t.clone()); g.know(t); } } }
    let up = lib.to_uppercase(); let mut c = String::from(include_str!("../runtime/codi_lib.h"));
    let mut h = format!("/* {lib}.h - written by Codi {}. Do not edit.\n\n   Every function returns CODI_OK, CODI_ERROR when Codi reports a failure, or CODI_STOPPED when the code had to stop,\n   for example because of a number overflow. If it is not CODI_OK, `error` says why and there is no result. `error` may be\n   NULL. After CODI_STOPPED a value that was being changed may be half changed, and some memory is not given back.\n\n   Text is UTF-8 with a length and no zero byte at the end. Text that you pass in is copied. Text that you get back is\n   yours: release it with {lib}_text_free. Everything here can be called from any thread, one call at a time. */\n#ifndef {up}_H\n#define {up}_H\n#include <stdbool.h>\n#include <stdint.h>\n#ifdef __cplusplus\nextern \"C\" {{\n#endif\n#ifndef CODI_TYPES\n#define CODI_TYPES\n/* To pass text in, set `data` and `len`, and leave `owner` NULL. */\ntypedef struct {{ const char *data; int64_t len; void *owner; }} codi_text;\nenum {{ CODI_OK = 0, CODI_ERROR = 1, CODI_STOPPED = 2 }};\n#endif\n\nvoid {lib}_text_free(codi_text *text);\n", env!("CARGO_PKG_VERSION"));
    let _ = writeln!(c, "CT_EXPORT void {lib}_text_free(codi_text *t) {{ if (!t) return; ct_give_back(t); }}\n#ifdef CT_CHECK_MEMORY\nCT_EXPORT int64_t {lib}_blocks(void) {{ return ct_live; }}\n#endif");
    for (n, t) in &handles {
        let b = mangle(t); let _ = writeln!(h, "\n/* {t}: made and used only by the functions below. */\ntypedef struct {lib}_{n} {lib}_{n};\nvoid {lib}_{n}_free({lib}_{n} *value);");
        let _ = writeln!(c, "typedef struct {lib}_{n} {lib}_{n};\nCT_EXPORT void {lib}_{n}_free({lib}_{n} *p) {{ if (!p) return; pthread_mutex_lock(&ct_lock); if (!_setjmp(ct_stop)) unbox_{b}((box_{b} *)p); else ct_depth = 0; pthread_mutex_unlock(&ct_lock); }}");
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
        let _ = writeln!(c, "CT_EXPORT {head} {{\n  if (error) *error = (codi_text){{ 0 }};\n{zero}  pthread_mutex_lock(&ct_lock); if (_setjmp(ct_stop)) return ct_stopped(error);\n  int code = CODI_OK;\n  {{\n{need}{pre}{body}  }}\n  pthread_mutex_unlock(&ct_lock); return code;\n}}");
    }
    h += "\n#ifdef __cplusplus\n}\n#endif\n#endif\n"; Ok((c, h))
}
