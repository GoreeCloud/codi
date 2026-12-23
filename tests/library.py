#!/usr/bin/env python3
"""Builds Codi libraries and calls them from C, C++, Python, JavaScript, TypeScript, Kotlin and a web page. Usage: tests/library.py"""
import ctypes as c, hashlib, http.server, json, os, re, shutil, subprocess, sys, tempfile, threading
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent)); from kotlin_here import kotlin_compiler, runtime
ROOT = Path(__file__).resolve().parent.parent; CODI = ROOT / 'target/release/codi'; SRC = 'tests/library/notes.codi'
done = bad = 0
def ok(good, what, more=''):
    global done, bad
    done += 1
    if not good: bad += 1; print(f'FAIL  {what}\n{str(more)[:1500]}')
def run(*a, **env):
    try: return subprocess.run([str(x) for x in a], cwd=ROOT, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=120, env={**os.environ, **env})
    except subprocess.TimeoutExpired: return subprocess.CompletedProcess(a, 99, '', 'no answer after 120 seconds')
def build(to, src=SRC, *more, **env): r = run(CODI, 'build', src, '--library', '-o', to, *more, **env); ok(r.returncode == 0, f'builds {src}', r); return r

with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as t:
    t = Path(t); want = (ROOT / 'tests/library/expected.txt').read_text(); probe = t / 'probe.c'; probe.write_text('int main(void) { return 0; }\n')
    SAN = '-fsanitize=address,undefined -fno-sanitize-recover=all -O1'; TSAN = '-fsanitize=thread -O1'
    for name, cc, use, lang, flags in (('C', 'gcc', 'gcc', 'c', ''), ('C, address sanitizer', 'gcc', 'gcc', 'c', SAN), ('C, thread sanitizer', 'gcc', 'gcc', 'c', TSAN), ('C++ with clang', 'clang', 'clang++', 'c++', '')):
        if not shutil.which(use) or run(use, *flags.split(), probe, '-o', t / 'probe').returncode or run(t / 'probe').returncode: print(f'skip  {name}: not possible here'); continue
        d = t / hashlib.md5(name.encode()).hexdigest(); build(d, CODI_CC=cc, CODI_CFLAGS=flags)
        r = run(use, '-Wall', '-Wextra', '-Werror', *flags.split(), '-I', d, '-x', lang, 'tests/library/use.c', '-x', 'none', d / 'libnotes.a', '-lm', '-pthread', '-o', d / 'use'); ok(r.returncode == 0, f'{name}: compiles without warnings', r.stderr)
        r = run(d / 'use'); ok(r.returncode == 0 and r.stdout == want and not r.stderr, f'{name}: runs', r.stdout + r.stderr)

    # A program that has chosen a language, where C itself writes 1,5 for 1.5.
    if shutil.which('localedef') and run('localedef', '-i', 'de_DE', '-f', 'UTF-8', t / 'de_DE.UTF-8').returncode == 0:
        (t / 'num.codi').write_text('use std.json\nexport fn show(x: Float) -> Text = "{x} {x / 3.0} {x * 0.00001}"\nexport fn read(t: Text) -> Text! = json.write(try json.parse(t), 0)\nexport fn parse(t: Text) -> Float! = t.parse_float()\n'); build(t / 'num', t / 'num.codi')
        (t / 'num.c').write_text('''#include "num.h"
#include <locale.h>
#include <stdio.h>
int main(void) {
  codi_text r, e, in = { "[2.75, 0.001]", 13, 0 }, half = { "0.5", 3, 0 }; double d; if (!setlocale(LC_ALL, "de_DE.UTF-8")) return 1;
  num_show(1.5, &r, 0); printf("%.1f %.*s ", 1.5, (int)r.len, r.data); num_text_free(&r); if (num_read(in, &r, &e)) r = e; printf("%.*s ", (int)r.len, r.data); num_text_free(&r);
  printf("%d ", num_parse(half, &d, 0)); printf("%.1f", d); return 0;
}
'''); r = run('gcc', '-I', t / 'num', t / 'num.c', t / 'num/libnum.a', '-lm', '-pthread', '-o', t / 'num.out'); ok(r.returncode == 0, 'the German program links', r); r = run(t / 'num.out', LOCPATH=str(t)); ok(r.stdout == '1,5 1.5 0.5 0.000015000000000000002 [2.75, 0.001] 0 0,5', 'numbers stay the same in a German program, and it keeps its own', r)
    else: print('skip  a German program: no locale data here')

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

    r = run(CODI, 'permissions', SRC); ok('as a library, is allowed to:' in r.stdout and 'fs.read' in r.stdout and 'because say -> print' in r.stdout and 'It cannot use: fs.write, clock' in r.stdout, 'permissions work for a library', r)
    for n, s, w in (('Bad-Name.codi', 'export fn f() {}\n', "a library can't be called `Bad-Name`"), ('none.codi', 'fn f() {}\n', 'this file exports nothing')):
        (t / n).write_text(s); r = run(CODI, 'build', t / n, '--library', '-o', t / 'no'); ok(r.returncode == 1 and w in r.stderr and 'help:' in r.stderr, f'refused: {w}', r)

    # The web: Node, TypeScript's checker, and a page in Chrome.
    w = t / 'web'; build(w, SRC, '--target', 'web', '--check-memory'); [shutil.copy(ROOT / 'tests/library' / f, w / g) for f, g in (('use.mjs', 'use.mjs'), ('use.ts', 'use.mts'))]
    (w / 'node.mjs').write_text('''import * as lib from './notes.mjs'; import { test } from './use.mjs';
const all = [], make = WebAssembly.instantiate; WebAssembly.instantiate = async (...a) => { const r = await make(...a); all.push((r.instance ?? r).exports); return r; };
const r = await test(lib, (o) => lib.load(undefined, o)); const n = await lib.load(), x = all.at(-1);
for (let i = 0; i < 20000; i++) { const b = n.Book.parse(`t${i}\\nline`); b.addLine('more'); b.line(0); try { n.number('x'); } catch {} b.free(); } const live = Number(x.notes_blocks()), size = x.memory.buffer.byteLength;
let forgotten = 0; if (globalThis.gc) { for (let i = 0; i < 500; i++) n.Book.new('left'); forgotten = Number(x.notes_blocks()); for (let i = 0; i < 20 && Number(x.notes_blocks()); i++) { gc(); await new Promise((f) => setTimeout(f, 10)); } }
console.log(JSON.stringify({ ...r, live, size, forgotten, left: Number(x.notes_blocks()) }));
''')
    r = run('node', '--expose-gc', w / 'node.mjs'); j = json.loads(r.stdout) if r.returncode == 0 else {}
    ok(j and not j['bad'] and j['done'] > 65, f"Node: {j.get('done')} checks", r.stderr + '\n'.join(j.get('bad', []))); ok(j.get('live') == 0 and j.get('size', 1 << 30) < 3 << 20, 'Node: 20,000 rounds give all memory back', j); ok(j.get('forgotten') and j.get('left') == 0, 'Node: forgotten objects are released', j)
    if shutil.which('tsc'):
        for how in (['--module', 'nodenext'], ['--module', 'esnext', '--moduleResolution', 'bundler']): r = run('tsc', '--strict', '--noEmit', '--target', 'esnext', '--lib', 'esnext,dom', *how, w / 'use.mts'); ok(r.returncode == 0, f'TypeScript accepts and refuses the right things ({how[-1]})', r.stdout)
    else: print('skip  TypeScript: no tsc here')
    chrome = next((c for c in ('google-chrome', 'chromium', 'chromium-browser') if shutil.which(c)), None)
    if chrome:
        (w / 'page.html').write_text('<!doctype html><meta http-equiv="Content-Security-Policy" content="default-src \'self\'; script-src \'self\' \'wasm-unsafe-eval\'"><title>t</title><script type="module" src="page.mjs"></script>')
        (w / 'page.mjs').write_text("import * as lib from './notes.mjs'; import { test } from './use.mjs'; const show = (s) => fetch('done', { method: 'POST', body: s });\ntry { const r = await test(lib, (o) => lib.load(undefined, o)); const bytes = await lib.load(await fetch('notes.wasm')), named = await lib.load('notes.wasm'); show(`${r.done} done; ${r.bad.length} bad; ${bytes.hello()} ${named.hello()}; ${r.bad.join(' / ')}`); } catch (e) { show(`threw ${e}`); }\n")
        class Quiet(http.server.SimpleHTTPRequestHandler):
            extensions_map = {**http.server.SimpleHTTPRequestHandler.extensions_map, '.mjs': 'text/javascript', '.wasm': 'application/wasm'}
            def __init__(s, *a): super().__init__(*a, directory=str(w))
            def log_message(s, *a): pass
            def do_POST(s): answer.append(s.rfile.read(int(s.headers['Content-Length'])).decode()); s.send_response(204); s.end_headers(); ready.set()
        answer, ready = [], threading.Event(); srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Quiet); threading.Thread(target=srv.serve_forever, daemon=True).start()
        # The page says when it is done, however long that takes on a busy machine.
        b = subprocess.Popen([chrome, '--headless=new', '--no-sandbox', '--disable-gpu', '--no-first-run', '--disable-background-networking', '--disable-component-update', f'--user-data-dir={t / "profile"}', '--remote-debugging-port=0', f'http://127.0.0.1:{srv.server_port}/page.html'], env={**os.environ, 'no_proxy': '127.0.0.1'}, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
        ready.wait(90); os.killpg(b.pid, 15); b.wait(20); srv.shutdown(); got = answer[0] if answer else 'the page never answered'
        ok(re.fullmatch(r'\d+ done; 0 bad; hello hello; ', got), 'Chrome: the same checks in a page with a strict policy', got)
    else: print('skip  Chrome: not here')
    x, y = t / 'wx', t / 'wy'; build(x, SRC, '--target', 'web'); build(y, SRC, '--target', 'web'); ok(all((x / n).read_bytes() == (y / n).read_bytes() for n in ('notes.wasm', 'notes.mjs', 'notes.d.mts')), 'building twice gives the same web files')
    for n, s, w_ in (('a.codi', 'struct D { n: Int }\nexport fn D.constructor(d: D) -> Int = d.n\n', 'which every object already has'), ('b.codi', 'export fn a_b() {}\nexport fn aB() {}\n', 'would both be `a_b` in C'), ('c.codi', 'export fn _a1() {}\nexport fn b__c() {}\nexport fn b_c() {}\n', 'would both be `bC` in JavaScript')):
        (t / n).write_text(s); r = run(CODI, 'build', t / n, '--library', '--target', 'web', '-o', t / 'no'); ok(r.returncode == 1 and w_ in r.stderr and 'help:' in r.stderr, f'refused: {w_}', r)

    # Kotlin on a Java machine. tests/android.py runs the same program on Android.
    jenv = {'JAVA_TOOL_OPTIONS': '', '_JAVA_OPTIONS': ''}; kotlinc = kotlin_compiler()
    if kotlinc and shutil.which('java'):
        def kotlin(jar, *a): return run(*kotlinc, '-include-runtime' if len(kotlinc) == 1 else '-no-reflect', '-d', jar, *a, **jenv)
        def java(d, jar, *a): return run('java', '-Xcheck:jni', f'-XX:ErrorFile={t}/crash.log', f'-Djava.library.path={d}', '-cp', os.pathsep.join([str(jar), *runtime(kotlinc)]), *a, **jenv)
        k = t / 'kt'; build(k, SRC, '--kotlin', 'com.example.my_notes', '--check-memory'); r = kotlin(t / 'strict.jar', '-Werror', '-Xexplicit-api=strict', k / 'Notes.kt'); ok(r.returncode == 0, 'Kotlin: compiles without warnings in strict mode', r)
        r = kotlin(t / 'use.jar', k / 'Notes.kt', 'tests/library/Use.kt'); ok(r.returncode == 0, 'Kotlin: the test program compiles', r); r = run('gcc', '-shared', '-fPIC', 'tests/library/probe.c', '-L', k, '-lnotes', '-Wl,-rpath,$ORIGIN', '-o', k / 'libprobe.so'); ok(r.returncode == 0, 'Kotlin: the probe links', r)
        r = java(k, t / 'use.jar', 'UseKt', t); ok(re.search(r'^(\d+) checks in Kotlin, 0 failed$', r.stdout, re.M) and 'WARNING' not in r.stdout + r.stderr and 'one\ntwo grün🙂\n' in r.stdout, 'Kotlin: ' + next((l for l in r.stdout.split('\n') if 'checks in' in l), 'no answer'), r)
        if '-v' in sys.argv: print(r.stdout)
        # What must not compile, one at a time.
        for what, code, why in (('text for a number', 'Notes.add("1", 2)', 'type mismatch'), ('a mood for a book', 'Book.new("a").joined(Book.new("b").mood())', 'type mismatch'), ('a function that is not there', 'Notes.missing()', 'unresolved reference'), ('a method without its value', 'Book.size()', 'unresolved reference'), ('the way in', 'NotesNative.c_nothing(arrayOfNulls(1))', 'private in file')):
            (t / 'Wrong.kt').write_text(f'import com.example.my_notes.*\nfun wrong() {{ {code} }}\n'); r = kotlin(t / 'wrong.jar', k / 'Notes.kt', t / 'Wrong.kt'); ok(r.returncode and why in r.stderr, f'Kotlin refuses {what}', r)
        # Names that Kotlin or Java keep for themselves, and types that are called like Kotlin's own.
        (t / 'odd.codi').write_text('''struct String { n: Int }
struct Long { t: Text }
struct Any { x: Float, on: Bool }
struct Odd { s: String }
export fn String.new(n: Int) -> String = String { n: n }
export fn String.to_string(s: String) -> Text = "<{s.n}>"
export fn String.equals(s: String, other: String) -> Bool = s.n == other.n
export fn Long.new(text: Text) -> Long = Long { t: text }
export fn Long.show(l: Long, string: String, any: Any) -> Text = "{l.t} {string.n} {any.x} {any.on}"
export fn Any.new(x: Float, on: Bool) -> Any = Any { x: x, on: on }
export fn Odd.new(s: String) -> Odd = Odd { s: s }
export fn Odd.held(o: Odd) -> String = o.s
export fn when(object: Int, kotlin: Int, why: Int, a_b: Int, aB: Int) -> Int = object * 10000 + kotlin * 1000 + why * 100 + a_b * 10 + aB
export fn bytes(text: Text, native: Text) -> Text = text + native
export fn to_string() -> Text = "all of it"
'''); o = t / 'odd'; build(o, t / 'odd.codi', '--kotlin', 'odd')
        (t / 'OddUse.kt').write_text('''import odd.OddLibrary
fun main() { val s = odd.String.new(7); println("$s ${s.equals(odd.String.new(7))} ${odd.Long.new("t").show(s, odd.Any.new(1.5, true))} ${odd.Odd.new(s).held()} ${OddLibrary.`when`(`object` = 1, kotlin_ = 2, 3, 4, 5)} ${OddLibrary.bytes("a", "b")} $OddLibrary") }
'''); r = kotlin(t / 'odd.jar', '-Werror', o / 'OddLibrary.kt', t / 'OddUse.kt'); ok(r.returncode == 0, 'Kotlin: unusual names compile', r); r = java(o, t / 'odd.jar', 'OddUseKt'); ok(r.stdout == '<7> true t 7 1.5 true <7> 12345 ab all of it\n', 'Kotlin: unusual names work', r)
        # A Kotlin file next to a library that was built from other code.
        (t / 'odd.codi').write_text((t / 'odd.codi').read_text().replace('x: Float, on: Bool) ->', 'x: Float, on: Int) ->').replace('on: on', 'on: on == 1')); build(t / 'odd2', t / 'odd.codi', '--kotlin', 'odd'); r = java(t / 'odd2', t / 'odd.jar', 'OddUseKt'); ok(r.returncode and 'OddLibrary.kt and libodd.so come from different builds' in r.stderr, 'Kotlin: files from different builds are noticed', r)
        x, y = t / 'kx', t / 'ky'; build(x, SRC, '--kotlin', 'a.b'); build(y, SRC, '--kotlin', 'a.b'); ok(all((x / n).read_bytes() == (y / n).read_bytes() for n in ('libnotes.so', 'Notes.kt')), 'building twice gives the same Kotlin files')
    else: print('skip  Kotlin: no compiler or no Java here')
    for n, s, more, w_ in (('k.codi', 'struct D { n: Int }\nexport fn D.close(d: D) -> Int = d.n\n', ['--kotlin', 'a.b'], 'would be `close` in Kotlin'), ('k.codi', 'export fn to_string() -> Int = 1\n', ['--kotlin', 'a.b'], 'would be `toString` in Kotlin'), ('k.codi', 'struct CodiException { n: Int }\nexport fn f(e: CodiException) {}\n', ['--kotlin', 'a.b'], 'a name that the Kotlin file needs'), ('k.codi', 'export fn f() {}\n', ['--kotlin', 'com.new.x'], "`com.new.x` can't be the name of a Kotlin package"), ('k.codi', 'export fn f() {}\n', ['--kotlin', 'a..b'], "can't be the name of a Kotlin package")):
        (t / n).write_text(s); r = run(CODI, 'build', t / n, '--library', *more, '-o', t / 'no'); ok(r.returncode == 1 and w_ in r.stderr and 'help:' in r.stderr, f'refused: {w_}', r)
    (t / 'k.codi').write_text('export fn f() {}\nfn main() {}\n')
    for more, w_ in ((['--library', '--target', 'web', '--kotlin', 'a.b'], '`--kotlin` goes with `--library`, for native or android'), (['--library', '--kotlin'], '`--kotlin` needs the name of a package'), (['--target', 'android'], '`--target android` goes with `--library`')):
        r = run(CODI, 'build', t / 'k.codi', *more, *([] if more[-1] == '--kotlin' else ['-o', t / 'no'])); ok(r.returncode == 2 and w_ in r.stderr, f'refused: {w_}', r)
    r = run(CODI, 'build', t / 'k.codi', '--library', '--target', 'android', '-o', t / 'no', ANDROID_NDK_HOME='', ANDROID_NDK_ROOT='', ANDROID_NDK='', ANDROID_HOME='', ANDROID_SDK_ROOT='', HOME=str(t)); ok(r.returncode == 2 and "can't find the Android NDK" in r.stderr and 'help:' in r.stderr, 'says how to get the NDK', r)

    # A function that needs much stack for each call must hit the edge of memory, not the program's own data.
    f = [f'n{i}' for i in range(80)]; p = t / 'wide.codi'
    p.write_text('struct Wide { ' + ', '.join(f'{x}: Int' for x in f) + ' }\nfn next(var w: Wide, n: Int) { w.n7 = n\n    w.n60 = w.n7 + 1 }\nfn fall(n: Int, w: Wide) -> Int { var mine = w\n    next(var mine, n)\n    return if n == 0 { mine.n60 } else { fall(n - 1, mine) + mine.n7 } }\n'
        'export fn wide(n: Int) -> Int = fall(n, Wide { ' + ', '.join(f'{x}: 1' for x in f) + ' })\nexport fn hello() -> Text = "a text that is built into the program, and has to stay as it is"\n')
    build(t / 'wide', p, '--target', 'web'); (t / 'wide.mjs').write_text("import { load } from './wide/wide.mjs'; const w = await load(), a = w.hello(), out = [String(w.wide(10n))]; for (const n of [1000n, 1700n, 5000n, 1000000n]) { try { w.wide(n); out.push('answer'); } catch (e) { out.push(e.stopped); } out.push(w.hello() === a); } console.log(out.join(' '));\n")
    r = run('node', t / 'wide.mjs'); ok(r.stdout.startswith('56 ') and 'false' not in r.stdout and 'true true' in r.stdout, 'a stack that grows too large leaves the data alone', r)

    # Typed input and too much recursion in ordinary web programs, next to the native ones.
    p = t / 'read.codi'; p.write_text('fn main() uses io {\n    print(read_line().otherwise("none"))\n    print(read_line().otherwise("none"))\n    print("[{read_input() catch why { why }}]")\n    print(read_line().otherwise("none"))\n}\n'); run(CODI, 'build', p, '-o', t / 'read'); run(CODI, 'build', p, '--target', 'web', '-o', t / 'read.wasm')
    for s in ('', 'one', 'one\n', 'one\ntwo\nthree\nfour', '\n\n\n', 'ä\n🙂\n\ufeffz', 'a\r\nb\r\n', 'x' * 200000 + '\ny\n'):
        a, b = (subprocess.run(c_, input=s.encode(), capture_output=True, timeout=60).stdout for c_ in ([str(t / 'read')], ['node', str(t / 'read.mjs')])); ok(a == b and a, f'native and web read the same: {s[:12]!r}', (a[:200], b[:200]))
    (t / 'run.mjs').write_text("import { runCodi } from './read.mjs'; import fs from 'node:fs'; const f = fs.readFileSync(new URL('./read.wasm', import.meta.url)); for (const input of [undefined, 'q', new Uint8Array([65, 10, 66])]) { const l = []; await runCodi(f, { input, write: (d, s) => l.push(s) }); console.log(l.join('|')); }\n")
    r = run('node', t / 'run.mjs'); ok(r.stdout == 'none|none|[this page gave the program no typed input]|none\nq|none|[]|none\nA|B|[]|none\n', 'runCodi takes text or bytes, and says so without input', r)
    p = t / 'fall.codi'; p.write_text('fn fall(n: Int, t: Text) -> Int { let m = "{t}{n % 10}"\n    return if n == 0 { m.len } else { fall(n - 1, m.slice(1, m.len)) + m.len } }\nfn main() uses io { print("start")\n    print(fall(9000000000, "x")) }\n'); run(CODI, 'build', p, '--target', 'web', '-o', t / 'fall.wasm')
    r = run('node', t / 'fall.mjs'); ok(r.returncode == 101 and r.stdout == 'start\n' and 'the calls went too deep' in r.stderr, 'too much recursion in a web program is reported', r)
print(f'{done} library checks, {bad} failed'); sys.exit(bad > 0)
