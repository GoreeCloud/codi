//! Type, permission and exhaustiveness checks plus C generation, in one pass per function.
use crate::ast::*;
use crate::lexer::*;
use std::collections::{BTreeMap, BTreeSet, HashMap};
use std::fmt::Write;

pub const EFFECTS: &[(&str, &str)] = &[("io", "print to the console"), ("fs", "read and write files"), ("clock", "read the time"), ("secrets", "open Secret values"),
    ("net", "use the network"), ("env", "read environment variables"), ("random", "use random numbers"), ("process", "start other programs")];

struct Var { c: String, ty: Type, mutable: bool, owned: bool }
struct Sig { params: Vec<Type>, ret: Type, uses: Vec<String> }
/// A generated value. `place`: it names existing storage (Some(true) = a local this function owns).
struct V { code: String, ty: Type, place: Option<bool>, fx: bool }
fn v(code: impl Into<String>, ty: Type) -> V { V { code: code.into(), ty, place: None, fx: false } }
fn vfx(code: impl Into<String>, ty: Type) -> V { V { code: code.into(), ty, place: None, fx: true } }

#[derive(Default)]
pub struct Gen {
    structs: HashMap<String, Vec<(String, Type)>>, enums: HashMap<String, Vec<(String, Vec<Type>)>>,
    consts: HashMap<String, (Type, String)>, funcs: HashMap<String, Sig>,
    types: BTreeSet<Type>, scopes: Vec<HashMap<String, Var>>, n: usize,
    ret: Option<Type>, uses: Vec<String>, seen_uses: BTreeSet<String>, loops: usize, frozen: Vec<String>, fname: String,
    pub calls: BTreeMap<String, Vec<(String, usize)>>, pub reach: BTreeMap<String, Vec<(String, String, usize)>>,
    pub warnings: Vec<Error>,
}
pub struct Output { pub c: String, pub gen: Gen, pub tests: usize }

fn cstr(s: &str) -> String {
    let mut o = String::from("\"");
    for b in s.bytes() { match b { b'"' => o.push_str("\\\""), b'\\' => o.push_str("\\\\"), b'?' => o.push_str("\\?"), 32..=126 => o.push(b as char), _ => { let _ = write!(o, "\\{b:03o}"); } } }
    o.push('"'); o
}
fn mangle(t: &Type) -> String {
    match t { Type::Int => "I".into(), Type::Float => "D".into(), Type::Bool => "B".into(), Type::Text => "T".into(), Type::Nothing | Type::Never => "N".into(),
        Type::List(t) => format!("L{}", mangle(t)), Type::Secret(t) => mangle(t), Type::Fallible(t) => format!("F{}", mangle(t)), Type::User(n) => format!("U{n}_") }
}
fn ctype(t: &Type) -> String {
    match t { Type::Int => "int64_t".into(), Type::Float => "double".into(), Type::Bool => "bool".into(), Type::Text => "ct_text".into(), Type::Nothing | Type::Never => "ct_unit".into(),
        Type::Secret(t) => ctype(t), _ => format!("ty_{}", mangle(t)) }
}
fn int_lit(i: i64) -> String { if i == i64::MIN { "INT64_MIN".into() } else { format!("INT64_C({i})").replace("INT64_C(-", "(-INT64_C(") + if i < 0 { ")" } else { "" } } }

pub fn compile(p: &Program, tests: bool) -> Result<Output, Vec<Error>> {
    let mut g = Gen::default();
    let mut errs = vec![];
    if let Err(e) = g.declare(p) { return Err(vec![e]); }
    let (mut protos, mut bodies, mut test_calls, mut ntests) = (String::new(), String::new(), String::new(), 0);
    for f in &p.funcs {
        let cname = if f.is_test { ntests += 1; format!("test_{ntests}") } else { format!("fn_{}", f.name) };
        match g.func(f, &cname) {
            Ok((proto, body)) => { let _ = writeln!(protos, "static {proto};"); let _ = writeln!(bodies, "static {proto} {{\n{body}}}\n"); }
            Err(e) => errs.push(e),
        }
        if f.is_test { let _ = writeln!(test_calls, "  failed += ct_test({}, {cname}());", cstr(&f.name)); }
    }
    if !errs.is_empty() { errs.sort_by_key(|e| (e.pos.line, e.pos.col)); return Err(errs); }
    let entry = if tests {
        format!("static int ct_test(const char *name, ty_FN r) {{\n  int64_t n = 0; while (name[n]) n++;\n  ct_text parts[4] = {{ r.e ? CT_T(\"FAIL  \") : CT_T(\"ok    \"), {{ name, n }}, r.e ? CT_T(\"\\n        \") : CT_T(\"\"), r.e ? *r.e : CT_T(\"\") }};\n  ct_print(ct_cat(4, parts)); return r.e != 0;\n}}\n#ifdef __wasm__\n__attribute__((export_name(\"codi_main\")))\n#endif\nint main(void) {{\n  int failed = 0;\n{test_calls}  ct_host_exit(failed ? 1 : 0);\n}}\n")
    } else {
        let Some(m) = p.funcs.iter().find(|f| f.name == "main" && !f.is_test) else { return Err(vec![Error { pos: Pos { line: 1, col: 1 }, msg: "this program has no `main` function".into(), hint: Some("add `fn main() uses io { ... }`".into()) }]) };
        if !m.params.is_empty() || !matches!(&m.ret, Type::Nothing) && m.ret != Type::Fallible(Box::new(Type::Nothing)) { return Err(vec![Error { pos: m.pos, msg: "`main` takes no parameters and returns nothing or `!`".into(), hint: None }]); }
        let run = if m.ret == Type::Nothing { "  fn_main();\n".to_string() } else { "  ty_FN r = fn_main();\n  if (r.e) { ct_text p[3] = { CT_T(\"codi: error: \"), *r.e, CT_T(\"\\n\") }; ct_text t = ct_cat(3, p); ct_host_write(2, t.p, t.len); ct_host_exit(1); }\n".into() };
        format!("#ifdef __wasm__\n__attribute__((export_name(\"codi_main\"))) void ct_entry(void) {{\n{run}}}\n#else\nint main(void) {{\n{run}  ct_host_exit(0);\n}}\n#endif\n")
    };
    g.types.insert(Type::Fallible(Box::new(Type::Nothing)));
    let types = match g.emit_types(p) { Ok(t) => t, Err(e) => return Err(vec![e]) };
    Ok(Output { c: format!("{}\n{types}\n{protos}\n{bodies}\n{entry}", include_str!("../runtime/codi_rt.h")), gen: g, tests: ntests })
}

const BUILTINS: &[&str] = &["print", "clock_ms", "read_file", "write_file", "sqrt", "to_float", "to_int", "text", "secret", "expose", "wrap_add", "wrap_mul"];

