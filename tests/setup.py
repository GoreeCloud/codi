#!/usr/bin/env python3
"""Installs Codi from a package, updates it, goes back, and takes it away, as a person would. Usage: tests/setup.py [PACKAGE]

With a package, it is the finished one that is tried. Without, one is put together from the compiler that was built here. Versions
before and after it are the same program with another number written into it. Nothing outside of a folder of its own is touched."""
import hashlib, importlib.util, io, os, random, re, shutil, signal, subprocess, sys, tarfile, tempfile, time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent; R = random.Random(1); n = bad = 0
spec = importlib.util.spec_from_file_location('package', ROOT / 'release/package.py'); package = importlib.util.module_from_spec(spec); spec.loader.exec_module(package)
ARCH = os.uname().machine; BIN = f'{ARCH}/codi'

def ok(good, what, more=''):
    global n, bad; n += 1
    if not good: bad += 1; print(f'FAIL  {what}\n      {str(more)[:1500]}')

T = Path(tempfile.mkdtemp()); HOME = T / 'home'; HOME.mkdir(); LOCAL = HOME / '.local'; CODI = LOCAL / 'bin/codi'; SHARE = LOCAL / 'share/codi'
ENV = {'HOME': str(HOME), 'PATH': f'{LOCAL}/bin:' + os.environ['PATH'], 'LANG': 'C.UTF-8'}
def run(*a, env=None, **k): return subprocess.run([str(x) for x in a], capture_output=True, text=True, env={**ENV, **(env or {})}, timeout=300, **k)
def said(r): return r.stdout + r.stderr
def state():
    """Everything in the folder of versions and the link, to see whether something changed."""
    return {str(p.relative_to(LOCAL)): os.readlink(p) if p.is_symlink() else hashlib.sha256(p.read_bytes()).hexdigest() if p.is_file() else '' for p in sorted(LOCAL.rglob('*')) if p.name != 'lock'}
def now(): return run(CODI, '--version').stdout.split()[1:2]
def refused(what, r, text, before):
    ok(r.returncode != 0 and text in r.stderr and r.stderr.startswith('codi: ') and 'panicked' not in r.stderr, f'{what}: refused, with a reason', (r.returncode, said(r))); ok(state() == before, f'{what}: nothing changed', set(state()) ^ set(before))

if len(sys.argv) > 1:
    given = Path(sys.argv[1]).resolve(); main = {}
    with tarfile.open(given) as t:
        for m in t:
            if m.isfile(): main[m.name.split('/', 1)[1]] = (bool(m.mode & 0o100), t.extractfile(m).read())
            top = m.name.split('/')[0]
    sums = main.pop('SHA256SUMS')[1].decode(); V = top.split('-')[1]
    ok(sums == ''.join(f'{package.sha(b)}  {n_}\n' for n_, (_, b) in sorted(main.items())), 'the package lists all of its files, and nothing else')
    ok(set(main) == {'install', 'LICENSE', 'README.txt', 'NOTICES.txt', 'TRACE.json', 'x86_64/codi', 'aarch64/codi'}, 'the package has what it should have', sorted(main))
else:
    (T / 'built' / ARCH).mkdir(parents=True); shutil.copy(ROOT / 'target/release/codi', T / 'built' / BIN); V, main = package.files(T / 'built', True)
    name, data = package.pack(V, main, 1_700_000_000); ok(package.pack(*package.files(T / 'built', True), 1_700_000_000) == (name, data), 'the same files make the same package, byte by byte'); given = T / name; given.write_bytes(data)
    with tarfile.open(given) as t: ok(all((m.uid, m.gid, m.uname, m.gname, m.mtime, m.mode) == (0, 0, '', '', 1_700_000_000, 0o755 if m.isdir() or m.name.endswith(('/codi', '/install')) else 0o644) for m in t), 'the package does not say who made it, and when')
    # The order of files must not depend on chance, which differs from one Python to the next.
    all_ = {subprocess.run([sys.executable, str(ROOT / 'release/package.py'), str(T / 'built'), str(T / 'out'), '--trial'], capture_output=True, text=True, env={**os.environ, 'PYTHONHASHSEED': str(i)}).stdout for i in range(4)}; ok(len(all_) == 1 and name in next(iter(all_)), 'four other runs of Python make the same package', all_)
    git = package.git
    for what, status, text in (('one kind of processor', '', 'both processors are needed'), ('changes that are not committed', ' M src/main.rs', 'not committed')):
        package.git = lambda *a: status if a[0] == 'status' else git(*a)
        try: package.files(T / 'built', False); why = 'made'
        except SystemExit as e: why = str(e)
        ok(text in why, f'no package for others from {what}', why)
    package.git = git

