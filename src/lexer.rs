//! Turns source text into tokens. Newlines end statements, except inside ( ) and [ ],
//! after an operator or comma, and before a line that starts with `.`.

#[derive(Clone, Copy, Debug, PartialEq, Default)]
pub struct Pos { pub file: usize, pub line: usize, pub col: usize }
impl Pos {
    /// File and line in one number, for messages from running programs.
    pub fn code(&self) -> usize { self.file << 20 | self.line.min((1 << 20) - 1) }
}

#[derive(Debug, Clone)]
pub struct Error { pub pos: Pos, pub msg: String, pub hint: Option<String> }
pub type Res<T> = Result<T, Error>;
pub fn err<T>(pos: Pos, msg: impl Into<String>) -> Res<T> { Err(Error { pos, msg: msg.into(), hint: None }) }
pub fn hint<T>(pos: Pos, msg: impl Into<String>, h: impl Into<String>) -> Res<T> {
    Err(Error { pos, msg: msg.into(), hint: Some(h.into()) })
}

#[derive(Clone, Debug, PartialEq)]
pub enum StrPart { Lit(String), Code(String, Pos) }

#[derive(Clone, Debug, PartialEq)]
pub enum Tok { Int(i64), Float(f64), Str(Vec<StrPart>), Id(String), Sym(&'static str), Nl, Eof }

pub const KEYWORDS: &[&str] = &["fn", "struct", "enum", "const", "test", "let", "var", "if", "else", "while", "for", "in",
    "match", "return", "fail", "try", "catch", "break", "continue", "and", "or", "not", "true", "false", "uses", "expect", "use", "pub"];

// Longest first.
pub const SYMS: &[&str] = &["->", "=>", "==", "!=", "<=", ">=", "<<", ">>", "..", "+=", "-=", "*=", "/=", "(", ")", "[", "]", "{", "}",
    ",", ":", ";", ".", "=", "<", ">", "+", "-", "*", "/", "%", "&", "|", "^", "!", "?"];

pub fn lex(src: &str, start: Pos) -> Res<Vec<(Tok, Pos)>> {
    let c: Vec<char> = src.chars().collect();
    let (mut i, file, mut line, mut col) = (0, start.file, start.line, start.col);
    let mut out: Vec<(Tok, Pos)> = vec![];
    let mut depth: Vec<char> = vec![];
    'next: while i < c.len() {
        let ch = c[i];
        let pos = Pos { file, line, col };
        if ch == '\n' {
            let inside = matches!(depth.last(), Some('(') | Some('['));
            let glue = match out.last() {
                None | Some((Tok::Nl, _)) => true,
                Some((Tok::Sym(s), _)) => !matches!(*s, ")" | "]" | "}" | "!" | "?"),
                Some((Tok::Id(s), _)) => matches!(s.as_str(), "and" | "or" | "not"),
                _ => false,
            };
            if !inside && !glue { out.push((Tok::Nl, pos)); }
            i += 1; line += 1; col = 1; continue;
        }
        if ch.is_whitespace() { i += 1; col += 1; continue; }
        if ch == '/' && c.get(i + 1) == Some(&'/') { while i < c.len() && c[i] != '\n' { i += 1; col += 1; } continue; }
        if ch.is_ascii_digit() {
            let s = i;
            if ch == '0' && matches!(c.get(i + 1), Some('x') | Some('b')) {
                let radix = if c[i + 1] == 'x' { 16 } else { 2 };
                i += 2;
                while i < c.len() && (c[i].is_ascii_alphanumeric() || c[i] == '_') { i += 1; }
                let t: String = c[s + 2..i].iter().filter(|x| **x != '_').collect();
                match i64::from_str_radix(&t, radix) { Ok(v) => out.push((Tok::Int(v), pos)), Err(_) => return err(pos, "this number is not valid or is too large for Int") }
                col += i - s; continue;
            }
            while i < c.len() && (c[i].is_ascii_digit() || c[i] == '_') { i += 1; }
            let mut float = false;
            if c.get(i) == Some(&'.') && c.get(i + 1).map_or(false, |x| x.is_ascii_digit()) {
                float = true; i += 1;
                while i < c.len() && (c[i].is_ascii_digit() || c[i] == '_') { i += 1; }
            }
            if matches!(c.get(i), Some('e')) && c.get(i + 1).map_or(false, |x| x.is_ascii_digit() || *x == '-') {
                float = true; i += 2;
                while i < c.len() && c[i].is_ascii_digit() { i += 1; }
            }
            let t: String = c[s..i].iter().filter(|x| **x != '_').collect();
            if float { match t.parse::<f64>() { Ok(v) if v.is_finite() => out.push((Tok::Float(v), pos)), _ => return err(pos, "this decimal number is not valid") } }
            else { match t.parse::<i64>() { Ok(v) => out.push((Tok::Int(v), pos)), Err(_) => return err(pos, "this number is too large for Int") } }
            col += i - s; continue;
        }
        if ch.is_alphabetic() || ch == '_' {
            let s = i;
            while i < c.len() && (c[i].is_alphanumeric() || c[i] == '_') { i += 1; }
            let t: String = c[s..i].iter().collect();
            if !t.is_ascii() { return hint(pos, format!("`{t}` contains letters outside A-Z"), "names use A-Z, a-z, 0-9 and _ for now; any language works inside text and comments"); }
            out.push((Tok::Id(t), pos));
            col += i - s; continue;
        }
        if ch == '"' {
            let (mut parts, mut cur) = (vec![], String::new());
            i += 1; col += 1;
            loop {
                match c.get(i) {
                    None | Some('\n') => return err(pos, "this text never closes; add a `\"`"),
                    Some('"') => { i += 1; col += 1; break; }
                    Some('\\') => {
                        let e = match c.get(i + 1) { Some('n') => '\n', Some('t') => '\t', Some('r') => '\r', Some('0') => '\0', Some('"') => '"', Some('\\') => '\\', Some('{') => '{', Some('}') => '}',
                            _ => return err(Pos { file, line, col }, "unknown escape; use \\n \\t \\r \\0 \\\" \\\\ \\{ or \\}") };
                        cur.push(e); i += 2; col += 2;
                    }
                    Some('{') => {
                        if !cur.is_empty() { parts.push(StrPart::Lit(std::mem::take(&mut cur))); }
                        i += 1; col += 1;
                        let (s, p) = (i, Pos { file, line, col });
                        let (mut d, mut quoted) = (1, false);
                        while i < c.len() && c[i] != '\n' {
                            match c[i] { '\\' if quoted => { i += 1; col += 1; } '"' => quoted = !quoted, '{' if !quoted => d += 1, '}' if !quoted => { d -= 1; if d == 0 { break; } } _ => {} }
                            i += 1; col += 1;
                        }
                        if d != 0 || i >= c.len() { return hint(p, "`{` inside text never closes", "write \\{ for a literal brace"); }
                        parts.push(StrPart::Code(c[s..i].iter().collect(), p));
                        i += 1; col += 1;
                    }
                    Some(x) => { cur.push(*x); i += 1; col += 1; }
                }
            }
            if !cur.is_empty() || parts.is_empty() { parts.push(StrPart::Lit(cur)); }
            out.push((Tok::Str(parts), pos)); continue;
        }
        for s in SYMS {
            if s.chars().enumerate().all(|(k, x)| c.get(i + k) == Some(&x)) {
                match *s {
                    "(" | "[" | "{" => depth.push(ch),
                    ")" | "]" | "}" => {
                        let want = match ch { ')' => '(', ']' => '[', _ => '{' };
                        if depth.pop() != Some(want) { return err(pos, format!("this `{ch}` does not match an open bracket")); }
                    }
                    "." => while matches!(out.last(), Some((Tok::Nl, _))) { out.pop(); },
                    _ => {}
                }
                out.push((Tok::Sym(s), pos));
                i += s.len(); col += s.len();
                continue 'next;
            }
        }
        return err(pos, format!("unexpected character `{ch}`"));
    }
    if !depth.is_empty() { return err(Pos { file, line, col }, format!("the file ended while `{}` was still open", depth[depth.len() - 1])); }
    out.push((Tok::Nl, Pos { file, line, col }));
    out.push((Tok::Eof, Pos { file, line, col }));
    Ok(out)
}