impl Gen {
    fn declare(&mut self, p: &Program) -> Res<()> {
        let builtin = ["Int", "Float", "Bool", "Text", "List", "Secret", "Nothing"];
        for (n, f, pos) in &p.structs {
            if builtin.contains(&n.as_str()) || self.structs.insert(n.clone(), f.clone()).is_some() { return err(*pos, format!("the type `{n}` already exists")); }
            for (i, (a, _)) in f.iter().enumerate() { if f[..i].iter().any(|(b, _)| a == b) { return err(*pos, format!("`{n}` has two fields named `{a}`")); } }
        }
        for (n, vs, pos) in &p.enums {
            if builtin.contains(&n.as_str()) || self.structs.contains_key(n) || self.enums.insert(n.clone(), vs.clone()).is_some() { return err(*pos, format!("the type `{n}` already exists")); }
            for (i, (a, _)) in vs.iter().enumerate() { if vs[..i].iter().any(|(b, _)| a == b) { return err(*pos, format!("`{n}` has two variants named `{a}`")); } }
        }
        for (_, f, pos) in &p.structs { for (_, t) in f { self.know(t, *pos)?; } }
        for (_, vs, pos) in &p.enums { for (_, ts) in vs { for t in ts { self.know(t, *pos)?; } } }
        for (n, e, pos) in &p.consts {
            let (t, c) = match &e.kind { Kind::Int(i) => (Type::Int, int_lit(*i)), Kind::Float(f) => (Type::Float, format!("({f:?})")), Kind::Bool(b) => (Type::Bool, b.to_string()),
                Kind::Text(ps) => match &ps[..] { [Part::Lit(s)] => (Type::Text, format!("CT_T({})", cstr(s))), _ => return err(e.pos, "a constant can't contain `{ }`") },
                _ => return err(e.pos, "a constant must be a plain number, text, true or false") };
            if self.consts.insert(n.clone(), (t, c)).is_some() { return err(*pos, format!("the constant `{n}` already exists")); }
        }
        for f in p.funcs.iter().filter(|f| !f.is_test) {
            if BUILTINS.contains(&f.name.as_str()) { return err(f.pos, format!("`{}` is a built-in function; choose another name", f.name)); }
            for (_, t, pos) in &f.params { self.know(t, *pos)?; }
            self.know(&f.ret, f.pos)?;
            let s = Sig { params: f.params.iter().map(|p| p.1.clone()).collect(), ret: f.ret.clone(), uses: f.uses.iter().map(|u| u.0.clone()).collect() };
            if self.funcs.insert(f.name.clone(), s).is_some() { return err(f.pos, format!("the function `{}` already exists", f.name)); }
        }
        Ok(())
    }
    /// Checks that a type exists and records it for output.
    fn know(&mut self, t: &Type, pos: Pos) -> Res<()> {
        match t {
            Type::User(n) if !self.structs.contains_key(n) && !self.enums.contains_key(n) => return err(pos, format!("there is no type named `{n}`")),
            Type::List(x) | Type::Secret(x) | Type::Fallible(x) => self.know(x, pos)?,
            _ => {}
        }
        if let Type::Secret(_) = t { return Ok(()); }
        self.types.insert(plain(t)); Ok(())
    }
    fn needs_copy(&self, t: &Type) -> bool {
        match t { Type::List(_) => true, Type::Secret(t) => self.needs_copy(t), Type::User(n) => self.structs.get(n).map_or(false, |f| f.iter().any(|(_, t)| !matches!(t, Type::User(m) if m == n) && self.needs_copy(t))), _ => false }
    }
    fn own(&self, x: &V) -> String { if x.place.is_some() && self.needs_copy(&x.ty) { format!("copy_{}({})", mangle(&x.ty), x.code) } else { x.code.clone() } }
    fn tmp(&mut self) -> String { self.n += 1; format!("t{}", self.n) }

    // ---- layout ----
    fn reaches(&self, t: &Type, target: &str, seen: &mut BTreeSet<String>) -> bool {
        match t { Type::Secret(t) => self.reaches(t, target, seen),
            Type::User(n) => n == target || seen.insert(n.clone()) && (self.structs.get(n).map_or(false, |f| f.iter().any(|(_, t)| self.reaches(t, target, seen))) || self.enums.get(n).map_or(false, |vs| vs.iter().any(|(_, ts)| ts.iter().any(|t| self.reaches(t, target, seen))))),
            _ => false }
    }
    fn boxed(&self, t: &Type, owner: &str) -> bool { self.reaches(t, owner, &mut BTreeSet::new()) }
    fn emit_types(&mut self, p: &Program) -> Res<String> {
        let (mut fwd, mut defs, mut fns) = (String::new(), String::new(), String::new());
        for (n, ..) in p.structs.iter() { self.types.insert(Type::User(n.clone())); }
        for (n, ..) in p.enums.iter() { self.types.insert(Type::User(n.clone())); }
        for (n, f, pos) in &p.structs { if f.iter().any(|(_, t)| self.struct_loop(t, n, &mut BTreeSet::new())) { return hint(*pos, format!("`{n}` contains itself, so it would never end"), "put the inner value in a List or an enum variant"); } }
        let all: Vec<Type> = self.types.iter().filter(|t| matches!(t, Type::List(_) | Type::Fallible(_) | Type::User(_))).cloned().collect();
        for t in &all { let c = ctype(t); let _ = writeln!(fwd, "typedef struct {c} {c};"); }
        let mut done = BTreeSet::new();
        for t in &all { self.define(t, &mut done, &mut defs); }
        for t in &all { if self.needs_copy(t) { let _ = writeln!(fns, "static {0} copy_{1}({0} v);", ctype(t), mangle(t)); } }
        for t in &all {
            let (c, m) = (ctype(t), mangle(t));
            match t {
                Type::List(e) => {
                    let (ec, one) = (ctype(e), if self.needs_copy(e) { format!("copy_{}(v.d[i])", mangle(e)) } else { "v.d[i]".into() });
                    let _ = writeln!(fns, "static {c} new_{m}(int64_t n, int l) {{ return ({c}){{ ct_alloc(ct_count(n, sizeof({ec}), l)), n, n }}; }}");
                    if one == "v.d[i]" { let _ = writeln!(fns, "static {c} copy_{m}({c} v) {{ {c} r = new_{m}(v.len, 0); if (v.len) memcpy(r.d, v.d, (size_t)v.len * sizeof({ec})); return r; }}"); }
                    else { let _ = writeln!(fns, "static {c} copy_{m}({c} v) {{ {c} r = new_{m}(v.len, 0); for (int64_t i = 0; i < v.len; i++) r.d[i] = {one}; return r; }}"); }
                    let _ = writeln!(fns, "static ct_unit push_{m}({c} *l, {ec} x) {{ if (l->len == l->cap) {{ int64_t cap = l->cap ? l->cap * 2 : 4; {ec} *d = ct_alloc(ct_count(cap, sizeof({ec}), 0)); if (l->len) memcpy(d, l->d, (size_t)l->len * sizeof({ec})); l->d = d; l->cap = cap; }} l->d[l->len++] = x; return 0; }}");
                }
                Type::User(n) => {
                    let _ = writeln!(fns, "static {c} *box_{m}({c} v) {{ {c} *p = ct_alloc(sizeof *p); *p = v; return p; }}");
                    if self.needs_copy(t) { let mut b = String::new(); for (f, ft) in &self.structs[n] { if self.needs_copy(ft) { let _ = write!(b, " v.f_{f} = copy_{}(v.f_{f});", mangle(ft)); } } let _ = writeln!(fns, "static {c} copy_{m}({c} v) {{{b} return v; }}"); }
                }
                _ => {}
            }
        }
        fns.push_str("static const ct_text *ct_fail(ct_text t) { ct_text *p = ct_alloc(sizeof *p); *p = t; return p; }\n");
        if self.types.contains(&Type::List(Box::new(Type::Text))) {
            fns.push_str("static ty_LT ct_split(ct_text t, ct_text s, int l) { ty_LT r = { 0 }; if (!s.len) ct_trap(\"cannot split on empty text\", l); int64_t a = 0; for (int64_t i = 0; i + s.len <= t.len;) { if (memcmp(t.p + i, s.p, (size_t)s.len) == 0) { push_LT(&r, (ct_text){ t.p + a, i - a }); i += s.len; a = i; } else i++; } push_LT(&r, (ct_text){ t.p + a, t.len - a }); return r; }\n");
            fns.push_str("static ct_text ct_join(ty_LT v, ct_text s) { int64_t n = 0, k = 0; for (int64_t i = 0; i < v.len; i++) n += v.d[i].len + (i ? s.len : 0); char *p = ct_alloc(n); for (int64_t i = 0; i < v.len; i++) { if (i) { memcpy(p + k, s.p, (size_t)s.len); k += s.len; } memcpy(p + k, v.d[i].p, (size_t)v.d[i].len); k += v.d[i].len; } return (ct_text){ p, n }; }\n");
        }
        Ok(format!("{fwd}{defs}{fns}"))
    }
    fn struct_loop(&self, t: &Type, target: &str, seen: &mut BTreeSet<String>) -> bool {
        match t { Type::Secret(t) => self.struct_loop(t, target, seen), Type::User(n) if self.structs.contains_key(n) => n == target || seen.insert(n.clone()) && self.structs[n].iter().any(|(_, t)| self.struct_loop(t, target, seen)), _ => false }
    }
    fn define(&self, t: &Type, done: &mut BTreeSet<Type>, out: &mut String) {
        if !done.insert(t.clone()) { return; }
        let c = ctype(t);
        let body = match t {
            Type::List(e) => format!("{} *d; int64_t len, cap;", ctype(e)),
            Type::Fallible(e) => { self.define(&plain(e), done, out); format!("{} v; const ct_text *e;", ctype(e)) }
            Type::User(n) => if let Some(f) = self.structs.get(n) {
                for (_, t) in f { self.define(&plain(t), done, out); }
                f.iter().map(|(n, t)| format!("{} f_{n};", ctype(t))).collect::<Vec<_>>().join(" ") + if f.is_empty() { "char none;" } else { "" }
            } else {
                let vs = &self.enums[n];
                for (_, ts) in vs { for t in ts { if !self.boxed(t, n) { self.define(&plain(t), done, out); } } }
                let mut s = String::from("int32_t tag;");
                if vs.iter().any(|v| !v.1.is_empty()) {
                    s += " union {";
                    for (i, (_, ts)) in vs.iter().enumerate() { if !ts.is_empty() { let _ = write!(s, " struct {{ {} }} v{i};", ts.iter().enumerate().map(|(k, t)| format!("{} {}a{k};", ctype(t), if self.boxed(t, n) { "*" } else { "" })).collect::<Vec<_>>().join(" ")); } }
                    s += " } u;";
                }
                s
            },
            _ => return,
        };
        let _ = writeln!(out, "struct {c} {{ {body} }};");
    }

