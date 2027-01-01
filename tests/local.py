#!/usr/bin/env python3
"""Connections between programs on this computer: with programs that are not in Codi, after crashes, in the way of others, and with several real users. Usage: tests/local.py [conversations] [seed]"""
import contextlib, os, random, re, shutil, signal, socket, stat, struct, subprocess, sys, tempfile, threading, time
from pathlib import Path
import net
from net import CODI, ROOT, ok, until

def run(*a, **k): return net.run(*a, text=True, **k)
class Service:
    """A running `service.codi`, or what it said when it did not start."""
    def __init__(self, program, path, at_once=16, limit=20000, users='', **how):
        self.p = subprocess.Popen([str(program), str(path), str(at_once), str(limit), users], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, **how); self.path = str(path); self.said = []; self.up = self.p.stdout.readline() == 'ready\n'
        if self.up: threading.Thread(target=lambda: self.said.extend(l.rstrip('\n') for l in self.p.stdout), daemon=True).start(); self.why = ''
        else: self.why = self.p.communicate(timeout=20)[1].split('\n')[0]  # A sanitizer may add something.
    def ask(self, what, path=None): return knock(path or self.path, what)
    def end(self, sig=signal.SIGTERM): self.p.send_signal(sig); self.p.wait(20); return self.p.returncode, self.p.stderr.read()
def knock(path, what, timeout=20):
    with socket.socket(socket.AF_UNIX) as s:
        s.settimeout(timeout)
        try: s.connect(str(path)); s.sendall(what); s.shutdown(socket.SHUT_WR); out = b''
        except OSError as e: return e.strerror
        try:
            while b := s.recv(65536): out += b
        except OSError as e: return e.strerror
        return out.decode()
class Caller:
    """A running `client.codi`."""
    def __init__(self, program, **how): self.p = subprocess.Popen([str(program)], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, **how)
    def ask(self, path, what='who', users='', limit=5000): self.p.stdin.write(f'{limit} {users} {what} {path}\n'); self.p.stdin.flush(); return self.p.stdout.readline().rstrip('\n')
    def end(self): return self.p.communicate(timeout=20)[1], self.p.returncode
@contextlib.contextmanager
def other(path, backlog=5, kind=socket.SOCK_STREAM):
    """A program that is not in Codi, and that has this place."""
    with socket.socket(socket.AF_UNIX, kind) as s:
        s.bind(str(path))
        if kind == socket.SOCK_STREAM: s.listen(backlog)
        yield s
mode = lambda p: stat.S_IMODE(os.lstat(p).st_mode); me = os.getuid(); BUSY = 'another program is serving there'; OTHER = 'there is something else already'

