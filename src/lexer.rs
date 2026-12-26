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
/// A mistake that follows from another one, which has been reported. It ends what is being checked, and nobody hears of it.
pub fn known<T>(pos: Pos) -> Res<T> { err(pos, "") }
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

/// The tokens, or the first mistake.
pub fn lex(src: &str, start: Pos) -> Res<Vec<(Tok, Pos)>> { let (t, mut e) = lex_all(src, start); if e.is_empty() { Ok(t) } else { Err(e.remove(0)) } }
/// All tokens and all mistakes. What can't be read is replaced by something likely, so that the rest still makes sense.
pub fn lex_all(src: &str, start: Pos) -> (Vec<(Tok, Pos)>, Vec<Error>) {
    let (t, e, open) = scan(src, start, false); if !open { return (t, e); }
    // A bracket is missing somewhere. A line that starts like a declaration then ends what is still open.
    let (t, e, _) = scan(src, start, true); (t, e)
}
/// Characters that can't be seen and change how the text around them looks: they move the cursor, or turn the direction of writing.
pub fn hidden(c: char) -> bool { c.is_control() && c != '\n' && c != '\t' || matches!(c, '\u{2028}'..='\u{202e}' | '\u{2066}'..='\u{2069}') }
/// How a line at the left edge starts if it is a declaration.
const DECLARES: &[&str] = &["fn", "pub", "struct", "enum", "const", "test", "use", "export", "interface"];

/// Words that only a new statement starts with.
const STARTS: &[&str] = &["let", "var", "return", "for", "while", "fail", "expect", "break", "continue"];