    // ---- functions ----
    fn func(&mut self, f: &Func, cname: &str) -> Res<(String, String)> {
        for (u, pos) in &f.uses { if !EFFECTS.iter().any(|e| e.0 == u) { return hint(*pos, format!("there is no permission named `{u}`"), format!("choose from: {}", EFFECTS.iter().map(|e| e.0).collect::<Vec<_>>().join(", "))); } }
        self.scopes = vec![HashMap::new()]; self.loops = 0; self.frozen.clear(); self.seen_uses.clear();
        self.ret = Some(f.ret.clone()); self.uses = f.uses.iter().map(|u| u.0.clone()).collect();
        self.fname = if f.is_test { format!("test \"{}\"", f.name) } else { f.name.clone() };
        let mut ps = vec![];
        for (n, t, pos) in &f.params { let c = self.bind(n, t.clone(), false, false, *pos)?; ps.push(format!("{} {c}", ctype(t))); }
        let (mut body, t) = self.stmts(&f.body, None, None)?;
        if t != Type::Never {
            match &f.ret {
                Type::Nothing => body.push_str("return 0;\n"),
                Type::Fallible(x) if **x == Type::Nothing => { let _ = writeln!(body, "return ({}){{ 0 }};", ctype(&f.ret)); }
                r => return hint(f.pos, format!("`{}` can finish without returning a value of type {r}", f.name), "every path needs a `return`, `fail`, or a covered `match`"),
            }
        }
        for (u, pos) in &f.uses { if !self.seen_uses.contains(u) { self.warnings.push(Error { pos: *pos, msg: format!("`{}` asks for `{u}` but never needs it", self.fname), hint: Some(format!("remove `{u}` so the function holds fewer permissions")) }); } }
        Ok((format!("{} {cname}({})", ctype(&f.ret), if ps.is_empty() { "void".into() } else { ps.join(", ") }), body))
    }
    fn bind(&mut self, n: &str, ty: Type, mutable: bool, owned: bool, pos: Pos) -> Res<String> {
        if n == "_" { self.n += 1; return Ok(format!("unused_{}", self.n)); }
        if self.scopes.last().unwrap().contains_key(n) { return err(pos, format!("`{n}` already exists here")); }
        self.know(&ty, pos)?;
        self.n += 1; let c = format!("v_{n}_{}", self.n);
        self.scopes.last_mut().unwrap().insert(n.into(), Var { c: c.clone(), ty, mutable, owned }); Ok(c)
    }
    fn var(&self, n: &str) -> Option<&Var> { self.scopes.iter().rev().find_map(|s| s.get(n)) }
    fn need(&mut self, u: &str, who: &str, pos: Pos) -> Res<()> {
        self.seen_uses.insert(u.into());
        if !self.uses.iter().any(|x| x == u) {
            let what = EFFECTS.iter().find(|e| e.0 == u).unwrap().1;
            return hint(pos, format!("`{who}` needs permission to {what}, but `{}` does not declare it", self.fname), format!("add `uses {}` to the signature of `{}`, or remove this call", self.uses.iter().map(String::as_str).chain([u]).collect::<Vec<_>>().join(", "), self.fname));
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
        let (mut o, mut last) = (String::new(), Type::Nothing);
        for (i, s) in b.iter().enumerate() {
            if last == Type::Never { return hint(s.pos, "this line can never run", "it comes after a return, fail, break or endless loop"); }
            match (&s.kind, result) {
                (StmtKind::Expr(e), Some(r)) if i + 1 == b.len() => {
                    let x = self.expr(e, want)?; self.handled(&x, e.pos)?;
                    if matches!(x.ty, Type::Nothing | Type::Never) { let _ = writeln!(o, "{};", x.code); } else { let _ = writeln!(o, "{r} = {};", self.own(&x)); }
                    last = x.ty;
                }
                _ => last = self.stmt(s, &mut o)?,
            }
        }
        Ok((o, last))
    }
    fn handled(&self, x: &V, pos: Pos) -> Res<()> { if let Type::Fallible(_) = x.ty { hint(pos, "this can fail, and the error is not handled", "put `try` in front to pass the error up, or add `catch` with a fallback") } else { Ok(()) } }
    fn value(&mut self, e: &Expr, want: Option<&Type>) -> Res<V> {
        let x = self.expr(e, want)?; self.handled(&x, e.pos)?;
        if matches!(x.ty, Type::Nothing | Type::Never) { return err(e.pos, "this does not produce a value"); }
        if let Some(w) = want { self.fit(&x.ty, w, e.pos)?; }
        Ok(x)
    }
    fn fit(&self, t: &Type, w: &Type, pos: Pos) -> Res<()> {
        if t == w { return Ok(()); }
        let m = format!("expected {w}, found {t}");
        match (t, w) { (Type::Int, Type::Float) => hint(pos, m, "use to_float(...), or write the number with a decimal point"), (Type::Float, Type::Int) => hint(pos, m, "use to_int(...) to drop the fraction"),
            (Type::Secret(_), _) => hint(pos, m, "a Secret stays closed until `expose`, which needs `uses secrets`"), (_, Type::Text) => hint(pos, m, "use text(...) or \"{value}\""), _ => err(pos, m) }
    }
    fn stmt(&mut self, s: &Stmt, o: &mut String) -> Res<Type> {
        let line = s.pos.line;
        match &s.kind {
            StmtKind::Let { name, mutable, ty, value } => {
                if let Some(t) = ty { self.know(t, s.pos)?; }
                let x = self.value(value, ty.as_ref())?;
                let code = self.own(&x);
                let c = self.bind(name, x.ty.clone(), *mutable, true, s.pos)?;
                let _ = writeln!(o, "{} {c} = {code}; (void){c};", ctype(&x.ty));
            }
            StmtKind::Assign(t, op, e) => {
                let (lv, ty) = self.target(t)?;
                let x = self.value(e, Some(&ty))?;
                let c = ctype(&ty);
                match op {
                    None if matches!(t.kind, Kind::Name(_)) => { let _ = writeln!(o, "{lv} = {};", self.own(&x)); }
                    None => { let k = self.tmp(); let _ = writeln!(o, "{{ {c} {k} = {}; {lv} = {k}; }}", self.own(&x)); }
                    Some(op) => { let (k, p) = (self.tmp(), self.tmp()); let r = self.arith(op, &v(format!("(*{p})"), ty.clone()), &v(k.clone(), ty.clone()), s.pos)?; let _ = writeln!(o, "{{ {c} {k} = {}; {c} *{p} = &{lv}; *{p} = {}; }}", x.code, r.code); }
                }
            }
            StmtKind::Expr(e) => {
                match &e.kind {
                    Kind::If(c, a, b) => { let (code, t) = self.gen_if(c, a, b.as_deref(), None, None)?; o.push_str(&code); return Ok(t); }
                    Kind::Match(x, arms) => { let (code, t) = self.gen_match(x, arms, None, None, e.pos)?; o.push_str(&code); return Ok(t); }
                    Kind::Block(b) => { let (code, t) = self.stmts(b, None, None)?; let _ = writeln!(o, "{{\n{code}}}"); return Ok(t); }
                    _ => {}
                }
                let x = self.expr(e, None)?; self.handled(&x, e.pos)?;
                if x.ty != Type::Nothing && !matches!(e.kind, Kind::Call(..) | Kind::Method(..) | Kind::Catch(..) | Kind::Try(..)) { return hint(e.pos, "this value is never used", "store it with `let`, or return it"); }
                let _ = writeln!(o, "(void){};", x.code);
            }
            StmtKind::Return(e) => {
                let ret = self.ret.clone().unwrap();
                let (inner, fall) = match &ret { Type::Fallible(t) => ((**t).clone(), true), t => (t.clone(), false) };
                let rc = ctype(&ret);
                match e {
                    None => { if inner != Type::Nothing { return err(s.pos, format!("`{}` must return a value of type {inner}", self.fname)); } let _ = writeln!(o, "return {};", if fall { format!("({rc}){{ 0 }}") } else { "0".into() }); }
                    Some(e) => {
                        let x = self.expr(e, Some(&inner))?;
                        if fall && x.ty == ret { let _ = writeln!(o, "return {};", x.code); return Ok(Type::Never); }
                        self.handled(&x, e.pos)?; self.fit(&x.ty, &inner, e.pos)?;
                        let code = if x.place == Some(true) && matches!(e.kind, Kind::Name(_)) { x.code } else { self.own(&x) };
                        let _ = if fall { writeln!(o, "return ({rc}){{ .v = {code} }};") } else { writeln!(o, "return {code};") };
                    }
                }
                return Ok(Type::Never);
            }
            StmtKind::Fail(e) => { let c = self.fallible_ret(s.pos, "fail")?; let x = self.value(e, Some(&Type::Text))?; let _ = writeln!(o, "return ({c}){{ .e = ct_fail({}) }};", x.code); return Ok(Type::Never); }
            StmtKind::Expect(e, text) => { let c = self.fallible_ret(s.pos, "expect")?; let x = self.value(e, Some(&Type::Bool))?; let _ = writeln!(o, "if (!({})) return ({c}){{ .e = ct_fail(CT_T({})) }};", x.code, cstr(&format!("line {line}: expected {text}"))); }
            StmtKind::While(c, b) => {
                let x = self.value(c, Some(&Type::Bool))?;
                self.loops += 1; let r = self.stmts(b, None, None); self.loops -= 1;
                let _ = writeln!(o, "while ({}) {{\n{}}}", x.code, r?.0);
                if matches!(c.kind, Kind::Bool(true)) && !has_break(b) { return Ok(Type::Never); }
            }
            StmtKind::ForRange(n, a, b, body) => {
                let (a, b) = (self.value(a, Some(&Type::Int))?, self.value(b, Some(&Type::Int))?);
                let (i, end) = (self.tmp(), self.tmp());
                self.scopes.push(HashMap::new());
                let c = self.bind(n, Type::Int, false, true, s.pos)?;
                self.loops += 1; let r = self.stmts(body, None, None); self.loops -= 1; self.scopes.pop();
                let _ = writeln!(o, "{{ int64_t {i} = {}; const int64_t {end} = {}; for (; {i} < {end}; {i}++) {{ const int64_t {c} = {i}; (void){c};\n{}}} }}", a.code, b.code, r?.0);
            }
            StmtKind::ForEach(n, l, body) => {
                let x = self.value(l, None)?;
                let Type::List(et) = &x.ty else { return hint(l.pos, format!("can't loop over {}", x.ty), "loop over a List, or a range such as 0..10") };
                let (l2, i) = (self.tmp(), self.tmp());
                let root = self.root(l); let froze = root.is_some(); if let Some(r) = root { self.frozen.push(r); }
                self.scopes.push(HashMap::new());
                let c = self.bind(n, (**et).clone(), false, false, s.pos)?;
                self.loops += 1; let r = self.stmts(body, None, None); self.loops -= 1; self.scopes.pop(); if froze { self.frozen.pop(); }
                let _ = writeln!(o, "{{ const {} {l2} = {}; for (int64_t {i} = 0; {i} < {l2}.len; {i}++) {{ const {} {c} = {l2}.d[{i}]; (void){c};\n{}}} }}", ctype(&x.ty), x.code, ctype(et), r?.0);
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
        match &self.ret { Some(t @ Type::Fallible(_)) => Ok(ctype(t)), Some(t) => hint(pos, format!("`{w}` needs a function that can fail, but `{}` can't", self.fname), format!("write its result as `-> {}`", if *t == Type::Nothing { "!".into() } else { format!("{t}!") })), None => unreachable!() }
    }
    fn root(&self, e: &Expr) -> Option<String> { match &e.kind { Kind::Name(n) => self.var(n).map(|v| v.c.clone()), Kind::Field(a, _) | Kind::Index(a, _) => self.root(a), _ => None } }
    /// A place that can be changed.
    fn target(&mut self, e: &Expr) -> Res<(String, Type)> {
        match &e.kind {
            Kind::Name(n) => {
                let Some(x) = self.var(n) else { return err(e.pos, format!("there is no variable named `{n}`")) };
                if !x.mutable { return hint(e.pos, format!("`{n}` can't be changed"), if x.owned { format!("declare it with `var {n}` to allow changes") } else { format!("make a changeable copy first: `var my_{n} = {n}`") }); }
                if self.frozen.contains(&x.c) { return hint(e.pos, format!("`{n}` can't change while a loop is reading it"), "collect the changes in a new list, then assign it after the loop"); }
                Ok((x.c.clone(), x.ty.clone()))
            }
            Kind::Field(a, f) => { let (c, t) = self.target(a)?; let ft = self.field(&t, f, e.pos)?; Ok((format!("{c}.f_{f}"), ft)) }
            Kind::Index(a, i) => {
                let (c, t) = self.target(a)?; let Type::List(et) = t else { return err(e.pos, format!("{t} can't be changed by position")) };
                let i = self.value(i, Some(&Type::Int))?; let k = self.tmp();
                Ok((format!("(*({{ {} *{k} = &{c}; &{k}->d[ct_ix({}, {k}->len, {})]; }}))", ctype(&Type::List(et.clone())), i.code, e.pos.line), *et))
            }
            _ => err(e.pos, "this can't be assigned to"),
        }
    }
    fn field(&self, t: &Type, f: &str, pos: Pos) -> Res<Type> {
        if let Type::User(n) = t { if let Some(fs) = self.structs.get(n) {
            return match fs.iter().find(|x| x.0 == f) { Some(x) => Ok(x.1.clone()), None => hint(pos, format!("`{n}` has no field `{f}`"), format!("its fields are: {}", fs.iter().map(|x| x.0.as_str()).collect::<Vec<_>>().join(", "))) };
        } }
        err(pos, format!("{t} has no field `{f}`"))
    }

    // ---- branches ----
    fn gen_if(&mut self, c: &Expr, a: &[Stmt], b: Option<&[Stmt]>, r: Option<&str>, want: Option<&Type>) -> Res<(String, Type)> {
        let x = self.value(c, Some(&Type::Bool))?;
        let (ac, at) = self.stmts(a, r, want)?;
        let Some(b) = b else { if r.is_some() && !matches!(at, Type::Nothing | Type::Never) { return hint(c.pos, "this `if` has no `else`, so it may not produce a value", "add an `else` branch"); } return Ok((format!("if ({}) {{\n{ac}}}\n", x.code), Type::Nothing)); };
        let w2 = if r.is_some() && at != Type::Never { Some(at.clone()) } else { want.cloned() };
        let (bc, bt) = self.stmts(b, r, w2.as_ref())?;
        let t = self.join(at, bt, r.is_some(), b.last().map_or(c.pos, |s| s.pos))?;
        Ok((format!("if ({}) {{\n{ac}}} else {{\n{bc}}}\n", x.code), t))
    }
    fn join(&self, a: Type, b: Type, value: bool, pos: Pos) -> Res<Type> {
        match (a, b) { (Type::Never, t) | (t, Type::Never) => Ok(t), (a, b) if a == b || !value => Ok(if value { a } else { Type::Nothing }), (a, b) => err(pos, format!("the branches disagree: one gives {a}, another gives {b}")) }
    }
    fn gen_match(&mut self, s: &Expr, arms: &[(Pattern, Pos, Vec<Stmt>)], r: Option<&str>, want: Option<&Type>, pos: Pos) -> Res<(String, Type)> {
        let x = self.value(s, None)?;
        let m = self.tmp();
        let mut o = format!("{{ const {} {m} = {}; (void){m};\n", ctype(&x.ty), x.code);
        let variants = if let Type::User(n) = &x.ty { self.enums.get(n).cloned() } else { None };
        if variants.is_none() && !matches!(x.ty, Type::Int | Type::Text | Type::Bool) { return err(s.pos, format!("can't match on {}", x.ty)); }
        let (mut seen, mut wild, mut ty, mut want) = (BTreeSet::new(), false, Type::Never, want.cloned());
        for (i, (p, ppos, body)) in arms.iter().enumerate() {
            if wild { return err(*ppos, "this arm can never run, because `_` above it catches everything"); }
            self.scopes.push(HashMap::new());
            let mut binds = String::new();
            let (cond, key) = match (p, &x.ty) {
                (Pattern::Wild, _) => { wild = true; ("1".to_string(), "_".to_string()) }
                (Pattern::Int(k), Type::Int) => (format!("{m} == {}", int_lit(*k)), k.to_string()),
                (Pattern::Bool(k), Type::Bool) => (format!("{m} == {k}"), k.to_string()),
                (Pattern::Text(k), Type::Text) => (format!("ct_text_eq({m}, CT_T({}))", cstr(k)), format!("{k:?}")),
                (Pattern::Variant(n, names), Type::User(en)) if variants.is_some() => {
                    let vs = variants.as_ref().unwrap();
                    let Some(k) = vs.iter().position(|v| v.0 == *n) else { return hint(*ppos, format!("`{en}` has no variant `{n}`"), format!("its variants are: {}", vs.iter().map(|v| v.0.as_str()).collect::<Vec<_>>().join(", "))) };
                    let tys = vs[k].1.clone();
                    if names.len() != tys.len() { return err(*ppos, format!("`{n}` holds {} value(s), but this pattern names {}", tys.len(), names.len())); }
                    for (j, (nm, t)) in names.iter().zip(&tys).enumerate() { if nm == "_" { continue; } let c = self.bind(nm, t.clone(), false, false, *ppos)?; let _ = writeln!(binds, "const {} {c} = {}{m}.u.v{k}.a{j}; (void){c};", ctype(t), if self.boxed(t, en) { "*" } else { "" }); }
                    (format!("{m}.tag == {k}"), n.clone())
                }
                _ => return err(*ppos, format!("this pattern does not fit a value of type {}", x.ty)),
            };
            if !seen.insert(key.clone()) { return err(*ppos, format!("`{key}` is already covered above")); }
            let (bc, bt) = self.stmts(body, r, want.as_ref())?;
            self.scopes.pop();
            if r.is_some() && !matches!(bt, Type::Never) && want.is_none() { want = Some(bt.clone()); }
            ty = if i == 0 { bt } else { self.join(ty, bt, r.is_some(), *ppos)? };
            let _ = writeln!(o, "{}if ({cond}) {{\n{binds}{bc}}}", if i > 0 { "else " } else { "" });
        }
        let missing: Vec<String> = if wild { vec![] } else if let Some(vs) = &variants { vs.iter().filter(|v| !seen.contains(&v.0)).map(|v| v.0.clone()).collect() } else if x.ty == Type::Bool { ["true", "false"].iter().filter(|b| !seen.contains(**b)).map(|b| b.to_string()).collect() } else { vec!["every other value".into()] };
        if !missing.is_empty() { return hint(pos, format!("this `match` does not cover: {}", missing.join(", ")), "add the missing cases, or `_ =>` for everything else"); }
        o.push_str("else __builtin_unreachable();\n}\n");
        Ok((o, ty))
    }
    fn branch_value(&mut self, e: &Expr, want: Option<&Type>) -> Res<V> {
        let t = self.tmp();
        let (code, ty) = match &e.kind { Kind::If(c, a, b) => self.gen_if(c, a, b.as_deref(), Some(&t), want)?, Kind::Match(x, arms) => self.gen_match(x, arms, Some(&t), want, e.pos)?, Kind::Block(b) => { let (c, ty) = self.stmts(b, Some(&t), want)?; (format!("{{\n{c}}}\n"), ty) } _ => unreachable!() };
        Ok(vfx(if matches!(ty, Type::Nothing | Type::Never) { format!("({{ {code} (ct_unit)0; }})") } else { format!("({{ {} {t};\n{code} {t}; }})", ctype(&ty)) }, ty))
    }

    // ---- expressions ----
    /// Joins arguments left to right, using temporaries whenever order could be observed.
    fn seq(&mut self, args: &[(String, Type, bool)], f: impl Fn(&[String]) -> String) -> (String, bool) {
        let fx = args.iter().any(|a| a.2);
        if !fx || args.len() < 2 { return (f(&args.iter().map(|a| a.0.clone()).collect::<Vec<_>>()), fx); }
        let (mut pre, mut names) = (String::new(), vec![]);
        for (c, t, _) in args { let k = self.tmp(); let _ = write!(pre, "{} {k} = {c}; ", ctype(t)); names.push(k); }
        (format!("({{ {pre}{}; }})", f(&names)), true)
    }
    fn arith(&mut self, op: &str, a: &V, b: &V, pos: Pos) -> Res<V> {
        let l = pos.line;
        if a.ty != b.ty { return if matches!((&a.ty, &b.ty), (Type::Int, Type::Float) | (Type::Float, Type::Int)) { hint(pos, format!("`{op}` can't mix Int and Float"), "convert one side with to_float(...) or to_int(...)") } else { let m = format!("`{op}` can't combine {} and {}", a.ty, b.ty); if op == "+" && (a.ty == Type::Text || b.ty == Type::Text) { hint(pos, m, "build text with \"{value}\"") } else { err(pos, m) } }; }
        let args = [(a.code.clone(), a.ty.clone(), a.fx), (b.code.clone(), b.ty.clone(), b.fx)];
        let cmp = matches!(op, "==" | "!=" | "<" | "<=" | ">" | ">=");
        let (ty, f): (Type, Box<dyn Fn(&[String]) -> String>) = match (&a.ty, op) {
            (Type::Int, "+" | "-" | "*" | "/" | "%" | "<<" | ">>") => { let n = match op { "+" => "add", "-" => "sub", "*" => "mul", "/" => "div", "%" => "mod", "<<" => "shl", _ => "shr" }; (Type::Int, Box::new(move |x| format!("ct_{n}({}, {}, {l})", x[0], x[1]))) }
            (Type::Int, "&" | "|" | "^") | (Type::Float, "+" | "-" | "*" | "/") => { let op = op.to_string(); (a.ty.clone(), Box::new(move |x| format!("({} {op} {})", x[0], x[1]))) }
            (Type::Text, "+") => (Type::Text, Box::new(|x| format!("ct_cat(2, (ct_text[]){{ {}, {} }})", x[0], x[1]))),
            (Type::Int | Type::Float, _) if cmp => { let op = op.to_string(); (Type::Bool, Box::new(move |x| format!("({} {op} {})", x[0], x[1]))) }
            (Type::Bool, "==" | "!=") => { let op = op.to_string(); (Type::Bool, Box::new(move |x| format!("({} {op} {})", x[0], x[1]))) }
            (Type::Text, "==") => (Type::Bool, Box::new(|x| format!("ct_text_eq({}, {})", x[0], x[1]))),
            (Type::Text, "!=") => (Type::Bool, Box::new(|x| format!("(!ct_text_eq({}, {}))", x[0], x[1]))),
            (Type::Text, _) if cmp => { let op = op.to_string(); (Type::Bool, Box::new(move |x| format!("(ct_text_cmp({}, {}) {op} 0)", x[0], x[1]))) }
            (Type::User(n), "==" | "!=") if self.enums.get(n).map_or(false, |v| v.iter().all(|v| v.1.is_empty())) => { let op = op.to_string(); (Type::Bool, Box::new(move |x| format!("({}.tag {op} {}.tag)", x[0], x[1]))) }
            (Type::Secret(_), _) => return hint(pos, "a Secret can't be used in an expression", "open it with `expose`, which needs `uses secrets`"),
            (Type::User(_), "==" | "!=") => return hint(pos, format!("{} values can't be compared yet", a.ty), "compare their fields, or use `match`"),
            _ => return err(pos, format!("`{op}` does not work on {}", a.ty)),
        };
        let (code, fx) = self.seq(&args, f);
        Ok(V { code, ty, place: None, fx })
    }
    fn to_text(&self, x: &V, pos: Pos) -> Res<String> {
        Ok(match &x.ty { Type::Text => x.code.clone(), Type::Int => format!("ct_int_text({})", x.code), Type::Float => format!("ct_float_text({})", x.code), Type::Bool => format!("ct_bool_text({})", x.code),
            Type::Secret(_) => return hint(pos, "a Secret can't be turned into text", "this keeps passwords and private data out of logs; open it with `expose`, which needs `uses secrets`"),
            t => return err(pos, format!("{t} can't be turned into text yet")) })
    }
    fn expr(&mut self, e: &Expr, want: Option<&Type>) -> Res<V> {
        let (pos, line) = (e.pos, e.pos.line);
        Ok(match &e.kind {
            Kind::Int(i) => v(int_lit(*i), Type::Int),
            Kind::Float(f) => v(format!("({f:?})"), Type::Float),
            Kind::Bool(b) => v(b.to_string(), Type::Bool),
            Kind::Text(ps) => {
                if let [Part::Lit(s)] = &ps[..] { return Ok(v(format!("CT_T({})", cstr(s)), Type::Text)); }
                let mut a = vec![];
                for p in ps { a.push(match p { Part::Lit(s) => (format!("CT_T({})", cstr(s)), Type::Text, false), Part::Expr(e) => { let x = self.value(e, None)?; (self.to_text(&x, e.pos)?, Type::Text, x.fx) } }); }
                let n = a.len(); let (code, fx) = self.seq(&a, |x| format!("ct_cat({n}, (ct_text[]){{ {} }})", x.join(", ")));
                V { code, ty: Type::Text, place: None, fx }
            }
            Kind::Name(n) => {
                if let Some(x) = self.var(n) { return Ok(V { code: x.c.clone(), ty: x.ty.clone(), place: Some(x.owned), fx: false }); }
                if let Some((t, c)) = self.consts.get(n) { return Ok(v(c.clone(), t.clone())); }
                if self.funcs.contains_key(n) { return hint(pos, format!("`{n}` is a function"), format!("call it with `{n}(...)`")); }
                return err(pos, format!("there is no variable named `{n}`"));
            }
            Kind::List(items) => {
                let mut et = match want { Some(Type::List(t)) => Some((**t).clone()), _ => None };
                let mut a = vec![];
                for i in items { let x = self.value(i, et.as_ref())?; a.push((self.own(&x), x.ty.clone(), x.fx)); et = Some(x.ty); }
                let Some(et) = et else { return hint(pos, "the type of this empty list is unknown", "write it down, as in `var names: List[Text] = []`") };
                let t = Type::List(Box::new(et.clone())); self.know(&t, pos)?;
                let (c, m, k) = (ctype(&t), mangle(&t), self.tmp());
                if a.is_empty() { return Ok(v(format!("({c}){{ 0 }}"), t)); }
                let fx = a.iter().any(|x| x.2);
                let body: String = a.iter().enumerate().map(|(i, x)| format!("{k}.d[{i}] = {}; ", x.0)).collect();
                V { code: format!("({{ {c} {k} = new_{m}({}, {line}); {body}{k}; }})", a.len()), ty: t, place: None, fx }
            }
            Kind::Repeat(x, n) => {
                let w = match want { Some(Type::List(t)) => Some((**t).clone()), _ => None };
                let x = self.value(x, w.as_ref())?; let n = self.value(n, Some(&Type::Int))?;
                let t = Type::List(Box::new(x.ty.clone())); self.know(&t, pos)?;
                let (k, i, s) = (self.tmp(), self.tmp(), self.tmp());
                let one = if self.needs_copy(&x.ty) { format!("copy_{}({s})", mangle(&x.ty)) } else { s.clone() };
                V { code: format!("({{ {} {s} = {}; {} {k} = new_{}({}, {line}); for (int64_t {i} = 0; {i} < {k}.len; {i}++) {k}.d[{i}] = {one}; {k}; }})", ctype(&x.ty), x.code, ctype(&t), mangle(&t), n.code), ty: t, place: None, fx: x.fx || n.fx }
            }
            Kind::Struct(n, fields) => {
                let Some(def) = self.structs.get(n).cloned() else { return err(pos, format!("there is no struct named `{n}`")) };
                let (mut a, mut names) = (vec![], vec![]);
                for (f, fe) in fields {
                    let t = self.field(&Type::User(n.clone()), f, fe.pos)?;
                    if names.contains(f) { return err(fe.pos, format!("`{f}` is set twice")); }
                    let x = self.value(fe, Some(&t))?; a.push((self.own(&x), t, x.fx)); names.push(f.clone());
                }
                let miss: Vec<&str> = def.iter().filter(|d| !names.contains(&d.0)).map(|d| d.0.as_str()).collect();
                if !miss.is_empty() { return err(pos, format!("`{n}` still needs: {}", miss.join(", "))); }
                let c = ctype(&Type::User(n.clone()));
                let (code, fx) = self.seq(&a, |x| format!("({c}){{ {} }}", if x.is_empty() { "0".into() } else { names.iter().zip(x).map(|(n, x)| format!(".f_{n} = {x}")).collect::<Vec<_>>().join(", ") }));
                V { code, ty: Type::User(n.clone()), place: None, fx }
            }
            Kind::Unary("not", a) => { let x = self.value(a, Some(&Type::Bool))?; V { code: format!("(!{})", x.code), ty: Type::Bool, place: None, fx: x.fx } }
            Kind::Unary(_, a) => { let x = self.value(a, None)?; match x.ty { Type::Int => V { code: format!("ct_sub(0, {}, {line})", x.code), ty: Type::Int, place: None, fx: x.fx }, Type::Float => V { code: format!("(-{})", x.code), ty: Type::Float, place: None, fx: x.fx }, t => return err(pos, format!("`-` does not work on {t}")) } }
            Kind::Binary(op @ ("and" | "or"), a, b) => { let (a, b) = (self.value(a, Some(&Type::Bool))?, self.value(b, Some(&Type::Bool))?); V { code: format!("({} {} {})", a.code, if *op == "and" { "&&" } else { "||" }, b.code), ty: Type::Bool, place: None, fx: a.fx || b.fx } }
            Kind::Binary(op, a, b) => { let (a, b) = (self.value(a, None)?, self.value(b, None)?); self.arith(op, &a, &b, pos)? }
            Kind::If(..) | Kind::Match(..) | Kind::Block(_) => self.branch_value(e, want)?,
            Kind::Index(a, i) => {
                let x = self.value(a, None)?; let i = self.value(i, Some(&Type::Int))?;
                let Type::List(et) = &x.ty else { return if x.ty == Type::Text { hint(pos, "Text can't be read with [ ]", "use .slice(start, end) or .byte(i)") } else { err(pos, format!("{} can't be read with [ ]", x.ty)) } };
                let (code, fx) = self.seq(&[(x.code.clone(), x.ty.clone(), x.fx), (i.code, Type::Int, i.fx)], |y| if x.place.is_some() || y[0] != x.code { format!("{0}.d[ct_ix({1}, {0}.len, {line})]", y[0], y[1]) } else { format!("({{ const __auto_type lx = {}; lx.d[ct_ix({}, lx.len, {line})]; }})", y[0], y[1]) });
                V { code, ty: (**et).clone(), place: Some(false), fx }
            }
            Kind::Field(a, f) => {
                if let Kind::Name(n) = &a.kind { if self.var(n).is_none() && self.enums.contains_key(n) { return self.variant(n, f, &[], pos); } }
                let x = self.value(a, None)?;
                if f == "len" && matches!(x.ty, Type::List(_) | Type::Text) { return Ok(V { code: format!("{}.len", x.code), ty: Type::Int, place: None, fx: x.fx }); }
                let t = self.field(&x.ty, f, pos)?;
                V { code: format!("{}.f_{f}", x.code), ty: t, place: Some(false), fx: x.fx }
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
                    Handler::Value(d) => { let d = self.value(d, Some(&t))?; (format!("{r} = {};\n", self.own(&d)), t.clone()) }
                    Handler::Block(n, b) => { self.scopes.push(HashMap::new()); let c = self.bind(n, Type::Text, false, true, pos)?; let q = self.stmts(b, Some(&r), Some(&t)); self.scopes.pop(); let (bc, bt) = q?; (format!("const ct_text {c} = *{k}.e; (void){c};\n{bc}"), bt) }
                };
                if ht != Type::Never { if ht == Type::Nothing && t != Type::Nothing { return hint(pos, format!("this `catch` must give a value of type {t}"), "end the block with a fallback value, or leave with return, fail or break"); } if t != Type::Nothing { self.fit(&ht, &t, pos)?; } }
                vfx(format!("({{ {} {k} = {}; {} {r} = {k}.v;\nif (__builtin_expect(!!{k}.e, 0)) {{\n{hc}}}\n{r}; }})", ctype(&x.ty), x.code, ctype(&t)), t)
            }
            Kind::Method(a, m, args) => {
                if let Kind::Name(n) = &a.kind { if self.var(n).is_none() && self.enums.contains_key(n) { return self.variant(n, m, args, pos); } }
                if m == "push" || m == "pop" {
                    let (lv, t) = self.target(a)?;
                    if let Type::List(et) = &t {
                        if args.len() != (m == "push") as usize { return err(pos, format!("`{m}` takes {} value(s)", (m == "push") as usize)); }
                        let (c, k) = (ctype(&t), self.tmp());
                        if m == "pop" { return Ok(vfx(format!("({{ {c} *{k} = &{lv}; {k}->d[{k}->len = ct_ix({k}->len - 1, {k}->len, {line})]; }})"), (**et).clone())); }
                        let x = self.value(&args[0], Some(et))?;
                        return Ok(vfx(format!("({{ {} {k} = {}; push_{}(&{lv}, {k}); }})", ctype(et), self.own(&x), mangle(&t)), Type::Nothing));
                    }
                }
                let x = self.value(a, None)?;
                let sig: Option<(&[Type], Type, &str)> = match (&x.ty, m.as_str()) {
                    (Type::Text, "slice") => Some((&[Type::Int, Type::Int], Type::Text, "ct_slice(@, L)")), (Type::Text, "byte") => Some((&[Type::Int], Type::Int, "ct_byte(@, L)")),
                    (Type::Text, "trim") => Some((&[], Type::Text, "ct_trim(@)")), (Type::Text, "find") => Some((&[Type::Text], Type::Int, "ct_find(@)")),
                    (Type::Text, "split") => Some((&[Type::Text], Type::List(Box::new(Type::Text)), "ct_split(@, L)")),
                    (Type::Text, "parse_int") => Some((&[], Type::Fallible(Box::new(Type::Int)), "({ ty_FI q = { 0 }; ct_text m = ct_parse_int(@, &q.v); if (m.len) q.e = ct_fail(m); q; })")),
                    (Type::List(t), "join") if **t == Type::Text => Some((&[Type::Text], Type::Text, "ct_join(@)")),
                    _ => None,
                };
                if let Some((ps, ret, tpl)) = sig {
                    if args.len() != ps.len() { return err(pos, format!("`{m}` takes {} value(s), but got {}", ps.len(), args.len())); }
                    self.know(&ret, pos)?;
                    let mut l = vec![(x.code.clone(), x.ty.clone(), x.fx)];
                    for (a, t) in args.iter().zip(ps) { let y = self.value(a, Some(t))?; l.push((y.code, y.ty, y.fx)); }
                    let (code, fx) = self.seq(&l, |y| tpl.replace("L)", &format!("{line})")).replace('@', &y.join(", ")));
                    return Ok(V { code, ty: ret, place: None, fx });
                }
                if !self.funcs.contains_key(m) { return err(pos, format!("{} has no method `{m}`", x.ty)); }
                self.call(m, Some(x), args, pos)?
            }
            Kind::Call(n, args) => self.call(n, None, args, pos)?,
        })
    }
    fn variant(&mut self, en: &str, vn: &str, args: &[Expr], pos: Pos) -> Res<V> {
        let vs = self.enums[en].clone();
        let Some(k) = vs.iter().position(|v| v.0 == vn) else { return hint(pos, format!("`{en}` has no variant `{vn}`"), format!("its variants are: {}", vs.iter().map(|v| v.0.as_str()).collect::<Vec<_>>().join(", "))) };
        let ts = &vs[k].1;
        if ts.len() != args.len() { return err(pos, format!("`{en}.{vn}` holds {} value(s), but got {}", ts.len(), args.len())); }
        let mut a = vec![];
        for (e, t) in args.iter().zip(ts) { let x = self.value(e, Some(t))?; let c = self.own(&x); a.push((c, t.clone(), x.fx)); }
        let t = Type::User(en.into()); let c = ctype(&t);
        let bx: Vec<Option<String>> = ts.iter().map(|t| if self.boxed(t, en) { Some(mangle(t)) } else { None }).collect();
        let (code, fx) = self.seq(&a, |x| if x.is_empty() { format!("({c}){{ .tag = {k} }}") } else { format!("({c}){{ .tag = {k}, .u.v{k} = {{ {} }} }}", x.iter().zip(&bx).map(|(x, b)| match b { Some(m) => format!("box_{m}({x})"), None => x.clone() }).collect::<Vec<_>>().join(", ")) });
        Ok(V { code, ty: t, place: None, fx })
    }
    fn call(&mut self, n: &str, first: Option<V>, args: &[Expr], pos: Pos) -> Res<V> {
        let line = pos.line; let me = self.fname.clone();
        if first.is_none() && BUILTINS.contains(&n) {
            let count = match n { "clock_ms" => 0, "write_file" | "wrap_add" | "wrap_mul" => 2, _ => 1 };
            if args.len() != count { return err(pos, format!("`{n}` takes {count} value(s), but got {}", args.len())); }
            let eff = match n { "print" => "io", "clock_ms" => "clock", "read_file" | "write_file" => "fs", "expose" => "secrets", _ => "" };
            if !eff.is_empty() { self.need(eff, n, pos)?; self.reach.entry(me).or_default().push((eff.into(), n.into(), line)); }
            let want = match n { "read_file" | "write_file" => Some(Type::Text), "sqrt" | "to_int" => Some(Type::Float), "to_float" | "wrap_add" | "wrap_mul" => Some(Type::Int), _ => None };
            let mut a = vec![]; for x in args { a.push(self.value(x, want.as_ref())?); }
            let ft = Type::Fallible(Box::new(if n == "read_file" { Type::Text } else { Type::Nothing }));
            return Ok(match n {
                "print" => vfx(format!("ct_print({})", self.to_text(&a[0], args[0].pos)?), Type::Nothing),
                "clock_ms" => vfx("ct_clock()", Type::Int),
                "read_file" => { self.know(&ft, pos)?; vfx(format!("({{ ty_FT q = {{ 0 }}; ct_text m = ct_read_file({}, &q.v); if (m.len) q.e = ct_fail(m); q; }})", a[0].code), ft) }
                "write_file" => { self.know(&ft, pos)?; let l = [(a[0].code.clone(), Type::Text, true), (a[1].code.clone(), Type::Text, true)]; let (c, _) = self.seq(&l, |x| format!("({{ ty_FN q = {{ 0 }}; ct_text m = ct_write_file({}, {}); if (m.len) q.e = ct_fail(m); q; }})", x[0], x[1])); vfx(c, ft) }
                "sqrt" => V { code: format!("ct_sqrt({})", a[0].code), ty: Type::Float, place: None, fx: a[0].fx },
                "to_float" => V { code: format!("((double){})", a[0].code), ty: Type::Float, place: None, fx: a[0].fx },
                "to_int" => V { code: format!("ct_f2i({}, {line})", a[0].code), ty: Type::Int, place: None, fx: a[0].fx },
                "text" => V { code: self.to_text(&a[0], args[0].pos)?, ty: Type::Text, place: None, fx: a[0].fx },
                "secret" => V { code: self.own(&a[0]), ty: Type::Secret(Box::new(a[0].ty.clone())), place: None, fx: a[0].fx },
                "expose" => { let Type::Secret(t) = &a[0].ty else { return err(pos, format!("`expose` opens a Secret, but this is {}", a[0].ty)) }; vfx(a[0].code.clone(), (**t).clone()) }
                _ => { let op = if n == "wrap_add" { "+" } else { "*" }; let l = [(a[0].code.clone(), Type::Int, a[0].fx), (a[1].code.clone(), Type::Int, a[1].fx)]; let (code, fx) = self.seq(&l, |x| format!("((int64_t)((uint64_t){} {op} (uint64_t){}))", x[0], x[1])); V { code, ty: Type::Int, place: None, fx } }
            });
        }
        let Some(s) = self.funcs.get(n) else { return err(pos, format!("there is no function named `{n}`")) };
        let (ps, ret, uses) = (s.params.clone(), s.ret.clone(), s.uses.clone());
        let given = args.len() + first.is_some() as usize;
        if given != ps.len() { return err(pos, format!("`{n}` takes {} value(s), but got {given}", ps.len())); }
        for u in &uses { if EFFECTS.iter().any(|e| e.0 == u) { self.need(u, n, pos)?; } }
        self.calls.entry(me).or_default().push((n.into(), line));
        let mut a = vec![]; let skip = first.is_some() as usize;
        if let Some(x) = first { self.fit(&x.ty, &ps[0], pos)?; a.push((x.code, x.ty, x.fx)); }
        for (e, t) in args.iter().zip(&ps[skip..]) { let x = self.value(e, Some(t))?; a.push((x.code, x.ty, x.fx)); }
        let (code, _) = self.seq(&a, |x| format!("fn_{n}({})", x.join(", ")));
        Ok(vfx(code, ret))
    }
}
fn plain(t: &Type) -> Type { match t { Type::Secret(t) => plain(t), Type::List(t) => Type::List(Box::new(plain(t))), Type::Fallible(t) => Type::Fallible(Box::new(plain(t))), t => t.clone() } }
fn has_break(b: &[Stmt]) -> bool {
    fn ex(e: &Expr) -> bool { match &e.kind { Kind::If(_, a, b) => has_break(a) || b.as_ref().map_or(false, |b| has_break(b)), Kind::Match(_, arms) => arms.iter().any(|a| has_break(&a.2)), Kind::Block(b) => has_break(b), Kind::Catch(a, h) => ex(a) || matches!(h, Handler::Block(_, b) if has_break(b)), Kind::Try(a) => ex(a), _ => false } }
    b.iter().any(|s| match &s.kind { StmtKind::Break => true, StmtKind::Expr(e) | StmtKind::Let { value: e, .. } | StmtKind::Assign(_, _, e) => ex(e), _ => false })
}
