#!/usr/bin/env python3
"""Tests the GoreeMark parser in examples/goreemark: natively, on the web, and from JavaScript and Kotlin. Usage: tests/goreemark.py

With GOREEMARK set to the Rust version's program, it also compares random documents with that, GOREEMARK_COUNT of them. With
COMMONMARK set to the specification's spec.txt, it compares all examples in there too."""
import json, os, re, shutil, subprocess, sys, tempfile, time
from pathlib import Path
HERE = Path(__file__).resolve().parent; ROOT = HERE.parent; CODI = ROOT / 'target/release/codi'; sys.path[:0] = [str(HERE), str(HERE / 'goreemark')]
import make; from kotlin_here import kotlin_compiler, runtime
done = bad = 0
def ok(good, what, more=''):
    global done, bad
    done += 1
    if not good: bad += 1; print(f'FAIL  {what}\n{str(more)[:1800]}')
def run(*a, **env): return subprocess.run([str(x) for x in a], cwd=ROOT, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=600, env={**os.environ, **env})
def build(src, *a, **env): r = run(CODI, 'build', src, *a, **env); ok(r.returncode == 0, f'builds {src}', r)
def batch(docs, *cmd):
    p = subprocess.run([str(x) for x in cmd], input=b''.join(b'%d\n%s\n' % (len(d), d) for d in docs), capture_output=True, timeout=600); out, at = [], 0
    while len(out) < len(docs) and p.stdout.find(b'\n', at) >= 0: e = p.stdout.index(b'\n', at); n = int(p.stdout[at:e]); out.append(p.stdout[e + 1:e + 1 + n].decode('utf8', 'replace')); at = e + 2 + n
    return out + [f'no answer: {p.stderr[-400:]}'] * (len(docs) - len(out)), p
def same(what, docs, got, want): wrong = [k for k in range(len(docs)) if got[k] != want[k]]; ok(not wrong, f'{what}: {len(docs)} documents, {len(wrong)} different', '\n'.join(f'{docs[k][:200]!r}\n   got {got[k][-500:]!r}\n  want {want[k][-500:]!r}' for k in wrong[:3]))

def cases():
    """Documents and what they have to become. What stands before the body is the same for all, unless a layout brings its style."""
    text = (ROOT / 'examples/goreemark/document.codi').read_text(); parts = (ROOT / 'examples/goreemark/parts.codi').read_text(); plain = lambda name, t: re.search(rf'const {name} = "(.*)"\n', t)[1].replace('\\n', '\n').replace('\\"', '"').replace('\\{', '{').replace('\\}', '}')
    top, rest, style, name = plain('TOP', text), plain('REST', text), plain('STYLE', parts), plain('STYLE_HASH', parts); out = []
    for c in json.loads((HERE / 'goreemark/cases.json').read_text()):
        page = c['page']
        if not page.startswith('error: '): page = top + "default-src 'none';" + (f" style-src 'sha256-{name}';" if 'styled' in c else '') + rest + (f'<style>{style}</style>' if 'styled' in c else '') + '</head><body>\n' + page
        out.append((c['source'].encode() if 'source' in c else bytes.fromhex(c['bytes']), page, 'source' in c))
    return out

