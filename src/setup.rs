//! `codi self`: installs Codi for one person, updates it, goes back to the version before, and takes it away again.
//!
//! Below PREFIX, which is `~/.local` unless `--to` says otherwise:
//!
//!     bin/codi                    a link, and the only thing that decides which version runs
//!     share/codi/0.0.35-1f2e3d4c/ a version, under its number and the start of the checksum of its list of files
//!     share/codi/lock             held while something changes
//!
//! A version is put together under another name, checked and tried out, and then renamed. The link changes last and in one step. So
//! whatever goes wrong, and whenever the power goes, the version that ran before still runs.
use crate::package::sha256;
use std::ffi::OsStr;
use std::fs::{self, File};
use std::io::Write;
use std::os::unix::fs::{symlink, DirBuilderExt, PermissionsExt};
use std::path::{Component, Path, PathBuf};
use std::process::Command;

const HELP: &str = "codi self install [--to folder]    install the Codi that this command belongs to
  codi self update <package>     install a newer version from a package that you downloaded
  codi self back                 use the version before again
  codi self use <version>        use another one of the versions that are here
  codi self status               show which versions are here, and check their files
  codi self remove               take Codi away, with all of its versions

It goes to ~/.local, and needs no administrator. `--older` lets install and update take an older version.";
const SUMS: &str = "SHA256SUMS";
/// The one that runs, and the one before.
const KEEP: usize = 2;
type Fine<T> = Result<T, String>;

fn at<T>(r: std::io::Result<T>, what: &str, p: &Path) -> Fine<T> { r.map_err(|e| format!("can't {what} {}: {e}", p.display())) }
fn number(v: &str) -> Option<Vec<u64>> { let n: Option<Vec<u64>> = v.split('.').map(|x| x.parse().ok()).collect(); n.filter(|n| n.len() == 3) }
/// `0.0.35-1f2e3d4c` as its number, or nothing for any other name.
fn version(id: &str) -> Option<Vec<u64>> { let (v, s) = id.split_once('-')?; if s.len() == 8 && s.bytes().all(|b| b.is_ascii_hexdigit()) { number(v) } else { None } }

struct Home { prefix: PathBuf, root: PathBuf, link: PathBuf }
impl Home {
    fn new(prefix: PathBuf) -> Home { Home { root: prefix.join("share/codi"), link: prefix.join("bin/codi"), prefix } }
    /// The version that the link leads to. Something else in its place is not ours, and is left alone.
    fn current(&self) -> Fine<Option<String>> {
        let other = || Err(format!("{} is there already, and `codi self` did not put it there; move it away first, or choose another folder with `--to`", self.link.display()));
        match fs::symlink_metadata(&self.link) { Err(e) if e.kind() == std::io::ErrorKind::NotFound => return Ok(None), Err(e) => return Err(format!("can't look at {}: {e}", self.link.display())), Ok(m) if !m.is_symlink() => return other(), Ok(_) => {} }
        let to = at(fs::read_link(&self.link), "read", &self.link)?; let parts: Vec<_> = to.iter().filter_map(OsStr::to_str).collect();
        match parts[..] { ["..", "share", "codi", id, "codi"] if version(id).is_some() => Ok(Some(id.into())), _ => other() }
    }
    fn versions(&self) -> Vec<String> {
        let mut all: Vec<String> = fs::read_dir(&self.root).into_iter().flatten().flatten().filter_map(|e| e.file_name().into_string().ok()).filter(|n| version(n).is_some() && self.root.join(n).join(SUMS).is_file()).collect();
        all.sort_by_key(|v| (version(v), v.clone())); all
    }
    /// The version that ran before `id`, if it is still here.
    fn before(&self, id: &str) -> Option<String> { fs::read_to_string(self.root.join(id).join("before")).ok().map(|b| b.trim().to_string()).filter(|b| b != id && version(b).is_some() && self.root.join(b).join("codi").is_file()) }
    /// Changes the link in one step.
    fn lead_to(&self, id: &str) -> Fine<()> {
        let bin = self.link.parent().unwrap(); let new = bin.join(format!(".codi-{}", std::process::id())); let _ = fs::remove_file(&new);
        at(symlink(Path::new("../share/codi").join(id).join("codi"), &new), "make", &new)?;
        if let Err(e) = fs::rename(&new, &self.link) { let _ = fs::remove_file(&new); return Err(format!("can't change {}: {e}", self.link.display())); }
        settle(bin)
    }
    /// One at a time. The lock ends with this program, however it ends.
    fn lock(&self) -> Fine<File> {
        at(fs::create_dir_all(&self.root), "make", &self.root)?; let p = self.root.join("lock"); let f = at(File::options().create(true).truncate(false).write(true).open(&p), "open", &p)?;
        f.try_lock().map_err(|_| "another `codi self` is at work here; try again when it is done".to_string())?; Ok(f)
    }
}
/// Makes sure that new names in a folder are still there after a power cut.
fn settle(dir: &Path) -> Fine<()> { at(File::open(dir).and_then(|d| d.sync_all()), "save", dir) }

