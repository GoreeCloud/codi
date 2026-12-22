use crate::ast::*;
use crate::lexer::*;

pub struct Parser<'a> { t: Vec<(Tok, Pos)>, i: usize, src: &'a [&'a str], depth: usize }

pub fn parse(src: &str) -> Res<Program> {
    let lines: Vec<&str> = src.lines().collect();
    let mut p = Parser { t: lex(src, Pos { line: 1, col: 1 })?, i: 0, src: &lines, depth: 0 };
    p.program()
}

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
    fn want(&mut self, s: &str, why: &str) -> Res<()> { if self.eat(s) { Ok(()) } else { err(self.pos(), format!("expected `{s}` {why}, found {}", self.show())) } }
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

    fn program(&mut self) -> Res<Program> {
        let mut g = Program::default();
        loop {
            self.nl();
            let pos = self.pos();
            if matches!(self.peek(), Tok::Eof) { return Ok(g); }
            if self.eat("fn") {
                let name = self.lower_ident("a function name")?;
                self.want("(", "after the function name")?;
                let mut params = vec![];
                while !self.is(")") {
                    let p = self.pos(); let n = self.lower_ident("a parameter name")?;
                    self.want(":", "and a type after the parameter name")?;
                    params.push((n, self.ty()?, p));
                    if !self.eat(",") { break; }
                }
                self.want(")", "to close the parameters")?;
                let ret = if self.eat("->") { if self.eat("!") { Type::Fallible(Box::new(Type::Nothing)) } else { let t = self.ty()?; if self.eat("!") { Type::Fallible(Box::new(t)) } else { t } } } else { Type::Nothing };
                let uses = self.uses()?;
                let body = if self.eat("=") {
                    let e = self.expr()?;
                    let k = if ret == Type::Nothing { StmtKind::Expr(e.clone()) } else { StmtKind::Return(Some(e.clone())) };
                    vec![Stmt { pos: e.pos, kind: k }]
                } else { self.block()? };
                g.funcs.push(Func { name, pos, params, ret, uses, body, is_test: false });
            } else if self.eat("test") {
                let name = match self.next() { Tok::Str(p) => match &p[..] { [StrPart::Lit(s)] => s.clone(), _ => return err(pos, "a test name can't contain `{ }`") }, _ => return err(pos, "write a name in quotes after `test`") };
                let uses = self.uses()?;
                g.funcs.push(Func { name, pos, params: vec![], ret: Type::Fallible(Box::new(Type::Nothing)), uses, body: self.block()?, is_test: true });
            } else if self.eat("struct") {
                let name = self.type_name()?;
                self.want("{", "to open the struct")?;
                let mut f = vec![];
                loop {
                    self.nl(); if self.eat("}") { break; }
                    let n = self.lower_ident("a field name")?; self.want(":", "and a type after the field name")?;
                    f.push((n, self.ty()?));
                    self.eat(",");
                }
                g.structs.push((name, f, pos));
            } else if self.eat("enum") {
                let name = self.type_name()?;
                self.want("{", "to open the enum")?;
                let mut v = vec![];
                loop {
                    self.nl(); if self.eat("}") { break; }
                    let n = self.type_name()?;
                    let mut tys = vec![];
                    if self.eat("(") { while !self.is(")") { tys.push(self.ty()?); if !self.eat(",") { break; } } self.want(")", "to close the variant")?; }
                    v.push((n, tys));
                    self.eat(",");
                }
                if v.is_empty() { return err(pos, format!("enum `{name}` has no variants")); }
                g.enums.push((name, v, pos));
            } else if self.eat("const") {
                let n = self.ident("a constant name")?; self.want("=", "and a value")?;
                g.consts.push((n, self.expr()?, pos));
            } else {
                return hint(pos, format!("expected a declaration, found {}", self.show()), "top-level code starts with fn, struct, enum, const or test");
            }
            if !matches!(self.peek(), Tok::Nl | Tok::Eof) { return err(self.pos(), format!("expected a new line, found {}", self.show())); }
        }
    }
    fn uses(&mut self) -> Res<Vec<(String, Pos)>> {
        let mut u = vec![];
        if self.eat("uses") { loop { let p = self.pos(); u.push((self.ident("a permission name")?, p)); if !self.eat(",") { break; } } }
        Ok(u)
    }
    fn type_name(&mut self) -> Res<String> {
        let p = self.pos(); let s = self.ident("a type name")?;
        if !upper(&s) { return err(p, format!("`{s}` must start with a capital letter")); }
        Ok(s)
    }
    fn ty(&mut self) -> Res<Type> {
        let s = self.type_name()?;
        Ok(match s.as_str() {
            "Int" => Type::Int, "Float" => Type::Float, "Bool" => Type::Bool, "Text" => Type::Text, "Nothing" => Type::Nothing,
            "List" | "Secret" => {
                self.want("[", &format!("after {s}, as in {s}[Text]"))?; let t = Box::new(self.ty()?); self.want("]", "to close the type")?;
                if s == "List" { Type::List(t) } else { Type::Secret(t) }
            }
            _ => Type::User(s),
        })
    }

    fn block(&mut self) -> Res<Vec<Stmt>> {
        self.depth += 1;
        if self.depth > 200 { return hint(self.pos(), "this code is nested too deeply (over 200 levels)", "move the inner parts into functions"); }
        let r = self.block_in(); self.depth -= 1; r
    }
    fn block_in(&mut self) -> Res<Vec<Stmt>> {
        self.want("{", "to open a block")?;
        let mut v = vec![];
        loop {
            self.nl();
            if self.eat("}") { return Ok(v); }
            v.push(self.stmt()?);
            if !self.is("}") && !self.is(";") && !matches!(self.peek(), Tok::Nl) { return err(self.pos(), format!("expected a new line, found {}", self.show())); }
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
            let h = if named { let n = self.lower_ident("an error name")?; Handler::Block(n, self.block()?) } else { Handler::Value(Box::new(self.bin(0)?)) };
            e = Expr { pos, kind: Kind::Catch(Box::new(e), h) };
        }
        Ok(e)
    }
    fn bin(&mut self, level: usize) -> Res<Expr> {
        const L: &[&[&str]] = &[&["or"], &["and"], &["==", "!=", "<", "<=", ">", ">="], &["|", "^"], &["&"], &["<<", ">>"], &["+", "-"], &["*", "/", "%"]];
        if level == L.len() { return self.unary(); }
        if level == 2 && self.is("not") { let pos = self.pos(); self.next(); return Ok(Expr { pos, kind: Kind::Unary("not", Box::new(self.bin(2)?)) }); }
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
        self.depth += 1;
        if self.depth > 200 { return hint(self.pos(), "this code is nested too deeply (over 200 levels)", "move the inner parts into functions"); }
        let r = self.unary_in(); self.depth -= 1; r
    }
    fn unary_in(&mut self) -> Res<Expr> {
        let pos = self.pos();
        if self.eat("-") {
            let e = self.unary()?;
            return Ok(match e.kind { Kind::Int(v) => Expr { pos, kind: Kind::Int(-v) }, Kind::Float(v) => Expr { pos, kind: Kind::Float(-v) }, _ => Expr { pos, kind: Kind::Unary("-", Box::new(e)) } });
        }
        if self.eat("try") { let e = self.unary()?; return Ok(Expr { pos, kind: Kind::Try(Box::new(e)) }); }
        let mut e = self.primary()?;
        loop {
            let pos = self.pos();
            if self.eat("[") { let ix = self.expr()?; self.want("]", "to close the index")?; e = Expr { pos, kind: Kind::Index(Box::new(e), Box::new(ix)) }; }
            else if self.eat(".") {
                let n = self.ident("a field or method name")?;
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
    fn args(&mut self) -> Res<Vec<Expr>> {
        self.want("(", "to open the arguments")?;
        let mut v = vec![];
        while !self.is(")") { v.push(self.expr()?); if !self.eat(",") { break; } }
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
                        let mut q = Parser { t: lex(&s, at)?, i: 0, src: self.src, depth: self.depth };
                        let e = q.expr()?; q.nl();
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
                        self.nl(); if self.eat("}") { break; }
                        let p = self.pos();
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
                    }
                    Kind::Match(Box::new(s), arms)
                }
                k if KEYWORDS.contains(&k) => return err(pos, format!("expected a value, found `{k}`")),
                _ => {
                    self.next();
                    if self.is("(") { if upper(&s) { return hint(pos, format!("`{s}` is not a function"), "write variants with their enum, as in Shape.Circle(1.0)"); } Kind::Call(s, self.args()?) }
                    else if upper(&s) && self.struct_body(&s) {
                        self.next(); let mut f = vec![];
                        loop { self.nl(); if self.eat("}") { break; } let n = self.lower_ident("a field name")?; self.want(":", "and a value after the field name")?; f.push((n, self.expr()?)); if !self.eat(",") { self.nl(); self.want("}", "to close the struct")?; break; } }
                        Kind::Struct(s, f)
                    } else { Kind::Name(s) }
                }
            },
            _ => return err(pos, format!("expected a value, found {}", self.show())),
        };
        Ok(Expr { pos, kind })
    }
}