major, minor, patch = map(int, V.split('.'))
def other(v, change=None):
    """The package under another number, with another change if there is one."""
    assert len(v) == len(V); out = dict(main); old = out[BIN][1]; new = old.replace(V.encode(), v.encode()); assert new != old
    out[BIN] = (True, new); out['TRACE.json'] = (False, main['TRACE.json'][1].replace(V.encode(), v.encode()))
    if change: change(out)
    f, data = package.pack(v, out, 1_700_000_000); p = T / 'packages' / f'{len(list((T / "packages").iterdir()))}' / f; p.parent.mkdir(); p.write_bytes(data); return p
(T / 'packages').mkdir()
def near(d): return f'{major}.{minor}.{patch + d}'
def unpack(p):
    to = Path(tempfile.mkdtemp(dir=T)); subprocess.run(['tar', '-xzf', str(p), '-C', str(to)], check=True); return next(to.iterdir())

# The first time.
pack = unpack(given); r = run(pack / 'install', env={'PATH': os.environ['PATH']})
ok(r.returncode == 0 and f'installed Codi {V} as {CODI}' in r.stdout and 'export PATH=' in r.stdout, 'installs, and says how the shell finds it', said(r)); shutil.rmtree(pack)
ok(now() == [V] and os.readlink(CODI).startswith('../share/codi/'), 'it runs without the package that it came from'); first = state()
program = T / 'hello.codi'; program.write_text('use std.json\n\nfn main() uses io {\n    print("hello")\n}\n')
if shutil.which('cc'): r = run('codi', 'run', program); ok(r.stdout == 'hello\n', 'the installed compiler builds and runs a program', said(r))
one = [p for p in SHARE.iterdir() if p.is_dir()]; ok(len(one) == 1 and sorted(p.name for p in one[0].iterdir()) == ['LICENSE', 'NOTICES.txt', 'README.txt', 'SHA256SUMS', 'TRACE.json', 'codi'], 'what is installed: the compiler, its notices and its record', one)
r = run(unpack(given) / 'install'); ok(r.returncode == 0 and 'installed already' in r.stdout and state() == first, 'a second time changes nothing', said(r))
r = run('codi', 'self', 'status'); ok(r.returncode == 0 and re.search(rf'^\* {re.escape(V)}-[0-9a-f]{{8}}  all files in order, from revision [0-9a-f]{{12}}$', r.stdout, re.M), 'status', said(r))
refused('back, when there is nothing before', run('codi', 'self', 'back'), 'no version before', first)

# Forward, back, and another one.
r = run('codi', 'self', 'update', other(near(1))); ok(r.returncode == 0 and f'updated Codi from {V} to {near(1)}' in r.stdout and 'SHA-256 of the package: ' in r.stdout and now() == [near(1)], 'updates', said(r))
r = run('codi', 'self', 'back'); ok(r.returncode == 0 and now() == [V], 'goes back', said(r)); r = run('codi', 'self', 'use', near(1)); ok(r.returncode == 0 and now() == [near(1)], 'and forward again', said(r))
r = run('codi', 'self', 'update', other(near(2))); ok(r.returncode == 0 and now() == [near(2)] and f'removed {V}-' in r.stdout, 'a third version makes room by removing the oldest', said(r))
ok(sorted(p.name.split('-')[0] for p in SHARE.iterdir() if p.is_dir()) == [near(1), near(2)], 'two versions stay', list(SHARE.iterdir())); r = run('codi', 'self', 'back'); ok(now() == [near(1)], 'and the one before is one of them', said(r)); run('codi', 'self', 'use', near(2)); here = state()
refused('a version that is not here', run('codi', 'self', 'use', '9.9.9'), 'is not here', here)