def alone(t, service, client, AMOUNT, R):
    p = t / 'a.sock'; s = Service(service, p, at_once=8); c = Caller(client); wrong = []
    ok(s.up and mode(p) == 0o600 and stat.S_ISSOCK(os.lstat(p).st_mode), 'the file is for one user only', s.why)
    def talk(seed):
        r = random.Random(seed)
        with socket.socket(socket.AF_UNIX) as x:
            x.settimeout(60); x.connect(str(p))
            for _ in range(r.randrange(1, 6)):
                b = r.randbytes(r.choice([1, 100, 70000, 300000])); w = threading.Thread(target=lambda: x.sendall(b'back %d\n' % len(b) + b)); w.start(); got = b''
                while len(got) < len(b) and (d := x.recv(65536)): got += d
                w.join(); wrong.extend([seed] if got != b else [])
    seeds = [R.randrange(1 << 30) for _ in range(AMOUNT)]; hands = [threading.Thread(target=lambda i=i: [talk(x) for x in seeds[i::40]]) for i in range(40)]
    s.ask(b'who\n'); time.sleep(.2); files = len(os.listdir(f'/proc/{s.p.pid}/fd')); [h.start() for h in hands]; [h.join() for h in hands]
    ok(not wrong, f'{AMOUNT} conversations, 40 at once with 8 places', wrong[:5])
    ok(until(lambda: len(os.listdir(f'/proc/{s.p.pid}/fd')) <= files), 'no connection stays open'); ok(s.ask(b'who\n') == f'{me} []\n' and c.ask(p) == f'{me} []/', 'both kinds of callers are known', c.ask(p))
    lost = []
    for n in (1, 50): x = Service(service, t / 'crash.sock'); [x.ask(b'crash\n') for _ in range(n)]; lost.append(re.findall(r'^memory: ([^,]*)', x.end()[1], re.M))
    ok(lost[0] and lost[0] == lost[1], 'fifty crashes in connections cost no more memory than one', lost)
    m = Service(service, t / 'm.sock'); ok(m.ask(b'fail\n') == m.ask(b'crash\n') == '' and until(lambda: len(m.said) == 2) and sorted(m.said) == ['trouble: asked to fail', 'trouble: stopped at tests/local/service.codi, line 14: division by zero'], 'a mistake ends only its own connection', m.said); m.end()

    inode = os.lstat(p).st_ino; again = [Service(service, p) for _ in range(3)]; ok(all(a.why.endswith(f"can't listen on {p}: {BUSY}") for a in again) and os.lstat(p).st_ino == inode and s.ask(b'who\n') == f'{me} []\n', 'a second one does not push the first one aside', again[0].why)
    code, err = s.end(); ok(code == 0 and 'all released' in err and not p.exists() and mode(f'{p}.lock') == 0o600, 'asked to stop, it takes its file along and releases all memory', err)
    # A crash leaves the file behind.
    s = Service(service, p); s.end(signal.SIGKILL); ok(p.exists() and c.ask(p) == f"error: can't reach {p}: Connection refused", 'after a crash, nobody answers')
    for _ in range(5):
        all_ = []; hands = [threading.Thread(target=lambda: all_.append(Service(service, p))) for _ in range(20)]; [h.start() for h in hands]; [h.join() for h in hands]; up = [a for a in all_ if a.up]
        if not ok(len(up) == 1 and all(a.why.endswith(BUSY) for a in all_ if not a.up) and c.ask(p) == f'{me} []/', 'of 20 that start at once after a crash, exactly one serves', [a.why for a in all_]): break
        up[0].end(signal.SIGKILL)
    for users, before, want in (('', 0, 0o600), ('', 0o777, 0o600), ('4711', 0, 0o666), ('4711', 0o777, 0o666)):
        s = Service(service, p, users=users, preexec_fn=lambda: os.umask(before)); ok(s.up and mode(p) == want, f'the rights of the file with {users or "nobody"} and {before:o}', s.why or oct(mode(p))); s.end()

    p.unlink(missing_ok=True)
    with other(p) as x: a = Service(service, p); ok(a.why.endswith(BUSY) and p.exists(), 'a program that is not in Codi is not pushed aside', a.why)
    os.unlink(p)
    with other(p, 0) as x:
        full = [socket.socket(socket.AF_UNIX) for _ in range(3)]
        for f in full: f.setblocking(False); f.connect_ex(str(p))
        a = Service(service, p); ok(a.why.endswith(BUSY), 'also when it has no time', a.why)
        start = time.monotonic(); got = c.ask(p, limit=400); ok(got.startswith('error: ') and .3 < time.monotonic() - start < 3, 'a caller waits for its turn, and not for longer than wanted', got)
        def let_in():
            time.sleep(.5)
            for _ in range(5):
                x.settimeout(5)
                try: y = x.accept()[0]
                except OSError: return
                y.settimeout(5)
                with y:
                    if y.recv(100): y.sendall(b'at last'); return
        for f in full: f.close()
        h = threading.Thread(target=let_in); h.start(); got = c.ask(p, 'hello'); h.join(); ok(got == 'at last', 'and gets it', got)
    os.unlink(p)
    def place(kind):
        if kind == 'a file': p.write_text('mine')
        elif kind == 'a folder': p.mkdir()
        elif kind == 'a link': (t / 'far').write_text('far'); p.symlink_to(t / 'far')
        elif kind == 'a link to nowhere': p.symlink_to(t / 'nowhere')
        elif kind == 'a pipe': os.mkfifo(p)
    for kind in ('a file', 'a folder', 'a link', 'a link to nowhere', 'a pipe'):
        place(kind); before = os.lstat(p); a = Service(service, p); now = os.lstat(p); ok(not a.up and a.why.endswith(OTHER) and (before.st_ino, before.st_mode, before.st_size) == (now.st_ino, now.st_mode, now.st_size) and not (t / 'nowhere').exists(), f'{kind} at that place stays', a.why); p.rmdir() if kind == 'a folder' else p.unlink()
    with other(p, kind=socket.SOCK_DGRAM): a = Service(service, p); ok(a.why.endswith(OTHER), 'another kind of socket stays', a.why)
    p.unlink(); lock = Path(f'{p}.lock'); lock.unlink(); lock.symlink_to(t / 'nowhere'); a = Service(service, p); ok(not a.up and not (t / 'nowhere').exists(), 'the lock file can not be a link', a.why); lock.unlink()

    for rights, good in ((0o700, True), (0o755, True), (0o770, False), (0o757, False), (0o1777, True)):
        f = t / f'f{rights:o}'; f.mkdir(); f.chmod(rights); a = Service(service, f / 's'); ok(a.up == good and (good or a.why.endswith('other users can change the folder that it is in')) and (good or not list(f.iterdir())), f'a folder with the rights {rights:o}', a.why); a.up and a.end()
    long = str(t / 'x') + 'x' * (106 - len(str(t / 'x'))); a = Service(service, long + 'x'); ok(a.up, 'a path of 107 bytes', a.why); ok(c.ask(long + 'x') == f'{me} []/', 'is found'); a.end()
    a = Service(service, long + 'xx'); ok(a.why.endswith('the system allows only 107 bytes for this path') and c.ask(long + 'xx').endswith('only 107 bytes for this path'), 'one of 108 is refused', a.why)
    ok(c.ask('').endswith('this is not a path') and c.ask('\\0x').endswith('this is not a path') and c.ask(f'{p}\\0x').endswith('this is not a path'), 'a path without anything, or with a zero byte', c.ask('\\0x'))
    a = Service(service, t / 'no/s'); ok(a.why.endswith('No such file or directory'), 'a folder that is not there', a.why)
    a = Service(service, 'here.sock', cwd=t); ok(a.up and (t / 'here.sock').exists(), 'a path without a folder', a.why); a.end()
    err, code = c.end(); ok(code == 0 and 'all released' in err, 'the caller releases all memory', err)

