//! Names across modules, generic types and functions, and the operations types can support.
//!
//! A generic definition is checked once with its type parameters left open, so mistakes show up where they are
//! written. Each use with real types then becomes its own C function or struct.
use crate::ast::*;
use crate::gen::*;
use crate::lexer::*;
use std::collections::{BTreeMap, BTreeSet};
use std::fmt::Write;

/// What a type parameter can be asked to support besides interfaces, and how to say that a type does not.
pub const CONSTRAINTS: &[(&str, &str)] = &[("Equal", "compared with =="), ("Order", "put in order with <"), ("Key", "used as a key"), ("Show", "shown as text")];
pub const PRELUDE: &str = "std.prelude";

pub type Binds = BTreeMap<String, Type>;
#[derive(Clone)]
pub struct Sig { pub params: Vec<(Type, bool)>, pub ret: Type, pub uses: Vec<String>, pub keys: Vec<String> }
#[derive(Clone)]
pub struct TypeInfo { pub module: String, pub keys: Vec<String>, pub def: TypeDef }
pub struct Inst { pub full: String, pub args: Vec<Type>, pub name: String, /** How many generic calls led here. */ pub steps: usize }
enum Arg<'a> { Val(V, &'a Expr, usize), Var(String, Type, Option<String>) }

pub fn qual(module: &str, name: &str) -> String { if module.is_empty() { name.into() } else { format!("{module}.{name}") } }
/// A unique spelling of a type, used to name instances.
fn key(t: &Type) -> String {
    match t { Type::User(n) | Type::Param(n) => n.clone(), Type::List(t) => format!("List[{}]", key(t)), Type::Secret(t) => format!("Secret[{}]", key(t)), Type::Fallible(t) => format!("{}!", key(t)), Type::Func(a, r) => format!("fn({}) -> {}", a.iter().map(key).collect::<Vec<_>>().join(", "), key(r)), t => t.to_string() }
}
fn inst_name(full: &str, args: &[Type]) -> String { if args.is_empty() { full.into() } else { format!("{full}[{}]", args.iter().map(key).collect::<Vec<_>>().join(", ")) } }
/// Any name as a C identifier, without two names ever meeting.
pub fn cid(s: &str) -> String {
    let mut o = String::new();
    for c in s.chars() { match c { '_' => o.push_str("_u"), '.' => o.push_str("_d"), '[' => o.push_str("_l"), ']' => o.push_str("_r"), ',' => o.push_str("_c"), '\'' => o.push_str("_q"), '!' => o.push_str("_f"), '(' => o.push_str("_p"), ')' => o.push_str("_e"), '-' => o.push_str("_m"), '>' => o.push_str("_g"), ' ' => {} c => o.push(c) } }
    o
}

impl Gen {
    /// Whether a value of one of these types would have to be kept somewhere. Giving back `T!` is the one use that needs none.
    fn stores(&self, t: &Type, none: &[&String]) -> bool {
        match t {
            Type::Fallible(p) if matches!(&**p, Type::Param(k) if none.contains(&k)) => false,
            Type::Param(k) => none.contains(&k), Type::List(t) | Type::Secret(t) | Type::Fallible(t) => self.stores(t, none), Type::App(_, a) => a.iter().any(|t| self.stores(t, none)),
            Type::Func(a, r) => a.iter().any(|t| self.stores(t, none)) || self.stores(r, none), Type::User(n) => self.insts.get(n).map_or(false, |x| x.1.iter().any(|t| self.stores(t, none))), _ => false,
        }
    }
    // ---- names ----
    /// Finds what a name means here: this module first, then a module named before the dot, then the prelude.
    pub fn resolve(&self, n: &str, pos: Pos, exists: impl Fn(&Self, &str) -> bool) -> Res<Option<String>> {
        if let Some((m, rest)) = n.split_once('.') {
            if let Some(full) = self.aliases.get(&self.cur).and_then(|a| a.get(m)) {
                let full = qual(full, rest);
                if !exists(self, &full) { return Ok(None); }
                if self.private.contains(&full) { return hint(pos, format!("`{rest}` is private to `{m}`"), format!("write `pub` in front of it in {m}.codi to share it")); }
                return Ok(Some(full));
            }
        }
        let own = qual(&self.cur, n);
        if exists(self, &own) { return Ok(Some(own)); }
        let std = qual(PRELUDE, n);
        Ok(if exists(self, &std) && !self.private.contains(&std) { Some(std) } else { None })
    }
    pub fn is_module(&self, n: &str) -> bool { self.aliases.get(&self.cur).map_or(false, |a| a.contains_key(n)) }
    /// The dotted name an expression spells, unless it starts at a variable.
    pub fn path(&self, e: &Expr) -> Option<String> {
        match &e.kind { Kind::Name(n) if self.var(n).is_none() => Some(n.clone()), Kind::Field(a, f) => Some(format!("{}.{f}", self.path(a)?)), _ => None }
    }
    pub fn find_type(&self, n: &str, pos: Pos) -> Res<String> {
        if let Some(f) = self.resolve(n, pos, |g, f| g.defs.contains_key(f))? { if self.ruined.contains(&f) { return known(pos); } return Ok(f); }
        if self.resolve(n, pos, |g, f| g.interfaces.contains_key(f))?.is_some() { return hint(pos, format!("`{n}` is an interface, not a type"), format!("ask for any type that keeps to it, as in `fn f[T: {n}](x: T)`")); }
        let m = n.split('.').next().unwrap();
        if n.contains('.') && !self.is_module(m) { return hint(pos, format!("there is no module named `{m}` here"), format!("add `use {m}` at the top of this file")); }
        self.no_type(n, pos)
    }
    /// The function that `value.name(...)` calls.
    pub fn find_method(&self, t: &Type, m: &str, pos: Pos) -> Res<Option<String>> {
        let has = |g: &Self, f: &str| g.funcs.contains_key(f);
        let base = match t { Type::User(n) => self.insts[n].0.clone(), Type::List(_) => qual(PRELUDE, "List"), Type::Text => qual(PRELUDE, "Text"), _ => String::new() };
        let own = format!("{base}.{m}");
        if has(self, &own) {
            if self.private.contains(&own) && self.home(&base) != self.cur && !self.promised.contains(&own) { return err(pos, format!("`{m}` is private to the module of {t}")); }
            return Ok(Some(own));
        }
        // A plain function works as a method when its first parameter takes this value.
        let takes = |g: &Self, f: &str| g.funcs[f].params.first().map_or(false, |p| g.unify(&p.0, t, &mut Binds::new(), &g.funcs[f].keys));
        let near = self.resolve(m, pos, has)?;
        if let Some(f) = near.as_ref().filter(|f| takes(self, f)) { return Ok(Some(f.clone())); }
        if let Type::User(_) = t { let f = qual(&self.home(&base), m); if has(self, &f) && !self.private.contains(&f) && takes(self, &f) { return Ok(Some(f)); } }
        Ok(near.filter(|f| !self.funcs[f].params.is_empty()))
    }
    pub fn home(&self, base: &str) -> String { self.defs.get(base).map_or(PRELUDE.into(), |d| d.module.clone()) }