def main():
    with tempfile.TemporaryDirectory() as t:
        t = Path(t); all_ = cases(); docs, want = [c[0] for c in all_], [c[1] for c in all_]; src = 'examples/goreemark/batch.codi'
        build(src, '-o', t / 'n'); same('native', docs, batch(docs, t / 'n')[0], want); build(src, '--target', 'web', '-o', t / 'w.wasm'); same('web', docs, batch(docs, 'node', t / 'w.mjs')[0], want)
        build(src, '--check-memory', '-o', t / 'm'); r = batch(docs, t / 'm')[1]; ok(b'memory: all released' in r.stderr, 'all memory is released', r.stderr)
        (t / 'p.c').write_text('int main(void) { return 0; }\n'); san = '-fsanitize=address,undefined'
        if run('gcc', san, t / 'p.c', '-o', t / 'p').returncode == 0 and run(t / 'p').returncode == 0: build(src, '-o', t / 'a', CODI_CC='gcc', CODI_CFLAGS=f'{san} -fno-sanitize-recover=all -O1'); same('with the address sanitizer', docs, batch(docs, t / 'a')[0], want)
        r = run(CODI, 'permissions', 'examples/goreemark/goreemark.codi'); ok('nothing outside its own memory' in r.stdout and 'It cannot use: io, fs.read, fs.write, clock, secrets, net.connect, net.listen, local.connect, local.listen, env, random, process, system.network\n' in r.stdout, 'the parser holds no permission at all', r)

        # The library, called from JavaScript and Kotlin.
        text = [(d.decode(), w) for d, w, is_text in all_ if is_text]; lib = 'examples/goreemark/goreemark.codi'; (t / 'cases.json').write_text(json.dumps([{'source': d, 'want': w} for d, w in text])); shutil.copy(HERE / 'goreemark/use.mjs', t)
        build(lib, '--library', '--target', 'web', '-o', t / 'web'); r = run('node', t / 'use.mjs', t / 'web/goreemark.mjs', t / 'cases.json'); ok(r.returncode == 0 and f'{len(text)} documents in JavaScript, 0 different' in r.stdout, 'JavaScript', r.stdout + r.stderr)
        kotlinc = kotlin_compiler()
        if kotlinc and shutil.which('java'):
            write(t / 'files', text); quiet = {'JAVA_TOOL_OPTIONS': '', '_JAVA_OPTIONS': ''}; build(lib, '--library', '--kotlin', 'com.example.gmd', '-o', t / 'kt')
            r = run(*kotlinc, '-include-runtime' if len(kotlinc) == 1 else '-no-reflect', '-d', t / 'k.jar', t / 'kt/Goreemark.kt', HERE / 'goreemark/Render.kt', **quiet); ok(r.returncode == 0, 'the Kotlin program compiles', r)
            r = run('java', '-Xcheck:jni', f'-Djava.library.path={t / "kt"}', '-cp', os.pathsep.join([str(t / 'k.jar'), *runtime(kotlinc)]), 'RenderKt', t / 'files', **quiet); ok(f'{len(text)} documents in Kotlin, 0 different, and 0 from four threads' in r.stdout, 'Kotlin', r.stdout + r.stderr)
        else: print('skip  Kotlin: no compiler or no Java here')

        # Input that is made to take long. Each of these took minutes, or would have, in an earlier draft.
        most = 262000; fill = lambda s: (s * (most // len(s) + 1))[:most]
        for what, d in (('quotes', fill('>')), ('bullets', fill('- ')), ('bullets, then blank lines', fill('- ')[:60000] + 'a' + '\n' * 200000), ('open brackets', fill('[')), ('nested images', '![' * 40000 + 'a' + '](b)' * 40000), ('labels', fill('[a]: b\n')), ('tables after a label', '[x\n' + fill('a|b\n-|-\n')[:most - 9]), ('emphasis', fill('*a **a ')), ('comments', fill('<!--')), ('backquotes', ''.join('`' * k + ' ' for k in range(1, 700))), ('almost rules', fill('* - ')), ('a wide table', '|' + 'a|' * 1000 + '\n|' + '-|' * 1000 + '\n' + fill('|x\n')[:200000])):
            start = time.time(); got, p = batch([d.encode()], t / 'n'); took = time.time() - start; ok(p.returncode == 0 and took < 20 and not got[0].startswith('no answer'), f'{what}: {took:.1f} s', got[0][:200])

        rust = os.environ.get('GOREEMARK')
        if rust:
            build('examples/goreemark/main.codi', '-o', t / 'cli'); count = int(os.environ.get('GOREEMARK_COUNT', '1500')); random_ = [(d, True) for d in make.many(count, int(os.environ.get('CODI_SEED', '1')))]
            spec = os.environ.get('COMMONMARK'); spec = [m[1].replace('→', '\t') for m in re.finditer(r'^`{32} example.*?\n(.*?)^\.\n.*?^`{32}$', Path(spec).read_text(), re.S | re.M)] if spec else []
            # The Rust version keeps the space at the start of a line inside inline code.
            code = lambda h: re.sub(r'(?<!<pre>)<code>[^<]*', lambda m: re.sub(' +', ' ', m[0]), h)
            for what, some in (('random documents', random_), ("the specification's examples", [(d, True) for d in spec] + [(make.MARK + d, True) for d in spec])):
                wrong = []
                for d, _ in some:
                    (t / 'd.gmd').write_bytes(d.encode()); a, b = ([(r.returncode, code(r.stdout)) for r in (run(exe, c, t / 'd.gmd') for c in ('render', 'inspect', 'validate'))] for exe in (rust, t / 'cli'))
                    errors = [run(exe, 'validate', t / 'd.gmd').stderr.strip().removeprefix('error: ').removeprefix('goreemark: ') for exe in (rust, t / 'cli')] if a[0][0] else ['', '']
                    if a != b or errors[0] != errors[1]: wrong.append((d, a[0], b[0], errors))
                ok(not wrong, f'{what}: {len(some)} compared with the Rust version, {len(wrong)} different', wrong[:2]); print(f'      {len(some)} of {what} compared with the Rust version, {len(wrong)} different')
        else: print('skip  comparison with the Rust version of GoreeMark (set GOREEMARK to its program)')
    print(f'{done} GoreeMark checks on {len(all_)} documents, {bad} failed'); sys.exit(bad > 0)
def write(folder, text):
    folder.mkdir()
    for i, (d, w) in enumerate(text): (folder / f'{i}.in').write_bytes(d.encode()); (folder / f'{i}.out').write_bytes(w.encode())
if __name__ == '__main__': main()
