//! Packages: folders of Codi code that other programs use.
//!
//! `codi.package` names a package and what it uses. `codi.lock` records the contents of every package by hash, so a
//! build always sees the code that was looked at. Nothing here uses the network: packages are folders that are
//! already on this computer. Files are read once, and what was hashed is what gets compiled.
use crate::gen::parts;
use crate::lexer::*;
use std::collections::BTreeMap;
use std::path::{Path, PathBuf};

pub const FILE: &str = "codi.package";
pub const LOCK: &str = "codi.lock";
const MAX_FILES: usize = 10_000;
const MAX_BYTES: u64 = 64 << 20;

pub struct Dep { pub name: String, pub path: String, pub allow: Vec<String>, pub pos: Pos }
pub struct Package { pub name: String, pub version: String, pub dir: PathBuf, /** How to show its manifest, and its text. */ pub file: String, pub src: String, pub deps: Vec<Dep>, /** Everything in it, by path. Empty for the program's own package. */ pub files: BTreeMap<String, String>, pub hash: String }
/// The program's own package and all the others it leads to.
pub struct Graph { pub root: String, pub all: BTreeMap<String, Package> }
/// Something wrong at a place in a manifest, or with a whole package.
pub enum Trouble { At { file: String, src: String, error: Error }, Plain(String, String) }

pub fn sha256(data: &[u8]) -> String {
    extern "C" { fn Hacl_Hash_SHA2_hash_256(output: *mut u8, input: *const u8, len: u32); }
    assert!(data.len() as u64 <= MAX_BYTES * 2); let mut out = [0u8; 32];
    // SAFETY: `out` has the 32 bytes that SHA-256 writes, and `data` is valid for the length given, which fits in 32 bits.
    unsafe { Hacl_Hash_SHA2_hash_256(out.as_mut_ptr(), data.as_ptr(), data.len() as u32) };
    out.iter().map(|b| format!("{b:02x}")).collect()
}

fn good_name(s: &str) -> bool { s.starts_with(|c: char| c.is_ascii_lowercase()) && s.chars().all(|c| c.is_ascii_lowercase() || c.is_ascii_digit() || c == '_') && !KEYWORDS.contains(&s) && s != "std" }
fn good_version(s: &str) -> bool {
    let (main, extra) = s.split_once('-').map_or((s, None), |(a, b)| (a, Some(b))); let n: Vec<&str> = main.split('.').collect();
    n.len() == 3 && n.iter().all(|x| !x.is_empty() && x.len() < 10 && x.chars().all(|c| c.is_ascii_digit())) && extra.map_or(true, |e| !e.is_empty() && e.len() < 50 && e.chars().all(|c| c.is_ascii_alphanumeric() || c == '.' || c == '-'))
}

/// Reads `package name "1.0.0"` and lines such as `use kit from "../kit" allow fs.read`.
fn manifest(src: &str) -> Res<(String, String, Vec<Dep>)> {
    let t = lex(src, Pos { file: 0, line: 1, col: 1 })?; let mut i = 0;
    fn word(t: &[(Tok, Pos)], i: &mut usize, w: &str, why: &str) -> Res<()> { if matches!(&t[*i].0, Tok::Id(s) if s == w) { *i += 1; Ok(()) } else { hint(t[*i].1, format!("expected `{w}` {why}"), "a package file looks like this: `package notes \"1.0.0\"`, then lines such as `use kit from \"../kit\"`") } }
    fn name(t: &[(Tok, Pos)], i: &mut usize) -> Res<String> { match &t[*i].0 { Tok::Id(s) if good_name(s) => { *i += 1; Ok(s.clone()) } Tok::Id(s) => hint(t[*i].1, format!("`{s}` can't be the name of a package"), "use small letters, digits and _, and not a word that Codi already uses"), _ => err(t[*i].1, "expected the name of a package") } }
    fn text(t: &[(Tok, Pos)], i: &mut usize, what: &str) -> Res<String> { match &t[*i].0 { Tok::Str(p) => if let [StrPart::Lit(s)] = &p[..] { *i += 1; Ok(s.clone()) } else { err(t[*i].1, format!("{what} can't contain `{{ }}`")) }, _ => err(t[*i].1, format!("expected {what} in quotes")) } }
    let end = |i: &mut usize| -> Res<()> { match t[*i].0 { Tok::Nl => { *i += 1; Ok(()) } Tok::Eof => Ok(()), _ => err(t[*i].1, "expected a new line") } };
    while matches!(t[i].0, Tok::Nl) { i += 1; }
    word(&t, &mut i, "package", "and the package's name on the first line")?; let me = name(&t, &mut i)?;
    let at = t[i].1; let version = text(&t, &mut i, "a version")?; if !good_version(&version) { return hint(at, format!("`{version}` is not a version"), "write three numbers, as in \"1.0.0\""); } end(&mut i)?;
    let mut deps: Vec<Dep> = vec![];
    loop {
        while matches!(t[i].0, Tok::Nl) { i += 1; } if matches!(t[i].0, Tok::Eof) { return Ok((me, version, deps)); }
        let pos = t[i].1; word(&t, &mut i, "use", "and the name of a package")?; let n = name(&t, &mut i)?;
        if n == me { return err(pos, "a package can't use itself this way; its own files are always there"); } if deps.iter().any(|d| d.name == n) { return err(pos, format!("`{n}` is listed twice")); }
        word(&t, &mut i, "from", "and the folder it is in")?; let path = text(&t, &mut i, "a folder")?; let mut allow = vec![];
        if path.trim().is_empty() || path.contains('\0') { return err(pos, format!("the folder of `{n}` is missing")); }
        if matches!(&t[i].0, Tok::Id(s) if s == "allow") {
            loop {
                i += 1; let at = t[i].1; let mut p = String::new();
                loop { match &t[i].0 { Tok::Id(s) => { p.push_str(s); i += 1; } _ => return err(t[i].1, "expected the name of a permission") } if t[i].0 != Tok::Sym(".") { break; } p.push('.'); i += 1; }
                if parts(&p).is_empty() { return hint(at, format!("there is no permission named `{p}`"), "see `codi permissions`"); }
                allow.push(p); if t[i].0 != Tok::Sym(",") { break; }
            }
        }
        end(&mut i)?; deps.push(Dep { name: n, path, allow, pos });
    }
}