    // ---- types ----
    /// Turns a type as written into a checked one, in the current module.
    pub fn globalize(&mut self, t: &Type, pos: Pos) -> Res<Type> {
        Ok(match t {
            Type::List(t) => Type::List(Box::new(self.globalize(t, pos)?)), Type::Secret(t) => Type::Secret(Box::new(self.globalize(t, pos)?)), Type::Fallible(t) => Type::Fallible(Box::new(self.globalize(t, pos)?)),
            Type::Func(a, r) => { let mut v = vec![]; for t in a { v.push(self.globalize(t, pos)?); } Type::Func(v, Box::new(self.globalize(r, pos)?)) }
            Type::User(n) => { if let Some(t) = self.tparams.get(n) { return Ok(t.clone()); } let f = self.find_type(n, pos)?; self.apply(&f, vec![], pos)? }
            Type::App(n, a) => { let f = self.find_type(n, pos)?; let mut args = vec![]; for t in a { args.push(self.globalize(t, pos)?); } self.apply(&f, args, pos)? }
            t => t.clone(),
        })
    }
    fn apply(&mut self, full: &str, args: Vec<Type>, pos: Pos) -> Res<Type> {
        let keys = self.defs[full].keys.clone();
        if keys.len() != args.len() {
            let names: Vec<String> = keys.iter().map(|k| pretty(k)).collect(); let n = pretty(full);
            return if keys.is_empty() { err(pos, format!("`{n}` takes no types in [ ]")) } else { hint(pos, format!("`{n}` needs {} type(s), but got {}", keys.len(), args.len()), format!("write it as `{n}[{}]`, with real types", names.join(", "))) };
        }
        self.require(&keys, &args, &pretty(full), pos)?;
        self.inst(full, args, pos)
    }
    fn require(&self, keys: &[String], args: &[Type], who: &str, pos: Pos) -> Res<()> {
        for (k, t) in keys.iter().zip(args) { for c in self.pcons.get(k).into_iter().flatten() { if !self.supports(t, c, &mut BTreeSet::new()) {
            let Some(what) = CONSTRAINTS.iter().find(|x| x.0 == c).map(|x| x.1) else {
                return if let Type::Param(p) = t { hint(pos, format!("`{who}` needs a type that promises `{c}`, but `{}` could be anything", pretty(p)), format!("write `{}: {c}` where it is declared", pretty(p))) }
                    else if let Type::User(n) = t { let n = pretty(&self.insts[n].0); hint(pos, format!("`{who}` needs a type that promises `{c}`, but {t} does not"), format!("write `: {c}` after the name `{n}` where it is declared, and add the functions that `{c}` asks for")) }
                    else { err(pos, format!("`{who}` needs a type that promises `{c}`, but {t} does not")) };
            };
            return if let Type::Param(p) = t { hint(pos, format!("`{who}` needs a type that can be {what}, but `{}` could be anything", pretty(p)), format!("write `{}: {c}` where it is declared", pretty(p))) } else { err(pos, format!("`{who}` needs a type that can be {what}, but {t} can't be")) };
        } } }
        Ok(())
    }
    pub fn supports(&self, t: &Type, c: &str, seen: &mut BTreeSet<String>) -> bool {
        match t {
            Type::Param(k) => self.pcons.get(k).map_or(false, |v| v.iter().any(|x| x == c || c == "Equal" && (x == "Key" || x == "Order"))),
            t if self.interfaces.contains_key(c) => matches!(t, Type::User(n) if self.keeps(n, c)),
            Type::User(n) if matches!(c, "Show" | "Order") => self.keeps(n, c),
            Type::Int | Type::Text => true, Type::Float => c != "Key", Type::Bool => c != "Order",
            Type::List(t) => matches!(c, "Equal" | "Key") && self.supports(t, c, seen),
            Type::User(n) => matches!(c, "Equal" | "Key") && (!seen.insert(n.clone()) || self.parts(n).iter().all(|t| self.supports(t, c, seen))),
            _ => false,
        }
    }
    /// Has this struct or enum promised that?
    fn keeps(&self, n: &str, c: &str) -> bool { self.insts.get(n).and_then(|i| self.promises.get(&i.0)).map_or(false, |p| p.iter().any(|x| x == c)) }
    fn parts(&self, n: &str) -> Vec<Type> { self.structs.get(n).map(|f| f.iter().map(|x| x.1.clone()).collect()).unwrap_or_else(|| self.enums.get(n).map_or(vec![], |v| v.iter().flat_map(|x| x.1.clone()).collect())) }
    /// A struct or enum with its type arguments filled in.
    pub fn inst(&mut self, full: &str, args: Vec<Type>, pos: Pos) -> Res<Type> {
        if self.ruined.contains(full) { return known(pos); }
        let r = self.inst_in(full, args, pos); if r.is_err() { self.ruined.insert(full.into()); } r
    }
    fn inst_in(&mut self, full: &str, args: Vec<Type>, pos: Pos) -> Res<Type> {
        let name = inst_name(full, &args); let t = Type::User(name.clone());
        if self.insts.contains_key(&name) { return Ok(t); }
        if self.depth > 40 || name.len() > 4000 { return hint(pos, format!("`{}` keeps growing and never ends", pretty(full)), "a type can contain itself only with the same types in [ ]"); }
        let info = self.defs[full].clone();
        let names = info.def.generics.iter().map(|g| g.0.clone()).zip(args.iter().cloned()).collect();
        self.insts.insert(name.clone(), (full.into(), args)); self.fresh.push(name.clone());
        let saved = (std::mem::replace(&mut self.cur, info.module.clone()), std::mem::replace(&mut self.tparams, names)); self.depth += 1;
        let r = self.fill(&name, &info.def);
        self.depth -= 1; self.cur = saved.0; self.tparams = saved.1; r?;
        if self.depth > 0 { return Ok(t); }
        // Everything that was put together on the way is complete now, so each struct can be followed to its end.
        let mut found = None; for n in std::mem::take(&mut self.fresh) { found = found.or_else(|| self.endless(&n, &mut BTreeSet::new())); }
        if let Some(n) = found { let base = self.insts[&n].0.clone(); self.ruined.insert(base.clone()); return hint(self.defs[&base].def.pos, format!("`{}` contains itself, so it would never end", pretty(&base)), "put the inner value in a List or an enum variant"); }
        Ok(t)
    }
    /// A struct that leads back to itself through its fields, found on the way from `n`. Whatever has an end is remembered in `sound`.
    fn endless(&mut self, n: &str, way: &mut BTreeSet<String>) -> Option<String> {
        if self.sound.contains(n) || !self.structs.contains_key(n) { return None; } if !way.insert(n.into()) { return Some(n.into()); }
        for (_, t) in self.structs[n].clone() { let mut t = &t; while let Type::Secret(x) = t { t = x; } if let Type::User(m) = t { let r = self.endless(m, way); if r.is_some() { return r; } } }
        way.remove(n); self.sound.insert(n.into()); None
    }
    fn fill(&mut self, name: &str, d: &TypeDef) -> Res<()> {
        match &d.shape {
            Shape::Struct(f) => { self.structs.insert(name.into(), vec![]); let mut v = vec![]; for (x, at) in f.iter().zip(&d.places) { v.push((x.name.clone(), self.globalize(&x.ty, *at)?)); } self.structs.insert(name.into(), v); }
            Shape::Enum(vs) => { self.enums.insert(name.into(), vec![]); let mut v = vec![]; for ((n, ts), at) in vs.iter().zip(&d.places) { let mut a = vec![]; for t in ts { a.push(self.globalize(t, *at)?); } v.push((n.clone(), a)); } self.enums.insert(name.into(), v); }
        }
        Ok(())
    }
    /// Does this type mention a type parameter that is still open?
    pub fn open(&self, t: &Type) -> bool { match t { Type::Param(_) => true, Type::List(t) | Type::Secret(t) | Type::Fallible(t) => self.open(t), Type::Func(a, r) => self.open(r) || a.iter().any(|t| self.open(t)), Type::User(n) => self.insts.get(n).map_or(false, |i| i.1.iter().any(|t| self.open(t))), _ => false } }
    fn nesting(&self, t: &Type) -> usize { match t { Type::List(t) | Type::Secret(t) | Type::Fallible(t) => 1 + self.nesting(t), Type::Func(a, r) => 1 + a.iter().chain([&**r]).map(|t| self.nesting(t)).max().unwrap_or(0), Type::User(n) => self.insts.get(n).map_or(0, |i| i.1.iter().map(|t| 1 + self.nesting(t)).max().unwrap_or(0)), _ => 0 } }
    fn unbound(&self, t: &Type, map: &Binds, keys: &[String]) -> bool { match t { Type::Param(k) => keys.contains(k) && !map.contains_key(k), Type::List(t) | Type::Secret(t) | Type::Fallible(t) => self.unbound(t, map, keys), Type::Func(a, r) => self.unbound(r, map, keys) || a.iter().any(|t| self.unbound(t, map, keys)), Type::User(n) => self.insts[n].1.iter().any(|t| self.unbound(t, map, keys)), _ => false } }
    fn subst(&mut self, t: &Type, map: &Binds, pos: Pos) -> Res<Type> {
        Ok(match t {
            Type::Param(k) => map.get(k).cloned().unwrap_or_else(|| t.clone()),
            Type::List(t) => Type::List(Box::new(self.subst(t, map, pos)?)), Type::Secret(t) => Type::Secret(Box::new(self.subst(t, map, pos)?)), Type::Fallible(t) => Type::Fallible(Box::new(self.subst(t, map, pos)?)),
            Type::Func(a, r) => { let mut v = vec![]; for t in a { v.push(self.subst(t, map, pos)?); } Type::Func(v, Box::new(self.subst(r, map, pos)?)) }
            Type::User(n) => { let (f, a) = self.insts[n].clone(); if a.is_empty() { return Ok(t.clone()); } let mut args = vec![]; for t in &a { args.push(self.subst(t, map, pos)?); } self.inst(&f, args, pos)? }
            t => t.clone(),
        })
    }
    /// Matches a declared type against a real one, learning what each type parameter stands for.
    fn unify(&self, pat: &Type, t: &Type, map: &mut Binds, keys: &[String]) -> bool {
        match (pat, t) {
            // A type parameter stands for a value, so it can't be "nothing" or "may fail". The one exception is the `T!` that a
            // function gives back: `fn() -> !` fits there too, and then there is no value. `instance` checks that nobody keeps one.
            (Type::Fallible(p), Type::Fallible(n)) if **n == Type::Nothing && matches!(&**p, Type::Param(k) if keys.contains(k)) => { let Type::Param(k) = &**p else { unreachable!() }; *map.entry(k.clone()).or_insert(Type::Nothing) == Type::Nothing }
            (Type::Param(k), Type::Fallible(_) | Type::Nothing | Type::Never) if keys.contains(k) => false,
            (Type::Param(k), _) if keys.contains(k) => match map.get(k) { Some(b) => b == t, None => { map.insert(k.clone(), t.clone()); true } },
            (Type::List(a), Type::List(b)) | (Type::Secret(a), Type::Secret(b)) | (Type::Fallible(a), Type::Fallible(b)) => self.unify(a, b, map, keys),
            (Type::Func(a, r), Type::Func(b, s)) => a.len() == b.len() && a.iter().zip(b).all(|(p, t)| self.unify(p, t, map, keys)) && self.unify(r, s, map, keys),
            (Type::User(a), Type::User(b)) => { let (x, y) = (&self.insts[a], &self.insts[b]); x.0 == y.0 && x.1.iter().zip(&y.1).all(|(p, t)| self.unify(p, t, map, keys)) }
            _ => pat == t,
        }
    }
    fn learn(&mut self, pat: &Type, t: &Type, map: &mut Binds, keys: &[String], pos: Pos) -> Res<()> {
        if keys.is_empty() { return self.fit(t, pat, pos); }
        if self.unify(pat, t, map, keys) { return Ok(()); }
        let p = self.subst(pat, map, pos)?; self.fit(t, &p, pos)?; err(pos, format!("expected {p}, found {t}"))
    }
    fn typed(&mut self, e: &Expr, pat: &Type, map: &mut Binds, keys: &[String]) -> Res<V> {
        // What is known so far fills in the parameter types that a function without a name leaves out.
        if let (Kind::Lambda { .. }, Type::Func(ps, r)) = (&e.kind, pat) {
            let known = |g: &mut Self, t: &Type| -> Res<Option<Type>> { Ok(if g.unbound(t, map, keys) { None } else { Some(g.subst(t, map, e.pos)?) }) };
            let mut want = vec![]; for p in ps { want.push(known(self, p)?); } let ret = known(self, r)?;
            // Where a function that may fail is asked for, `fn(x) = x * 2` fits too, and `fn(x) = 2 * try f(x)` may use `try`.
            // The first time round finds the type of the value, and the second one makes the function that gives it.
            // Types found inside it are kept until it is done, so functions in functions in functions don't take ever longer.
            let open = ret.is_none() && matches!(**r, Type::Fallible(_)) && matches!(&e.kind, Kind::Lambda { ret: None, short: true, .. });
            let x = if !open { self.lambda(e, Some((want, ret)))? } else {
                let key = format!("{:?} {want:?}", e.pos); self.finding += 1;
                let x = (|| {
                    let got = match self.found.get(&key) { Some(t) => t.clone(), None => {
                        let made = self.lambdas.len(); self.may_try = true; let x = self.lambda(e, Some((want.clone(), None)))?; self.lambdas.truncate(made);
                        let Type::Func(_, got) = x.ty else { unreachable!() }; let got = if matches!(*got, Type::Fallible(_)) { *got } else { Type::Fallible(got) }; self.found.insert(key, got.clone()); got
                    } };
                    self.lambda(e, Some((want, Some(got))))
                })();
                self.finding -= 1; if self.finding == 0 { self.found.clear(); } x?
            };
            self.learn(pat, &x.ty, map, keys, e.pos)?; return Ok(x);
        }
        let x = if self.unbound(pat, map, keys) { self.value(e, None)? } else { let p = self.subst(pat, map, e.pos)?; self.value(e, Some(&p))? };
        self.learn(pat, &x.ty, map, keys, e.pos)?; Ok(x)
    }
    fn solved(&self, map: &Binds, keys: &[String], who: &str, pos: Pos) -> Res<Vec<Type>> {
        if let Some(k) = keys.iter().find(|k| !map.contains_key(*k)) { return hint(pos, format!("can't tell what `{}` is in `{who}` here", pretty(k)), "write the type down, as in `let ages: Map[Text, Int] = Map.new()`"); }
        let a: Vec<Type> = keys.iter().map(|k| map[k].clone()).collect(); self.require(keys, &a, who, pos)?; Ok(a)
    }

