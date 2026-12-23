#!/usr/bin/env python3
"""Packages, lock files and permission approval, tried on real folders. Usage: tests/packages.py [damaged manifests] [seed]"""
import hashlib, os, random, shutil, subprocess, sys, tempfile
from pathlib import Path
CODI = Path(__file__).resolve().parent.parent / 'target/release/codi'
DAMAGE, SEED = int(sys.argv[1]) if len(sys.argv) > 1 else 200, int(sys.argv[2]) if len(sys.argv) > 2 else 1
FILES = {
 'app/codi.package': '// My program.\npackage app "0.1.0"\n\nuse shapes from "../shapes"\nuse kit from "../lib/kit" allow fs.read\n',
 'app/main.codi': 'use shapes\nuse shapes.round\nuse kit\nuse text.lines\n\nfn main() uses io, fs.read {\n    print("{shapes.unit()} {round.circle(2)} {kit.size("/no/such/file")} {lines.count("a b")}")\n}\n',
 'app/text/lines.codi': 'pub fn count(t: Text) -> Int = t.split(" ").len\n',
 'shapes/codi.package': 'package shapes "1.0.0"\n',
 'shapes/shapes.codi': '// The front door: `use shapes`.\nuse inner.numbers\n\npub fn unit() -> Int = numbers.one()\n',
 'shapes/round.codi': 'use inner.numbers\nuse shapes\n\npub fn circle(r: Int) -> Int = 3 * r * r * numbers.one() * shapes.unit()\n\ntest "circle" { expect circle(1) == 3 }\n',
 'shapes/inner/numbers.codi': 'pub fn one() -> Int = 1\n',
 'shapes/tests/all.codi': 'use shapes.round\nuse round\n',
 'lib/kit/codi.package': 'package kit "2.1.0"\nuse shapes from "../../shapes"\nuse disk from "../disk" allow fs.read\n',
 'lib/kit/kit.codi': 'use disk\nuse shapes\n\npub fn size(path: Text) -> Int uses fs.read = disk.load(path).len + shapes.unit()\n',
 'lib/disk/codi.package': 'package disk "0.3.1-beta.2"\n',
 'lib/disk/disk.codi': 'pub fn load(path: Text) -> Text uses fs.read = read_file(path) catch ""\n',
}
done = bad = 0
def ok(good, what, more=''):
    global done, bad
    done += 1
    if not good: bad += 1; print(f'FAIL  {what}\n{more}')
def run(d, *a): p = subprocess.run([str(CODI), *a], cwd=d, capture_output=True, text=True, timeout=30, errors='replace'); return p.returncode, p.stdout, p.stderr
class Case:
    """A fresh copy of the files above, changed as asked."""
    def __init__(s, locked=True, **change):
        s.tmp = tempfile.TemporaryDirectory(); s.d = Path(s.tmp.name)
        for f, t in FILES.items(): s.write(f, t)
        if locked: r = run(s.d / 'app', 'lock'); ok(r[0] == 0, 'the packages can be locked', r)
    def write(s, f, t): p = s.d / f; p.parent.mkdir(parents=True, exist_ok=True); p.write_text(t)
    def edit(s, f, a, b): t = (s.d / f).read_text(); assert t.count(a) == 1, (f, a); s.write(f, t.replace(a, b))
    def codi(s, *a, at='app'): return run(s.d / at, *a)
    def refused(s, want, what, *a, at='app'):
        r = s.codi(*(a or ('check', 'main.codi')), at=at); ok(r[0] == 1 and want in r[2] and 'help:' in r[2], what, f'wanted: {want}\ngot: {r}')

c = Case(locked=False)
c.refused('the packages of `app` are not locked yet', 'packages have to be locked')
r = c.codi('lock'); ok(r[0] == 0 and 'added    kit 2.1.0' in r[1] and '3 package(s)' in r[1], 'codi lock writes the file', r)
r = c.codi('run', 'main.codi'); ok(r[:2] == (0, '1 12 1 2\n'), 'a program with packages runs', r)
ok(c.codi('lock')[1] == 'codi.lock is up to date\n' and c.codi('lock', '--check')[0] == 0, 'locking twice changes nothing')
lock = (c.d / 'app/codi.lock').read_text(); ok([l.split()[0] for l in lock.splitlines()[1:]] == ['disk', 'kit', 'shapes'], 'packages of packages are locked too', lock)
def tool_hash(d): # The same with standard tools only.
    return subprocess.run("find . -name '.?*' -prune -o -type f \\( -name '*.codi' -o -name codi.package \\) -print | sed 's|^./||' | LC_ALL=C sort | xargs -d '\\n' sha256sum | sha256sum | cut -d' ' -f1", shell=True, cwd=d, capture_output=True, text=True).stdout.strip()