/// The last part of the result says whether brackets do not match.
fn scan(src: &str, start: Pos, edges: bool) -> (Vec<(Tok, Pos)>, Vec<Error>, bool) {
    let (mut errs, mut unmatched): (Vec<Error>, bool) = (vec![], false); let mut strange: Vec<String> = vec![];
    let shut = |b: &(char, Pos)| Tok::Sym(match b.0 { '(' => ")", '[' => "]", _ => "}" });
    let mut c: Vec<char> = src.chars().collect();
    let (mut i, file, mut line, mut col) = (0, start.file, start.line, start.col);
    // Whoever reads the code has to see what the compiler sees. In a comment as well, or it could hide where the comment ends.
    let (mut l, mut k) = (start.line, start.col);
    for i in 0..c.len() {
        if hidden(c[i]) && !(c[i] == '\r' && c.get(i + 1) == Some(&'\n')) {
            errs.push(Error { pos: Pos { file, line: l, col: k }, msg: format!("there is a hidden character here, U+{:04X}", c[i] as u32), hint: Some(format!("hidden characters can make code look like something else; in a text, write it as `\\u{{{:x}}}`", c[i] as u32)) }); c[i] = ' ';
        }
        if c[i] == '\n' { l += 1; k = 1; } else { k += 1; }
    }
    let mut out: Vec<(Tok, Pos)> = vec![];
    let mut depth: Vec<(char, Pos)> = vec![];
    'next: while i < c.len() {
        let ch = c[i];
        let pos = Pos { file, line, col };
        if ch == '\n' {
            let inside = matches!(depth.last(), Some(('(' | '[', _)));
            let glue = match out.last() {
                None | Some((Tok::Nl, _)) => true,
                Some((Tok::Sym(s), _)) => !matches!(*s, ")" | "]" | "}" | "!" | "?"),
                Some((Tok::Id(s), _)) => matches!(s.as_str(), "and" | "or" | "not"),
                _ => false,
            };
            if edges && inside {
                // Does the next line go on with this one? Between brackets, what is listed is separated by commas.
                let next: String = c[i..].iter().skip_while(|x| x.is_whitespace()).take(8).collect(); let word: String = next.chars().take_while(|x| x.is_ascii_alphanumeric() || *x == '_').collect();
                let own = STARTS.contains(&word.as_str()) || !glue && !matches!(word.as_str(), "and" | "or" | "catch") && next.starts_with(|x: char| x.is_ascii_alphanumeric() || x == '_' || x == '"' || x == '}');
                if own && !next.is_empty() {
                    let (b, from) = *depth.last().unwrap(); errs.push(Error { pos: from, msg: format!("this line ends while `{b}` is still open"), hint: Some(format!("close it with `{}`", if b == '(' { ')' } else { ']' })) });
                    while matches!(out.last(), Some((Tok::Nl, _))) || matches!(out.last(), Some((Tok::Sym(","), _))) { out.pop(); }
                    while let Some(b) = depth.pop_if(|b| b.0 != '{') { out.push((shut(&b), pos)); } out.push((Tok::Nl, pos)); i += 1; line += 1; col = 1; continue;
                }
            }
            if !inside && !glue { out.push((Tok::Nl, pos)); }
            i += 1; line += 1; col = 1; continue;
        }
        if edges && col == 1 && !depth.is_empty() && ch.is_ascii_lowercase() {
            let word: String = c[i..].iter().take_while(|x| x.is_ascii_lowercase()).collect();
            if DECLARES.contains(&word.as_str()) && c.get(i + word.len()) == Some(&' ') {
                let (b, from) = depth[0]; errs.push(Error { pos, msg: format!("a new declaration starts here, but `{b}` from line {} is still open", from.line), hint: Some(format!("close it with `{}`", match b { '(' => ')', '[' => ']', _ => '}' })) });
                while let Some(b) = depth.pop() { if matches!(out.last(), Some((Tok::Nl, _))) && b.0 != '{' { out.pop(); } out.push((shut(&b), pos)); } out.push((Tok::Nl, pos));
            }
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
                match i64::from_str_radix(&t, radix) { Ok(v) => out.push((Tok::Int(v), pos)), Err(_) => { errs.push(Error { pos, msg: "this number is not valid or is too large for Int".into(), hint: None }); out.push((Tok::Int(0), pos)); } }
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
            if float { match t.parse::<f64>() { Ok(v) if v.is_finite() => out.push((Tok::Float(v), pos)), _ => { errs.push(Error { pos, msg: "this decimal number is not valid".into(), hint: None }); out.push((Tok::Float(0.0), pos)); } } }
            else { match t.parse::<i64>() { Ok(v) => out.push((Tok::Int(v), pos)), Err(_) => { errs.push(Error { pos, msg: "this number is too large for Int".into(), hint: Some("the largest is 9223372036854775807".into()) }); out.push((Tok::Int(0), pos)); } } }
            col += i - s; continue;
        }
        if ch.is_alphabetic() || ch == '_' {
            let s = i;
            while i < c.len() && (c[i].is_alphanumeric() || c[i] == '_') { i += 1; }
            let t: String = c[s..i].iter().collect();
            if !t.is_ascii() && !strange.contains(&t) { errs.push(Error { pos, msg: format!("`{t}` contains letters outside A-Z"), hint: Some("names use A-Z, a-z, 0-9 and _ for now; any language works inside text and comments".into()) }); strange.push(t.clone()); }
            out.push((Tok::Id(t), pos));
            col += i - s; continue;
        }
        if ch == '"' {
            let (mut parts, mut cur) = (vec![], String::new());
            i += 1; col += 1;
            loop {
                match c.get(i) {
                    None | Some('\n') => {
                        errs.push(Error { pos, msg: "this text never closes; add a `\"`".into(), hint: None });
                        // The text has probably swallowed what closes the brackets of this line, and what opens a block.
                        let block = cur.trim_end().ends_with('{'); parts.push(StrPart::Lit(std::mem::take(&mut cur))); out.push((Tok::Str(parts), pos));
                        while let Some(b) = depth.pop_if(|b| b.1.line == line && b.0 != '{') { out.push((shut(&b), pos)); } if block { depth.push(('{', pos)); out.push((Tok::Sym("{"), pos)); }
                        continue 'next;
                    }
                    Some('"') => { i += 1; col += 1; break; }
                    Some('\\') if c.get(i + 1) == Some(&'u') => {
                        // A character by its number, as in `\u{e9}`.
                        let digits: String = if c.get(i + 2) == Some(&'{') { c[i + 3..].iter().take_while(|x| x.is_ascii_hexdigit()).take(7).collect() } else { String::new() }; let whole = c.get(i + 2) == Some(&'{') && c.get(i + 3 + digits.len()) == Some(&'}');
                        match u32::from_str_radix(&digits, 16).ok().filter(|_| whole && digits.len() < 7).and_then(char::from_u32) {
                            Some(x) => cur.push(x),
                            None => errs.push(Error { pos: Pos { file, line, col }, msg: "`\\u` needs the number of a character, as in `\\u{e9}`".into(), hint: None }),
                        }
                        let n = if whole { 4 + digits.len() } else { 2 }; i += n; col += n;
                    }
                    Some('\\') => {
                        let e = match c.get(i + 1) { Some('n') => '\n', Some('t') => '\t', Some('r') => '\r', Some('0') => '\0', Some('"') => '"', Some('\\') => '\\', Some('{') => '{', Some('}') => '}',
                            _ => { errs.push(Error { pos: Pos { file, line, col }, msg: "unknown escape; use \\n \\t \\r \\0 \\\" \\\\ \\{ \\} or \\u{e9}".into(), hint: None }); if !matches!(c.get(i + 1), None | Some('\n')) { i += 1; col += 1; } i += 1; col += 1; continue } };
                        cur.push(e); i += 2; col += 2;
                    }
                    Some('{') => {
                        if !cur.is_empty() { parts.push(StrPart::Lit(std::mem::take(&mut cur))); }
                        i += 1; col += 1;
                        let (s, p, at) = (i, Pos { file, line, col }, col);
                        let (mut d, mut quoted) = (1, false);
                        while i < c.len() && c[i] != '\n' {
                            match c[i] { '\\' if quoted => { i += 1; col += 1; } '"' => quoted = !quoted, '{' if !quoted => d += 1, '}' if !quoted => { d -= 1; if d == 0 { break; } } _ => {} }
                            i += 1; col += 1;
                        }
                        if d != 0 || i >= c.len() { errs.push(Error { pos: p, msg: "`{` inside text never closes".into(), hint: Some("write \\{ for a literal brace".into()) }); i = s; col = at; continue; }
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
                    "(" | "[" | "{" => depth.push((ch, pos)),
                    ")" | "]" | "}" => {
                        let want = match ch { ')' => '(', ']' => '[', _ => '{' };
                        if depth.last().map(|b| b.0) == Some(want) { depth.pop(); } else {
                            unmatched = true; errs.push(Error { pos, msg: format!("this `{ch}` does not match an open bracket"), hint: depth.last().map(|b| format!("`{}` from line {} has to close first", b.0, b.1.line)) });
                            // Close what stands in between, or leave this one out if nothing waits for it.
                            if !depth.iter().any(|b| b.0 == want) || ch != '}' && depth.iter().rev().take_while(|b| b.0 != want).any(|b| b.0 == '{') { i += 1; col += 1; continue 'next; }
                            while let Some(b) = depth.pop() { if b.0 == want { break; } out.push((shut(&b), pos)); }
                        }
                    }
                    "." => while matches!(out.last(), Some((Tok::Nl, _))) { out.pop(); },
                    _ => {}
                }
                out.push((Tok::Sym(s), pos));
                i += s.len(); col += s.len();
                continue 'next;
            }
        }
        errs.push(Error { pos, msg: format!("unexpected character `{ch}`"), hint: None }); i += 1; col += 1;
    }
    if let Some((b, from)) = depth.last() { unmatched = true; errs.push(Error { pos: Pos { file, line, col }, msg: format!("the file ended while `{b}` was still open"), hint: Some(format!("it opens in line {}", from.line)) }); }
    while let Some(b) = depth.pop() { out.push((shut(&b), Pos { file, line, col })); }
    out.push((Tok::Nl, Pos { file, line, col }));
    out.push((Tok::Eof, Pos { file, line, col }));
    (out, errs, unmatched)
}