    // ---- declarations ----
    pub fn declare(&mut self, mods: &[Module]) {
        let builtin = ["Int", "Float", "Bool", "Text", "List", "Secret", "Nothing", "Self"]; let mut n = 0;
        let mut open = |g: &mut Self, gs: &[Generic]| -> Res<Vec<String>> {
            let mut keys = vec![];
            for (name, cons) in gs {
                n += 1; let k = format!("{name}'{n}");
                let mut asks = vec![];
                for (c, pos) in cons { if let Some(f) = g.resolve(c, *pos, |g, f| g.interfaces.contains_key(f))? { asks.push(f); continue; } asks.push(c.clone()); if !CONSTRAINTS.iter().any(|x| x.0 == c) { return hint(*pos, format!("`{c}` is not something a type can be asked for"), format!("use the name of an interface, or one of: {}", CONSTRAINTS.iter().map(|x| x.0).collect::<Vec<_>>().join(", "))); } }
                g.pcons.insert(k.clone(), asks); keys.push(k);
            }
            Ok(keys)
        };
        for m in mods {
            self.aliases.insert(m.name.clone(), m.uses.iter().cloned().collect());
            for i in &m.prog.interfaces { self.soft(|g| {
                let full = qual(&m.name, &i.name); if CONSTRAINTS.iter().any(|c| c.0 == i.name) || builtin.contains(&i.name.as_str()) { return err(i.pos, format!("`{}` is built in; choose another name", i.name)); }
                if g.interfaces.contains_key(&full) { return err(i.pos, format!("the interface `{}` already exists", i.name)); }
                if !i.public { g.private.insert(full.clone()); } g.interfaces.insert(full, i.clone()); Ok(())
            }); }
        }
        for m in mods {
            self.cur = m.name.clone();
            for d in &m.prog.types { let full = qual(&m.name, &d.name); let done = self.soft(|g| {
                let (full, keys) = (full.clone(), open(g, &d.generics)?);
                if let Some(x) = d.generics.iter().find(|x| builtin.contains(&x.0.as_str())) { return err(d.pos, format!("`{}` is a built-in type; choose another name", x.0)); }
                let (what, names): (_, Vec<&String>) = match &d.shape { Shape::Struct(f) => ("fields", f.iter().map(|x| &x.name).collect()), Shape::Enum(v) => ("variants", v.iter().map(|x| &x.0).collect()) };
                for (i, a) in names.iter().enumerate() { if names[..i].contains(a) { g.tell(err(d.places[i], format!("`{}` has two {what} named `{a}`", d.name))); } }
                if builtin.contains(&d.name.as_str()) || g.defs.contains_key(&full) { return err(d.pos, format!("the type `{}` already exists", d.name)); }
                if g.interfaces.contains_key(&full) { return err(d.pos, format!("`{}` is already the name of an interface", d.name)); }
                if !d.public { g.private.insert(full.clone()); }
                if let Shape::Struct(f) = &d.shape { for x in f { if !x.public { g.hidden.insert((full.clone(), x.name.clone())); } } }
                let mut kept: Vec<String> = vec![];
                for (c, pos) in &d.promises { g.soft(|g| {
                    let f = match g.resolve(c, *pos, |g, f| g.interfaces.contains_key(f))? { Some(f) => f, None if matches!(c.as_str(), "Show" | "Order") => c.clone(),
                        None if CONSTRAINTS.iter().any(|x| x.0 == c) => return hint(*pos, format!("`{c}` can't be promised"), "the compiler works it out from what the type holds; remove this"),
                        None => return hint(*pos, format!("there is no interface named `{c}`"), "declare it with `interface`, or promise Show or Order") };
                    if kept.contains(&f) { return err(*pos, format!("`{}` promises `{c}` twice", d.name)); } kept.push(f); Ok(())
                }); }
                if !kept.is_empty() { g.promises.insert(full.clone(), kept); }
                g.defs.insert(full, TypeInfo { module: m.name.clone(), keys, def: d.clone() }); Ok(())
            }); if done.is_none() && !self.defs.contains_key(&full) { self.broken.insert(d.name.clone()); } }
        }
        for m in mods { for d in &m.prog.types { self.cur = m.name.clone(); let full = qual(&m.name, &d.name); let Some(info) = self.defs.get(&full) else { continue }; let args = info.keys.iter().map(|k| Type::Param(k.clone())).collect(); if self.soft(|g| g.inst(&full, args, d.pos)).is_none() { self.broken.insert(d.name.clone()); } } }
        for m in mods {
            self.cur = m.name.clone();
            for (n, e, pos, public) in &m.prog.consts { let done = self.soft(|g| {
                let (t, c) = match &e.kind { Kind::Int(i) => (Type::Int, int_lit(*i)), Kind::Float(f) => (Type::Float, format!("({f:?})")), Kind::Bool(b) => (Type::Bool, b.to_string()),
                    Kind::Text(ps) => match &ps[..] { [Part::Lit(s)] => (Type::Text, format!("CT_T({})", cstr(s))), _ => return err(e.pos, "a constant can't contain `{ }`") },
                    _ => return err(e.pos, "a constant must be a plain number, text, true or false") };
                let full = qual(&m.name, n); if g.consts.contains_key(&full) { return err(*pos, format!("the constant `{n}` already exists")); }
                if !public { g.private.insert(full.clone()); } g.consts.insert(full, (t, c)); Ok(())
            }); if done.is_none() { self.broken.insert(n.clone()); } }
            for f in m.prog.funcs.iter().filter(|f| !f.is_test) { let full = qual(&m.name, &f.name); let done = self.soft(|g| {
                if BUILTINS.contains(&f.name.as_str()) { return err(f.pos, format!("`{}` is a built-in function; choose another name", f.name)); }
                if let Some((t, _)) = f.name.split_once('.') { if !g.defs.contains_key(&qual(&m.name, t)) && !(m.name == PRELUDE && builtin.contains(&t)) { return hint(f.pos, format!("`{t}` is not a type in this file"), "a type's own functions live in the file that declares it; use a plain function instead"); } }
                let keys = open(g, &f.generics)?;
                g.tparams = f.generics.iter().zip(&keys).map(|(x, k)| (x.0.clone(), Type::Param(k.clone()))).collect();
                let mut params = vec![]; let mut lost = false; for p in &f.params { match g.soft(|g| g.globalize(&p.ty, p.pos)) { Some(t) => params.push((t, p.var)), None => lost = true } }
                let s = Sig { params, ret: g.globalize(&f.ret, f.pos)?, uses: f.uses.iter().map(|u| u.0.clone()).collect(), keys };
                if lost { return known(f.pos); } if g.funcs.contains_key(&full) { return err(f.pos, format!("the function `{}` already exists", f.name)); }
                if !f.public { g.private.insert(full.clone()); } g.funcs.insert(full.clone(), s); Ok(())
            }); if done.is_none() && !self.funcs.contains_key(&full) { self.broken.insert(f.name.rsplit('.').next().unwrap().into()); } }
            self.tparams.clear();
        }
        self.keep_promises(mods)
    }
    /// The functions an interface asks for. In them, the type parameter `me` stands for the type that promises it.
    fn asked_for(&mut self, c: &str) -> Res<Vec<(Func, Sig)>> {
        let me = Type::Param(format!("Self'{c}")); let Type::Param(key) = &me else { unreachable!() };
        let one = |name: &str, params: Vec<(&str, bool)>, ret: Type| { // Show and Order, which the compiler itself makes use of
            let at = Pos::default(); let f = Func { name: name.into(), pos: at, generics: vec![], params: params.iter().map(|p| Param { name: p.0.into(), ty: me.clone(), pos: at, var: p.1 }).collect(), ret: ret.clone(), uses: vec![], body: vec![], is_test: false, public: true, exported: false };
            vec![(f, Sig { params: params.iter().map(|_| (me.clone(), false)).collect(), ret, uses: vec![], keys: vec![key.clone()] })]
        };
        match c { "Show" => return Ok(one("show", vec![("self", false)], Type::Text)), "Order" => return Ok(one("before", vec![("self", false), ("other", false)], Type::Bool)), _ => {} }
        let i = self.interfaces[c].clone(); let home = c.rsplit_once('.').map_or(String::new(), |x| x.0.to_string());
        self.cur = home; self.pcons.insert(key.clone(), vec![c.into()]); self.tparams = [("Self".to_string(), me.clone())].into_iter().collect();
        let mut v: Vec<(Func, Sig)> = vec![];
        for f in i.funcs {
            if v.iter().any(|x| x.0.name == f.name) { return err(f.pos, format!("`{}` asks for `{}` twice", i.name, f.name)); }
            for (u, pos) in &f.uses { if parts(u).is_empty() { return hint(*pos, format!("there is no permission named `{u}`"), "remove it, or see `codi permissions`"); } }
            let mut params = vec![]; for p in &f.params { params.push((self.globalize(&p.ty, p.pos)?, p.var)); }
            let s = Sig { params, ret: self.globalize(&f.ret, f.pos)?, uses: f.uses.iter().map(|u| u.0.clone()).collect(), keys: vec![key.clone()] }; v.push((f, s));
        }
        self.tparams.clear(); Ok(v)
    }
    /// Checks that every type has the functions its interfaces ask for, with the same types and no extra permissions.
    fn keep_promises(&mut self, mods: &[Module]) {
        let all: Vec<String> = self.interfaces.keys().cloned().chain(["Show".into(), "Order".into()]).collect(); let mut asked = BTreeMap::new();
        for c in all { let Some(v) = self.soft(|g| g.asked_for(&c)) else { self.broken.insert(c.rsplit('.').next().unwrap().into()); if let Some(i) = self.interfaces.get(&c) { for f in &i.funcs { self.broken.insert(f.name.clone()); } } continue }; if self.interfaces.contains_key(&c) { for (f, s) in &v { self.asked.insert(format!("{c}.{}", f.name), s.clone()); } } asked.insert(c, v); }
        for m in mods { for d in &m.prog.types {
            let full = qual(&m.name, &d.name); let Some(kept) = self.promises.get(&full).cloned() else { continue }; self.cur = m.name.clone();
            let Some(info) = self.defs.get(&full) else { continue }; let keys = info.keys.clone(); let Some(me) = self.soft(|g| g.inst(&full, keys.iter().map(|k| Type::Param(k.clone())).collect(), d.pos)) else { continue };
            for (c, (_, at)) in kept.iter().zip(&d.promises) { self.soft(|g| {
                if c == "Order" && !g.supports(&me, "Equal", &mut BTreeSet::new()) { return hint(*at, format!("`{}` can't promise `Order`, because something inside it can't be compared with ==", d.name), "types with an order can always be compared"); }
                for (f, s) in asked.get(c).into_iter().flatten() { g.soft(|g| {
                    let map: Binds = [(s.keys[0].clone(), me.clone())].into_iter().collect(); let mut want = vec![]; for p in &s.params { want.push(g.subst(&p.0, &map, *at)?); } let ret = g.subst(&s.ret, &map, *at)?;
                    let own = format!("{full}.{}", f.name); let text = g.spell(d, f, &want, &ret);
                    let Some(has) = g.funcs.get(&own).cloned() else { return hint(*at, format!("`{}` promises `{}`, but has no function `{}`", d.name, pretty(c), f.name), format!("add `{text}`")) };
                    let pos = m.prog.funcs.iter().find(|x| x.name == format!("{}.{}", d.name, f.name)).map_or(*at, |x| x.pos); let mut map = Binds::new();
                    let open = Type::Func(has.params.iter().map(|p| p.0.clone()).collect(), Box::new(has.ret.clone()));
                    let fits = has.params.len() == want.len() && has.params.iter().zip(&s.params).all(|(a, b)| a.1 == b.1) && g.unify(&open, &Type::Func(want, Box::new(ret)), &mut map, &has.keys);
                    if !fits { return hint(pos, format!("`{}.{}` does not match what `{}` asks for", d.name, f.name, pretty(c)), format!("write it as `{text}`")); }
                    let who = format!("{}.{}", d.name, f.name); g.solved(&map, &has.keys, &who, pos)?;
                    let may: Vec<&str> = s.uses.iter().flat_map(|u| parts(u)).collect(); let extra: Vec<&str> = has.uses.iter().flat_map(|u| parts(u)).filter(|p| !may.contains(p)).collect();
                    if !extra.is_empty() {
                        let how = if g.interfaces.contains_key(c) { format!("add `uses {}` to `{}` in the interface, or remove it here", extra.join(", "), f.name) } else { "remove it here".to_string() };
                        return hint(pos, format!("`{who}` uses `{}`, but `{}` does not allow that", extra.join(", "), pretty(c)), how);
                    }
                    g.promised.insert(own); Ok(())
                }); }
                Ok(())
            }); }
        } }
    }
    /// What a function that keeps a promise looks like, for messages.
    fn spell(&self, d: &TypeDef, f: &Func, want: &[Type], ret: &Type) -> String {
        let g = if d.generics.is_empty() { String::new() } else { format!("[{}]", d.generics.iter().map(|(n, c)| if c.is_empty() { n.clone() } else { format!("{n}: {}", c.iter().map(|c| c.0.clone()).collect::<Vec<_>>().join(" + ")) }).collect::<Vec<_>>().join(", ")) };
        let ps: Vec<String> = f.params.iter().zip(want).map(|(p, t)| format!("{}{}: {t}", if p.var { "var " } else { "" }, p.name)).collect();
        let r = if *ret == Type::Nothing { String::new() } else { format!(" -> {ret}") }; let u = if f.uses.is_empty() { String::new() } else { format!(" uses {}", f.uses.iter().map(|u| u.0.clone()).collect::<Vec<_>>().join(", ")) };
        format!("fn {}.{}{g}({}){r}{u}", d.name, f.name, ps.join(", "))
    }
    /// Code that calls a type's own function for a promise the compiler makes use of: `show` or `before`.
    pub fn kept(&mut self, t: &Type, f: &str, pos: Pos) -> Res<String> {
        let Type::User(n) = t else { unreachable!() }; let full = format!("{}.{f}", self.insts[n].0); let mut map = Binds::new();
        // One that does not match the promise was refused where it is written.
        let Some(sig) = self.funcs.get(&full).filter(|_| self.promised.contains(&full)).cloned() else { return known(pos) };
        self.unify(&sig.params[0].0, t, &mut map, &sig.keys); let who = pretty(&full); let me = self.fname.clone(); self.calls.entry(me).or_default().push((who.clone(), pos.code()));
        let targs = self.solved(&map, &sig.keys, &who, pos)?; Ok(format!("fn_{}", cid(&self.instance(&full, targs, pos)?)))
    }

