#!/usr/bin/env python3
"""The promises of docs/SECURITY.md: every test that it names is there, and the attacks below fail. Usage: tests/security.py"""
import os, platform, re, shutil, signal, socket, stat, subprocess, sys, tempfile, time
from pathlib import Path
import net
from net import CODI, ROOT, ok, run, until

HOME = {**os.environ, 'HOME': os.environ.get('HOME', '/')}
def codi(*a, **k): return subprocess.run([str(x) for x in (CODI, *a)], capture_output=True, text=True, timeout=300, **k)
def numbers(r): return sorted(set(re.findall(r'^error (C\d+):', r.stderr, re.M)))

# What has to be refused, and with which message.
PERMISSIONS = [
    ('a file that is read in silence', 'fn main() { let t = read_file("x") catch "" }', 'C601'),
    ('a value that holds a function', 'struct Box { work: fn() }\nfn make() -> Box = Box { work: fn() { print("x") } }\nfn main() { make().work() }', 'C601'),
    ('a function that is handed on', 'fn apply(f: fn(Text) -> Text!) -> Text! = f("x")\nfn main() -> ! uses io { print(try apply(fn(p) = read_file(p))) }', 'C601'),
    ('a list of functions', 'fn all() -> List[fn() -> Int] = [fn() = clock_ms()]\nfn main() uses io { print(all()[0]()) }', 'C601'),
    ('a function that is stored for later', 'use std.tasks\nfn main() -> ! uses io { try tasks.each([1], fn(x) -> ! { try write_file("x", "y") }) }', 'C601'),
    ('a constant', 'const X = read_file("x")\nfn main() uses io { print("x") }', 'C314'),
    ('what lies below the standard library', 'fn main() uses io { print(rt_env("HOME").len) }', 'C201'),
    ('a module that calls itself standard', 'use std.evil\nfn main() uses io { print(evil.go()) }', 'C801'),
]
SECRETS = [
    ('in a text', 'print("{s}")', 'C603'), ('as text', 'print(s)', 'C603'), ('in an error', 'let f = fn() -> ! { fail "no {s}" }', 'C603'), ('compared', 'print(s == secret("b"))', 'C603'), ('its length', 'print(s.len)', 'C202'),
    ('in order', 'print([s].sorted().len)', 'C702'), ('as a key', 'var m: Map[Secret[Text], Int] = Map.new()', 'C702'), ('looked for', 'print([s].contains(s))', 'C702'), ('in an option', 'print("{Option.Some(s)}")', 'C304'), ('in JSON', 'print(json.write(json.Json.Text(s), 0))', 'C301'), ('opened', 'print(expose(s))', 'C601'),
]

ZERO = r'''use std.files
fn summed(p: Text) -> Text uses fs.read {
    let d = files.sha256(p, 100) catch _ { return "refused" }
    return "read"
}
fn read(p: Text) -> Text uses fs.read = (files.read(p, 100) catch _ { return "refused" }).data
fn main() -> ! uses io, fs, env {
    try write_file("secret.txt", "TOP SECRET")
    try files.make_folder("inner")
    let bad = "secret.txt\0.jpg"
    print("{bad.ends_with(".jpg")} {read_file(bad) catch "refused"} {read(bad)} {summed(bad)} {files.exists(bad) catch false}")
    write_file(bad, "gone") catch _ { print("write refused") }
    files.replace(bad, "gone") catch _ { print("replace refused") }
    print("removed {files.remove(bad) catch true}")
    let b = files.make_folder("new\0er") catch _ { print("folder refused"); false }
    let l = files.list("inner\0x") catch _ { [] }
    print("{l.len} {env_var("HOME\0x").is_some()} {try read_file("secret.txt")}")
}
'''
WANT = 'true refused refused refused false\nwrite refused\nreplace refused\nremoved false\nfolder refused\n0 false TOP SECRET\n'
DEEP = '''struct Big { a: Int, b: Int, c: Int, d: Int, e: Int, f: Int }
struct Huge { a: Big, b: Big, c: Big, d: Big }
struct Vast { a: Huge, b: Huge, c: Huge, d: Huge, e: Huge, f: Huge, g: Huge, h: Huge, i: Huge, j: Huge, k: Huge, l: Huge, m: Huge, n: Huge, o: Huge, p: Huge, q: Huge, r: Huge, s: Huge, t: Huge, u: Huge, v: Huge, w: Huge, x: Huge }
fn big(n: Int) -> Big = Big { a: n, b: 2, c: 3, d: 4, e: 5, f: 6 }
fn huge(n: Int) -> Huge = Huge { a: big(n), b: big(n), c: big(n), d: big(n) }
fn deep(n: Int, x: Vast) -> Int = if n == 0 { x.a.a.a } else { 1 + deep(n - 1, Vast { a: x.b, b: huge(n), c: x.a, d: x.c, e: x.d, f: x.e, g: x.f, h: x.g, i: x.h, j: x.i, k: x.j, l: x.k, m: x.l, n: x.m, o: x.n, p: x.o, q: x.p, r: x.q, s: x.r, t: x.s, u: x.t, v: x.u, w: x.v, x: x.w }) }
fn main() uses io { let h = huge(1)
    print(deep(100000000, Vast { a: h, b: h, c: h, d: h, e: h, f: h, g: h, h: h, i: h, j: h, k: h, l: h, m: h, n: h, o: h, p: h, q: h, r: h, s: h, t: h, u: h, v: h, w: h, x: h })) }
'''
TINY = '''use std.http
use std.net
fn main() -> ! uses io, net.listen, clock {
    try net.listen(net.on(0), fn(l) -> ! {
        print("port {l.port}")
        var how = http.on(0)
        how.body = 3000000
        try http.serve_calls_at(l, how, fn(x) = x.answer(http.plain("{(try x.body(3000000)).len}")), fn(why) = print_error(why))
    })
}
'''