/// Everything that counts as part of a package: its Codi files and its manifest. Links are refused, because what they
/// point at would not be covered by the hash.
fn contents(dir: &Path, shown: &str) -> Result<BTreeMap<String, String>, Trouble> {
    let (mut files, mut todo, mut bytes) = (BTreeMap::new(), vec![String::new()], 0u64);
    let bad = |what: &str, p: &str, e: String| Trouble::Plain(format!("can't {what} {shown}/{p}: {e}"), "every file of a package has to be readable".into());
    while let Some(at) = todo.pop() {
        for e in std::fs::read_dir(dir.join(&at)).map_err(|e| bad("open", &at, e.to_string()))? {
            let e = e.map_err(|e| bad("open", &at, e.to_string()))?;
            let Ok(n) = e.file_name().into_string() else { return Err(Trouble::Plain(format!("{shown}/{at} holds a file whose name is not valid text"), "rename it".into())) };
            if n.starts_with('.') { continue; } let p = if at.is_empty() { n.clone() } else { format!("{at}/{n}") };
            let kind = e.file_type().map_err(|e| bad("look at", &p, e.to_string()))?;
            if kind.is_symlink() { return Err(Trouble::Plain(format!("{shown}/{p} is a link"), "a package can't contain links, because the lock file would not cover what they point at; copy the real file".into())); }
            if kind.is_dir() { todo.push(p); if todo.len() > MAX_FILES { return Err(Trouble::Plain(format!("the package {shown} has too many folders"), "is this the right folder?".into())); } continue; }
            if n != FILE && !n.ends_with(".codi") { continue; }
            if n.chars().any(|c| c.is_control() || c == '\\') { return Err(Trouble::Plain(format!("{shown} holds a Codi file with an unusual name: {n:?}"), "rename it".into())); }
            if !kind.is_file() { return Err(bad("read", &p, "it is not a regular file".into())); }
            bytes += e.metadata().map_err(|e| bad("look at", &p, e.to_string()))?.len();
            if bytes > MAX_BYTES || files.len() >= MAX_FILES { return Err(Trouble::Plain(format!("the package {shown} is too large"), "a package can have 10,000 Codi files and 64 MB of code".into())); }
            let s = std::fs::read_to_string(dir.join(&p)).map_err(|e| bad("read", &p, e.to_string()))?; files.insert(p, s);
        }
    }
    Ok(files)
}
/// The same as `sha256sum` of the list that `sha256sum` prints for the files, sorted by name.
fn hash(files: &BTreeMap<String, String>) -> String { sha256(files.iter().map(|(p, s)| format!("{}  {p}\n", sha256(s.as_bytes()))).collect::<String>().as_bytes()) }

fn open(dir: &Path, shown: &str, own: bool) -> Result<Package, Trouble> {
    let file = if shown.is_empty() { FILE.to_string() } else { format!("{shown}/{FILE}") };
    let real = std::fs::canonicalize(if dir.as_os_str().is_empty() { Path::new(".") } else { dir }).map_err(|e| Trouble::Plain(format!("can't open the folder {shown}: {e}"), "check the path".into()))?;
    let files = if own { BTreeMap::new() } else { contents(&real, shown)? };
    let src = if own { std::fs::read_to_string(real.join(FILE)).map_err(|e| Trouble::Plain(format!("can't read the package file {file}: {e}"), "check the file".into()))? } else { files.get(FILE).cloned().ok_or_else(|| Trouble::Plain(format!("{shown} is not a package"), format!("it needs a file named {FILE}, which starts with `package name \"1.0.0\"`")))? };
    let (name, version, deps) = manifest(&src).map_err(|error| Trouble::At { file: file.clone(), src: src.clone(), error })?;
    let hash = if own { String::new() } else { hash(&files) }; Ok(Package { name, version, dir: real, file, src, deps, files, hash })
}

