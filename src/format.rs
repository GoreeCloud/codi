//! `codi format`: one style for all Codi code.
//!
//! It works on tokens and keeps every line break the author chose, except next to the braces of a block that
//! spans lines. The result is checked: it must hold the same tokens and comments, or nothing is written.
use crate::lexer::*;

#[derive(Clone, Copy, PartialEq, Debug)]
enum K { Word, Key, Lit, Sym, Note }
#[derive(Clone, Debug)]
struct T { k: K, s: String, /** Line breaks before it. */ nl: usize }

/// Splits source into tokens, keeping comments and the exact spelling of numbers and text.
fn scan(src: &str) -> Vec<T> {
    let c: Vec<char> = src.chars().collect(); let (mut i, mut nl) = (0, 0); let mut out: Vec<T> = vec![];
    while i < c.len() {
        let s = i;
        let k = match c[i] {
            '\n' => { nl += 1; i += 1; continue }
            x if x.is_whitespace() => { i += 1; continue }
            '/' if c.get(i + 1) == Some(&'/') => { while i < c.len() && c[i] != '\n' { i += 1; } K::Note }
            '"' => {
                i += 1; let (mut depth, mut inner) = (0, false);
                while i < c.len() {
                    match c[i] { '\\' if depth == 0 || inner => i += 1, '"' if depth == 0 => break, '"' => inner = !inner, '{' if !inner => depth += 1, '}' if !inner && depth > 0 => depth -= 1, _ => {} }
                    i += 1;
                }
                i += 1; K::Lit
            }
            x if x.is_ascii_digit() => {
                let plain = !(x == '0' && matches!(c.get(i + 1), Some('x') | Some('b')));
                while i < c.len() && (c[i].is_ascii_alphanumeric() || c[i] == '_' || plain && (c[i] == '.' && c.get(i + 1).map_or(false, |d| d.is_ascii_digit()) && !c[s..i].contains(&'.') || c[i] == '-' && c[i - 1] == 'e')) { i += 1; }
                K::Lit
            }
            x if x.is_alphabetic() || x == '_' => { while i < c.len() && (c[i].is_alphanumeric() || c[i] == '_') { i += 1; } if KEYWORDS.contains(&c[s..i].iter().collect::<String>().as_str()) { K::Key } else { K::Word } }
            _ => { let two: String = c[i..(i + 2).min(c.len())].iter().collect(); i += if SYMS.contains(&two.as_str()) { 2 } else { 1 }; K::Sym }
        };
        out.push(T { k, s: c[s..i.min(c.len())].iter().collect::<String>().trim_end().to_string(), nl }); nl = 0;
    }
    out
}

/// Is a line break after this token part of the grammar, or does the statement go on?
fn goes_on(t: &T) -> bool { match t.k { K::Sym => !matches!(t.s.as_str(), ")" | "]" | "}" | "!" | "?"), K::Key => matches!(t.s.as_str(), "and" | "or" | "not"), _ => false } }

