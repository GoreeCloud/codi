"""Shared values, time, files and `embed`, seen from outside. Usage: service.py [ROUNDS] [SEED]"""
import json, os, pathlib, random, resource, signal, subprocess, sys, tempfile, time
from datetime import datetime, timedelta, timezone
ROOT = pathlib.Path(__file__).resolve().parent.parent; CODI = ROOT / 'target/release/codi'; ROUNDS = int(sys.argv[1]) if len(sys.argv) > 1 else 100; SEED = int(sys.argv[2]) if len(sys.argv) > 2 else random.randrange(1 << 32); R = random.Random(SEED)
done = bad = 0
def ok(good, what, more=''):
    global done, bad
    done += 1
    if not good: bad += 1; print(f'FAIL  {what}\n{str(more)[:2500]}')
def run(*a, **k): return subprocess.run([str(x) for x in a], capture_output=True, text=True, timeout=300, **k)
with tempfile.TemporaryDirectory() as t:
    t = pathlib.Path(t)
    def build(name, code, *more, env={}):
        (t / f'{name}.codi').write_text(code); r = run(CODI, 'build', t / f'{name}.codi', '-o', t / name, *more, env={**os.environ, **env}); ok(r.returncode == 0, f'builds {name}', r.stderr + r.stdout); return t / name
    # Looking at a shared value without a copy, while it is replaced and while others crash. Everything is given back.
    for name, flags, more in (('as usual', '', ()), ('counting memory', '', ('--check-memory',)), ('address', '-fsanitize=address,undefined -fno-sanitize-recover=all -O1 -g', ()), ('thread', '-fsanitize=thread -O1 -g', ())):
        p = t / 'look'; r = run(CODI, 'build', ROOT / 'tests/service/look.codi', '-o', p, *more, env={**os.environ, **({'CODI_CC': 'gcc', 'CODI_CFLAGS': flags} if flags else {})}); r2 = subprocess.run([p], capture_output=True, text=True, timeout=300, env={**os.environ, 'ASAN_OPTIONS': 'detect_leaks=1'}) if not r.returncode else r
        ok(r2.returncode == 0 and r2.stdout == '0' + ' 3000' * 7 + '\n' and (r2.stderr.startswith('memory: all released') if more else not r2.stderr), f'looking at a shared value, {name}', r2.stdout[-500:] + r2.stderr[-1500:])
    for name, flags in (('address', '-fsanitize=address,undefined -fno-sanitize-recover=all -O1 -g'), ('thread', '-fsanitize=thread -O1 -g')):
        r = run(CODI, 'test', ROOT / 'tests/service/language.codi', env={**os.environ, 'CODI_CC': 'gcc', 'CODI_CFLAGS': flags, 'ASAN_OPTIONS': 'detect_leaks=0'}); ok(r.returncode == 0 and 'FAIL' not in r.stdout, f'the language tests under the {name} sanitizer', r.stdout[-1500:] + r.stderr[-1500:])
    # Times, compared with Python.
    p = build('times', 'use std.time\nfn main() -> ! uses io {\n    while true {\n        let l = match read_line() { Some(l) => l, None => return }\n        let t = time.parse(l) catch _ { print("no"); continue }\n        print("{t.ns} {t.text()}")\n    }\n}\n')
    start = datetime(1970, 1, 1, tzinfo=timezone.utc); asked, want = [], []
    for i in range(ROUNDS * 50):
        at = start + timedelta(seconds=R.randrange(-9 * 10 ** 9, 9 * 10 ** 9), microseconds=R.choice([0, R.randrange(10 ** 6)])); away = R.choice([0, R.randrange(-1439, 1440)]); there = at.astimezone(timezone(timedelta(minutes=away))); s = there.isoformat(); s = s.replace('+00:00', 'Z') if R.random() < .5 else s
        if R.random() < .3: k = R.randrange(len(s)); s = s[:k] + R.choice(['', '9', 'x', '-', ':']) + s[k + 1:]
        asked.append(s)
        try:
            if not (len(s) >= 20 and s[10] == 'T' and (s.endswith('Z') or s[-6] in '+-') and s.isascii()): raise ValueError
            d = datetime.fromisoformat(s); body = s[19:-1] if s.endswith('Z') else s[19:-6]; whole = s[:19]
            if not (whole[4] == whole[7] == '-' and whole[13] == whole[16] == ':') or body and not (body[0] == '.' and body[1:].isdigit()) or (not s.endswith('Z') and (s[-3] != ':' or int(s[-2:]) > 59 or int(s[-5:-3]) > 23)): raise ValueError
            n = (d - start) // timedelta(microseconds=1) * 1000
            if abs(n) > 9223372035 * 10 ** 9: raise ValueError
            part = f'{n % 10 ** 9:09}'.rstrip('0'); u = d.astimezone(timezone.utc); want.append(f'{n} {u.year:04}-{u:%m-%dT%H:%M:%S}{"." + part if part else ""}Z')
        except (ValueError, OverflowError): want.append('no')
    got = run(p, input='\n'.join(asked) + '\n').stdout.split('\n')[:-1]; wrong = [x for x in zip(asked, got, want) if x[1] != x[2]]; ok(len(got) == len(want) and not wrong, 'times are read and written as Python does it', wrong[:8]); ok(want.count('no') > ROUNDS, 'some of them make no sense', want.count('no'))
    # A file is replaced whole or not at all.
    p = build('put', 'use std.files\nfn main() -> ! uses io, env, fs {\n    let a = args()\n    for i in 0..try a[1].parse_int() {\n        try files.replace(a[0], [text(i)].map(fn(x) = x + "\\n").join("") + a[2].split("x").map(fn(y) = "{i} is written here again and again").join("\\n") + "\\nend")\n    }\n    print("done")\n}\n')
    d = t / 'place'; d.mkdir(); f = d / 'file'; big = 'x' * 20000
    ok(run(p, f, 1, big).stdout == 'done\n' and f.read_text().endswith('end') and f.stat().st_mode & 0o777 == 0o600, 'a file is written'); old = f.read_text()
    def small(): resource.setrlimit(resource.RLIMIT_FSIZE, (100000, 100000)); signal.signal(signal.SIGXFSZ, signal.SIG_IGN)
    r = run(p, f, 1, big, preexec_fn=small); ok(r.returncode == 1 and 'File too large' in r.stderr and f.read_text() == old and os.listdir(d) == ['file'], 'without room the old file stays', r.stderr)
    for i in range(ROUNDS):
        q = subprocess.Popen([p, f, '100000', big], stdout=subprocess.DEVNULL); time.sleep(R.random() * .02); q.kill(); q.wait(); s = f.read_text().split('\n'); ok(s[-1] == 'end' and len(s) == 20003 and all(x.startswith(s[0] + ' ') for x in s[1:-1]), f'killed {i}', s[:3]); left = [n for n in os.listdir(d) if n != 'file']; ok(len(left) <= 1 and all(n.startswith('.new-') for n in left), 'at most one unfinished file', left); [(d / n).unlink() for n in left]
    # In the order that survives a power cut: written, forced onto the disk, moved, and the folder forced as well.
    (t / 'spy.c').write_text('#define _GNU_SOURCE\n#include <dlfcn.h>\n#include <stdio.h>\n#include <sys/stat.h>\n#include <unistd.h>\nstatic void say(const char *w) { dprintf(2, "%s\\n", w); }\nint fsync(int fd) { struct stat s; fstat(fd, &s); say(S_ISDIR(s.st_mode) ? "force folder" : "force file"); return ((int (*)(int))dlsym(RTLD_NEXT, "fsync"))(fd); }\nint rename(const char *a, const char *b) { say("move"); return ((int (*)(const char *, const char *))dlsym(RTLD_NEXT, "rename"))(a, b); }\nint unlink(const char *a) { say("remove"); return ((int (*)(const char *))dlsym(RTLD_NEXT, "unlink"))(a); }\nint mkdir(const char *a, mode_t m) { say("make"); return ((int (*)(const char *, mode_t))dlsym(RTLD_NEXT, "mkdir"))(a, m); }\n')
    run('gcc', '-shared', '-fPIC', t / 'spy.c', '-o', t / 'spy.so', '-ldl', check=True); r = run(p, f, 1, big, env={**os.environ, 'LD_PRELOAD': str(t / 'spy.so')}); ok(r.stderr == 'force file\nmove\nforce folder\n', 'the order of a replacement', r.stderr)
    p2 = build('other', 'use std.files\nfn main() -> ! uses env, fs.write {\n    let a = args()\n    let new = try files.make_folder(a[0])\n    let gone = try files.remove(a[1])\n}\n'); r = run(p2, d / 'new', f, env={**os.environ, 'LD_PRELOAD': str(t / 'spy.so')}); ok(r.stderr == 'make\nforce folder\nremove\nforce folder\n' and not f.exists() and (d / 'new').stat().st_mode & 0o777 == 0o700, 'the order of making and removing', r.stderr)
    # A lock holds between programs, and ends with the program that had it.
    p = build('hold', 'use std.files\nuse std.tasks\nfn main() -> ! uses io, env, fs.write, clock {\n    try files.lock(args()[0], fn() -> ! {\n        print("have it")\n        try tasks.sleep(try args()[1].parse_int())\n    })\n}\n')
    q = subprocess.Popen([p, t / 'lock', '60000'], stdout=subprocess.PIPE, text=True); time.sleep(.3); r = run(p, t / 'lock', 0); ok(r.returncode == 1 and 'is in use by another program' in r.stderr, 'a second program has to wait', r); q.kill(); q.wait(); r = run(p, t / 'lock', 0); ok(r.stdout == 'have it\n', 'a killed program gives it back', r); (t / 'link').symlink_to('lock'); ok(run(p, t / 'link', 0).returncode == 1, 'a lock is no link')
    # Reading never follows a link, never waits for a pipe, and looks at the file that it opened.
    p = build('look', 'use std.files\nfn main() -> ! uses io, env, fs.read { print("{(try files.read(args()[0], 100)).data} {(try files.read_target(args()[0], 100)).data}") }\n'); (d / 'real').write_text('hello'); (d / 'link').symlink_to('real'); os.mkfifo(d / 'pipe'); r = run(p, d / 'link'); ok('not a link' in r.stderr, 'no link', r); ok(run(p, d / 'real').stdout == 'hello hello\n', 'a real file'); ok('not a link or special file' in run(p, d / 'pipe').stderr, 'no pipe'); ok(run(p, '/dev/zero').returncode == 1, 'no device')
    # What is built into a program.
    (t / 'in').mkdir(); hard = '"\\ {x} } { ??= %d é 日本 \t\r\n' * 50 + '\0end'; (t / 'in/a.txt').write_bytes(hard.encode()); p = build('text', 'const A = embed("in/a.txt")\nfn main() uses io { print(A) }\n'); (t / 'in/a.txt').unlink(); ok(subprocess.run([p], capture_output=True).stdout == hard.encode() + b'\n', 'a built-in file is the same, and is not read again')
    (t / 'in/b.txt').write_bytes(b'\xff'); (t / 'secret.txt').write_text('no')
    for name, code, says in (('above', 'const A = embed("../a.txt")', 'takes the path of a file next to this one'), ('absolute', 'const A = embed("/etc/hostname")', 'takes the path of a file next to this one'), ('in between', 'const A = embed("in/../secret.txt")', 'takes the path of a file next to this one'), ('made up', 'const N = "b"\nconst A = embed("in/{N}.txt")', 'takes the path of a file next to this one'), ('missing', 'const A = embed("in/none.txt")', "can't read"), ('folder', 'const A = embed("in")', "can't read"), ('no text', 'const A = embed("in/b.txt")', 'is not text'), ('elsewhere', 'fn f() -> Text = embed("secret.txt")', 'can only be the whole value of a constant')):
        (t / 'e.codi').write_text(code + '\nfn main() uses io { print("x") }\n'); r = run(CODI, 'check', t / 'e.codi'); ok(r.returncode == 1 and says in r.stderr + r.stdout, f'embed: {name}', r.stderr + r.stdout)
    (t / 'kit').mkdir(); (t / 'kit/codi.package').write_text('package kit "1.0.0"\n'); (t / 'kit/kit.codi').write_text('pub const X = embed("x.txt")\n'); (t / 'kit/x.txt').write_text('x'); (t / 'app').mkdir(); (t / 'app/codi.package').write_text('package app "1.0.0"\nuse kit from "../kit"\n'); (t / 'app/main.codi').write_text('use kit\nfn main() uses io { print(kit.X) }\n'); run(CODI, 'lock', t / 'app'); r = run(CODI, 'check', t / 'app/main.codi'); ok("a package can't use `embed` yet" in r.stderr + r.stdout, 'embed: in a package', r.stderr + r.stdout)
    # On the web, tasks run one after another, and there are no files.
    if run('sh', '-c', 'command -v node && command -v clang').returncode == 0:
        (t / 'w.codi').write_text('use std.tasks\nuse std.time\nuse std.files\nfn main() -> ! uses io, fs {\n    print("{try tasks.share(0, fn(n) -> Int! { try tasks.each([1, 2, 3], fn(i) -> ! { let x = try n.change(fn(x) = x + i) }); return n.get() })}")\n    print((try time.parse("2026-12-24T03:53:08.5+01:30")).text())\n    files.replace("/x", "y") catch why { print(why) }\n}\n'); r = run(CODI, 'build', t / 'w.codi', '--target', 'web', '-o', t / 'w.wasm'); ok(r.returncode == 0, 'builds for the web', r.stderr); r = run('node', t / 'w.mjs'); ok(r.stdout == '6\n2026-12-24T02:23:08.5Z\nfiles are not available on the web target\n', 'the web build does the same', r)
print(f'Shared values, time, files and built-in files, also killed, without room and under sanitizers: {done} checks, {bad} failed, seed {SEED}'); sys.exit(bad > 0)