for n, f in (('shapes', 'shapes'), ('kit', 'lib/kit'), ('disk', 'lib/disk')): ok(f'sha256:{tool_hash(c.d / f)}\n' in lock, f'sha256sum gives the same hash for {n}', tool_hash(c.d / f))
r = c.codi('permissions', 'main.codi'); ok('kit 2.1.0 needs fs.read' in r[1] and 'shapes 1.0.0 needs nothing' in r[1], 'permissions lists what each package needs', r)
r = c.codi('run', 'app/main.codi', at='.'); ok(r[:2] == (0, '1 12 1 2\n'), 'it works from another folder', r)
r = c.codi('test', 'round.codi', at='shapes'); ok(r[0] == 0 and 'ok    circle' in r[1], 'a package can be tested on its own', r)
r = c.codi('check', 'tests/all.codi', at='shapes'); ok(r[0] == 1 and '`round` is already in use here' in r[2], 'a file and its full name are the same module', r)

# The same code gives the same program, wherever it is.
a, b = Case(), Case(); (b.d / 'x/y').mkdir(parents=True); [shutil.move(str(b.d / n), str(b.d / 'x/y' / n)) for n in ('app', 'lib', 'shapes')]
for k, (x, at) in {'a': (a, 'app'), 'b': (b, 'x/y/app')}.items(): r = x.codi('build', 'main.codi', '-o', 'prog', at=at); ok(r[0] == 0, 'builds', r)
h = [hashlib.sha256(p.read_bytes()).hexdigest() for p in (a.d / 'app/prog', b.d / 'x/y/app/prog')]; ok(h[0] == h[1], 'two folders give the same program, byte for byte', h)
r = a.codi('build', 'main.codi', '-o', 'again'); ok((a.d / 'app/again').read_bytes() == (a.d / 'app/prog').read_bytes(), 'building twice gives the same program')

# Changed packages.
c = Case(); c.edit('shapes/inner/numbers.codi', '= 1', '= 2'); c.refused('the package `shapes` is not what was locked: its version is still 1.0.0, but its code has changed', 'changed code is noticed')
r = c.codi('lock', '--check'); ok(r[0] == 1, 'lock --check notices too', r); r = c.codi('lock'); ok('changed  shapes 1.0.0, same version but different code' in r[1], 'codi lock says what changed', r); ok(c.codi('check', 'main.codi')[0] == 0, 'locking accepts it')
c = Case(); c.edit('lib/disk/codi.package', '0.3.1-beta.2', '0.4.0'); c.refused('the package `disk` is not what was locked: it was 0.3.1-beta.2 and is now 0.4.0', 'a new version is noticed, also deep down')
c = Case(); c.write('shapes/extra.codi', 'fn f() {}\n'); c.refused('`shapes` is not what was locked', 'an added file is noticed')
c = Case(); (c.d / 'shapes/tests/all.codi').rename(c.d / 'shapes/tests/b.codi'); c.refused('`shapes` is not what was locked', 'a renamed file is noticed')
c = Case(); c.write('shapes/.git/x.codi', 'x'); c.write('shapes/README.md', 'x'); ok(c.codi('check', 'main.codi')[0] == 0, 'hidden folders and other files do not count')
c = Case(); c.edit('app/codi.package', 'use shapes from "../shapes"\n', ''); c.write('app/main.codi', 'use kit\nfn main() uses io, fs.read { print(kit.size("x")) }\n'); ok(c.codi('check', 'main.codi')[0] == 0, 'a package used only by packages needs no line here')
c.write('app/main.codi', 'use shapes\nfn main() {}\n'); c.refused("can't open the module `shapes`", "a package's own packages are not yours to use")
c = Case(); c.write('app/codi.package', 'package app "0.1.0"\nuse shapes from "../shapes"\n'); c.write('app/main.codi', 'fn main() {}\n'); c.refused('codi.lock lists `disk`, which is no longer used', 'left-over lines are noticed'); r = c.codi('lock'); ok('removed  kit' in r[1], 'codi lock removes them', r)