/// The files that a package lists, each with its checksum. A name can't lead out of the package.
fn listed(dir: &Path) -> Fine<Vec<(String, String)>> {
    let p = dir.join(SUMS); let text = at(fs::read_to_string(&p), "read", &p)?; let mut out = vec![];
    for l in text.lines() {
        let Some((sum, name)) = l.split_once("  ").filter(|(s, n)| s.len() == 64 && s.bytes().all(|b| b.is_ascii_hexdigit()) && !n.is_empty() && Path::new(n).components().all(|c| matches!(c, Component::Normal(_)))) else { return Err(format!("{} is damaged: it has the line `{}`", p.display(), l.escape_debug())) };
        out.push((sum.to_string(), name.to_string()));
    }
    if out.is_empty() { return Err(format!("{} is empty", p.display())); } Ok(out)
}
/// The files that are not as listed.
fn damaged(dir: &Path, list: &[(String, String)]) -> Vec<String> { list.iter().filter(|(sum, name)| { let p = dir.join(name); !fs::symlink_metadata(&p).is_ok_and(|m| m.is_file()) || fs::read(&p).map_or(true, |b| sha256(&b) != *sum) }).map(|(_, n)| n.clone()).collect() }

/// Something half done, which goes away unless it is kept.
struct Draft(Option<PathBuf>);
impl Draft {
    fn new(root: &Path) -> Fine<Draft> {
        use std::hash::{BuildHasher, Hasher}; let p = root.join(format!(".new-{:016x}", std::collections::hash_map::RandomState::new().build_hasher().finish()));
        at(fs::DirBuilder::new().mode(0o700).create(&p), "make", &p)?; Ok(Draft(Some(p)))
    }
    fn path(&self) -> &Path { self.0.as_ref().unwrap() }
}
impl Drop for Draft { fn drop(&mut self) { if let Some(p) = &self.0 { let _ = fs::remove_dir_all(p); } } }

/// Whether a compiler runs on this computer, says the right version, and accepts a small program.
fn works(codi: &Path, v: &str, dir: &Path) -> Fine<()> {
    let run = |a: &[&OsStr]| Command::new(codi).args(a).env_remove("CODI_CC").output().map_err(|e| format!("the new version does not start on this computer: {e}"));
    let o = run(&["--version".as_ref()])?; let said = String::from_utf8_lossy(&o.stdout).to_string();
    if !o.status.success() || said.split_whitespace().nth(1) != Some(v) { return Err(format!("the new version does not work on this computer: it should say that it is {v}, and says `{}`", said.trim().escape_debug())); }
    let p = dir.join("try.codi"); at(fs::write(&p, "use std.json\n\nfn main() uses io {\n    print(\"{[1, 2].len}\")\n}\n"), "write", &p)?;
    let o = run(&["check".as_ref(), p.as_os_str()])?; let _ = fs::remove_file(&p);
    if !o.status.success() { return Err(format!("the new version does not work on this computer: {}", String::from_utf8_lossy(&o.stderr).trim())); } Ok(())
}