# None of these ever ends, and none does anything that can be seen. So nothing may come after them, whatever the C compiler thinks.
ENDLESS = {
    'a loop that changes a number': 'var i = n\n    while i != 0 { i = if i == 1 { 2 } else { 1 } }\n    return i',
    'a loop that does nothing': 'while n != 0 { }\n    return n',
    'a loop that goes round early': 'var i = n\n    while i > 0 {\n        if i > 5 { i = 1\n            continue }\n        i += 1\n    }\n    return i',
    'a loop in a loop': 'var i = n\n    while i < 9 { while i < 8 { i = (i + 1) % 7 } }\n    return i',
    'a loop whose number nobody needs': 'var i = n\n    while i != 0 { i = i % 5 + 1 }\n    return 7',
    'while true': 'while true { }',
    'a function that only calls itself': 'return spin(n % 3 + 1)',
}

def main():
    page = (ROOT / 'docs/SECURITY.md').read_text(); tables = page.split('## A second line of defense')[0]; me = Path(__file__).name
    rows = [l for l in tables.split('\n') if l.startswith('| ') and not l.startswith(('| What is ensured', '| ---'))]; ok(len(rows) >= 20, 'the page has its promises', len(rows))
    for l in rows:
        named = re.findall(r'\[([^\]]+)\]\(\.\./(tests/[^)]+)\) `([^`]+)`', l); lost = [(f, w) for n, f, w in named if Path(f).name != n or not (ROOT / f).exists() or w not in (ROOT / f).read_text()]
        ok(named and not lost, f'a test shows: {l[2:70]}...', lost or 'none is named')
    runs = (ROOT / 'tests/run.sh').read_text(); ok(all(f in runs or f.startswith('tests/fail/') for f in re.findall(r'\]\(\.\./(tests/[^)]+\.py)\)', tables)), 'and each of them is part of the suite')

    with tempfile.TemporaryDirectory() as d:
        t = Path(d); f = t / 'a.codi'
        for kind, all_, wrap in (('permissions', PERMISSIONS, '{}'), ('secrets', SECRETS, 'use std.json\nfn main() uses io {{\n    let s = secret("a")\n    {}\n}}\n')):
            (t / 'std').mkdir(exist_ok=True); (t / 'std/evil.codi').write_text('pub fn go() -> Int = rt_env("HOME").len\n')
            for name, code, want in all_: f.write_text(wrap.format(code) if '{}' != wrap else code + '\n'); r = codi('check', f); ok(want in numbers(r), f'{kind}: {name} is refused', r.stdout + r.stderr)
        # Characters that nobody sees, one of each kind, in a comment, a text and code.
        for c in '\0\x07\x08\x0b\x0c\x1b\x7f\x85\x9b\u2028\u2029\u202a\u202b\u202d\u202e\u2066\u2067\u2068\u2069':
            for name, code in (('comment', f'// a{c}b\nfn main() uses io {{ print("x") }}\n'), ('text', f'fn main() uses io {{ print("a{c}b") }}\n'), ('code', f'fn main() uses io {{ print({c}1) }}\n')):
                f.write_text(code); r = codi('check', f); ok(numbers(r) == ['C122'] and c not in r.stderr, f'hidden: U+{ord(c):04X} in a {name} is refused, and not shown', r.stderr)
        f.write_bytes(b'fn main() uses io {\r\n    // two\r\n    print("x")\r\n}\r\n'); r = codi('run', f); ok(r.stdout == 'x\n', 'lines may end as on Windows', r)
        f.write_bytes(b'fn main() uses io { // one\rprint("x")\n}\n'); ok(numbers(codi('check', f)) == ['C122'], 'hidden: a carriage return alone is refused')

        # Packages.
        (t / 'kit').mkdir(); (t / 'app').mkdir(); (t / 'kit/codi.package').write_text('package kit "1.0.0"\n'); (t / 'app/codi.package').write_text('package app "1.0.0"\nuse kit from "../kit"\n'); (t / 'app/main.codi').write_text('use kit\nfn main() uses io, fs, env { print(kit.name()) }\n')
        for name, code, want in (('reads a file', 'pub fn name() -> Text uses fs.read = read_file("/etc/hostname") catch ""', 'C804'), ('hands out a function that does', 'pub fn work() -> fn() -> Text = fn() = read_file("/etc/hostname") catch ""\npub fn name() -> Text = work()()', 'C601'), ('is content with little', 'pub fn name() -> Text = "kit"', '')):
            (t / 'kit/kit.codi').write_text(code + '\n'); codi('lock', t / 'app'); r = codi('check', t / 'app/main.codi'); ok(numbers(r) == ([want] if want else []), f'a package that {name}: {want or "is taken"}', r.stdout + r.stderr)
        (t / 'kit/kit.codi').write_text('pub fn name() -> Text = "kat"\n'); r = codi('check', t / 'app/main.codi'); ok(r.returncode == 1 and 'its code has changed' in r.stderr, 'a package that has changed is refused', r)

        # A path that ends too early.
        f.write_text(ZERO)
        for how in ([], ['--check-memory']):
            w = Path(tempfile.mkdtemp(dir=t)); r = codi('run', f, *how, cwd=w); ok(r.stdout == WANT and r.returncode == 0 and sorted(x.name for x in w.iterdir()) == ['inner', 'secret.txt'], f'a path with a zero byte opens nothing {how}', (r, list(w.iterdir())))

        # The name of a file ends up in the C code, for messages.
        odd = t / 'a";system("touch hacked");"\\.codi'; odd.write_text('fn main() uses io { let z = 0\n print(1 / z) }\n'); r = codi('run', odd, cwd=t); ok('division by zero' in r.stderr and r.returncode == 101 and not (t / 'hacked').exists(), 'the name of a file is no C code', r)

        # The folder of a build.
        tmp = t / 'tmp'; tmp.mkdir(); spy = t / 'spy'; seen = t / 'seen'; env = {**HOME, 'TMPDIR': str(tmp), 'CODI_CC': str(spy)}
        def gone(): return list(tmp.iterdir()) == []
        spy.write_text(f'#!/bin/sh\nfor d in {tmp}/*; do stat -c "%a %n" "$d" >> {seen}; done\nexec cc "$@"\n'); spy.chmod(0o755); f.write_text('fn main() uses io { print("hello") }\n')
        for _ in range(3): r = codi('run', f, env=env); ok(r.stdout == 'hello\n' and gone(), 'a build leaves nothing behind', (r, list(tmp.iterdir())))
        all_ = [l.split() for l in seen.read_text().splitlines()]; ok(len(all_) == 3 and all(m == '700' and re.search(r'/codi-\d+-[0-9a-f]{16}$', n) for m, n in all_) and len({n[-16:] for _, n in all_}) == 3, 'its folder is only for this user, and has a name that nobody can guess', all_)
        spy.write_text('#!/bin/sh\necho no >&2; exit 1\n'); r = codi('run', f, env=env); ok(r.returncode == 2 and gone(), 'also if the C compiler fails', r)
        r = codi('run', f, env={**env, 'CODI_CC': '/nowhere'}); ok(r.returncode == 2 and gone(), 'or is not there', r)
        r = codi('run', f, env={**env, 'TMPDIR': str(t / 'none')}); ok(r.returncode == 2 and "can't make a build folder" in r.stderr, 'without a place to build, it says so', r)
        f.write_text('use std.tasks\nfn main() -> ! uses io, clock { print("up")\n try tasks.sleep(60000) }\n'); p = subprocess.Popen([CODI, 'run', f], stdout=subprocess.PIPE, text=True, env={**env, 'CODI_CC': 'cc'}, start_new_session=True)
        ok(p.stdout.readline() == 'up\n' and until(gone, 5), 'nothing is left while the program runs'); os.killpg(p.pid, signal.SIGKILL); p.wait(); p.stdout.close()

        # What is built.
        f.write_text('use std.net\nfn main() -> ! uses io, net.connect { print(try net.connect(net.plain("127.0.0.1", 1), fn(c) = c.read())) }\n'); deep = t / 'deep.codi'; deep.write_text(DEEP); lib = t / 'part.codi'; lib.write_text('export fn twice(t: Text) -> Text = t + t\n')
        for cc in ('gcc', 'clang'):
            if not shutil.which(cc): print(f'skip  {cc}: not here'); continue
            env = {**HOME, 'CODI_CC': cc}; r = codi('build', f, '-o', t / 'p', env=env); r2 = codi('build', lib, '--library', '-o', t / cc, env=env); ok(r.returncode == r2.returncode == 0, f'{cc} builds', (r, r2))
            for what, x in (('a program', t / 'p'), ('a library', t / cc / 'libpart.so')):
                s = run('readelf', '-hldW', '--dyn-syms', x, text=True).stdout; stack = re.search(r'GNU_STACK.*', s)
                ok(re.search(r'Type:\s+DYN\b', s) and 'GNU_RELRO' in s and re.search(r'BIND_NOW|Flags:.*\bNOW', s) and stack and ' RWE ' not in stack[0], f'{what} from {cc} moves, and has no stack that can be run or tables that can be changed', s[:1500])
                if what == 'a program': ok('__stack_chk_fail' in s and '_chk@' in s.replace('__stack_chk_fail', ''), f'{what} from {cc} has a mark on its stack, and checked functions', s[-2500:])
            r = codi('build', deep, '-o', t / 'd', env=env); r = subprocess.run([t / 'd'], capture_output=True); code = run('objdump', '-d', '--no-show-raw-insn', t / 'd', text=True).stdout
            ok(r.returncode == -signal.SIGSEGV and not r.stdout, f'calls that go too deep end the program from {cc}', r)
            # ARM has a larger guard, and compilers only take care of steps that are larger than it.
            if platform.machine() == 'x86_64': ok(re.search(r'(orq?|movq?)\s+\$0x0,(0x[0-9a-f]+)?\(%rsp', code), f'and each page of the stack is touched ({cc})', code[:200])

        # As a program from each compiler, and in the browser. A program for the browser has less room for calls inside one another, and may say so.
        for what, body in ENDLESS.items():
            f.write_text('fn spin(n: Int) -> Int {\n    ' + body + '\n}\nfn main() uses io {\n    print("start")\n    print(spin(1))\n    print("never")\n}\n')
            for name, cc, flags in (('gcc', 'gcc', ''), ('gcc -O3', 'gcc', '-O3'), ('clang', 'clang', ''), ('clang -O1', 'clang', '-O1'), ('clang -O3', 'clang', '-O3'), ('web', 'clang', '')):
                if not shutil.which(cc): continue
                r = codi('build', f, '-o', t / ('e.wasm' if name == 'web' else 'e'), *(['--target', 'web'] if name == 'web' else []), env={**HOME, 'CODI_CC': cc, 'CODI_CFLAGS': flags}); q = subprocess.Popen(['node', t / 'e.mjs'] if name == 'web' else [t / 'e'], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
                try: out, err = q.communicate(timeout=1.5); got = (q.returncode, out, err)
                except subprocess.TimeoutExpired: q.kill(); out, err = q.communicate(); got = 'runs'
                deep = 'calls itself' in what and got != 'runs' and (q.returncode == -signal.SIGSEGV or b'too deep' in err)
                ok(r.returncode == 0 and (got == 'runs' or deep) and b'never' not in out, f'{what} keeps running ({name})', (r.stderr, got))

        # 2.4 MB, of which each byte comes alone. This took 6 seconds of work, and four times as much for twice the size.
        f.write_text(TINY); ok(codi('build', f, '-o', t / 's').returncode == 0, 'the server is built'); p = subprocess.Popen([t / 's'], stdout=subprocess.PIPE, text=True); port = int(p.stdout.readline().split()[1]); n = 1_000_000
        with socket.create_connection(('127.0.0.1', port), 60) as c:
            c.sendall(b'POST / HTTP/1.1\r\nHost: localhost\r\nConnection: close\r\nTransfer-Encoding: chunked\r\n\r\n' + b'1\r\nx\r\n' * n + b'0\r\n\r\n'); got = b''
            while x := c.recv(65536): got += x
        busy = sum(map(int, Path(f'/proc/{p.pid}/stat').read_text().rsplit(')', 1)[1].split()[11:13])) / os.sysconf('SC_CLK_TCK'); p.terminate(); p.wait(); p.stdout.close()
        ok(got.endswith(b'\r\n\r\n%d' % n), 'a body in tiny pieces arrives whole', got[-300:]); ok(busy < 8, 'tiny pieces do not keep the server busy', f'{busy} s')
    print(f'security: {net.done} checks, {net.bad} failed'); sys.exit(net.bad > 0)
if __name__ == '__main__': main()