pub fn format(src: &str) -> Result<String, String> {
    let mut t = scan(src);
    // A block with a line break anywhere inside opens and closes on lines of its own.
    let mut open: Vec<usize> = vec![]; let mut pairs = vec![];
    for i in 0..t.len() { if t[i].k == K::Sym { match t[i].s.as_str() { "{" | "(" | "[" => open.push(i), "}" | ")" | "]" => if let Some(o) = open.pop() { pairs.push((o, i)); }, _ => {} } } }
    for (o, c) in pairs {
        let wide = (o + 1..=c).any(|k| t[k].nl > 0);
        if t[o].s == "{" && wide { if t[o + 1].k != K::Note || t[o + 1].nl > 0 { t[o + 1].nl = t[o + 1].nl.max(1); } t[c].nl = t[c].nl.max(1); }
    }
    let mut out = String::new();
    // Brackets still open, each with the number of the line it opened on. Several on one line indent once.
    let mut stack: Vec<(usize, char)> = vec![]; let mut line = 0;
    let mut last: Option<T> = None; // last token that is not a comment
    let mut unary = false; let mut at_start = true;
    for i in 0..t.len() {
        let x = t[i].clone(); let close = x.k == K::Sym && matches!(x.s.as_str(), "}" | ")" | "]");
        if x.nl > 0 && i > 0 {
            let after_open = matches!(&t[i - 1], T { k: K::Sym, s, .. } if s == "{" || s == "(" || s == "[");
            out.push('\n'); if x.nl > 1 && !after_open && !close { out.push('\n'); }
            line += 1; at_start = true;
        }
        if close { stack.pop(); }
        if at_start && i > 0 || i == 0 {
            // Closing brackets that start a line, one after another, all step back.
            let mut k = i + 1; let mut left = stack.clone();
            if close { while k < t.len() && t[k].nl == 0 && t[k].k == K::Sym && matches!(t[k].s.as_str(), "}" | ")" | "]") { left.pop(); k += 1; } }
            let mut lines: Vec<usize> = left.iter().map(|s| s.0).collect(); lines.dedup();
            let in_group = matches!(stack.last(), Some((_, '(')) | Some((_, '[')));
            let more = !close && (x.s == "." || !in_group && last.as_ref().map_or(false, |l| goes_on(l) && !matches!(l.s.as_str(), "{" | "," | ";")));
            out.push_str(&"    ".repeat(lines.len() + more as usize));
        } else if space(&t[i - 1], &x, last.as_ref(), unary) { out.push(' '); }
        // A minus sign is a sign, not a subtraction, when no value comes before it.
        let block = matches!(stack.last(), None | Some((_, '{')));
        unary = x.s == "-" && x.k == K::Sym && match &last { None => true, Some(_) if at_start && block && last.as_ref().map_or(true, |l| !goes_on(l)) => true, Some(l) => match l.k { K::Sym => !matches!(l.s.as_str(), ")" | "]" | "}" | "!" | "?"), K::Key => !matches!(l.s.as_str(), "true" | "false"), _ => false } };
        if x.k == K::Note { let body = x.s[2..].trim_start_matches('/'); let bars = &x.s[..x.s.len() - body.len()]; out.push_str(bars); if !body.is_empty() && !body.starts_with(' ') { out.push(' '); } out.push_str(body); } else { out.push_str(&x.s); }
        if x.k == K::Sym && matches!(x.s.as_str(), "{" | "(" | "[") { stack.push((line, x.s.chars().next().unwrap())); }
        at_start = false; if x.k != K::Note { last = Some(x); }
    }
    while out.ends_with('\n') { out.pop(); }
    if !out.is_empty() { out.push('\n'); }
    // Proof that nothing was lost: same tokens and comments, and statements still end in the same places.
    let words = |v: &[T]| v.iter().map(|t| if t.k == K::Note { t.s.trim_start_matches('/').trim().to_string() } else { t.s.clone() }).collect::<Vec<_>>();
    if words(&scan(src)) != words(&scan(&out)) { return Err("the result would not hold the same code".into()); }
    let p = Pos { file: 0, line: 1, col: 1 };
    let ends = |s: &str| lex(s, p).map(|v| { let v: Vec<Tok> = v.into_iter().map(|x| x.0).collect(); let mut o = vec![]; for (i, t) in v.iter().enumerate() { if *t == Tok::Nl && matches!(v.get(i + 1), Some(Tok::Sym("}")) | Some(Tok::Nl)) { continue; } o.push(match t { Tok::Str(p) => Tok::Str(p.iter().map(|x| match x { StrPart::Code(c, _) => StrPart::Code(c.clone(), p0()), l => l.clone() }).collect()), t => t.clone() }); } o }).ok();
    if ends(src) != ends(&out) { return Err("the result would not mean the same".into()); }
    Ok(out)
}
fn p0() -> Pos { Pos::default() }

/// Is there a space between two tokens on the same line? `last` is the token before `b`, skipping comments.
fn space(a: &T, b: &T, last: Option<&T>, unary: bool) -> bool {
    if b.k == K::Note { return true; }
    let (l, r) = (a.s.as_str(), b.s.as_str()); let (ls, rs) = (a.k == K::Sym, b.k == K::Sym);
    if ls && l == "{" && rs && r == "}" { return false; }
    if ls && matches!(l, "(" | "[" | "." | "..") || unary { return false; }
    if rs { match r {
        ")" | "]" | "," | ";" | ":" | "." | ".." | "?" => return false,
        "!" => return ls && l == "->",
        // After a name or a value this is a call, a position or a type argument.
        "(" if a.k == K::Key && l == "fn" => return false,
        "(" | "[" => return !(a.k == K::Word || r == "[" && a.k == K::Lit && l.starts_with('"') || ls && matches!(l, ")" | "]")),
        _ => {}
    } }
    let _ = last; true
}
