//! How mistakes are shown: as text for people, or as JSON for other programs. Each kind of message has a number.
//!
//! The numbers, what each message looks like, and what to do about it stand in `docs/MESSAGES.md`, which is built into the compiler.
//! So `codi explain` needs no network, and says the same as the document.
use crate::ast::Module;
use crate::lexer::Error;
use std::process::exit;
use std::sync::Mutex;

const ALL: &str = include_str!("../docs/MESSAGES.md");
/// So many messages are shown as text. JSON has all of them.
const MOST: usize = 50;
/// What was found so far, if it is wanted as JSON: errors and warnings.
static JSON: Mutex<Option<(Vec<String>, Vec<String>)>> = Mutex::new(None);

struct Entry<'a> { number: &'a str, title: &'a str, /** Messages with this number. `*` stands for anything. */ looks: Vec<&'a str>, text: &'a str }
fn entries() -> Vec<Entry<'static>> {
    ALL.split("\n### ").skip(1).map(|e| {
        let (head, rest) = e.split_once('\n').unwrap_or((e, "")); let (number, title) = head.split_once(' ').unwrap_or((head, "")); let rest = rest.split("\n## ").next().unwrap();
        let (looks, text) = rest.split_once("\n-->\n").map_or(("", rest), |(a, b)| (a.trim_start().trim_start_matches("<!--"), b));
        Entry { number, title, looks: looks.lines().map(str::trim).filter(|l| !l.is_empty()).collect(), text: text.trim() }
    }).collect()
}
/// Does a message look like this? `*` stands for any text, also none.
fn fits(look: &str, msg: &str) -> bool {
    let parts: Vec<&str> = look.split('*').collect(); let [first, middle @ .., last] = &parts[..] else { return look == msg };
    let Some(rest) = msg.strip_prefix(first) else { return false }; let Some(mut rest) = rest.strip_suffix(last) else { return false };
    for m in middle { let Some(i) = rest.find(m) else { return false }; rest = &rest[i + m.len()..]; } true
}
/// The number of a message. The one that says most about it counts, so `expected *` does not take what is meant for `expected a value*`.
fn number(all: &[Entry<'static>], msg: &str) -> &'static str {
    all.iter().flat_map(|e| e.looks.iter().map(move |l| (l.replace('*', "").len(), *l, e.number))).filter(|x| fits(x.1, msg)).max_by_key(|x| x.0).map_or("C000", |x| x.2)
}

pub fn as_json() { *JSON.lock().unwrap() = Some(Default::default()); }
fn quoted(s: &str) -> String {
    let mut o = String::from("\""); for c in s.chars() { match c { '"' => o.push_str("\\\""), '\\' => o.push_str("\\\\"), '\n' => o.push_str("\\n"), c if (c as u32) < 32 || c as u32 == 127 => o.push_str(&format!("\\u{:04x}", c as u32)), c => o.push(c) } } o.push('"'); o
}
fn put(mods: &[Module], e: &Error, kind: &str, all: &[Entry<'static>], also: &[usize]) {
    let (file, src) = (&mods[e.pos.file].file, &mods[e.pos.file].src); let (l, c, n) = (e.pos.line, e.pos.col, number(all, &e.msg)); let line = src.lines().nth(l.wrapping_sub(1));
    if let Some(j) = JSON.lock().unwrap().as_mut() {
        let o = format!("{{\"number\": {}, \"message\": {}, \"help\": {}, \"file\": {}, \"line\": {l}, \"column\": {c}, \"text\": {}}}", quoted(n), quoted(&e.msg), e.hint.as_ref().map_or("null".into(), |h| quoted(h)), quoted(file), quoted(line.unwrap_or("")));
        if kind == "error" { j.0.push(o) } else { j.1.push(o) } return;
    }
    eprintln!("{kind} {n}: {}\n  --> {file}:{l}:{c}", e.msg);
    // What can't be seen is shown as a box, so that a line looks as the compiler reads it.
    if let Some(t) = line { let t: String = t.chars().map(|c| if crate::lexer::hidden(c) { '\u{fffd}' } else { c }).collect(); let pad: String = t.chars().take(c - 1).map(|x| if x == '\t' { '\t' } else { ' ' }).collect(); eprintln!("{l:4} | {t}\n     | {pad}^"); }
    if let Some(h) = &e.hint { eprintln!("     = help: {h}"); }
    if !also.is_empty() { let (some, more) = also.split_at(also.len().min(8)); eprintln!("     = also in line {}{}", some.iter().map(|l| l.to_string()).collect::<Vec<_>>().join(", "), if more.is_empty() { String::new() } else { format!(" and {} more", more.len()) }); }
    eprintln!();
}
/// One message, followed by others or by nothing.
pub fn show(mods: &[Module], e: &Error, kind: &str) { put(mods, e, kind, &entries(), &[]) }
/// All mistakes. As text, the same one in several lines is shown once, with a list of the lines.
pub fn show_all(mods: &[Module], es: &[Error]) {
    let all = entries(); let json = JSON.lock().unwrap().is_some(); let mut left: Vec<&Error> = es.iter().collect(); let mut shown = 0;
    while !left.is_empty() && (json || shown < MOST) {
        let e = left.remove(0); let mut also = vec![];
        if !json { left.retain(|x| { let same = x.pos.file == e.pos.file && x.msg == e.msg && x.hint == e.hint; if same && x.pos.line != e.pos.line { also.push(x.pos.line); } !same }); also.dedup(); }
        put(mods, e, "error", &all, &also); shown += 1;
    }
    if json { return; }
    if !left.is_empty() { eprintln!("... and {} more\n", left.len()); }
    eprintln!("{} error(s). `codi explain {}` says more about the first one.", es.len(), number(&all, &es[0].msg));
}
/// A mistake without a place, which ends the program.
pub fn stop(msg: &str, help: &str) -> ! {
    let n = number(&entries(), msg);
    if let Some(j) = JSON.lock().unwrap().as_mut() { j.0.push(format!("{{\"number\": {}, \"message\": {}, \"help\": {}, \"file\": null, \"line\": null, \"column\": null, \"text\": null}}", quoted(n), quoted(msg), quoted(help))); }
    else { eprintln!("error {n}: {msg}\n     = help: {help}\n"); }
    fail()
}
/// Ends the program after a mistake was shown.
pub fn fail() -> ! { done(); exit(1) }
/// Writes the JSON, if that is wanted.
pub fn done() -> bool {
    let Some((e, w)) = JSON.lock().unwrap().take() else { return false }; let list = |v: &[String]| if v.is_empty() { "[]".into() } else { format!("[\n    {}\n  ]", v.join(",\n    ")) };
    println!("{{\n  \"format\": 1,\n  \"codi\": \"{}\",\n  \"ok\": {},\n  \"errors\": {},\n  \"warnings\": {}\n}}", env!("CARGO_PKG_VERSION"), e.is_empty(), list(&e), list(&w)); true
}

/// `codi explain C301`, or all numbers with their titles.
pub fn explain(what: Option<&str>) {
    let all = entries();
    let Some(w) = what else { println!("Every message of the compiler has a number. `codi explain C301` says more about one of them.\n"); for e in &all { println!("  {}  {}", e.number, e.title); } return };
    let digits = w.trim_start_matches(['C', 'c']); let Some(e) = all.iter().find(|e| e.number[1..] == *digits) else { eprintln!("codi: there is no message with the number `{w}`; `codi explain` lists them all"); exit(2) };
    println!("{}: {}\n", e.number, e.title); let mut code = false;
    // Code is set apart by its distance from the edge, which also works when it is read out.
    for l in e.text.lines() { if l.starts_with("```") { code = !code; continue; } if l.is_empty() { println!(); } else { println!("{}{l}", if code { "    " } else { "" }); } }
}