# What must not come in.
refused('an older version', run('codi', 'self', 'update', given), 'newer than', here)
def flip(out): b = bytearray(out[BIN][1]); b[len(b) // 2] ^= 1; out[BIN] = (True, bytes(b))
def wrong(p, how):
    """The same package with something else in it than its list says, or something that does not belong there."""
    raw = subprocess.run(['gzip', '-dc', str(p)], capture_output=True, check=True).stdout; out = io.BytesIO()
    with tarfile.open(fileobj=io.BytesIO(raw)) as a, tarfile.open(fileobj=out, mode='w', format=tarfile.USTAR_FORMAT) as b: how(a, b)
    q = p.with_name('w-' + p.name); q.write_bytes(subprocess.run(['gzip', '-n1'], input=out.getvalue(), capture_output=True, check=True).stdout); return q
def copy(a, b, but=None):
    for m in a:
        data = a.extractfile(m).read() if m.isfile() else None
        if but: m, data = but(m, data)
        if m: m.size = len(data or b''); b.addfile(m, io.BytesIO(data) if data is not None else None)
def damage(name):
    def but(m, data):
        if m.name.endswith('/' + name): data = bytearray(data); data[len(data) // 2] ^= 1; data = bytes(data)
        return m, data
    return lambda a, b: copy(a, b, but)
def extra(name, kind=tarfile.REGTYPE, link=''):
    def how(a, b): copy(a, b); i = tarfile.TarInfo(name); i.type = kind; i.linkname = link; i.size = 4 if kind == tarfile.REGTYPE else 0; b.addfile(i, io.BytesIO(b'evil'))
    return how
third = other(near(3)); topname = f'codi-{near(3)}-linux'
for name in (BIN, 'TRACE.json', 'NOTICES.txt', 'SHA256SUMS'): refused(f'a changed {name}', run('codi', 'self', 'update', wrong(third, damage(name))), 'damaged', here)
mark = T / 'ran'; evil = f'#!/bin/sh\ntouch {mark}\nexit 1\n'.encode()
refused('another program in place of the compiler', run('codi', 'self', 'update', wrong(third, lambda a, b: copy(a, b, lambda m, d: (m, evil if m.name.endswith('/' + BIN) else d)))), 'damaged', here); ok(not mark.exists(), 'and it was never started')
refused('a missing file', run('codi', 'self', 'update', wrong(third, lambda a, b: copy(a, b, lambda m, d: (None if m.name.endswith('LICENSE') else m, d)))), 'damaged', here)
for name, kind, link in ((f'{topname}/../../../../bin/evil', tarfile.REGTYPE, ''), ('/tmp/codi-evil', tarfile.REGTYPE, ''), ('evil', tarfile.REGTYPE, ''), (f'{topname}/two\nlines', tarfile.REGTYPE, ''), (f'{topname}/link', tarfile.SYMTYPE, '/etc'), (f'{topname}/hard', tarfile.LNKTYPE, f'{topname}/{BIN}'), (f'{topname}/pipe', tarfile.FIFOTYPE, '')):
    refused(f'a package with {name} in it', run('codi', 'self', 'update', wrong(third, extra(name, kind, link))), 'does not belong', here)
for what, data in (('half a package', third.read_bytes()[:2_000_000]), ('no package at all', b'hello'), ('an empty file', b'')): p = T / 'odd.tar.gz'; p.write_bytes(data); refused(what, run('codi', 'self', 'update', p), 'package', here)
refused('a package of something else', run('codi', 'self', 'update', wrong(third, lambda a, b: copy(a, b, lambda m, d: (setattr(m, 'name', m.name.replace('codi-', 'other-', 1)), (m, d))[1]))), 'not a package of Codi', here)
def broken(out): out[BIN] = (True, b'#!/bin/sh\nexit 1\n')
def unfit(out): a, b = b'pub struct Field { pub name: Text', b'pub struct Field { pub name: Tezt'; assert out[BIN][1].count(a) == 1; out[BIN] = (True, out[BIN][1].replace(a, b))
refused('a file that is not there', run('codi', 'self', 'update', T / 'nowhere.tar.gz'), "can't read", here); refused('a new version that does not run', run('codi', 'self', 'update', other(near(3), broken)), 'nothing was changed', here)
refused('a new version that runs, but can not read a program', run('codi', 'self', 'update', other(near(3), unfit)), 'does not work on this computer', here)
half = unpack(third); shell = half / BIN; real = shell.with_name('real'); shell.rename(real); shell.write_text(f'#!/bin/sh\n[ "$1" = check ] && exit 1\nexec {real} "$@"\n'); shell.chmod(0o755)
gone = other(near(3), lambda out: out.pop(BIN)); refused('a package without this processor', run('codi', 'self', 'update', gone), 'no Codi for this kind', here)
r = run(half / 'install'); refused('a changed package that is unpacked by hand', r, 'not come from a package' if 'not come from' in r.stderr else 'damaged', here)
for a, text in ((['back', 'x'], 'not a command'), (['--what'], 'does not know'), (['update'], 'needs the package'), (['install'], 'does not come from a package'), (['status', '--to'], 'needs a folder'), (['status', '--to', str(T / 'none')], 'not installed'), (['back', '--to', str(T / 'none')], 'not installed'), (['remove', '--to', str(T / 'none')], 'not installed')): refused('codi self ' + ' '.join(a), run('codi', 'self', *a), text, here)
ok(not (T / 'none').exists(), 'asking about a folder does not make one')

# Two at once: one of them waits its turn, and says so.
import fcntl
with open(SHARE / 'lock', 'w') as f:
    fcntl.flock(f, fcntl.LOCK_EX); refused('while another one is at work', run('codi', 'self', 'back'), 'at work', here); refused('an update while another one is at work', run('codi', 'self', 'update', third), 'at work', here)

# Stopped at any moment: the version before still runs, and the next try works.
lives = moved = 0; limit = 0.6; seen = []
for i in range(40):
    for v in SHARE.iterdir():
        if v.name.startswith(near(3)): run('codi', 'self', 'use', near(2)); shutil.rmtree(v, ignore_errors=True)
    p = subprocess.Popen(['codi', 'self', 'update', str(third)], env=ENV, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True); time.sleep(R.random() * limit); early = p.poll() is None
    try: os.killpg(p.pid, signal.SIGKILL)
    except ProcessLookupError: pass
    p.wait(); time.sleep(.02); v = now(); lives += v in ([near(2)], [near(3)]); moved += v == [near(3)]; seen.append((early, v)); r = run('codi', 'self', 'status'); ok(r.returncode == 0, 'after it was stopped, all files are in order', said(r))
ok(lives == 40, 'stopped 40 times in the middle of an update, and Codi always ran', seen); ok(0 < sum(e for e, _ in seen), 'some were really stopped in the middle', seen)
r = run('codi', 'self', 'update', third); ok(now() == [near(3)] and not [p for p in SHARE.iterdir() if p.name.startswith('.new-')], 'the next update works, and cleans up what was left', (said(r), list(SHARE.iterdir())))

# Damage on the disk, and a repair.
at = Path(os.path.realpath(CODI)).parent; (at / 'NOTICES.txt').write_text('x'); r = run('codi', 'self', 'status'); ok(r.returncode != 0 and 'DAMAGED: NOTICES.txt' in r.stderr, 'status finds a changed file', said(r))
r = run('codi', 'self', 'update', third); ok(r.returncode == 0 and 'repaired' in r.stdout and run('codi', 'self', 'status').returncode == 0, 'the same package repairs it', said(r)); r = run('codi', 'self', 'back'); ok(r.returncode == 0 and now() == [near(2)], 'the way back is still there after a repair', said(r)); run('codi', 'self', 'use', near(3))
old = next(p for p in SHARE.iterdir() if p.name.startswith(near(2))); (old / 'codi').chmod(0o755); (old / 'codi').write_bytes(b'x'); here = state(); refused('going back to a damaged version', run('codi', 'self', 'back'), 'damaged', here)
(at / 'SHA256SUMS').write_text('x'); r = run(unpack(third) / 'install'); ok(r.returncode == 0 and run(CODI, '--version').returncode == 0, 'a damaged list of files is repaired from a package', said(r))
r = run('codi', 'self', 'update', given, '--older'); ok(r.returncode == 0 and now() == [V], 'an older version comes when it is asked for', said(r))

# Another place, with a space and an umlaut in it, and a command that finds its own place.
far = T / 'an öther place'; r = run(unpack(given) / 'install', '--to', far); ok(r.returncode == 0 and run(far / 'bin/codi', '--version').stdout.split()[1] == V, 'another folder', said(r))
r = run(far / 'bin/codi', 'self', 'update', third); ok(r.returncode == 0 and run(far / 'bin/codi', '--version').stdout.split()[1] == near(3) and now() == [V], 'an installed Codi updates itself, and not another one', said(r))
(far / 'share/codi/mine.txt').write_text('mine'); r = run(far / 'bin/codi', 'self', 'remove'); ok(r.returncode == 0 and 'left alone' in r.stdout and [str(p.relative_to(far)) for p in far.rglob('*') if p.is_file() or p.is_symlink()] == ['share/codi/mine.txt'], 'removing leaves what is not from Codi', said(r))

# Somebody else's codi stays.
for what, make in (('a program', lambda p: p.write_text('mine')), ('a link', lambda p: p.symlink_to('/bin/true')), ('a folder', lambda p: p.mkdir())):
    q = Path(tempfile.mkdtemp(dir=T)); (q / 'bin').mkdir(); make(q / 'bin/codi'); r = run(unpack(given) / 'install', '--to', q); ok(r.returncode != 0 and 'move it away first' in r.stderr and not list((q / 'share').rglob('codi/*/*')) and (os.path.lexists(q / 'bin/codi')), f'{what} called codi that is not ours stays', said(r))
r = run('codi', 'self', 'remove'); ok(r.returncode == 0 and not os.path.lexists(CODI) and not SHARE.exists() and (LOCAL / 'bin').is_dir(), 'removes itself, and leaves the folders of others', (said(r), list(LOCAL.rglob('*'))))

if os.geteuid() == 0 or not (T / 'home').exists(): print('skip  a folder without permission: only a person who is not root can try this')
else: q = T / 'closed'; q.mkdir(); q.chmod(0o555); r = run(unpack(given) / 'install', '--to', q); ok(r.returncode != 0 and "can't make" in r.stderr, 'a folder without permission', said(r)); q.chmod(0o755)
subprocess.run(['chmod', '-R', 'u+w', str(T)]); shutil.rmtree(T)
print(f'installing, updating, going back and removing: {n} checks, {bad} wrong'); sys.exit(bad > 0)