    // ---- uses ----
    pub fn call_fn<'a>(&mut self, full: &str, mut recv: Option<(V, &'a Expr, usize)>, args: &'a [Expr], want: Option<&Type>, pos: Pos) -> Res<V> {
        let sig = self.funcs.get(full).unwrap_or_else(|| &self.asked[full]).clone(); let who = pretty(full); let (me, method) = (self.fname.clone(), recv.is_some() as usize);
        if args.len() + method != sig.params.len() { return err(pos, format!("`{who}` takes {} value(s), but got {}", sig.params.len() - method, args.len())); }
        for u in &sig.uses { if !parts(u).is_empty() { self.need(u, &who, pos)?; } }
        self.calls.entry(me).or_default().push((who.clone(), pos.code()));
        let mut map = Binds::new();
        if let (Some(w), false) = (want, sig.keys.is_empty()) { let r = match &sig.ret { Type::Fallible(t) => (**t).clone(), t => t.clone() }; let mut m = Binds::new(); if self.unify(&r, w, &mut m, &sig.keys) { map = m; } }
        let mut out: Vec<Arg> = vec![];
        // One wrong value does not keep the others from being checked, except where they tell what types the function works with.
        let (mut lost, open) = (false, !sig.keys.is_empty());
        for (i, (pt, var)) in sig.params.iter().enumerate() { let r = self.soft(|g| {
            let is_recv = i < method; let e = if is_recv { recv.as_ref().unwrap().1 } else { &args[i - method] };
            if *var {
                let inner = match &e.kind { Kind::Var(x) => &**x, _ if is_recv => e, _ => return hint(e.pos, format!("`{who}` changes this value"), "write `var` in front of it to agree to that") };
                let (lv, ty) = g.target(inner)?; g.learn(pt, &ty, &mut map, &sig.keys, inner.pos)?; let root = g.root(inner);
                if out.iter().any(|a| matches!(a, Arg::Var(_, _, r) if *r == root)) { return err(e.pos, "the same variable can't be changed through two parameters at once"); }
                out.push(Arg::Var(lv, ty, root));
            } else if is_recv { let (x, e, mark) = recv.take().unwrap(); g.learn(pt, &x.ty, &mut map, &sig.keys, e.pos)?; out.push(Arg::Val(x, e, mark)); }
            else {
                if let Kind::Var(_) = e.kind { return hint(e.pos, format!("`{who}` does not change this value"), "remove `var`"); }
                let x = g.typed(e, pt, &mut map, &sig.keys)?; out.push(Arg::Val(x, e, g.changed.len()));
            }
            Ok(())
        }); if r.is_none() { lost = true; if open { break; } } }
        if lost { return known(pos); }
        let targs = self.solved(&map, &sig.keys, &who, pos)?;
        // Anything borrowed from a variable that this call changes is held on its own first.
        let roots: Vec<String> = out.iter().filter_map(|a| if let Arg::Var(_, _, r) = a { r.clone() } else { None }).collect();
        for a in out.iter_mut() { if let Arg::Val(x, e, mark) = a { if self.root(e).map_or(false, |r| roots.contains(&r)) { *mark = 0; self.changed.extend(roots.iter().cloned()); } self.guard(e, x, *mark); } }
        let ret = self.subst(&sig.ret, &map, pos)?;
        let name = self.instance(full, targs, pos)?;
        // A function that returns or fills in a list may keep storage it was lent.
        let keeps = |g: &Self, t: &Type| g.holds_list(t, &mut BTreeSet::new());
        if keeps(self, &ret) || out.iter().any(|a| matches!(a, Arg::Var(_, t, _) if keeps(self, t))) { for a in &out { let c = match a { Arg::Val(x, ..) => &x.code, Arg::Var(l, ..) => l }; self.shared.insert(c.clone()); } }
        let mut vals: Vec<A> = out.iter().filter_map(|a| if let Arg::Val(x, ..) = a { Some(self.look(x)) } else { None }).collect();
        // Finding the place that is changed may stop the program too. It comes after the values.
        if out.iter().any(|a| matches!(a, Arg::Var(l, ..) if l.contains("ct_ix("))) { vals.push(A { code: "0".into(), ty: Type::Int, fx: ACTS, owned: false, take: false }); }
        let (code, _) = self.seq(&vals, |x| { let mut x = x.iter(); format!("fn_{}({})", cid(&name), out.iter().map(|a| match a { Arg::Val(..) => x.next().unwrap().clone(), Arg::Var(l, ..) => format!("&{l}") }).collect::<Vec<_>>().join(", ")) });
        Ok(vfx(code, ret))
    }
    /// The name of a function with its real types, which is written out later.
    fn instance(&mut self, full: &str, targs: Vec<Type>, pos: Pos) -> Res<String> {
        let name = inst_name(full, &targs);
        if targs.contains(&Type::Nothing) {
            let sig = &self.funcs[full]; let none: Vec<&String> = sig.keys.iter().zip(&targs).filter(|x| *x.1 == Type::Nothing).map(|x| x.0).collect();
            if self.stores(&sig.ret, &none) || sig.params.iter().any(|p| self.stores(&p.0, &none)) { return hint(pos, format!("`{}` needs a function that gives a value back, and this one gives none", pretty(full)), "return something, or use a function that is made for this, such as `tasks.each`"); }
        }
        // Types this deep, this many calls in, only come from a function that grows them each time round.
        if name.len() > 4000 || self.steps > 50 && targs.iter().any(|t| self.nesting(t) > 50) { return hint(pos, format!("`{}` keeps calling itself with bigger types", pretty(full)), "call it with the same types"); }
        if !targs.is_empty() && !targs.iter().any(|t| self.open(t)) && self.made.insert(name.clone()) { self.queue.push(Inst { full: full.into(), args: targs, name: name.clone(), steps: self.steps + 1 }); }
        Ok(name)
    }
    /// A named function as a value. Whoever names it needs its permissions, because it can be called from anywhere after that.
    pub fn func_value(&mut self, full: &str, want: Option<&Type>, pos: Pos) -> Res<V> {
        let (sig, who) = (self.funcs[full].clone(), pretty(full));
        if sig.params.iter().any(|p| p.1) { return hint(pos, format!("`{who}` changes its caller's value, so it can't be used as a value itself"), "call it from a function without a name"); }
        for u in &sig.uses { if !parts(u).is_empty() { self.need(u, &who, pos)?; } }
        let me = self.fname.clone(); self.calls.entry(me).or_default().push((who.clone(), pos.code()));
        let open = Type::Func(sig.params.iter().map(|p| p.0.clone()).collect(), Box::new(sig.ret.clone())); let mut map = Binds::new();
        if !sig.keys.is_empty() && !want.map_or(false, |w| self.unify(&open, w, &mut map, &sig.keys)) { return hint(pos, format!("can't tell which types `{who}` should work with here"), "wrap it and write them down, as in `fn(x: Int) = ...`"); }
        let targs = self.solved(&map, &sig.keys, &who, pos)?; let t = self.subst(&open, &map, pos)?; let name = self.instance(full, targs, pos)?;
        Ok(self.wrap_fn(&cid(&name), t))
    }
    /// The open form of a type, and what `want` already says about it.
    fn start(&mut self, full: &str, want: Option<&Type>) -> (String, Vec<String>, Binds) {
        let keys = self.defs[full].keys.clone(); let open = inst_name(full, &keys.iter().map(|k| Type::Param(k.clone())).collect::<Vec<_>>());
        let mut map = Binds::new(); if let (Some(w), false) = (want, keys.is_empty()) { let mut m = Binds::new(); if self.unify(&Type::User(open.clone()), w, &mut m, &keys) { map = m; } }
        (open, keys, map)
    }
    pub fn variant(&mut self, full: &str, vn: &str, args: &[Expr], want: Option<&Type>, pos: Pos) -> Res<V> {
        if self.ruined.contains(full) { return known(pos); }
        let en = pretty(full); let (open, keys, mut map) = self.start(full, want); let vs = self.enums[&open].clone();
        let Some(k) = vs.iter().position(|v| v.0 == vn) else { return hint(pos, format!("`{en}` has no variant `{vn}`"), format!("its variants are: {}", vs.iter().map(|v| v.0.as_str()).collect::<Vec<_>>().join(", "))) };
        let ts = &vs[k].1;
        if ts.len() != args.len() { return err(pos, format!("`{en}.{vn}` holds {} value(s), but got {}", ts.len(), args.len())); }
        let mut a = vec![]; for (e, t) in args.iter().zip(ts) { let x = self.typed(e, t, &mut map, &keys)?; a.push(self.give(&x)); }
        let targs = self.solved(&map, &keys, &format!("{en}.{vn}"), pos)?; let t = self.inst(full, targs, pos)?; self.know(&t);
        let (c, Type::User(name)) = (ctype(&t), &t) else { unreachable!() };
        let bx: Vec<Option<String>> = self.enums[name][k].1.iter().map(|t| if self.boxed(t, name) { Some(mangle(t)) } else { None }).collect();
        let (code, fx) = self.seq(&a, |x| if x.is_empty() { format!("({c}){{ .tag = {k} }}") } else { format!("({c}){{ .tag = {k}, .u.v{k} = {{ {} }} }}", x.iter().zip(&bx).map(|(x, b)| match b { Some(m) => format!("mk_{m}({x})"), None => x.clone() }).collect::<Vec<_>>().join(", ")) });
        Ok(V { code, ty: t, place: None, fx })
    }
    pub fn make(&mut self, n: &str, fields: &[(String, Expr)], want: Option<&Type>, pos: Pos) -> Res<V> {
        let full = self.find_type(n, pos)?; let (open, keys, mut map) = self.start(&full, want);
        let Some(def) = self.structs.get(&open).cloned() else { return err(pos, format!("`{n}` is an enum, so it is made from a variant")) };
        let (mut a, mut names, mut lost, mut strange) = (vec![], vec![], false, false);
        for (f, fe) in fields {
            let Some(t) = self.soft(|g| g.field(&Type::User(open.clone()), f, fe.pos)) else { strange = true; continue };
            if names.contains(f) { self.tell(err(fe.pos, format!("`{f}` is set twice"))); continue; } names.push(f.clone());
            match self.soft(|g| { let x = g.typed(fe, &t, &mut map, &keys)?; Ok(g.give(&x)) }) { Some(x) => a.push(x), None => lost = true }
        }
        // A field with a wrong name is probably the one that seems to be missing.
        if strange { return known(pos); }
        let miss: Vec<&str> = def.iter().filter(|d| !names.contains(&d.0)).map(|d| d.0.as_str()).collect();
        if !miss.is_empty() {
            if self.home(&full) != self.cur && miss.iter().any(|m| self.hidden.contains(&(full.clone(), m.to_string()))) { return hint(pos, format!("`{n}` has private fields, so it can't be made here"), "use a function from its module"); }
            return err(pos, format!("`{n}` still needs: {}", miss.join(", ")));
        }
        if lost { return known(pos); }
        let targs = self.solved(&map, &keys, n, pos)?; let t = self.inst(&full, targs, pos)?; self.know(&t); let c = ctype(&t);
        let (code, fx) = self.seq(&a, |x| format!("({c}){{ {} }}", if x.is_empty() { "0".into() } else { names.iter().zip(x).map(|(n, x)| format!(".f_{n} = {x}")).collect::<Vec<_>>().join(", ") }));
        Ok(V { code, ty: t, place: None, fx })
    }
    pub fn field(&self, t: &Type, f: &str, pos: Pos) -> Res<Type> {
        if let Type::User(n) = t { if let Some(fs) = self.structs.get(n) {
            let base = &self.insts[n].0; let hid = self.home(base) != self.cur;
            if hid && self.hidden.contains(&(base.clone(), f.into())) { return hint(pos, format!("the field `{f}` of {t} is private to its module"), "use a function from that module, or mark the field `pub` there"); }
            let seen: Vec<&str> = fs.iter().map(|x| x.0.as_str()).filter(|x| !hid || !self.hidden.contains(&(base.clone(), x.to_string()))).collect();
            return match fs.iter().find(|x| x.0 == f) { Some(x) => Ok(x.1.clone()), None if seen.is_empty() => err(pos, format!("{t} has no field `{f}`")), None => hint(pos, format!("{t} has no field `{f}`"), match Gen::near(f, seen.iter().copied()) { Some(x) => format!("did you mean `{x}`?"), None => format!("its fields are: {}", seen.join(", ")) }) };
        } }
        let m = format!("{t} has no field `{f}`"); if matches!(t, Type::Text | Type::List(_)) && matches!(f, "length" | "size" | "count") { hint(pos, m, "its length is `.len`") } else { err(pos, m) }
    }

    // ---- == and hashing ----
    pub fn eq_code(&mut self, t: &Type, a: &str, b: &str) -> String {
        match plain(t) { Type::Text => format!("ct_text_eq({a}, {b})"), t @ (Type::List(_) | Type::User(_)) => { let m = mangle(&t); self.ops.insert((t, false)); format!("eq_{m}({a}, {b})") } _ => format!("({a} == {b})") }
    }
    pub fn hash_code(&mut self, t: &Type, a: &str) -> String {
        match plain(t) { Type::Text => format!("ct_hash_text({a})"), t @ (Type::List(_) | Type::User(_)) => { let m = mangle(&t); self.ops.insert((t, true)); format!("hash_{m}({a})") } _ => format!("ct_hash_int((int64_t){a})") }
    }
    /// Writes the comparison and hashing functions that were asked for, and the ones those need.
    pub fn emit_ops(&mut self) -> String {
        let (mut protos, mut out, mut done) = (String::new(), String::new(), BTreeSet::new());
        while let Some((t, h)) = self.ops.iter().find(|x| !done.contains(*x)).cloned() {
            done.insert((t.clone(), h)); if self.open(&t) { continue; }
            let (c, m) = (ctype(&t), mangle(&t));
            let each = |g: &mut Self, t: &Type, a: String, b: String| if h { format!("h = ct_hash_mix(h, {});", g.hash_code(t, &a)) } else { format!("if (!{}) return false;", g.eq_code(t, &a, &b)) };
            let mut b = String::new();
            match &t {
                Type::List(e) => { let x = each(self, e, "a.d[i]".into(), "b.d[i]".into()); let _ = write!(b, "{} for (int64_t i = 0; i < a.len; i++) {x}", if h { "h = a.len;" } else { "if (a.len != b.len) return false;" }); }
                Type::User(n) => if let Some(f) = self.structs.get(n).cloned() { for (f, t) in f { let _ = write!(b, "{} ", each(self, &t, format!("a.f_{f}"), format!("b.f_{f}"))); } } else {
                    b += if h { "h = a.tag; " } else { "if (a.tag != b.tag) return false; " };
                    for (i, (_, ts)) in self.enums[n].clone().iter().enumerate() { if ts.is_empty() { continue; } let _ = write!(b, "if (a.tag == {i}) {{ "); for (k, t) in ts.iter().enumerate() { let v = if self.boxed(t, n) { "->v" } else { "" }; let _ = write!(b, "{} ", each(self, t, format!("a.u.v{i}.a{k}{v}"), format!("b.u.v{i}.a{k}{v}"))); } b += "} "; }
                },
                _ => {}
            }
            let sig = if h { format!("static int64_t hash_{m}({c} a)") } else { format!("static bool eq_{m}({c} a, {c} b)") };
            let _ = writeln!(protos, "{sig};"); let _ = writeln!(out, "{sig} {{ {}{b} return {}; }}", if h { "int64_t h = 0; " } else { "" }, if h { "h" } else { "true" });
        }
        protos + &out
    }
    /// Records a type, and everything inside it, for output.
    pub fn know(&mut self, t: &Type) {
        if self.open(t) { return; }
        if let Type::List(x) | Type::Secret(x) | Type::Fallible(x) = t { self.know(x); }
        if matches!(t, Type::Secret(_)) || !self.types.insert(plain(t)) { return; }
        if let Type::User(n) = t { for p in self.parts(n) { self.know(&p); } }
        if let Type::Func(a, r) = t { for p in a.iter().chain([&**r]) { self.know(p); } }
    }
}