/// Reads the package in a folder and every package it leads to.
pub fn graph(dir: &Path) -> Result<Graph, Trouble> {
    let shown = dir.display().to_string(); let root = open(dir, &shown, true)?; let mut g = Graph { root: root.name.clone(), all: BTreeMap::new() };
    fn follow(p: Package, shown: &Path, g: &mut Graph, above: &mut Vec<String>) -> Result<(), Trouble> {
        let name = p.name.clone(); above.push(name.clone()); g.all.insert(name.clone(), p);
        for i in 0..g.all[&name].deps.len() {
            let me = &g.all[&name]; let d = &me.deps[i]; let to = d.name.clone();
            let at = |msg: String, h: &str| Trouble::At { file: me.file.clone(), src: me.src.clone(), error: Error { pos: d.pos, msg, hint: Some(h.into()) } };
            if let Some(k) = above.iter().position(|a| *a == to) { return Err(at(format!("the package `{to}` leads back to itself: {}", above[k..].iter().chain([&to]).cloned().collect::<Vec<_>>().join(" -> ")), "move what they share into a third package")); }
            let path = shown.join(&d.path); let dir = me.dir.join(&d.path);
            let real = std::fs::canonicalize(&dir).map_err(|e| at(format!("can't open the package `{to}`: {e}"), &format!("it should be the folder {}", path.display())))?;
            if let Some(other) = g.all.get(&to) { if other.dir != real { return Err(at(format!("two different folders are both used as the package `{to}`: {} and {}", other.dir.display(), real.display()), "use one of them everywhere")); } continue; }
            let q = open(&real, &path.display().to_string(), false)?;
            if q.name != to { return Err(at(format!("the package in {} is called `{}`, not `{to}`", path.display(), q.name), "use the name it gives itself")); }
            follow(q, &path, g, above)?;
        }
        above.pop(); Ok(())
    }
    follow(root, dir, &mut g, &mut vec![])?; Ok(g)
}

// ---- the lock file ----
pub type Locked = BTreeMap<String, (String, String)>;
impl Graph {
    pub fn others(&self) -> impl Iterator<Item = &Package> { self.all.values().filter(|p| p.name != self.root) }
    pub fn lock_file(&self) -> PathBuf { self.all[&self.root].dir.join(LOCK) }
    pub fn lock_text(&self) -> String { format!("// Written by `codi lock`. Keep this file with your code, so that every build uses the same packages.\n{}", self.others().map(|p| format!("{} {} sha256:{}\n", p.name, p.version, p.hash)).collect::<String>()) }
    /// What the lock file says, or None if there is none.
    pub fn locked(&self) -> Result<Option<Locked>, Trouble> {
        let f = self.lock_file(); let s = match std::fs::read_to_string(&f) { Ok(s) => s, Err(e) if e.kind() == std::io::ErrorKind::NotFound => return Ok(None), Err(e) => return Err(Trouble::Plain(format!("can't read {LOCK}: {e}"), "check the file".into())) };
        let mut l = Locked::new();
        for (i, line) in s.lines().enumerate() {
            if line.trim().is_empty() || line.starts_with("//") { continue; } let w: Vec<&str> = line.split(' ').collect();
            let h = w.get(2).and_then(|h| h.strip_prefix("sha256:")).filter(|h| h.len() == 64 && h.bytes().all(|b| b.is_ascii_digit() || (b'a'..=b'f').contains(&b)));
            match (w.len(), h) { (3, Some(h)) if good_name(w[0]) && good_version(w[1]) && !l.contains_key(w[0]) => { l.insert(w[0].into(), (w[1].into(), h.into())); } _ => return Err(Trouble::Plain(format!("line {} of {LOCK} makes no sense", i + 1), "it may hold a merge conflict; look at it, then run `codi lock`".into())) }
        }
        Ok(Some(l))
    }
    /// Refuses packages that are not the ones that were locked.
    pub fn check_lock(&self) -> Result<(), Trouble> {
        if self.others().next().is_none() { return Ok(()); } let stop = |m: String, h: &str| Err(Trouble::Plain(m, h.into()));
        let Some(l) = self.locked()? else { return stop(format!("the packages of `{}` are not locked yet", self.root), "run `codi lock`, and keep the file it writes with your code") };
        for p in self.others() { match l.get(&p.name) { None => return stop(format!("the package `{}` is not in {LOCK}", p.name), "look at it, then run `codi lock`"),
            Some((v, h)) if *h != p.hash => return stop(format!("the package `{}` is not what was locked{}", p.name, if *v != p.version { format!(": it was {v} and is now {}", p.version) } else { format!(": its version is still {v}, but its code has changed") }), "look at what changed, then run `codi lock` to accept it"), _ => {} } }
        if let Some(n) = l.keys().find(|n| **n == self.root || !self.all.contains_key(*n)) { return stop(format!("{LOCK} lists `{n}`, which is no longer used"), "run `codi lock`"); } Ok(())
    }
}