def several(t, service, client):
    """As root: with users that are not each other. 1001 serves or calls, 1002 is a stranger."""
    t.chmod(0o755); as_ = lambda n: {'user': n, 'group': n, 'extra_groups': []}; call = {n: Caller(client, **as_(n)) for n in (0, 1001, 1002, 1003, 65534)}
    def folder(name, owner, rights=0o755): f = t / name; f.mkdir(); os.chown(f, owner, owner); f.chmod(rights); return f
    f = folder('one', 1001); p = f / 's'; s = Service(service, p, **as_(1001))
    ok(s.up and call[1001].ask(p) == '1001 []/' and call[0].ask(p, users='1001') == '0 []/' and call[1002].ask(p, users='1001') == f"error: can't reach {p}: Permission denied", 'without more, only the same user and root get in', (s.why, call[1002].ask(p, users='1001')))
    ok(call[0].ask(p) == f"error: can't trust {p}: user 1001 is not let in", 'root does not trust just anybody', call[0].ask(p))
    p.chmod(0o666); s.said.clear(); got = call[1002].ask(p, users='1001'); ok(got in ('', 'error: the connection broke: Connection reset by peer', 'error: the connection broke: Broken pipe') and until(lambda: s.said == ['trouble: user 1002 is not let in']), 'also if the file would let others in, the system says who they are', (got, s.said)); s.end()
    s = Service(service, p, users='1002', **as_(1001)); ok(s.up and mode(p) == 0o666, 'with another user', s.why); ok(call[1002].ask(p, users='1001') == '1002 []/' and call[1001].ask(p) == '1001 []/' and call[0].ask(p, users='1001') == '0 []/', 'that one gets in too')
    s.said.clear(); got = call[1003].ask(p, users='1001'); ok('1003' not in got and until(lambda: s.said == ['trouble: user 1003 is not let in']), 'and nobody else', (got, s.said))
    s.said.clear(); got = call[65534].ask(p, users='1001'); ok('65534' not in got and until(lambda: s.said == ['trouble: the system does not say which user the other program belongs to']), 'also not somebody whom the system can not name', (got, s.said))
    ok(call[1002].ask(p) == f"error: can't trust {p}: user 1001 is not let in", 'the caller also says whom it trusts', call[1002].ask(p)); s.end()
    f = folder('helper', 0); p = f / 's'; s = Service(service, p, users='1001'); ok(s.up and call[1001].ask(p) == '1001 []/' and '1002' not in call[1002].ask(p) and call[0].ask(p) == '0 []/', 'a helper of root for one user', s.why); s.end()

    # Somebody was faster, in a folder where everybody may put something.
    f = folder('all', 0, 0o1777); p = f / 's'; fake = subprocess.Popen([sys.executable, '-c', f"import socket,os,sys; s=socket.socket(socket.AF_UNIX); s.bind({str(p)!r}); os.chmod({str(p)!r},0o666); s.listen(); print('up',flush=True); c=s.accept()[0]; print(len(c.recv(99)),flush=True); sys.stdin.read()"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, **as_(1002)); fake.stdout.readline()
    a = Service(service, p, **as_(1001)); ok(not a.up and p.exists(), 'who takes the place first is not pushed aside', a.why); ok(call[1001].ask(p, 'secret') == f"error: can't trust {p}: user 1002 is not let in" and fake.stdout.readline() == '0\n', 'but it is not trusted, and hears nothing'); fake.kill(); fake.wait(); os.unlink(p)
    lock = Path(f'{p}.lock'); lock.unlink(missing_ok=True); lock.write_text(''); os.chown(lock, 1002, 1002); lock.chmod(0o666); a = Service(service, p, **as_(1001)); ok(not a.up and not p.exists(), 'a lock file of somebody else', a.why); a = Service(service, p); ok(not a.up and not p.exists(), 'also for root', a.why)
    for owner, rights in ((1002, 0o755), (1002, 0o1777), (0, 0o777)): f = folder(f'x{owner}{rights}', owner, rights); a = [Service(service, f / 's', **h) for h in (as_(1001), {})]; ok(all(x.why.endswith('other users can change the folder that it is in') for x in a), f'a folder of user {owner} with the rights {rights:o}', [x.why for x in a])
    # Root must never change the rights of something else because of a name.
    ok(all(c.end()[1] == 0 for c in call.values()), 'all callers end well')

HOST = [x for a in ('/usr:/usr', '/usr/lib:/lib', '/usr/lib64:/lib64', '/usr/bin:/bin') if Path(a.split(':')[0]).exists() for x in ('-v', a + ':ro')]
def root(t):
    """How to become root of something that does not matter."""
    if not os.getuid(): return []
    if subprocess.run(['sudo', '-n', 'true'], capture_output=True).returncode == 0: return ['sudo', '-n']
    image = os.environ.get('CODI_ANY_IMAGE')
    if image: return ['docker', 'run', '--rm', '--network', 'none', *HOST, '-v', f'{t}:{t}:ro', '-v', f'{ROOT}:{ROOT}:ro', '--entrypoint', '/usr/bin/env', image]

if __name__ == '__main__':
    if sys.argv[1:2] == ['several']:
        with tempfile.TemporaryDirectory() as t: several(Path(t), *sys.argv[2:4])
        print(f'several users: {net.done} checks, {net.bad} failed'); sys.exit(1 if net.bad else 0)
    AMOUNT = int(sys.argv[1]) if len(sys.argv) > 1 else 400; SEED = int(sys.argv[2]) if len(sys.argv) > 2 else random.randrange(1 << 32)
    with tempfile.TemporaryDirectory() as t:
        t = Path(t); programs = [t / 'service', t / 'client']
        for p in programs: r = run(CODI, 'build', f'tests/local/{p.name}.codi', '-o', p, '--check-memory'); ok(r.returncode == 0, 'builds', r.stderr) or sys.exit(1)
        (t / 'w').mkdir(); alone(t / 'w', *programs, AMOUNT, random.Random(SEED))
        how = root(t); [p.chmod(0o755) for p in (t, *programs)]
        if how is None: print('skip  several users: this needs root, or an image for Docker in CODI_ANY_IMAGE'); net.bad += bool(os.environ.get('CI'))
        else: r = subprocess.run([*how, sys.executable if how[:1] != ['docker'] else '/usr/bin/python3', '-B', ROOT / 'tests/local.py', 'several', *programs], capture_output=True, text=True); print(r.stdout, end=''); ok(r.returncode == 0 and ' 0 failed' in r.stdout, 'the part with several users', r.stderr[-1500:])
        r = run(CODI, 'permissions', 'tests/local/service.codi'); ok('local.listen' in r.stdout and re.search(r'^It cannot use: .*net\.connect, net\.listen, local\.connect, .*system\.network$', r.stdout, re.M), 'a service like this has no access to the network', r.stdout)
        for i, text in enumerate(re.findall(r'```codi\n(.*?)```', (ROOT / 'docs/NETWORKING.md').read_text().split('## Programs on the same computer')[1].split('\n## ')[0], re.S)): (t / 'page.codi').write_text(text); r = run(CODI, 'check', t / 'page.codi'); ok(r.returncode == 0 and 'warning' not in r.stderr + r.stdout, f'example {i + 1} of docs/NETWORKING.md', r.stderr + r.stdout)
        (t / 'web.codi').write_text('use std.net\nfn main() uses io, local.connect { net.connect_local(net.local("/tmp/x"), fn(c) -> ! {}) catch why { print(why) } }\n'); r = run(CODI, 'build', t / 'web.codi', '--target', 'web', '-o', t / 'web.wasm', env={'CODI_CC': 'clang', 'CODI_CFLAGS': ''})
        if 'wasm-ld' in r.stderr or not shutil.which('node'): print('skip  a web page: no linker for the web, or no node, here')
        else: r = run('node', t / 'web.mjs'); ok(r.stdout == 'connections are not available on the web target\n', 'a web page is told that it can do none of this', r.stdout + r.stderr)
    print(f'on this computer: {net.done} checks, seed {SEED}, {net.bad} failed'); sys.exit(1 if net.bad else 0)