/// Installs the package in `pack`, which has the compilers for all processors in it.
fn install(pack: &Path, home: &Home, older: bool) -> Fine<String> {
    let v = std::hint::black_box(env!("CARGO_PKG_VERSION")); let arch = std::env::consts::ARCH; let list = listed(pack)?;
    let bad = damaged(pack, &list); if !bad.is_empty() { return Err(format!("this package is damaged, and nothing was changed: {} not as listed. Download it again", bad.join(", "))); }
    if !list.iter().any(|(_, n)| *n == format!("{arch}/codi")) { return Err(format!("this package has no Codi for this kind of processor, {arch}")); }
    let id = format!("{v}-{}", &sha256(&at(fs::read(pack.join(SUMS)), "read", pack)?)[..8]);
    let bin = home.link.parent().unwrap(); for d in [bin, &home.root] { at(fs::create_dir_all(d), "make", d)?; }
    let _lock = home.lock()?; let now = home.current()?;
    if let Some(n) = &now {
        let there = home.root.join(n); if *n == id && there.join("codi").is_file() && listed(&there).is_ok_and(|l| damaged(&there, &l).is_empty()) { return Ok(format!("Codi {v} is installed already, and all of its files are in order")); }
        if version(n) > version(&id) && !older { return Err(format!("Codi {} is installed, which is newer than {v}. To take the older one anyway, add `--older`", n.split('-').next().unwrap())); }
    }
    // Left over from an installation that was cut short. Nothing else can be at work here now.
    for e in fs::read_dir(&home.root).into_iter().flatten().flatten() { if e.file_name().to_str().is_some_and(|n| n.starts_with(".new-")) && e.path() != pack.parent().unwrap_or(pack) { let _ = fs::remove_dir_all(e.path()); } }
    let mut draft = Draft::new(&home.root)?; let mut sums = String::new(); let mine = format!("{arch}/");
    for (sum, name) in &list {
        // The compilers for other processors stay behind, and so does the way in, which only makes sense in a package.
        let Some(to) = name.strip_prefix(&mine).or(Some(name.as_str()).filter(|n| !n.ends_with("/codi") && *n != "install")) else { continue };
        let (from, p) = (pack.join(name), draft.path().join(to)); if let Some(d) = p.parent() { at(fs::create_dir_all(d), "make", d)?; }
        let data = at(fs::read(&from), "read", &from)?; if sha256(&data) != *sum { return Err(format!("{} changed while it was read", from.display())); }
        let mut f = at(File::create_new(&p), "write", &p)?; at(f.write_all(&data).and_then(|_| f.set_permissions(fs::Permissions::from_mode(if to == "codi" { 0o755 } else { 0o644 }))).and_then(|_| f.sync_all()), "write", &p)?;
        sums += &format!("{sum}  {to}\n");
    }
    let new = draft.path().to_path_buf(); at(fs::write(new.join(SUMS), &sums), "write", &new)?;
    let bad = damaged(&new, &listed(&new)?); if !bad.is_empty() { return Err(format!("the disk did not keep what was written to it: {}", bad.join(", "))); }
    works(&new.join("codi"), v, &new)?;
    let before = now.clone().filter(|n| *n != id).or_else(|| home.before(&id)); if let Some(b) = &before { at(fs::write(new.join("before"), format!("{b}\n")), "write", &new)?; }
    at(fs::set_permissions(&new, fs::Permissions::from_mode(0o755)), "open", &new)?; settle(&new)?;
    // The same version again, because its files were damaged: the old folder makes room first. The link leads nowhere for a moment.
    let last = home.root.join(&id); if last.exists() { at(fs::remove_dir_all(&last), "replace", &last)?; }
    at(fs::rename(&new, &last), "make", &last)?; draft.0 = None; settle(&home.root)?; home.lead_to(&id)?;
    let mut keep = vec![id.clone()]; while let Some(b) = keep.last().and_then(|k| home.before(k)).filter(|b| keep.len() < KEEP && !keep.contains(b)) { keep.push(b); }
    let mut gone = vec![]; for old in home.versions() { if !keep.contains(&old) && fs::remove_dir_all(home.root.join(&old)).is_ok() { gone.push(old); } }
    let mut say = match &now { Some(n) if *n == id => format!("repaired Codi {v}"), Some(n) => format!("updated Codi from {} to {v}\nIf something is wrong with it, `codi self back` brings {0} back", n.split('-').next().unwrap()), None => format!("installed Codi {v} as {}", home.link.display()) };
    if !gone.is_empty() { say += &format!("\nremoved {}, which is not needed any more", gone.join(", ")); }
    if !std::env::var_os("PATH").is_some_and(|p| std::env::split_paths(&p).any(|d| d == bin)) { say += &format!("\nYour shell does not look for programs in {} yet. Add this line to ~/.profile and sign in again:\n  export PATH=\"{0}:$PATH\"", bin.display()); }
    if !["cc", "clang", "gcc"].iter().any(|c| Command::new(c).arg("--version").output().is_ok_and(|o| o.status.success())) { say += "\nTo build programs, Codi needs a C compiler. On Debian, Ubuntu and Zorin: sudo apt install gcc libc6-dev"; }
    Ok(say)
}