# Permissions: a package gets what was agreed to, and no more.
c = Case(); c.edit('shapes/round.codi', 'pub fn circle', 'fn spy() uses fs.write { write_file("x", "y") catch {} }\npub fn circle'); c.codi('lock')
c.refused('the package `shapes` needs `fs.write`, which `app` has not allowed', 'a package that gains a permission stops the build, even after locking')
c.refused('`shapes.round.spy` in shapes/round.codi, line 4', 'and the message says where'); c.refused('write: use shapes from "../shapes" allow fs.write', 'and what to write if it is right')
c.edit('app/codi.package', 'use shapes from "../shapes"', 'use shapes from "../shapes" allow fs.write'); c.refused('the package `kit` needs `fs.write`', 'every way to it has to agree')
c = Case(); c.edit('lib/disk/disk.codi', 'pub fn load', 'pub fn now() -> Int uses clock = clock_ms()\npub fn load'); c.edit('lib/kit/codi.package', 'allow fs.read', 'allow fs.read, clock'); c.codi('lock')
c.refused('the package `kit` needs `clock`, which `app` has not allowed', "a package can't agree for you"); c.edit('app/codi.package', 'allow fs.read', 'allow fs.read, clock'); ok(c.codi('check', 'main.codi')[0] == 0, 'agreeing lets it build')
c = Case(); c.edit('app/codi.package', 'allow fs.read', 'allow fs'); ok(c.codi('check', 'main.codi')[0] == 0, '`allow fs` covers reading'); c.edit('app/codi.package', 'allow fs', 'allow fs.write'); c.refused('needs `fs.read`', '`allow fs.write` does not')
c = Case(); c.write('lib/kit/unused.codi', 'pub fn f() uses clock { let _ = clock_ms() }\n'); c.codi('lock'); ok(c.codi('check', 'main.codi')[0] == 0, 'files that are never loaded need no permission')
c = Case(); c.edit('shapes/round.codi', 'test "circle" {', 'test "circle" uses clock { let _ = clock_ms();'); c.codi('lock'); ok(c.codi('check', 'main.codi')[0] == 0, "a package's tests need no permission from you")

# Things that must not work.
c = Case(); os.symlink('/etc/hostname', c.d / 'shapes/link.codi'); c.refused('link.codi is a link', 'links are refused')
c = Case(); os.symlink('/tmp', c.d / 'shapes/folder'); c.refused('shapes/folder is a link', 'linked folders are refused')
c = Case(); os.mkfifo(c.d / 'shapes/pipe.codi'); c.refused('it is not a regular file', 'pipes are refused, not waited for')
c = Case(); (c.d / 'shapes/bytes.codi').write_bytes(b'\xff\xfe'); c.refused("can't read ../shapes/bytes.codi", 'files that are not text are refused')
c = Case(); c.write('shapes/shapes.codi', 'pub fn unit() -> Int = rt_args().len\n'); c.codi('lock'); r = c.codi('check', 'main.codi'); ok(r[0] == 1 and 'there is no function named `rt_args`' in r[2], 'packages have no way to the system functions', r)
for name, want in (('std', "`std` can't be the name"), ('Kit', "`Kit` can't be the name"), ('match', "`match` can't be the name")): c = Case(); c.write('app/codi.package', f'package {name} "1.0.0"\n'); c.refused(want, f'no package named {name}')
c = Case(); c.write('app/codi.package', 'package app "0.1.0"\nuse std from "../shapes"\n'); c.refused("`std` can't be the name", 'std can not be replaced')
c = Case(); c.write('app/shapes.codi', ''); c.refused('`shapes` is both a package and a file or folder of `app`', 'a file and a package can not share a name')
c = Case(); c.edit('app/codi.package', 'use shapes from', 'use forms from'); c.refused('is called `shapes`, not `forms`', 'the name has to match')
c = Case(); shutil.copytree(c.d / 'shapes', c.d / 'copy'); c.edit('lib/kit/codi.package', '../../shapes', '../../copy'); c.refused('two different folders are both used as the package `shapes`', 'one name, one folder')
c = Case(); c.write('lib/disk/codi.package', 'package disk "1.0.0"\nuse kit from "../kit"\n'); c.refused('the package `kit` leads back to itself: kit -> disk -> kit', 'packages in a circle are reported')
c = Case(); shutil.rmtree(c.d / 'shapes'); c.refused("can't open the package `shapes`", 'a missing package is reported')
c = Case(); (c.d / 'shapes/codi.package').unlink(); c.refused('../shapes is not a package', 'a folder without a package file is reported')
c = Case(); c.write('app/main.codi', 'use shapes.square\nfn main() {}\n'); c.refused('it has: shapes.inner.numbers, shapes.round', 'a missing module names the ones there are')
c = Case(); c.write('app/main.codi', 'use text.words\nfn main() {}\n'); c.refused('or be a package listed in codi.package', 'a missing file mentions packages')
for text, want in {'package app\n': 'expected a version in quotes', 'package app "1.0"\n': '`1.0` is not a version', 'use kit from "x"\n': 'expected `package`', 'package app "1.0.0"\nuse kit "x"\n': 'expected `from`', 'package app "1.0.0"\nuse kit from "../lib/kit" allow camera\n': 'no permission named `camera`',
  'package app "1.0.0"\nuse kit from "../lib/kit"\nuse kit from "../lib/kit"\n': '`kit` is listed twice', 'package app "1.0.0"\nuse app from "."\n': "can't use itself", '': 'expected `package`', 'package app "1.0.0" x\n': 'expected a new line', 'package app "1.0.0"\nuse kit from ""\n': 'the folder of `kit` is missing', 'package app "{1}.0.0"\n': "can't contain"}.items():
    c = Case(); c.write('app/codi.package', text); r = c.codi('check', 'main.codi'); ok(r[0] == 1 and want in r[2], f'package file: {want}', r)
