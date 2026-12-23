#!/usr/bin/env python3
"""Builds Codi libraries and calls them from C, C++ and Python. Usage: tests/library.py"""
import ctypes as c, hashlib, os, shutil, subprocess, sys, tempfile, threading
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent; CODI = ROOT / 'target/release/codi'; SRC = 'tests/library/notes.codi'
done = bad = 0
def ok(good, what, more=''):
    global done, bad
    done += 1
    if not good: bad += 1; print(f'FAIL  {what}\n{str(more)[:1500]}')
def run(*a, **env):
    try: return subprocess.run([str(x) for x in a], cwd=ROOT, capture_output=True, text=True, timeout=120, env={**os.environ, **env})
    except subprocess.TimeoutExpired: return subprocess.CompletedProcess(a, 99, '', 'no answer after 120 seconds')
def build(to, src=SRC, *more, **env): r = run(CODI, 'build', src, '--library', '-o', to, *more, **env); ok(r.returncode == 0, f'builds {src}', r); return r

with tempfile.TemporaryDirectory() as t:
    t = Path(t); want = (ROOT / 'tests/library/expected.txt').read_text(); probe = t / 'probe.c'; probe.write_text('int main(void) { return 0; }\n')
    SAN = '-fsanitize=address,undefined -fno-sanitize-recover=all -O1'; TSAN = '-fsanitize=thread -O1'
    for name, cc, use, lang, flags in (('C', 'gcc', 'gcc', 'c', ''), ('C, address sanitizer', 'gcc', 'gcc', 'c', SAN), ('C, thread sanitizer', 'gcc', 'gcc', 'c', TSAN), ('C++ with clang', 'clang', 'clang++', 'c++', '')):
        if not shutil.which(use) or run(use, *flags.split(), probe, '-o', t / 'probe').returncode or run(t / 'probe').returncode: print(f'skip  {name}: not possible here'); continue
        d = t / hashlib.md5(name.encode()).hexdigest(); build(d, CODI_CC=cc, CODI_CFLAGS=flags)
        r = run(use, '-Wall', '-Wextra', '-Werror', *flags.split(), '-I', d, '-x', lang, 'tests/library/use.c', '-x', 'none', d / 'libnotes.a', '-lm', '-pthread', '-o', d / 'use'); ok(r.returncode == 0, f'{name}: compiles without warnings', r.stderr)
        r = run(d / 'use'); ok(r.returncode == 0 and r.stdout == want and not r.stderr, f'{name}: runs', r.stdout + r.stderr)

    # Python, through the shared library, counting every block.
    d = t / 'py'; build(d, SRC, '--check-memory'); L = c.CDLL(str(d / 'libnotes.so')); L.notes_blocks.restype = c.c_int64
    class Text(c.Structure): _fields_ = [('data', c.c_void_p), ('len', c.c_int64), ('owner', c.c_void_p)]
    def text(s): b = s.encode('utf-8', 'surrogateescape'); x = Text(c.cast(c.c_char_p(b), c.c_void_p), len(b), None); x.keep = b; return x
    def take(x): s = c.string_at(x.data, x.len).decode('utf-8', 'surrogateescape') if x.len else ''; L.notes_text_free(c.byref(x)); return s
    def call(f, *a, out=None):
        r, e = (out() if out else None), Text(); code = getattr(L, 'notes_' + f)(*a, *([c.byref(r)] if out else []), c.byref(e)); why = take(e)
        return (code, why) if code else take(r) if out is Text else r.value if out else None
    for s in ('', 'plain', 'grüße 名前 🙂', 'a\0b', '\udcff\udcfe', 'x' * 100000): ok(call('echo', text(s), out=Text) == s, f'text comes back whole: {s[:12]!r}')
    b = call('book_parse', text('T\none\ntwo'), out=c.c_void_p); ok(call('book_size', c.c_void_p(b), out=c.c_int64) == 2, 'a handle works from Python')
    f = t / 'abc'; f.write_bytes(b'abc'); ok(call('sha256', text(str(f)), out=Text) == hashlib.sha256(b'abc').hexdigest(), 'a library can use files and hashing')
    ok(call('add', c.c_int64(2**63 - 1), c.c_int64(1), out=c.c_int64) == (2, f'stopped at {SRC}, line 7: integer overflow'), 'an overflow is reported and Python goes on')
    def many():
        for i in range(500): take_ = call('shout', text(f'{i}'), out=Text); ok(take_ == f'{i}!', 'threads') if take_ != f'{i}!' else None
    th = [threading.Thread(target=many) for _ in range(6)]; [x.start() for x in th]; [x.join() for x in th]
    L.notes_book_free(c.c_void_p(b)); ok(L.notes_blocks() == 0, 'everything was given back', L.notes_blocks())

    # Nothing but the library's own functions can be seen, so two libraries fit in one program.
    names = run('nm', '-D', '--defined-only', d / 'libnotes.so').stdout.split('\n'); ok(all(' notes_' in n for n in names if n), 'only its own names are visible', names)
    other = t / 'other.codi'; other.write_text('use std.files\nexport fn hash(path: Text) -> Text! uses fs.read = (try files.sha256(path, 100)).sha256\nexport fn add(a: Int, b: Int) -> Int = a + b + 1\n')
    two = t / 'two'; build(two); build(two, other); (t / 'two.c').write_text('#include "notes.h"\n#include "other.h"\n#include <stdio.h>\nint main(void) { int64_t a, b; notes_add(1, 2, &a, NULL); other_add(1, 2, &b, NULL); printf("%d %d", (int)a, (int)b); return 0; }\n')
    r = run('gcc', '-I', two, t / 'two.c', two / 'libnotes.a', two / 'libother.a', '-lm', '-pthread', '-o', t / 'two.out'); ok(r.returncode == 0, 'two libraries link together', r.stderr); r = run(t / 'two.out'); ok(r.stdout == '3 4', 'and both work', r)
    x, y = t / 'x', t / 'y'; build(x); build(y); ok(all((x / n).read_bytes() == (y / n).read_bytes() for n in ('libnotes.so', 'libnotes.a', 'notes.h')), 'building twice gives the same files')

    r = run(CODI, 'permissions', SRC); ok('as a library, is allowed to:' in r.stdout and 'fs.read' in r.stdout and 'It cannot use: io, fs.write' in r.stdout, 'permissions work for a library', r)
    for n, s, w in (('Bad-Name.codi', 'export fn f() {}\n', "a library can't be called `Bad-Name`"), ('none.codi', 'fn f() {}\n', 'this file exports nothing')):
        (t / n).write_text(s); r = run(CODI, 'build', t / n, '--library', '-o', t / 'no'); ok(r.returncode == 1 and w in r.stderr and 'help:' in r.stderr, f'refused: {w}', r)
    r = run(CODI, 'build', SRC, '--library', '--target', 'web'); ok(r.returncode == 2 and 'not possible yet' in r.stderr, 'no web library yet', r)
print(f'{done} library checks, {bad} failed'); sys.exit(bad > 0)