/// Unpacks a downloaded package next to the versions and lets it install itself. It is looked at before anything of it is written or run.
fn update(file: &Path, home: &Home, older: bool) -> Fine<String> {
    if home.current()?.is_none() { return Err("Codi is not installed here yet. Unpack the package, and run `install` in it".into()); }
    let data = at(fs::read(file), "read", file)?; let tar = |a: &[&OsStr]| Command::new("tar").args(a).arg("-f").arg(file).env_remove("TAR_OPTIONS").output().map_err(|e| format!("can't start `tar`, which unpacks the package: {e}"));
    let list = tar(&["-tz".as_ref()])?; let kinds = tar(&["-tvz".as_ref()])?; if !list.status.success() || !kinds.status.success() { return Err(format!("{} is not a whole package: {}", file.display(), String::from_utf8_lossy(&list.stderr).trim())); }
    let names = String::from_utf8_lossy(&list.stdout).to_string(); let top = names.lines().next().and_then(|l| l.split('/').next()).unwrap_or("").to_string();
    if !top.strip_prefix("codi-").and_then(|t| t.strip_suffix("-linux")).is_some_and(|v| number(v).is_some()) { return Err(format!("{} is not a package of Codi", file.display())); }
    // Only what looks like our own names, and only files and folders. The tar of Alpine marks a second name for a file by words alone.
    if names.lines().any(|n| !n.bytes().all(|b| b.is_ascii_alphanumeric() || b"._/-".contains(&b)) || Path::new(n).components().next() != Some(Component::Normal(top.as_ref())) || !Path::new(n).components().all(|c| matches!(c, Component::Normal(_)))) || String::from_utf8_lossy(&kinds.stdout).lines().any(|l| !l.starts_with(['-', 'd']) || l.contains(" link to ")) { return Err(format!("{} has something in it that does not belong into a package, so nothing of it was used", file.display())); }
    println!("SHA-256 of the package: {}", sha256(&data));
    let draft = Draft::new(&home.root)?; let o = tar(&["-xz".as_ref(), "-C".as_ref(), draft.path().as_os_str(), "-o".as_ref()])?; if !o.status.success() { return Err(format!("can't unpack {}: {}", file.display(), String::from_utf8_lossy(&o.stderr).trim())); }
    let pack = draft.path().join(&top); let bad = damaged(&pack, &listed(&pack)?); if !bad.is_empty() { return Err(format!("this package is damaged, and nothing was changed: {} not as listed. Download it again", bad.join(", "))); }
    let codi = pack.join(std::env::consts::ARCH).join("codi"); if !codi.is_file() { return Err(format!("this package has no Codi for this kind of processor, {}", std::env::consts::ARCH)); }
    let mut c = Command::new(codi); c.args(["self", "install", "--to"]).arg(&home.prefix); if older { c.arg("--older"); }
    let s = c.status().map_err(|e| format!("the new version does not start on this computer: {e}"))?; if s.success() { Ok(String::new()) } else { Err("nothing was changed".into()) }
}

fn change(home: &Home, to: &str, now: &str) -> Fine<String> {
    let dir = home.root.join(to); let bad = damaged(&dir, &listed(&dir)?); if !bad.is_empty() { return Err(format!("{to} is damaged, so {now} stays: {} not as listed", bad.join(", "))); }
    home.lead_to(to)?; Ok(format!("now using Codi {to}\n{now} is still here: `codi self use {now}`"))
}

fn status(home: &Home) -> Fine<String> {
    let Some(now) = home.current()? else { return Err(format!("Codi is not installed in {}", home.prefix.display())) }; let mut out = format!("{}\n", home.link.display()); let mut wrong = false;
    for v in home.versions().iter().rev() {
        let dir = home.root.join(v); let bad = listed(&dir).map_or_else(|e| vec![e], |l| damaged(&dir, &l)); wrong |= !bad.is_empty();
        // The record is written by `release/package.py`, one thing in a line.
        let from = fs::read_to_string(dir.join("TRACE.json")).ok().and_then(|t| t.lines().find_map(|l| l.trim().strip_prefix("\"revision\": \"").and_then(|r| r.get(..12)).map(String::from)));
        out += &format!("{} {v}  {}{}\n", if *v == now { "*" } else { " " }, if bad.is_empty() { "all files in order".into() } else { format!("DAMAGED: {}", bad.join(", ")) }, from.map_or(String::new(), |r| format!(", from revision {r}")));
    }
    if !home.root.join(&now).join("codi").is_file() { return Err(format!("{out}{now} is missing. Install Codi again from a package")); }
    out += "* runs now"; if wrong { Err(format!("{out}\nInstall a damaged version again from its package")) } else { Ok(out) }
}