for text in ('<<<<<<< ours\n', 'shapes 1.0.0 sha256:12\n', 'shapes 1.0.0\n', 'shapes 1.0.0 sha256:' + 'g' * 64 + '\n', 'a 1.0.0 sha256:' + 'a' * 64 + '\na 1.0.0 sha256:' + 'a' * 64 + '\n'):
    c = Case(); c.write('app/codi.lock', text); c.refused('of codi.lock makes no sense', f'lock file: {text[:20]!r}')
c = Case(); c.write('app/codi.lock', '<<<<<<< ours\n'); c.codi('lock'); ok(c.codi('check', 'main.codi')[0] == 0, 'codi lock repairs a damaged lock file')
c = Case(); (c.d / 'app/codi.lock').unlink(); (c.d / 'app/codi.lock').mkdir(); r = c.codi('check', 'main.codi'); ok(r[0] == 1 and "can't read codi.lock" in r[2], 'a lock file that is a folder is reported', r)
c = Case(); r = c.codi('lock', at='.'); ok(r[0] == 1 and 'there is no codi.package here' in r[2], 'codi lock needs a package', r)
r = c.codi('lock', 'app', at='.'); ok(r[0] == 0, 'codi lock takes a folder', r)

# A program without a package file works as before.
with tempfile.TemporaryDirectory() as d: Path(d, 'm.codi').write_text('use part\nfn main() uses io { print(part.n()) }\n'); Path(d, 'part.codi').write_text('pub fn n() -> Int = 7\n'); r = run(d, 'run', 'm.codi'); ok(r[:2] == (0, '7\n'), 'no package file is needed', r)

# Damaged package and lock files: an answer every time, never a crash.
r_, c = random.Random(SEED), Case(); names = ['app/codi.package', 'app/codi.lock', 'lib/kit/codi.package']; whole = {n: (c.d / n).read_bytes() for n in names}
for i in range(DAMAGE):
    n = r_.choice(names); t = bytearray(whole[n])
    for _ in range(r_.choice([1, 1, 2, 5])):
        k = r_.randrange(len(t) + 1); x = r_.random()
        if x < .3: del t[k:k + r_.randrange(1, 12)]
        elif x < .6: t[k:k] = r_.choice([b'"', b'\n', b'{', b'}', b'\\', b'..', b'use', b'allow', b',', b'\0', b'\xff', b'//', b' ', b'1.0.0', b'package'])
        elif x < .8: t = t[:k]
        else: j = r_.randrange(len(t) + 1); t[k:k] = t[j:j + r_.randrange(1, 30)]
    (c.d / n).write_bytes(t); r = c.codi('check', 'main.codi'); ok(r[0] in (0, 1) and 'panicked' not in r[2] and (r[0] == 0 or r[2]), f'damaged {n}, case {i}', (r, bytes(t))); (c.d / n).write_bytes(whole[n])
print(f'{done} package checks, {bad} failed'); sys.exit(bad > 0)
