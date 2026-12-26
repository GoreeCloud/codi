use crate::ast::*;
use crate::lexer::*;

pub struct Parser<'a> { t: Vec<(Tok, Pos)>, i: usize, src: &'a [&'a str], depth: usize, /** Mistakes after which it went on. */ errs: Vec<Error>, broken: Vec<String> }

/// A program, or the first mistake in its layout.
pub fn parse(src: &str, file: usize) -> Res<Program> { let (p, mut e) = parse_all(src, file); if e.is_empty() { Ok(p) } else { Err(e.remove(0)) } }
/// What could be read of a program, and every mistake in its layout.
pub fn parse_all(src: &str, file: usize) -> (Program, Vec<Error>) {
    let lines: Vec<&str> = src.lines().collect(); let (t, errs) = lex_all(src, Pos { file, line: 1, col: 1 });
    let mut p = Parser { t, i: 0, src: &lines, depth: 0, errs, broken: vec![] };
    let mut g = p.program(); g.broken = p.broken; let mut e = p.errs;
    // One mistake in the layout makes the rest of its line look wrong too. What was noticed first says most: brackets before the rest.
    let mut lines = std::collections::BTreeSet::new(); e.retain(|e| lines.insert(e.pos.line)); e.sort_by_key(|e| (e.pos.line, e.pos.col)); (g, e)
}

/// So many levels fit inside one another.
const DEEPEST: usize = 200;
/// So many mistakes in the layout of one file are looked for.
const MOST: usize = 200;

fn upper(s: &str) -> bool { s.starts_with(|c: char| c.is_ascii_uppercase()) }

impl<'a> Parser<'a> {
    fn peek(&self) -> &Tok { &self.t[self.i].0 }
    fn pos(&self) -> Pos { self.t[self.i].1 }
    fn next(&mut self) -> Tok { let t = self.t[self.i].0.clone(); if self.i + 1 < self.t.len() { self.i += 1; } t }
    fn is(&self, s: &str) -> bool { match self.peek() { Tok::Sym(x) => *x == s, Tok::Id(x) => x == s && KEYWORDS.contains(&s), _ => false } }
    fn eat(&mut self, s: &str) -> bool { if self.is(s) { self.next(); true } else { false } }
    fn show(&self) -> String {
        match self.peek() { Tok::Nl => "the end of the line".into(), Tok::Eof => "the end of the file".into(), Tok::Sym(s) => format!("`{s}`"), Tok::Id(s) => format!("`{s}`"), Tok::Int(v) => format!("`{v}`"), Tok::Float(v) => format!("`{v}`"), Tok::Str(_) => "text".into() }
    }
    fn want(&mut self, s: &str, why: &str) -> Res<()> { if self.eat(s) { Ok(()) } else if s == "{" && self.is("=") { hint(self.pos(), format!("expected `{s}` {why}, found `=`"), "to compare, write `==`") } else { err(self.pos(), format!("expected `{s}` {why}, found {}", self.show())) } }
    fn nl(&mut self) { while matches!(self.peek(), Tok::Nl) || self.is(";") { self.next(); } }
    fn ident(&mut self, what: &str) -> Res<String> {
        match self.peek().clone() {
            Tok::Id(s) if KEYWORDS.contains(&s.as_str()) => err(self.pos(), format!("`{s}` is a reserved word, so it can't be {what}")),
            Tok::Id(s) => { self.next(); Ok(s) }
            _ => err(self.pos(), format!("expected {what}, found {}", self.show())),
        }
    }
    fn lower_ident(&mut self, what: &str) -> Res<String> {
        let p = self.pos(); let s = self.ident(what)?;
        if upper(&s) { return hint(p, format!("{what} must start with a small letter"), "capital first letters are for types and variants"); }
        Ok(s)
    }

    // ---- after a mistake ----
    fn report(&mut self, e: Error) { if self.errs.len() < MOST { self.errs.push(e); } }
    /// Every bracket has a partner by now, so a block never reaches the end of the file. If it did, this would go on for ever.
    fn more(&self) -> Res<()> { if matches!(self.peek(), Tok::Eof) { err(self.pos(), "the file ended while `{` was still open") } else { Ok(()) } }
    /// Goes to the end of what starts at `from`: the end of its line, `,` if that ends it too, or the bracket that closes what it stands in.
    fn skip(&mut self, from: usize, comma: bool) {
        let (bad, mut k, mut d) = (self.i, from, 0usize);
        while k + 1 < self.t.len() {
            match &self.t[k].0 { Tok::Sym("(" | "[" | "{") => d += 1, Tok::Sym(")" | "]" | "}") if d == 0 => break, Tok::Sym(")" | "]" | "}") => d -= 1, Tok::Nl | Tok::Sym(";") if d == 0 && k >= bad => break, Tok::Sym(",") if comma && d == 0 && k >= bad => break, _ => {} }
            k += 1;
        }
        self.i = k;
    }
    /// The blocks that belong to what starts at `from`, after a mistake in front of the first one: `if a = b { ... } else { ... }`.
    fn blocks(&mut self, from: usize) -> Vec<Vec<Stmt>> {
        let mut all = vec![]; let bad = self.i; let mut k = from; let mut d = 0usize;
        while k + 1 < self.t.len() {
            match &self.t[k].0 {
                Tok::Sym("{") if d == 0 && k >= bad => { self.i = k; if self.depth >= DEEPEST { break; } if let Ok(b) = self.block() { all.push(b); } k = self.i; let mut n = k; while matches!(self.t[n].0, Tok::Nl) { n += 1; } if matches!(&self.t[n].0, Tok::Id(s) if s == "else") { k = n + 1; } continue; }
                Tok::Sym("(" | "[" | "{") => d += 1, Tok::Sym(")" | "]" | "}") if d == 0 => break, Tok::Sym(")" | "]" | "}") => d -= 1, Tok::Nl | Tok::Sym(";") if d == 0 && k >= bad => break, _ => {}
            }
            k += 1;
        }
        self.i = k; all
    }

    fn program(&mut self) -> Program {
        let mut g = Program::default(); let mut astray = false;
        loop {
            self.nl(); if matches!(self.peek(), Tok::Eof) { return g; }
            let (from, depth) = (self.i, self.depth);
            let Err(e) = self.declaration(&mut g) else { astray = false; continue };
            // When a body ends too early, every line after it would stand outside. Hearing of the first one is enough.
            let stray = e.msg.starts_with("expected a declaration"); if !(stray && astray) { self.report(e); } astray = stray; self.depth = depth;
            // Whoever uses what this would have declared is not to blame.
            let mut k = from; let mut code = false; while matches!(&self.t[k].0, Tok::Id(s) if ["pub", "export", "fn", "struct", "enum", "interface", "const", "let", "var", "use"].contains(&s.as_str())) { code |= self.t[k].0 == Tok::Id("fn".into()); k += 1; } code |= self.t[k].0 == Tok::Id("test".into());
            while let Tok::Id(n) = &self.t[k].0 { self.broken.push(n.clone()); if !matches!(self.t[k + 1].0, Tok::Sym(".")) { break; } k += 2; }
            let end = self.i.max(from); if code { self.blocks(from); } if self.i <= end { self.i = end; self.skip(from, false); }
            // A bracket that closes nothing here would be met again and again.
            if self.i == from || !matches!(self.peek(), Tok::Nl | Tok::Eof) { self.next(); }
        }
    }
    /// One declaration. It is kept as soon as it is complete, also if something follows it that does not belong there.
    fn declaration(&mut self, g: &mut Program) -> Res<()> {
        {
            let pos = self.pos();
            if self.eat("use") {
                let mut path = vec![self.lower_ident("a module name")?];
                while self.eat(".") { path.push(self.lower_ident("a module name")?); }
                g.uses.push((path, pos)); return self.end_line();
            }
            let exported = matches!((self.peek(), self.t.get(self.i + 1)), (Tok::Id(s), Some((Tok::Id(f), _))) if s == "export" && f == "fn"); if exported { self.next(); }
            let public = exported || self.eat("pub");
            if !exported && public && matches!(self.peek(), Tok::Id(s) if s == "export") { return hint(self.pos(), "`export` already includes `pub`", "remove `pub`"); }
            if public && self.is("test") { return hint(self.pos(), "expected a declaration, found `test`", "a test belongs to its file and can't be shared; remove `pub`"); }
            if self.eat("fn") {
                let mut name = self.ident("a function name")?;
                if upper(&name) { self.want(".", "and a method name after the type")?; name = format!("{name}.{}", self.lower_ident("a method name")?); }
                let generics = self.generics()?;
                self.want("(", "after the function name")?;
                let mut params = vec![];
                while !self.is(")") {
                    let var = self.eat("var");
                    let p = self.pos(); let n = self.lower_ident("a parameter name")?;
                    self.want(":", "and a type after the parameter name")?;
                    params.push(Param { name: n, ty: self.ty()?, pos: p, var });
                    if !self.eat(",") { break; }
                }
                self.want(")", "to close the parameters")?;
                let ret = self.result()?.unwrap_or(Type::Nothing);
                let uses = self.uses()?;
                let body = if self.eat("=") {
                    let e = self.expr()?;
                    let k = if ret == Type::Nothing { StmtKind::Expr(e.clone()) } else { StmtKind::Return(Some(e.clone())) };
                    vec![Stmt { pos: e.pos, kind: k }]
                } else { self.block()? };
                g.funcs.push(Func { name, pos, generics, params, ret, uses, body, is_test: false, public, exported });
            } else if self.eat("test") {
                let name = match self.next() { Tok::Str(p) => match &p[..] { [StrPart::Lit(s)] => s.clone(), _ => return err(pos, "a test name can't contain `{ }`") }, _ => return err(pos, "write a name in quotes after `test`") };
                let uses = self.uses()?;
                g.funcs.push(Func { name, pos, generics: vec![], params: vec![], ret: Type::Fallible(Box::new(Type::Nothing)), uses, body: self.block()?, is_test: true, public: false, exported: false });
            } else if self.eat("struct") {
                let name = self.type_name()?; let generics = self.generics()?; let promises = self.promises()?;
                self.want("{", "to open the struct")?;
                let (mut f, mut places) = (vec![], vec![]);
                loop {
                    self.nl(); if self.eat("}") { break; } self.more()?;
                    let public = self.eat("pub");
                    let (from, depth) = (self.i, self.depth); let r = (|| { let n = self.lower_ident("a field name")?; self.want(":", "and a type after the field name")?; Ok(Field { name: n, ty: self.ty()?, public }) })();
                    match r { Ok(x) => { places.push(self.t[from].1); f.push(x) } Err(e) => { self.report(e); self.depth = depth; self.broken.push(name.clone()); self.skip(from, true); } }
                    self.apart("field");
                }
                if !self.broken.contains(&name) { g.types.push(TypeDef { name, pos, generics, promises, places, shape: Shape::Struct(f), public }); }
            } else if self.eat("enum") {
                let name = self.type_name()?; let generics = self.generics()?; let promises = self.promises()?;
                self.want("{", "to open the enum")?;
                let (mut v, mut places) = (vec![], vec![]);
                loop {
                    self.nl(); if self.eat("}") { break; } self.more()?;
                    let (from, depth) = (self.i, self.depth);
                    let r = (|| {
                        let n = self.type_name()?; let mut tys = vec![];
                        if self.eat("(") { while !self.is(")") { tys.push(self.ty()?); if !self.eat(",") { break; } } self.want(")", "to close the variant")?; }
                        Ok((n, tys))
                    })();
                    match r { Ok(x) => { places.push(self.t[from].1); v.push(x) } Err(e) => { self.report(e); self.depth = depth; self.broken.push(name.clone()); self.skip(from, true); } }
                    self.apart("variant");
                }
                if v.is_empty() && !self.broken.contains(&name) { return err(pos, format!("enum `{name}` has no variants")); }
                if !self.broken.contains(&name) { g.types.push(TypeDef { name, pos, generics, promises, places, shape: Shape::Enum(v), public }); }
            } else if matches!((self.peek(), self.t.get(self.i + 1)), (Tok::Id(s), Some((Tok::Id(_), _))) if s == "interface") {
                self.next(); let name = self.type_name()?; if self.is("[") { return hint(self.pos(), "an interface can't have type parameters yet", "write the real types in its functions"); }
                self.want("{", "to open the interface")?; let mut funcs = vec![];
                loop { self.nl(); if self.eat("}") { break; } self.more()?; funcs.push(self.asked(&name)?); if !self.is("}") { self.end_item()?; } }
                if funcs.is_empty() { return hint(pos, format!("the interface `{name}` asks for nothing"), "list what a type has to be able to do, as in `fn area(self) -> Float`"); }
                g.interfaces.push(Interface { name, pos, funcs, public });
            } else if self.eat("const") {
                let n = self.ident("a constant name")?; self.want("=", "and a value")?;
                g.consts.push((n, self.expr()?, pos, public));
            } else {
                return hint(pos, format!("expected a declaration, found {}", self.show()), "top-level code starts with use, pub, export, fn, struct, enum, interface, const or test");
            }
            self.end_line()
        }
    }
    /// `: Shape + Show` after the name of a type.
    fn promises(&mut self) -> Res<Vec<(String, Pos)>> { let mut v = vec![]; if self.eat(":") { loop { let p = self.pos(); v.push((self.interface_name()?, p)); if !self.eat("+") { break; } } } Ok(v) }
    /// The name of an interface, with its module where needed.
    fn interface_name(&mut self) -> Res<String> {
        if let (Tok::Id(m), Some((Tok::Sym("."), _))) = (self.peek().clone(), self.t.get(self.i + 1)) { if !upper(&m) { let m = self.ident("a module name")?; self.next(); return Ok(format!("{m}.{}", self.type_name()?)); } }
        self.type_name()
    }
    /// One line of an interface: `fn area(self) -> Float`.
    fn asked(&mut self, of: &str) -> Res<Func> {
        let pos = self.pos(); self.want("fn", "to say what a type has to be able to do")?;
        let name = self.lower_ident("a function name")?;
        if self.is("[") { return hint(self.pos(), "a function in an interface can't have type parameters", "write the real types"); }
        self.want("(", "after the function name")?;
        let var = self.eat("var"); let p = self.pos();
        if !matches!(self.peek(), Tok::Id(s) if s == "self") { return hint(p, format!("the first parameter of `{name}` has to be `self`"), format!("write `fn {name}(self)`; `self` is the value itself")); }
        self.next(); let me = || Type::User("Self".into()); let mut params = vec![Param { name: "self".into(), ty: me(), pos: p, var }];
        while self.eat(",") {
            if self.is(")") { break; }
            let var = self.eat("var"); let p = self.pos(); let n = self.lower_ident("a parameter name")?; self.want(":", "and a type after the parameter name")?;
            params.push(Param { name: n, ty: self.ty()?, pos: p, var });
        }
        self.want(")", "to close the parameters")?;
        let ret = self.result()?.unwrap_or(Type::Nothing); let uses = self.uses()?;
        if self.is("=") || self.is("{") { return hint(self.pos(), "an interface only says what a type has to be able to do", format!("write the body with each type that promises `{of}`, as in `fn Circle.{name}(...)`")); }
        Ok(Func { name, pos, generics: vec![], params, ret, uses, body: vec![], is_test: false, public: true, exported: false })
    }
    /// Between two fields or variants stands a comma or a new line. Without one, both are clear all the same, so it goes on.
    fn apart(&mut self, what: &str) {
        if self.eat(",") || self.is("}") || self.is(";") || matches!(self.peek(), Tok::Nl | Tok::Eof) { return; }
        let e = Error { pos: self.pos(), msg: format!("expected a new line after this {what}, found {}", self.show()), hint: Some("or put `,` between them".into()) }; self.report(e);
    }
    fn end_item(&self) -> Res<()> { if self.is(";") { Ok(()) } else { self.end_line() } }
    fn end_line(&self) -> Res<()> { if matches!(self.peek(), Tok::Nl | Tok::Eof) { Ok(()) } else { err(self.pos(), format!("expected a new line, found {}", self.show())) } }
    /// `[T, K: Key, V: Order + Show]`
    fn generics(&mut self) -> Res<Vec<Generic>> {
        let mut g: Vec<Generic> = vec![];
        if !self.eat("[") { return Ok(g); }
        while !self.is("]") {
            let p = self.pos(); let n = self.type_name()?; let mut c = vec![];
            if g.iter().any(|x| x.0 == n) { return err(p, format!("`{n}` is listed twice")); }
            if self.eat(":") { loop { let p = self.pos(); c.push((self.interface_name()?, p)); if !self.eat("+") { break; } } }
            g.push((n, c)); if !self.eat(",") { break; }
        }
        if g.is_empty() { return err(self.pos(), "name at least one type, as in [T]"); }
        self.want("]", "to close the type names")?; Ok(g)
    }
    /// `-> Int`, `-> Int!` or `-> !`
    fn result(&mut self) -> Res<Option<Type>> {
        if !self.eat("->") { return Ok(None); }
        if self.eat("!") { return Ok(Some(Type::Fallible(Box::new(Type::Nothing)))); }
        let none = matches!(self.peek(), Tok::Id(s) if s == "Nothing") && !matches!(self.t.get(self.i + 1), Some((Tok::Sym("?"), _)));
        let t = if none { self.next(); Type::Nothing } else { self.ty()? }; Ok(Some(if self.eat("!") { Type::Fallible(Box::new(t)) } else { t }))
    }
    /// A function without a name: `fn(a, b) = a < b` or `fn(x: Int) -> Int { ... }`.
    fn lambda(&mut self) -> Res<Kind> {
        self.want("fn", "to start a function")?;
        if let Tok::Id(n) = self.peek() { if !KEYWORDS.contains(&n.as_str()) { return hint(self.pos(), "a function inside another one has no name of its own", format!("store it, as in `let {n} = fn(...) ...`, or move it out of this function")); } }
        self.want("(", "after `fn`")?; let mut params = vec![];
        while !self.is(")") {
            if self.is("var") { return hint(self.pos(), "a function without a name can't change its caller's values", "return the new value instead, or use a named function"); }
            let pos = self.pos(); let name = self.lower_ident("a parameter name")?; let ty = if self.eat(":") { Some(self.ty()?) } else { None };
            params.push(LambdaParam { name, ty, pos }); if !self.eat(",") { break; }
        }
        self.want(")", "to close the parameters")?;
        let ret = self.result()?;
        if self.is("uses") { return hint(self.pos(), "`uses` does not belong here", "a function without a name shares the permissions of the function it is written in; remove this"); }
        let (body, short) = if self.eat("=") { let e = self.expr()?; (vec![Stmt { pos: e.pos, kind: StmtKind::Expr(e) }], true) } else { (self.block()?, false) };
        Ok(Kind::Lambda { params, ret, body, short })
    }
    fn uses(&mut self) -> Res<Vec<(String, Pos)>> {
        let mut u = vec![];
        if self.eat("uses") { loop { let p = self.pos(); let mut n = self.ident("a permission name")?; while self.eat(".") { n = format!("{n}.{}", self.ident("a permission name")?); } u.push((n, p)); if !self.eat(",") { break; } } }
        Ok(u)
    }
    fn type_name(&mut self) -> Res<String> {
        let p = self.pos(); let s = self.ident("a type name")?;
        if !upper(&s) { return err(p, format!("`{s}` must start with a capital letter")); }
        Ok(s)
    }
    fn ty(&mut self) -> Res<Type> {
        self.depth += 1; if self.depth > 200 { return err(self.pos(), "this type is nested too deeply"); }
        if self.eat("fn") {
            self.want("(", "after `fn`, as in fn(Int) -> Bool")?; let mut a = vec![];
            while !self.is(")") { a.push(self.ty()?); if !self.eat(",") { break; } }
            self.want(")", "to close the types")?;
            let r = self.result()?.unwrap_or(Type::Nothing); self.depth -= 1; return Ok(Type::Func(a, Box::new(r)));
        }
        let at = self.pos(); let mut s = self.ident("a type name")?;
        if s == "Nothing" { return hint(at, "`Nothing` is only a result, so no value can have this type", "it stands right after `->`; for something that may be missing, write `Text?`"); }
        if !upper(&s) { let p = self.pos(); if !self.is(".") { return err(p, format!("`{s}` must start with a capital letter")); } self.next(); s = format!("{s}.{}", self.type_name()?); }
        let mut t = match s.as_str() {
            "Int" => Type::Int, "Float" => Type::Float, "Bool" => Type::Bool, "Text" => Type::Text,
            "List" | "Secret" => {
                self.want("[", &format!("after {s}, as in {s}[Text]"))?; let t = Box::new(self.ty()?); self.want("]", "to close the type")?;
                if s == "List" { Type::List(t) } else { Type::Secret(t) }
            }
            _ if self.eat("[") => { let mut a = vec![]; while !self.is("]") { a.push(self.ty()?); if !self.eat(",") { break; } } self.want("]", "to close the type")?; Type::App(s, a) }
            _ => Type::User(s),
        };
        let mut more = self.depth; while self.eat("?") { more += 1; if more > 200 { return err(self.pos(), "this type is nested too deeply"); } t = Type::App("Option".into(), vec![t]); }
        self.depth -= 1; Ok(t)
    }

    fn block(&mut self) -> Res<Vec<Stmt>> {
        self.deeper()?; let r = self.block_in(); self.depth -= 1; r
    }
    /// The parser, the checker and the C compiler all go one level down for each of these, so there is an end to it.
    fn deeper(&mut self) -> Res<()> { self.depth += 1; if self.depth > DEEPEST { hint(self.pos(), "this code is nested too deeply (over 200 levels)", "move the inner parts into functions") } else { Ok(()) } }
    fn block_in(&mut self) -> Res<Vec<Stmt>> {
        self.want("{", "to open a block")?;
        let mut v = vec![];
        loop {
            self.nl();
            if self.eat("}") { return Ok(v); }
            self.more()?;
            let (pos, from, depth) = (self.pos(), self.i, self.depth);
            let r = match self.stmt() { Ok(s) => { v.push(s); if self.is("}") || self.is(";") || matches!(self.peek(), Tok::Nl) { Ok(()) } else { err(self.pos(), format!("expected a new line, found {}", self.show())) } } Err(e) => Err(e) };
            let Err(e) = r else { continue }; self.report(e); self.depth = depth;
            let from = from.min(self.t.len() - 1); let name = |k: usize| if let Some((Tok::Id(n), _)) = self.t.get(k) { vec![n.clone()] } else { vec![] };
            let (names, inner) = match &self.t[from].0 { Tok::Id(s) if s == "let" || s == "var" || s == "fn" => (name(from + 1), false), Tok::Id(s) if s == "for" => (name(from + 1), true), Tok::Id(s) => (vec![], s == "if" || s == "while"), _ => (vec![], false) };
            let blocks = if inner { self.blocks(from) } else { self.skip(from, false); vec![] };
            v.push(Stmt { pos, kind: StmtKind::Bad(names, blocks) });
            if self.i == from { self.next(); }
        }
    }
    fn stmt(&mut self) -> Res<Stmt> {
        let pos = self.pos();
        let done = |s: &Self| matches!(s.peek(), Tok::Nl) || s.is("}") || s.is(";") || s.is(",");
        let kind = if self.is("let") || self.is("var") {
            let mutable = self.is("var"); self.next();
            let name = self.lower_ident("a name")?;
            let ty = if self.eat(":") { Some(self.ty()?) } else { None };
            self.want("=", "and a starting value")?;
            StmtKind::Let { name, mutable, ty, value: self.expr()? }
        } else if self.eat("return") { StmtKind::Return(if done(self) { None } else { Some(self.expr()?) })
        } else if self.eat("fail") { StmtKind::Fail(self.expr()?)
        } else if self.eat("expect") {
            let e = self.expr()?;
            let text = self.src.get(pos.line - 1).map_or(String::new(), |l| l.trim().trim_start_matches("expect").trim().to_string());
            StmtKind::Expect(e, text)
        } else if self.eat("break") { StmtKind::Break } else if self.eat("continue") { StmtKind::Continue
        } else if self.eat("while") { let c = self.expr()?; StmtKind::While(c, self.block()?)
        } else if self.eat("for") {
            let n = self.lower_ident("a loop name")?; self.want("in", "after the loop name")?;
            let a = self.expr()?;
            if self.eat("..") { let b = self.expr()?; StmtKind::ForRange(n, a, b, self.block()?) } else { StmtKind::ForEach(n, a, self.block()?) }
        } else {
            let e = self.expr()?;
            let op = match self.peek() { Tok::Sym("=") => Some(None), Tok::Sym("+=") => Some(Some("+")), Tok::Sym("-=") => Some(Some("-")), Tok::Sym("*=") => Some(Some("*")), Tok::Sym("/=") => Some(Some("/")), _ => None };
            if let Some(op) = op { self.next(); StmtKind::Assign(e, op, self.expr()?) } else { StmtKind::Expr(e) }
        };
        Ok(Stmt { pos, kind })
    }

    pub fn expr(&mut self) -> Res<Expr> {
        let mut e = self.bin(0)?;
        while self.is("catch") {
            let pos = self.pos(); self.next();
            let named = matches!((self.peek(), self.t.get(self.i + 1)), (Tok::Id(s), Some((Tok::Sym("{"), _))) if !KEYWORDS.contains(&s.as_str()) && !upper(s));
            let h = if self.is("{") { Handler::Block("_".into(), self.block()?) } else if named { let n = self.lower_ident("an error name")?; Handler::Block(n, self.block()?) } else { Handler::Value(Box::new(self.bin(0)?)) };
            e = Expr { pos, kind: Kind::Catch(Box::new(e), h) };
        }
        Ok(e)
    }
    fn bin(&mut self, level: usize) -> Res<Expr> {
        const L: &[&[&str]] = &[&["or"], &["and"], &["==", "!=", "<", "<=", ">", ">="], &["|", "^"], &["&"], &["<<", ">>"], &["+", "-"], &["*", "/", "%"]];
        if level == L.len() { return self.unary(); }
        if level == 2 && self.is("not") { let pos = self.pos(); self.next(); self.deeper()?; let e = self.bin(2)?; self.depth -= 1; return Ok(Expr { pos, kind: Kind::Unary("not", Box::new(e)) }); }
        let mut a = self.bin(level + 1)?;
        while let Some(op) = L[level].iter().find(|o| self.is(o)) {
            let pos = self.pos(); self.next();
            let b = self.bin(level + 1)?;
            a = Expr { pos, kind: Kind::Binary(op, Box::new(a), Box::new(b)) };
            if level == 2 && L[2].iter().any(|o| self.is(o)) { return hint(self.pos(), "comparisons can't be chained", "write `a < b and b < c`"); }
        }
        Ok(a)
    }
    /// Every nested expression and block passes through here, so this bounds recursion.
    fn unary(&mut self) -> Res<Expr> {
        self.deeper()?; let r = self.unary_in(); self.depth -= 1; r
    }
    fn unary_in(&mut self) -> Res<Expr> {
        let pos = self.pos();
        if self.eat("-") {
            let e = self.unary()?;
            return Ok(match e.kind { Kind::Int(v) => Expr { pos, kind: Kind::Int(-v) }, Kind::Float(v) => Expr { pos, kind: Kind::Float(-v) }, _ => Expr { pos, kind: Kind::Unary("-", Box::new(e)) } });
        }
        if self.eat("try") { let e = self.unary()?; return Ok(Expr { pos, kind: Kind::Try(Box::new(e)) }); }
        let mut e = self.primary()?; let mut steps = 0;
        loop {
            let pos = self.pos(); steps += 1;
            if steps > 500 { return hint(pos, "over 500 calls, fields and indexes follow one another here", "keep a part of it in a variable, as in `let first = ...`, and go on from there"); }
            if self.eat("[") { let ix = self.expr()?; self.want("]", "to close the index")?; e = Expr { pos, kind: Kind::Index(Box::new(e), Box::new(ix)) }; }
            else if self.is("(") { let a = self.args()?; e = Expr { pos, kind: Kind::Apply(Box::new(e), a) }; }
            else if self.eat(".") {
                let n = self.ident("a field or method name")?;
                if let (Kind::Name(m), true) = (&e.kind, upper(&n) && self.struct_body(&n)) { let name = format!("{m}.{n}"); e = Expr { pos: e.pos, kind: Kind::Struct(name, self.struct_fields()?) }; continue; }
                e = if self.is("(") { let a = self.args()?; Expr { pos, kind: Kind::Method(Box::new(e), n, a) } } else { Expr { pos, kind: Kind::Field(Box::new(e), n) } };
            } else { return Ok(e); }
        }
    }
    /// Tells `Point { x: 1 }` from `if n > LIMIT { ... }`.
    fn struct_body(&self, name: &str) -> bool {
        if !self.is("{") { return false; }
        let mut k = self.i + 1;
        while matches!(self.t.get(k), Some((Tok::Nl, _))) { k += 1; }
        match (self.t.get(k).map(|t| &t.0), self.t.get(k + 1).map(|t| &t.0)) {
            (Some(Tok::Id(_)), Some(Tok::Sym(":"))) => true,
            (Some(Tok::Sym("}")), _) => name.chars().any(|c| c.is_ascii_lowercase()),
            _ => false,
        }
    }
    fn struct_fields(&mut self) -> Res<Vec<(String, Expr)>> {
        self.want("{", "to open the struct")?; let mut f = vec![];
        loop { self.nl(); if self.eat("}") { break; } self.more()?; let n = self.lower_ident("a field name")?; self.want(":", "and a value after the field name")?; f.push((n, self.expr()?)); if !self.eat(",") { self.nl(); self.want("}", "to close the struct")?; break; } }
        Ok(f)
    }
    fn args(&mut self) -> Res<Vec<Expr>> {
        self.want("(", "to open the arguments")?;
        let mut v = vec![];
        while !self.is(")") { let p = self.pos(); v.push(if self.eat("var") { Expr { pos: p, kind: Kind::Var(Box::new(self.unary()?)) } } else { self.expr()? }); if !self.eat(",") { break; } }
        self.want(")", "to close the arguments")?;
        Ok(v)
    }
    fn primary(&mut self) -> Res<Expr> {
        let pos = self.pos();
        let kind = match self.peek().clone() {
            Tok::Int(v) => { self.next(); Kind::Int(v) }
            Tok::Float(v) => { self.next(); Kind::Float(v) }
            Tok::Str(parts) => {
                self.next();
                let mut v = vec![];
                for p in parts { v.push(match p {
                    StrPart::Lit(s) => Part::Lit(s),
                    StrPart::Code(s, at) => {
                        let (t, errs) = lex_all(&s, at); let mut q = Parser { t, i: 0, src: self.src, depth: self.depth, errs, broken: vec![] };
                        let e = q.expr(); self.errs.append(&mut q.errs); let e = e?; q.nl();
                        if !matches!(q.peek(), Tok::Eof) { return err(q.pos(), format!("unexpected {} inside `{{ }}`", q.show())); }
                        Part::Expr(e)
                    }
                }); }
                Kind::Text(v)
            }
            Tok::Sym("(") => { self.next(); let e = self.expr()?; self.want(")", "to close the group")?; return Ok(e); }
            Tok::Sym("{") => Kind::Block(self.block()?),
            Tok::Sym("[") => {
                self.next();
                let mut v = vec![];
                while !self.is("]") {
                    v.push(self.expr()?);
                    if v.len() == 1 && self.eat(";") { let n = self.expr()?; self.want("]", "to close the list")?; return Ok(Expr { pos, kind: Kind::Repeat(Box::new(v.remove(0)), Box::new(n)) }); }
                    if !self.eat(",") { break; }
                }
                self.want("]", "to close the list")?;
                Kind::List(v)
            }
            Tok::Id(s) => match s.as_str() {
                "true" => { self.next(); Kind::Bool(true) }
                "false" => { self.next(); Kind::Bool(false) }
                "if" => {
                    self.next(); let c = self.expr()?; let a = self.block()?;
                    let save = self.i; self.nl();
                    let b = if self.eat("else") { Some(if self.is("if") { let p = self.pos(); let e = self.primary()?; vec![Stmt { pos: p, kind: StmtKind::Expr(e) }] } else { self.block()? }) } else { self.i = save; None };
                    Kind::If(Box::new(c), a, b)
                }
                "match" => {
                    self.next(); let s = self.expr()?; self.want("{", "to open the match")?;
                    let mut arms = vec![];
                    loop {
                        self.nl(); if self.eat("}") { break; } self.more()?;
                        let (p, from, depth) = (self.pos(), self.i, self.depth);
                        let r = (|| {
                        let pat = match self.next() {
                            Tok::Int(v) => Pattern::Int(v), Tok::Id(s) if s == "true" => Pattern::Bool(true), Tok::Id(s) if s == "false" => Pattern::Bool(false),
                            Tok::Sym("-") => match self.next() { Tok::Int(v) => Pattern::Int(-v), _ => return err(p, "expected a number after `-`") },
                            Tok::Str(x) => match &x[..] { [StrPart::Lit(s)] => Pattern::Text(s.clone()), _ => return err(p, "a pattern can't contain `{ }`") },
                            Tok::Id(s) if s == "_" => Pattern::Wild,
                            Tok::Id(s) if upper(&s) => { let mut b = vec![]; if self.eat("(") { while !self.is(")") { b.push(self.lower_ident("a name")?); if !self.eat(",") { break; } } self.want(")", "to close the pattern")?; } Pattern::Variant(s, b) }
                            _ => return hint(p, "this is not a pattern", "use a variant such as Circle(r), a literal, or _ for everything else"),
                        };
                        self.want("=>", "after the pattern")?;
                        let body = if self.is("{") { self.block()? } else { vec![self.stmt()?] };
                        arms.push((pat, p, body));
                        if !self.eat(",") && !self.is("}") && !matches!(self.peek(), Tok::Nl) { return err(self.pos(), format!("expected a new line after this arm, found {}", self.show())); }
                        Ok(())
                        })();
                        let Err(e) = r else { continue }; self.report(e); self.depth = depth;
                        // What the arm does is looked at if it can be found.
                        let mut names = vec![]; let (mut k, mut d) = (from, 0usize); while k + 1 < self.t.len() && !matches!(self.t[k].0, Tok::Sym("=>") | Tok::Nl) {
                            // Behind the end of this `match`, an arrow belongs to something else.
                            match &self.t[k].0 { Tok::Sym("(" | "[" | "{") => d += 1, Tok::Sym(")" | "]" | "}") if d == 0 => break, Tok::Sym(")" | "]" | "}") => d -= 1, _ => {} }
                            if let Tok::Id(n) = &self.t[k].0 { if !upper(n) { names.push(n.clone()); } } k += 1; }
                        let body = if k > self.i && matches!((&self.t[k].0, self.t.get(k + 1)), (Tok::Sym("=>"), Some((Tok::Sym("{"), _)))) { self.i = k + 1; self.block().unwrap_or_default() } else { self.skip(from, true); vec![] };
                        self.depth = depth; arms.push((Pattern::Bad(names), p, body)); self.eat(","); if self.i == from { self.next(); }
                    }
                    Kind::Match(Box::new(s), arms)
                }
                "fn" => self.lambda()?,
                k if KEYWORDS.contains(&k) => return self.no_value(),
                _ => {
                    self.next();
                    if self.is("(") { if upper(&s) { return hint(pos, format!("`{s}` is not a function"), "write variants with their enum, as in Shape.Circle(1.0)"); } Kind::Call(s, self.args()?) }
                    else if upper(&s) && self.struct_body(&s) {
                        Kind::Struct(s, self.struct_fields()?)
                    } else { Kind::Name(s) }
                }
            },
            _ => return self.no_value(),
        };
        Ok(Expr { pos, kind })
    }
    /// If the line before ends with an operator, that is where the value is missing, and this line is not part of it.
    fn no_value(&mut self) -> Res<Expr> {
        let what = self.show(); if self.i == 0 { return err(self.pos(), format!("expected a value, found {what}")); } let (before, at) = self.t[self.i - 1].clone();
        let Tok::Sym(s) = before else { return err(self.pos(), format!("expected a value, found {what}")) }; if at.line == self.pos().line || matches!(s, "(" | "[" | "{" | "," | "}") { return err(self.pos(), format!("expected a value, found {what}")); }
        self.t.insert(self.i, (Tok::Nl, at)); hint(at, "expected a value, found the end of the line", format!("write a value after `{s}`"))
    }
}