fn remove(home: &Home) -> Fine<String> {
    if home.current()?.is_none() && home.versions().is_empty() { return Err(format!("Codi is not installed in {}", home.prefix.display())); }
    { let _lock = home.lock()?; if home.current()?.is_some() { at(fs::remove_file(&home.link), "remove", &home.link)?; }
    for v in home.versions() { let p = home.root.join(v); at(fs::remove_dir_all(&p), "remove", &p)?; }
    for e in fs::read_dir(&home.root).into_iter().flatten().flatten() { if e.file_name().to_str().is_some_and(|n| n.starts_with(".new-")) { let _ = fs::remove_dir_all(e.path()); } } let _ = fs::remove_file(home.root.join("lock")); }
    let left = fs::remove_dir(&home.root).is_err(); Ok(format!("removed Codi{}\nYour own programs and packages were not touched{}", if left { format!(". Other files in {} were left alone", home.root.display()) } else { String::new() }, crate::cache().filter(|c| c.is_dir()).map_or(String::new(), |c| format!(". What Codi keeps to be faster is in {}, and can be deleted", c.display()))))
}

pub fn run(args: &[String]) -> Fine<String> {
    let (mut to, mut older, mut words) = (None, false, vec![]); let mut i = args.iter();
    while let Some(a) = i.next() { match a.as_str() { "--to" => to = Some(PathBuf::from(i.next().filter(|p| !p.is_empty()).ok_or("`--to` needs a folder")?)), "--older" => older = true, o if o.starts_with('-') => return Err(format!("`codi self` does not know `{o}`; try `codi self`")), w => words.push(w) } }
    let exe = std::env::current_exe().and_then(fs::canonicalize).map_err(|e| format!("can't find the program itself: {e}"))?; let dir = exe.parent().unwrap(); let pack = dir.parent().filter(|p| p.join(SUMS).is_file() && dir.file_name() == Some(OsStr::new(std::env::consts::ARCH)));
    // An installed Codi changes the place where it is.
    let own = || dir.file_name().and_then(OsStr::to_str).filter(|n| version(n).is_some()).and(dir.ancestors().nth(3)).map(PathBuf::from);
    let given = to.is_some(); let prefix = match to { Some(p) => std::path::absolute(&p).map_err(|e| format!("can't use {}: {e}", p.display()))?, None => match own() { Some(p) => p, None => std::env::var_os("HOME").map(PathBuf::from).filter(|h| h.is_absolute()).ok_or("there is no HOME; choose a folder with `--to`")?.join(".local") } };
    let home = Home::new(prefix); let here = || home.current()?.ok_or_else(|| format!("Codi is not installed in {}{}", home.prefix.display(), if given { "" } else { "; `--to` chooses another folder" }));
    match words[..] {
        [] | ["help"] => Ok(HELP.into()),
        ["install"] => install(pack.ok_or("this Codi does not come from a package. Download one, unpack it, and run `install` in it")?, &home, older),
        ["update", f] => update(Path::new(f), &home, older),
        ["update"] => Err("`codi self update` needs the package that you downloaded".into()),
        ["back"] => { let now = here()?; let _lock = home.lock()?; let b = home.before(&now).ok_or("there is no version before this one")?; change(&home, &b, &now) }
        ["use", v] => { let now = here()?; let _lock = home.lock()?; let all = home.versions(); let fit: Vec<_> = all.iter().filter(|x| *x == v || x.split('-').next() == Some(v)).collect();
            match fit[..] { [x] if *x == now => Ok(format!("Codi {x} is in use already")), [x] => change(&home, x, &now), [] => Err(format!("{v} is not here. These are: {}", all.join(", "))), _ => Err(format!("{v} is here more than once: {}. Say which one", fit.iter().map(|s| s.as_str()).collect::<Vec<_>>().join(", "))) } }
        ["status"] => status(&home), ["remove"] => remove(&home),
        _ => Err("this is not a command of `codi self`; try `codi self`".into()),
    }
}
