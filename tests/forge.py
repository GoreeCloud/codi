#!/usr/bin/env python3
"""Codi Forge gives the compiler random programs, and makes a fault that it finds small.
Usage: tests/forge.py [--seconds N] [--seed N] [--only shapes|answers|changes] [--keep folder] [--most N] [--shrink N]

shapes   Every operation where it stops or nearly does, and very long and very deep programs. Each works everywhere, or is refused.
answers  Random programs whose output is known, because a model in Python runs them too.
changes  The same programs with random damage. The compiler refuses them with a message, or every build does the same.

Every program is built with gcc, clang and for the web, with and without optimizing. One build looks for memory faults.
It ends after N faults, and takes N seconds to make each one small."""
import argparse, math, os, random, re, resource, shutil, struct, subprocess, sys, tempfile, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import broken, fuzz
ROOT = Path(__file__).resolve().parent.parent; CODI = str(ROOT / 'target/release/codi')
CAREFUL = '-O0 -fsanitize=address,undefined -fno-sanitize-recover=all'
# Name, C compiler, flags after those of Codi, and for the web or not. The first one also counts memory.
WAYS = [('careful', 'gcc', CAREFUL, False), ('gcc', 'gcc', '', False), ('clang', 'clang', '', False), ('web', 'clang', '', True)]
MORE = [('gcc -O0', 'gcc', '-O0', False), ('gcc -O3', 'gcc', '-O3 -march=native', False), ('clang -O0', 'clang', '-O0', False), ('clang -O3', 'clang', '-O3 -march=native', False), ('web -O1', 'clang', '-O1', True)] # Without optimizing, a web build may have more variables than a browser allows.
QUICK = WAYS[1:]
FUSED = [w for w in MORE if 'native' in w[2]] # These may use a multiplication that also adds.

def limits(web):
    resource.setrlimit(resource.RLIMIT_CPU, (20, 20)); resource.setrlimit(resource.RLIMIT_CORE, (0, 0)); resource.setrlimit(resource.RLIMIT_FSIZE, (64 << 20, 64 << 20))
    if web is False: resource.setrlimit(resource.RLIMIT_AS, (2 << 30, 2 << 30))
def run(cmd, t=20, env=None, web=None):
    try: p = subprocess.run(cmd, capture_output=True, timeout=t, env={**os.environ, **(env or {})}, stdin=subprocess.DEVNULL, preexec_fn=lambda: limits(web)); return p.returncode, p.stdout.decode(errors='replace'), p.stderr.decode(errors='replace')
    except subprocess.TimeoutExpired: return 'slow', '', ''

def check(f, t=20):
    """'' if the compiler takes this program, its message if it refuses it, or what went wrong with the compiler itself."""
    code, _, e = run([CODI, 'check', f], t)
    if code == 0: return '', None
    if code == 'slow': return '', f'no answer from the compiler after {t} seconds'
    if code != 1 or 'panicked' in e or 'internal error' in e or 'C000' in e or 'C999' in e or not e.startswith('error C'): return '', f'the compiler ended with {code}: {e[-300:]}'
    return e, None

def outcome(d, f, way):
    """What a program does when it is built in one way. The text starts with `?` if this says nothing about the others."""
    name, cc, flags, web = way; careful = name == 'careful'; out = str(Path(d) / (re.sub(r'\W', '', name) + ('.wasm' if web else '')))
    code, _, e = run([CODI, 'build', f, '-o', out, *(['--target', 'web'] if web else []), *(['--check-memory'] if careful else [])], 120, {'CODI_CC': cc, 'CODI_CFLAGS': flags})
    if code == 1 and '`main`' in e: return '?main' # `check` also takes files that are not programs of their own.
    if code: return f'?too slow to build with {name}' if code == 'slow' else f'the build with {name} failed: {e[-700:]}'
    code, o, e = run(['node', out[:-5] + '.mjs'] if web else [out], 30, {'ASAN_OPTIONS': 'detect_leaks=0'}, None if web or careful else False)
    if code == 'slow' or code in (-9, -24, -25): return '?slow'
    if 'stack-overflow' in e or 'calls went too deep' in e or code == -11 and not careful: return '?deep'
    if 'out of memory' in e or 'allocation-size-too-big' in e: return '?memory'
    if careful and code == 0:
        e, n = re.subn(r'^memory: all released.*\n', '', e, flags=re.M)
        if n != 1: return 'memory was not released: ' + e[-300:]
    return f'exit {code}\n{o}{e.replace(f, "FILE")}'

def compare(d, f, ways, want=None):
    """Why the builds of this program disagree, or None. `want` is the right answer, if it is known. Also says if it could be compared at all."""
    with ThreadPoolExecutor(2) as ex: got = list(ex.map(lambda w: outcome(d, f, w), ways))
    for g in got:
        if g.startswith(('the build', 'memory was')): return g, True
    known = [(w[0], g) for w, g in zip(ways, got) if g[0] != '?']
    # Some systems have more room for calls inside one another, but running outside of memory is never due to that alone.
    if '?deep' in got and got[0] != '?deep' and ways[0][0] == 'careful' and any(w[0] != 'careful' and not w[3] and g == '?deep' for w, g in zip(ways, got)): return 'a native build crashed, and the careful one says nothing about too many calls', True
    if '?deep' in got or '?memory' in got or '?main' in got or not known: return None, False
    want = want if want is not None else known[0][1]
    for n, g in known:
        if g != want:
            a, b = g.splitlines(), want.splitlines(); i = next((i for i, (x, y) in enumerate(zip(a, b)) if x != y), min(len(a), len(b))); return f'{n} differs in line {i + 1}: {(a[i:] or ["nothing"])[0][:200]!r} instead of {(b[i:] or ["nothing"])[0][:200]!r}', True
    return None, True

# ---- shapes: long and deep programs ----
def body(b, top=''): return top + 'fn main() uses io {\n' + b + '\n}\n'
def row(n, f, by=''): return by.join(map(f, range(n)))
def products(n):
    """Each step multiplies and adds, with numbers that C knows ahead and with others."""
    x = y = 0.1; lines = []
    for i in range(n): k = i % 9 - 4.3; lines += [f'x = part(x, {k!r}, 0.7)' if k > 0 else f'x = part(x, ({k!r}), 0.7)', f'y = part(y, seven, x)']; x = x * k + 0.7; y = y * 0.7 + x
    return body('var x = 0.1\nvar y = 0.1\nlet seven = "0.7".parse_float() catch 0.0\n' + '\n'.join(lines) + '\nprint(x)\nprint(y)', 'fn part(a: Float, b: Float, c: Float) -> Float = a * b + c\n'), f'{number(x)}\n{number(y)}'
# What it is, how large it gets when it is built, and the program with its answer.
LONG = [
 ('a sum', 3000, lambda n: (body(f'let a = {row(n, lambda i: str(i % 7), " + ")}\nprint(a)'), sum(i % 7 for i in range(n)))),
 ('a sum of decimal numbers', 3000, lambda n: (body(f'let a = {row(n, lambda i: "0.5", " + ")}\nprint(a)'), n / 2)),
 ('mixed operators', 3000, lambda n: (body(f'let x = 3\nlet a = {row(n, lambda i: "x" if i % 3 else "x * 2", " + ")}\nprint(a)'), sum(3 if i % 3 else 6 for i in range(n)))),
 ('products added up', 300, products),
 ('a sum of texts', 600, lambda n: (body(f'let b = "b"\nlet a = {row(n, lambda i: "b" if i % 2 else chr(34) + "a" + chr(34), " + ")}\nprint(a)'), ''.join('b' if i % 2 else 'a' for i in range(n)))),
 ('a sum that changes what it reads', 600, lambda n: (body(f'var x = 0\nlet a = {row(n, lambda i: "{ x += 1; x }", " + ")}\nprint(a)'), n * (n + 1) // 2)),
 ('two sums that say something', 1500, lambda n: (body(f'print((say(3) + {row(n, lambda i: "1", " + ")}) * (say(4) - {row(n, lambda i: "1", " - ")}))\nvar x = 5\nprint(x * ({{ x += 1; x }} + {row(n, lambda i: "1", " + ")}))', 'fn say(x: Int) -> Int uses io { print(x)\nreturn x }\n'), f'3\n4\n{(3 + n) * (4 - n)}\n{5 * (6 + n)}')),
 ('conditions with and', 3000, lambda n: (body(f'let t = true\nprint({row(n, lambda i: "t", " and ")})'), 'true')),
 ('conditions with or', 3000, lambda n: (body(f'let t = false\nprint({row(n, lambda i: "t", " or ")})'), 'false')),
 ('calls of text', 120, lambda n: (body(f'print("abc"{".trim()" * n})'), 'abc')),
 ('calls of a struct', 480, lambda n: (body(f'print(P {{ n: 0 }}{".up()" * n}.n)', 'struct P { n: Int }\nfn P.up(p: P) -> P = P { n: p.n + 1 }\n'), n)),
 ('else if', 2000, lambda n: (body(f'let x = {n - 1}\n{row(n, lambda i: f"if x == {i} {{ print({i}) }}", " else ")} else {{ print("none") }}'), n - 1)),
 ('else if with a value', 2000, lambda n: (body(f'let x = {n - 1}\nprint({row(n, lambda i: f"if x == {i} {{ {i} }}", " else ")} else {{ -1 }})'), n - 1)),
 ('else if with text', 600, lambda n: (body(f'let x = {n}\nprint({row(n, lambda i: f"if x == {i} {{ {chr(34)}{i}{chr(34)} }}", " else ")} else {{ "none" }})'), 'none')),
 ('match', 2000, lambda n: (body(f'let x = {n - 1}\nmatch x {{\n{row(n, lambda i: f"{i} => print({i})", chr(10))}\n_ => print("none")\n}}'), n - 1)),
 ('a table of numbers', 5000, lambda n: (body(f'var l = [{row(n, str, ", ")}]\nl[0] = 5\nl.push(1)\nprint(l[{n - 1}] + l.len)'), (n - 1 or 5) + n + 1)),
 ('a table of texts', 5000, lambda n: (body(f'let l = [{row(n, lambda i: f"{chr(34)}w{i}{chr(34)}", ", ")}]\nvar k = l\nk[0] = k[0] + "!"\nprint(l[0] + k[0] + l[{n - 1}])'), f'w0w0!w{n - 1}')),
 ('a table of tables', 300, lambda n: (body(f'let l = [{row(n, lambda i: f"[{i}, 1]", ", ")}]\nprint(l[{n - 1}][0])'), n - 1)),
 ('values in a text', 300, lambda n: (body(f'let x = 7\nprint("{"{x}" * n}")'), '7' * n)),
 ('variables', 5000, lambda n: (body('\n'.join(f'let v{i} = {f"v{i - 1} + 1" if i else 0}' for i in range(n)) + f'\nprint(v{n - 1})'), n - 1)),
 ('functions', 1000, lambda n: (body(f'print(f{n - 1}(0))', row(n, lambda i: f'fn f{i}(x: Int) -> Int = {f"f{i - 1}(x + 1)" if i else "x"}\n')), n - 1)),
 ('fields', 2000, lambda n: (body(f'print(S {{ {row(n, lambda i: f"f{i}: {i}", ", ")} }}.f{n - 1})', f'struct S {{ {row(n, lambda i: f"f{i}: Int", ", ")} }}\n'), n - 1)),
 ('variants', 2000, lambda n: (body(f'print(match E.V{n - 1} {{\n{row(n, lambda i: f"V{i} => {i}", chr(10))}\n}})', f'enum E {{ {row(n, lambda i: f"V{i}", ", ")} }}\n'), n - 1)),
 ('parameters', 1000, lambda n: (body(f'print(f({row(n, str, ", ")}))', f'fn f({row(n, lambda i: f"a{i}: Int", ", ")}) -> Int = a{n - 1}\n'), n - 1)),
]
DEEP = [
 ('brackets', lambda n: (body(f'print({"(" * n}1{" + 1)" * n})'), n + 1)),
 ('calls', lambda n: (body(f'print({"f(" * n}0{")" * n})', 'fn f(x: Int) -> Int = x + 1\n'), n)),
 ('calls with text', lambda n: (body(f'print({"f(" * n}""{")" * n}.len)', 'fn f(x: Text) -> Text = x + "a"\n'), n)),
 ('lists', lambda n: (body(f'print({"[" * n}1{"]" * n}.len)'), 1)),
 ('blocks', lambda n: (body('{ ' * n + 'print(1)' + ' }' * n), 1)),
 ('blocks with a value', lambda n: (body(f'print({"{ 1 + " * n}1{" }" * n})'), n + 1)),
 ('if', lambda n: (body('if true { ' * n + 'print(1)' + ' }' * n), 1)),
 ('if with a value', lambda n: (body(f'let t = true\nprint({"if t { 1 + " * n}0{" } else { 0 }" * n})'), n)),
 ('if with text', lambda n: (body('let t = true\nprint(' + 'if t { "a" + ' * n + '"b"' + ' } else { "c" }' * n + ')'), 'a' * n + 'b')),
 ('match', lambda n: (body('let t = 1\nprint(' + 'match t { 1 => 1 + ' * n + '0' + '\n_ => 0 }' * n + ')'), n)),
 ('loops', lambda n: (body(row(n, lambda i: f'for i{i} in 0..1 {{ ') + 'print(1)' + ' }' * n), 1)),
 ('not', lambda n: (body(f'print({"not " * n}true)'), 'false' if n % 2 else 'true')),
 ('minus', lambda n: (body(f'let x = 1\nprint({"-" * n}x)'), -1 if n % 2 else 1)),
 ('functions', lambda n: (body(f'let f = {"fn() = " * n}1\nprint(f{"()" * n})'), 1)),
 ('texts', lambda n: (body('print(' + '"{' * n + '1' + '}"' * n + ')'), 1)),
 ('try', lambda n: ('fn f(x: Int) -> Int! = x + 1\nfn g() -> Int! = ' + 'try f(' * n + '0' + ')' * n + '\nfn main() uses io { print(g() catch -1) }\n', n)),
 ('catch', lambda n: ('fn f() -> Int! { fail "no" }\nfn main() uses io { print(' + 'f() catch (' * n + '7' + ')' * n + ') }\n', 7)),
 ('options', lambda n: (body(f'let a: Int{"?" * n} = Option.None\nprint(match a {{ None => 1, Some(x) => 2 }})'), 1)),
 ('structs', lambda n: (body('print(' + ''.join(f'S{i} {{ a: ' for i in range(n, 0, -1)) + 'S0 { a: 1 }' + ' }' * n + '.a' * (n + 1) + ')', 'struct S0 { a: Int }\n' + ''.join(f'struct S{i} {{ a: S{i - 1} }}\n' for i in range(1, n + 1))), 1)),
]
def shapes(r):
    """One program for each kind: small, as large as it may get, and far too large."""
    for name, most, make in LONG:
        for n, ways in ((r.randrange(1, min(most, 200)), WAYS), (r.randrange(most // 2, most + 1), QUICK)): yield f'{n} long: {name}', *make(n), True, ways + (FUSED if name.startswith('products') else [])
        yield f'20000 long: {name}', *make(20000), None, []
    for name, make in DEEP:
        for n in (r.randrange(1, 40), r.randrange(40, 91)): yield f'{n} deep: {name}', *make(n), True, QUICK
        yield f'{(n := r.randrange(91, 200))} deep: {name}', *make(n), None, QUICK
        yield f'20000 deep: {name}', *make(20000), None, []

# ---- answers: programs about numbers, and what they do ----
class Stop(Exception): pass
LOW, TOP = -2 ** 63, 2 ** 63 - 1; EDGES = [0, 1, -1, 2, 3, 7, 10, 63, 64, 2 ** 31, -2 ** 31, 2 ** 32, 2 ** 53 + 1, TOP, TOP - 1, LOW, LOW + 1, 3037000500]
def around(n): return (n + 2 ** 63) % 2 ** 64 - 2 ** 63
def number(f):
    """A decimal number as Codi writes it, which is how JavaScript does, with `.0` after whole ones."""
    if f != f: return 'NaN'
    if f in (math.inf, -math.inf): return 'Infinity' if f > 0 else '-Infinity'
    if f == 0: return '-0.0' if math.copysign(1, f) < 0 else '0.0'
    s = repr(abs(f)); a, _, x = s.partition('e'); w, _, t = a.partition('.'); t = '' if t == '0' else t; d = (w + t).lstrip('0'); p = len(w) + int(x or 0) - (len(w + t) - len(d)); d = d.rstrip('0'); k = len(d)
    if k <= p <= 21: o = d + '0' * (p - k) + '.0'
    elif 0 < p <= 21: o = d[:p] + '.' + d[p:]
    elif -6 < p <= 0: o = '0.' + '0' * -p + d
    else: o = d[0] + ('.' + d[1:] if k > 1 else '') + f'e{"+" if p > 0 else "-"}{abs(p - 1)}'
    return ('-' if f < 0 else '') + o
class Numbers:
    """Makes a program out of nested tuples, writes it down, and runs it."""
    def __init__(s, seed): s.r = random.Random(seed); s.k = 0; s.vars = []; s.funcs = []; s.lines = []; s.loops = 0; s.pure = 0
    def new(s, p): s.k += 1; return f'{p}{s.k}'
    def pick(s, t, change=False): v = [n for n, x, m in s.vars if x == t and (m or not change)]; return s.r.choice(v) if v else None
    # -- making --
    def e(s, t, d=0):
        r = s.r; v = s.pick(t)
        if v and r.random() < (.35 if d < 3 else .7): return ('name', v)
        if t == 'L': return ('list', [s.e('I', d + 1) for _ in range(r.choice([1, 2, 3, 5, 12]))]) if d < 3 else ('list', [('int', r.choice(EDGES)) for _ in range(r.choice([2, 12]))])
        if d >= 3: return ('int', r.choice(EDGES) if r.random() < .3 else r.randrange(-20, 100)) if t == 'I' else ('float', r.choice([0.1, 0.5, 1.5, -2.25, 1e21, 1e-7, 3.0, 2.0 ** 63, -2.0 ** 63, 9223372036854774784.0, r.uniform(-10, 10)])) if t == 'F' else ('bool', r.random() < .5)
        k = r.random()
        if k < .08: return ('if', [(s.e('B', d + 1), s.e(t, d + 1)) for _ in range(r.choice([1, 1, 2, 5]))], s.e(t, d + 1))
        if k < .13: return ('match', s.e('I', d + 1), [(n, s.e(t, d + 1)) for n in r.sample(range(-3, 9), r.randrange(1, 5))], s.e(t, d + 1))
        if k < .2 and s.pick('I', True) and not s.pure: n = s.pick('I', True); return ('do', n, s.e('I', d + 1), s.e(t, d + 1))
        if t == 'B':
            if k < .45: o = r.choice(['and', 'or']); return ('chain', [o] * (n := r.choice([1, 1, 2, 5, 70])), [s.e('B', s.deep(d, n)) for _ in range(n + 1)])
            if k < .55: return ('not', s.e('B', d + 1))
            x = r.choice('IIF'); return ('cmp', r.choice(['==', '!=', '<', '<=', '>', '>=']), s.e(x, d + 1), s.e(x, d + 1))
        if t == 'F':
            if k < .35: return ('float_of', s.e('I', d + 1))
            if k < .42: return ('sqrt', s.e('F', d + 1))
            if k < .5: return ('neg', s.e('F', d + 1))
            o = r.choice(['+-', '*/']); n = r.choice([1, 1, 2, 4, 66]); return ('chain', [r.choice(o) for _ in range(n)], [s.e('F', s.deep(d, n)) for _ in range(n + 1)])
        if k < .3 and not s.pure and not s.loops > 1 and s.funcs:
            f = r.choice(s.funcs); v = s.pick('I', True)
            if not f[2] or v: return ('call', f[0], [s.e(x, d + 1) for x in f[1]], v if f[2] else None)
        if k < .36: return ('say', s.e('I', d + 1))
        if k < .42: return ('wrap', r.choice(['wrap_add', 'wrap_mul']), s.e('I', d + 1), s.e('I', d + 1))
        if k < .48: return ('int_of', s.e('F', d + 1))
        if k < .53: return ('neg', s.e('I', d + 1))
        if k < .6: return ('len', s.e('L', d + 1))
        if k < .68: a = s.e('L', d + 1); return ('at', a, ('chain', ['&'], [s.e('I', d + 1), ('int', r.choice([0, 1, 1, 1, 3]))]))
        o = r.choice(['+-', '+-', '*/%', '&', '|^', ['<<', '>>']]); n = r.choice([1, 1, 1, 2, 4, 80]); return ('chain', [r.choice(o) for _ in range(n)], [('int', r.choice([0, 1, 1, 2, 31, 32, 33, 62, 63, 64, -1])) if i and o[0] == '<<' and r.random() < .8 else s.e('I', s.deep(d, n)) for i in range(n + 1)])
    def deep(s, d, n): return d + 1 if n < 9 else 2 if s.r.random() < .06 else 3 # Most parts of a long chain are plain.
    def block(s, d, more=()):
        keep = list(s.vars); s.vars += more; b = [s.stmt(d + 1) for _ in range(s.r.randrange(1, 4))]; s.vars = keep; return b
    def stmt(s, d=0):
        r = s.r; k = r.random()
        if k < .25: t = r.choice('IIIFBL'); x = s.e(t); n = s.new('v'); m = r.random() < .7; s.vars.append((n, t, m)); return ('let', n, t, m, x)
        if k < .5: t = r.choice('IIIFBL'); n = s.pick(t, True); return ('set', n, s.e(t)) if n else ('print', s.e(t if t != 'L' else 'I'))
        if k < .6 and (n := s.pick('I', True)): return ('op', n, r.choice('+-*/%'), s.e('I'))
        if k < .66 and (n := s.pick('L', True)): return r.choice([('push', n, s.e('I')), ('put', n, r.randrange(3), s.e('I'))])
        if k < .74 and d < 3: return ('if!', [(s.e('B'), s.block(d)) for _ in range(r.choice([1, 1, 2, 4]))], s.block(d) if r.random() < .6 else None)
        if k < .82 and d < 3 and s.loops < 2: s.loops += 1; n = s.new('i'); a, b = r.randrange(-2, 3), r.randrange(0, 6); x = ('for', n, a, b, s.block(d, [(n, 'I', False)])); s.loops -= 1; return x
        if k < .87 and d < 3 and s.loops < 2: s.loops += 1; n = s.new('w'); x = ('while', n, r.randrange(1, 6), s.e('B', 1), s.block(d, [(n, 'I', False)])); s.loops -= 1; return x
        if k < .9 and s.loops: return ('skip', s.e('B', 1), r.choice(['break', 'continue']))
        if k < .93 and d < 3: return ('match!', s.e('I'), [(n, s.block(d)) for n in r.sample(range(-3, 9), r.randrange(1, 4))], s.block(d))
        return ('print', s.e(r.choice('IIFB')))
    def program(s):
        r = s.r; made = []
        for _ in range(r.randrange(0, 4)):
            ps = [(s.new('p'), t, False) for t in r.choices('IIFB', k=r.randrange(0, 4))]; var = s.new('q') if r.random() < .4 else None
            s.vars = ps + ([(var, 'I', True)] if var else []); n = s.new('f'); b = [s.stmt(1) for _ in range(r.randrange(1, 4))]; made.append((n, ps, var, b, s.e('I'))); s.funcs.append((n, [t for _, t, _ in ps], bool(var)))
        s.vars = []; main = [s.stmt() for _ in range(r.randrange(6, 20))]
        # Most programs would stop after a few lines. What stopped them becomes a plain number, a few times or until they reach the end.
        s.calm = {}
        for left in range(r.choice([0, 3, 400, 400, 400]), -1, -1):
            text, out = s.once(made, main)
            if s.stopped is None or not left: return text, out
            s.calm[id(s.stopped)] = r.randrange(1, 9)
    def once(s, made, main):
        s.lines = []; s.code = {}; s.put('fn say(x: Int) -> Int uses io {'); s.put('print("say {x}")'); s.put('return x'); s.put('}')
        for n, ps, var, b, x in made:
            s.put(f'fn {n}({", ".join([f"{p}: {TYPES[t]}" for p, t, _ in ps] + ([f"var {var}: Int"] if var else []))}) -> Int uses io {{')
            for y in b: s.write(y)
            s.put(f'return {s.t(x)}'); s.code[n] = (ps, var, b, x, len(s.lines)); s.put('}')
        s.put('fn main() uses io {')
        for y in main: s.write(y)
        s.put('print("end")'); s.put('}')
        s.out = []; s.fuel = 60000; s.line = 0; code = 0; why = ''; s.stopped = None
        try: s.go(main, {}); s.out.append('end')
        except Stop as e: code = 101; why = f'codi: stopped at FILE, line {s.line}: {e}\n'
        return '\n'.join(s.lines) + '\n', f'exit {code}\n' + ''.join(o + '\n' for o in s.out) + why
    # -- writing --
    def put(s, t): s.lines.append(t)
    def t(s, x):
        k = x[0]; t = s.t
        if id(x) in s.calm: return str(s.calm[id(x)])
        if k == 'name': return x[1]
        if k == 'int': return '(-9223372036854775807 - 1)' if x[1] == LOW else f'({x[1]})' if x[1] < 0 else str(x[1])
        if k == 'float': f = repr(x[1]).replace('e+', 'e'); return f'({f})' if f[0] == '-' else f
        if k == 'bool': return str(x[1]).lower()
        if k == 'list': return '[' + ', '.join(map(t, x[1])) + ']'
        if k == 'if': return '(' + ' else '.join(f'if {t(c)} {{ {t(v)} }}' for c, v in x[1]) + f' else {{ {t(x[2])} }})'
        if k == 'match': return f'(match {t(x[1])} {{ ' + ''.join(f'{n} => {t(v)}, ' for n, v in x[2]) + f'_ => {t(x[3])} }})'
        if k == 'do': return f'{{ {x[1]} = {t(x[2])}; {t(x[3])} }}'
        if k == 'chain': o = t(x[2][0]); return '(' + o + ''.join(f' {p} {t(y)}' for p, y in zip(x[1], x[2][1:])) + ')'
        if k == 'cmp': return f'({t(x[2])} {x[1]} {t(x[3])})'
        if k == 'not': return f'(not {t(x[1])})'
        if k == 'neg': return f'(-{t(x[1])})'
        if k == 'len': return f'{t(x[1])}.len'
        if k == 'at': return f'{t(x[1])}[{t(x[2])}]'
        if k == 'call': return f'{x[1]}({", ".join([t(y) for y in x[2]] + ([f"var {x[3]}"] if x[3] else []))})'
        if k == 'wrap': return f'{x[1]}({t(x[2])}, {t(x[3])})'
        return f'{ {"say": "say", "int_of": "to_int", "float_of": "to_float", "sqrt": "sqrt"}[k]}({t(x[1])})'
    def write(s, y):
        k = y[0]; s.code[id(y)] = [len(s.lines) + 1]; t = s.t
        if id(y) in s.calm: s.put(f'print({s.calm[id(y)]})')
        elif k == 'let': s.put(f'{"var" if y[3] else "let"} {y[1]}: {TYPES[y[2]]} = {t(y[4])}')
        elif k == 'set': s.put(f'{y[1]} = {t(y[2])}')
        elif k == 'op': s.put(f'{y[1]} {y[2]}= {t(y[3])}' if y[2] != '%' else f'{y[1]} = {y[1]} % {t(y[3])}')
        elif k == 'push': s.put(f'{y[1]}.push({t(y[2])})')
        elif k == 'put': s.put(f'{y[1]}[{y[2]}] = {t(y[3])}')
        elif k == 'print': s.put(f'print({t(y[1])})')
        elif k == 'skip': s.put(f'if {t(y[1])} {{ {y[2]} }}')
        elif k == 'for': s.put(f'for {y[1]} in {f"({y[2]})" if y[2] < 0 else y[2]}..{y[3]} {{'); s.many(y[4]); s.put('}')
        elif k == 'while': s.put(f'var {y[1]} = 0'); s.code[id(y)] = [len(s.lines) + 1]; s.put(f'while {y[1]} < {y[2]} and {t(y[3])} {{'); s.put(f'{y[1]} += 1'); s.many(y[4]); s.put('}')
        elif k == 'if!':
            for i, (c, b) in enumerate(y[1]): s.code[id(y)][i:] = [len(s.lines) + 1]; s.put(f'{"} else " if i else ""}if {t(c)} {{'); s.many(b)
            if y[2]: s.put('} else {'); s.many(y[2])
            s.put('}')
        else:
            s.put(f'match {t(y[1])} {{')
            for n, b in y[2]: s.put(f'{n} => {{'); s.many(b); s.put('}')
            s.put('_ => {'); s.many(y[3]); s.put('}'); s.put('}')
    def many(s, b):
        for y in b: s.write(y)
    # -- running --
    def fit(s, n):
        if not LOW <= n <= TOP: raise Stop('integer overflow')
        return n
    def two(s, o, a, b):
        if isinstance(a, float):
            if o == '+': return a + b
            if o == '-': return a - b
            if o == '*': return a * b
            if b: return a / b
            return math.nan if a == 0 or a != a else math.copysign(math.inf, a) * math.copysign(1, b)
        if o in '/%' and b == 0: raise Stop('division by zero')
        if o in ('<<', '>>') and not 0 <= b <= 63: raise Stop('shift amount outside 0..63')
        q = abs(a) // abs(b) * (1 if (a < 0) == (b < 0) else -1) if o in '/%' else 0
        return a & b if o == '&' else a | b if o == '|' else a ^ b if o == '^' else around(a << b) if o == '<<' else a >> b if o == '>>' else a - q * b if o == '%' else s.fit(q if o == '/' else a + b if o == '+' else a - b if o == '-' else a * b)
    def v(s, x, m):
        if id(x) in s.calm: return s.calm[id(x)]
        try: return s.value(x, m)
        except Stop: s.stopped = s.stopped or x; raise
    def value(s, x, m):
        s.fuel -= 1; k = x[0]; v = s.v
        if s.fuel < 0: raise RuntimeError
        if k == 'name': return m[x[1]]
        if k in ('int', 'float', 'bool'): return x[1]
        if k == 'list': return [v(y, m) for y in x[1]]
        if k == 'if': return v(next((y for c, y in x[1] if v(c, m)), x[2]), m)
        if k == 'match': n = v(x[1], m); return v(next((y for a, y in x[2] if a == n), x[3]), m)
        if k == 'do': m[x[1]] = v(x[2], m); return v(x[3], m)
        if k == 'chain':
            a = v(x[2][0], m)
            for o, y in zip(x[1], x[2][1:]):
                if o in ('and', 'or'):
                    if a == (o == 'or'): return a
                    a = v(y, m)
                else: a = s.two(o, a, v(y, m))
            return a
        if k == 'cmp': a, b = v(x[2], m), v(x[3], m); return {'==': a == b, '!=': a != b, '<': a < b, '<=': a <= b, '>': a > b, '>=': a >= b}[x[1]]
        if k == 'not': return not v(x[1], m)
        if k == 'neg': a = v(x[1], m); return -a if isinstance(a, float) else s.fit(-a)
        if k == 'len': return len(v(x[1], m))
        if k == 'at':
            a, i = v(x[1], m), v(x[2], m)
            if not 0 <= i < len(a): raise Stop('index outside the list')
            return a[i]
        if k == 'say': a = v(x[1], m); s.out.append(f'say {a}'); return a
        if k == 'wrap': a, b = v(x[2], m), v(x[3], m); return around(a + b if x[1] == 'wrap_add' else a * b)
        if k == 'float_of': return float(v(x[1], m))
        if k == 'sqrt': a = v(x[1], m); return math.nan if a < 0 or a != a else math.sqrt(a)
        if k == 'int_of':
            a = v(x[1], m)
            if not -2.0 ** 63 <= a < 2.0 ** 63: raise Stop('Float does not fit in Int')
            return int(a)
        ps, var, b, last, line = s.code[x[1]]; own = dict(zip([p for p, _, _ in ps], [v(y, m) for y in x[2]])); back = s.line
        if var: own[var] = m[x[3]]
        s.go(b, own); s.line = line; a = v(last, own); s.line = back
        if var: m[x[3]] = own[var]
        return a
    def go(s, b, m):
        """Runs statements. Gives 'break' or 'continue' if one of them says so."""
        for y in b:
            try: w = s.do(y, m)
            except Stop: s.stopped = s.stopped or y; raise
            if w: return w
    def do(s, y, m):
        if id(y) in s.calm: s.out.append(str(s.calm[id(y)])); return
        k = y[0]; at = s.code[id(y)]; s.line = at[0]; s.fuel -= 1; v = s.v
        if k == 'let': x = v(y[4], m); m[y[1]] = list(x) if y[2] == 'L' else x
        elif k == 'set': x = v(y[2], m); m[y[1]] = list(x) if isinstance(x, list) else x
        elif k == 'op':
            if y[2] == '%': a = m[y[1]]; m[y[1]] = s.two('%', a, v(y[3], m))
            else: x = v(y[3], m); m[y[1]] = s.two(y[2], m[y[1]], x)
        elif k == 'push': x = v(y[2], m); m[y[1]].append(x)
        elif k == 'put':
            x = v(y[3], m)
            if y[2] >= len(m[y[1]]): raise Stop('index outside the list')
            m[y[1]][y[2]] = x
        elif k == 'print': x = v(y[1], m); s.out.append(str(x).lower() if isinstance(x, bool) else number(x) if isinstance(x, float) else str(x))
        elif k == 'skip':
            if v(y[1], m): return y[2]
        elif k == 'for':
            for i in range(y[2], y[3]):
                m[y[1]] = i
                if s.go(y[4], m) == 'break': break
        elif k == 'while':
            m[y[1]] = 0
            while True:
                s.line = at[0]
                if not (m[y[1]] < y[2] and v(y[3], m)): break
                m[y[1]] += 1
                if s.go(y[4], m) == 'break': break
        elif k == 'if!':
            for i, (c, z) in enumerate(y[1]):
                s.line = at[i]
                if v(c, m): break
            else: z = y[2] or []
            if w := s.go(z, m): return w
        else:
            n = v(y[1], m)
            if w := s.go(next((z for a, z in y[2] if a == n), y[3]), m): return w
TYPES = {'I': 'Int', 'F': 'Float', 'B': 'Bool', 'L': 'List[Int]'}
def answer(seed):
    """A program and what it prints: about numbers, or from tests/fuzz.py about texts, lists, maps and types."""
    if seed % 3:
        for more in range(50):
            try: return Numbers(f'{seed} {more}').program()
            except (RuntimeError, OverflowError): pass
    src, want = fuzz.Gen(seed).program(); return src, 'exit 0\n' + want

# ---- edges: every operation where it stops or nearly does ----
EDGE = """fn swap(var place: Int, x: Int) { place = x }
fn number() -> Int! = read_line().otherwise("").parse_int()
fn main() -> ! uses io {
    let what = read_line().otherwise("")
    let a = try number()
    let b = try number()
    match what {
        "+" => print(a + b), "-" => print(a - b), "*" => print(a * b), "/" => print(a / b), "%" => print(a % b), "<<" => print(a << b), ">>" => print(a >> b)
        "&" => print(a & b), "|" => print(a | b), "^" => print(a ^ b), "neg" => print(-a), "wrap_add" => print(wrap_add(a, b)), "wrap_mul" => print(wrap_mul(a, b))
        "at" => print([5, 6, 7][a]), "int" => print(to_int(to_float(a) * 2.0))
        "left" => print((a + 1) & to_int(to_float(b) * 4.0)), "right" => print([a / b, b - 1, [7][a]].len)
        "place" => { var l = [1, 2]
            swap(var l[a], b + 1)
            print(l[a]) }
        "sum" => { var x = a
            x += b
            print(x) }
        _ => print("?")
    }
}
""".replace('fn number() -> Int!', 'fn number() -> Int! uses io')
def edges(d, r):
    """Each case is a run of its own, because a stop ends the program."""
    f = str(Path(d) / 'edge.codi'); Path(f).write_text(EDGE); m = Numbers(0); line = {o: i + 1 for i, l in enumerate(EDGE.splitlines()) for o in re.findall(r'"([^"?]+)" =>', l)}; line['sum'] += 1; line['place'] += 1; cases = []
    for o in line:
        n = [(a, b) for a in EDGES for b in ([-1, 0, 1, 62, 63, 64, 65, LOW] if o in ('<<', '>>') else EDGES if o not in ('neg', 'at', 'int') else [0])]; cases += [(o, a, b) for a, b in r.sample(n, min(len(n), 24))] + [(o, *x) for x in {'at': [(2, 0), (3, 0), (-1, 0)], 'int': [(2 ** 62, 0), (2 ** 62 - 1000, 0), (-2 ** 62, 0)], '/': [(LOW, -1), (LOW, 0), (-7, 2)], '%': [(LOW, -1), (-7, 2), (7, -2)], 'left': [(TOP, TOP), (TOP, 1), (1, TOP), (1, 2)], 'right': [(5, 0), (LOW, -1), (5, LOW), (0, LOW), (0, 1), (5, 1)], 'place': [(5, TOP), (5, 1), (1, TOP), (1, 1)], '>>': [(-5, 1), (LOW, 63), (LOW, 64)]}.get(o, [])]
    def want(o, a, b):
        try: x = m.fit(-a) if o == 'neg' else around(a + b) if o == 'wrap_add' else around(a * b) if o == 'wrap_mul' else m.fit(a + b) if o == 'sum' else None
        except Stop as e: return str(e)
        if x is not None: return x
        if o in ('left', 'right', 'place'): # What stops first is what stands first. A place that is changed comes last.
            for y, *z in {'left': [('+', a, 1), ('int', b * 2, 0)], 'right': [('/', a, b), ('-', b, 1), ('at', a if a == 0 else 9, 0)], 'place': [('+', b, 1), ('at', a if a in (0, 1) else 9, 0)]}[o]:
                if isinstance(w := want(y, *z), str): return w
            return (a + 1) & int(float(b) * 4) if o == 'left' else 3 if o == 'right' else b + 1
        if o == 'at': return a + 5 if 0 <= a < 3 else 'index outside the list'
        if o == 'int': x = float(a) * 2; return int(x) if -2.0 ** 63 <= x < 2.0 ** 63 else 'Float does not fit in Int'
        try: return m.two(o, a, b)
        except Stop as e: return str(e)
    def one(job):
        cmd, name, (o, a, b) = job; w = want(o, a, b); w = (101, '', f'codi: stopped at {f}, line {line[o]}: {w}\n') if isinstance(w, str) else (0, f'{w}\n', '')
        p = subprocess.run(cmd, input=f'{o}\n{a}\n{b}\n'.encode(), capture_output=True, timeout=30); g = (p.returncode, p.stdout.decode(), p.stderr.decode()); return None if g == w else f'{name}: {o} with {a} and {b} gives {g} instead of {w}'
    jobs = []
    for name, cc, flags, web in WAYS + MORE[:1]:
        out = str(Path(d) / f'edge{len(jobs)}{".wasm" if web else ""}'); subprocess.run([CODI, 'build', f, '-o', out, *(['--target', 'web'] if web else [])], check=True, capture_output=True, env={**os.environ, 'CODI_CC': cc, 'CODI_CFLAGS': flags})
        jobs += [(['node', out[:-5] + '.mjs'] if web else [out], name, c) for c in cases]
    with ThreadPoolExecutor(4) as ex: return len(cases), [x for x in ex.map(one, jobs) if x]

# ---- making a fault small ----
def smaller(d, src, bad, seconds):
    """Leaves out lines and then parts of lines for as long as the program still goes wrong."""
    end = time.time() + seconds; f = str(Path(d) / 'small.codi')
    def still(parts, sep):
        Path(f).write_text(sep.join(parts)); return bad(f)
    for split, sep in ((lambda t: t.split('\n'), '\n'), (broken.TOKEN.findall, '')):
        parts = split(src); size = max(1, len(parts) // 2)
        while time.time() < end:
            i = 0; lost = False
            while i < len(parts) and time.time() < end:
                less = parts[:i] + parts[i + size:]
                if less and still(less, sep): parts = less; lost = True
                else: i += size
            if size == 1 and not lost: break
            size = max(1, size // 2)
        src = sep.join(parts)
    return src

def main():
    p = argparse.ArgumentParser(); p.add_argument('--seconds', type=int, default=60); p.add_argument('--seed', type=int, default=1); p.add_argument('--only'); p.add_argument('--keep', default=tempfile.gettempdir()); p.add_argument('--most', type=int, default=5); p.add_argument('--shrink', type=int, default=90); a = p.parse_args(); r = random.Random(a.seed)
    for need in ('gcc', 'clang', 'node', 'wasm-ld'):
        if not shutil.which(need): sys.exit(f'FAIL  the forge needs {need}')
    print(f'seed {a.seed}'); bad = 0; n = dict.fromkeys(('edges', 'shapes', 'too large', 'answers', 'changes', 'refused', 'open'), 0)
    def fail(what, why, src, again=None):
        nonlocal bad; bad += 1; f = Path(a.keep) / f'codi-forge-{a.seed}-{bad}.codi'; f.write_text(src); print(f'FAIL  {what}, saved as {f}\n  {why[:900]}', flush=True)
        if again and a.shrink:
            s = smaller(d, src, again, a.shrink)
            if s != src: g = f.with_name(f.stem + '-small.codi'); g.write_text(s); print(f'  the smallest program that still goes wrong, saved as {g}:\n' + '\n'.join('    ' + l[:300] for l in s.splitlines()[:40]), flush=True)
    with tempfile.TemporaryDirectory() as d:
        f = str(Path(d) / 'p.codi')
        if a.only in (None, 'shapes'):
            n['edges'], wrong = edges(d, r)
            if wrong: fail(f'{len(wrong)} operations at the edge of what fits', '\n  '.join(wrong[:5]), EDGE)
            for what, src, want, must, ways in shapes(r):
                Path(f).write_text(src); no, why = check(f, 10); n['shapes'] += 1
                if not why and no and (must or not re.match(r'error C115: (this (code|type) is nested too deeply|over 500 calls)', no)): why = 'refused: ' + no[:300]
                if not why and not no and ways: why, _ = compare(d, f, ways, f'exit 0\n{number(want) if isinstance(want, float) else want}\n')
                n['too large'] += bool(no)
                if why: fail(what, why, src if len(src) < 1 << 20 else src[:1 << 20])
                if bad >= a.most: break
        end = time.time() + a.seconds; seed = a.seed * 1000003
        while time.time() < end and bad < a.most and a.only != 'shapes':
            seed += 1; src, want = answer(seed); Path(f).write_text(src)
            if a.only in (None, 'answers'):
                ways = WAYS + [random.Random(seed).choice(MORE)]; no, why = check(f); n['answers'] += 1; why = why or no and 'refused: ' + no[:600]
                if not why: why, _ = compare(d, f, ways, want)
                if why:
                    # Without a known answer, only what differs between the builds can be made small.
                    fail(f'program {seed}', why, src, (lambda g: not check(g)[0] and bool(compare(d, g, ways)[0])) if compare(d, f, ways)[0] else None); continue
            if a.only in (None, 'changes'):
                own = [broken.TOKEN.findall(src)]; now = src; took = 0
                for k in range(40):
                    q = random.Random(f'{seed} {k}'); s = broken.nudge(q, now) if q.random() < .8 else broken.damage(q, now, own)
                    Path(f).write_text(s, encoding='utf-8', errors='replace', newline=''); no, why = check(f)
                    if why: fail(f'change {k} of program {seed}', why, s, lambda g: bool(check(g)[1])); break
                    if no: n['refused'] += 1; continue
                    if s == now or re.search(r'\b(write_file|read_file|use)\b', s): continue
                    now = s; took += 1
                    if took % 3: continue
                    n['changes'] += 1; ways = [WAYS[0], random.Random(seed + k).choice([WAYS[1], *MORE[:4]]), WAYS[3]]; why, known = compare(d, f, ways); n['open'] += not known
                    if why: fail(f'change {k} of program {seed}', why, s, lambda g: not check(g)[0] and bool(compare(d, g, ways)[0])); break
    print(f"Codi Forge, seed {a.seed}: {n['edges']} operations at the edge, {n['shapes']} long and deep programs ({n['too large']} refused as too large), {n['answers']} with known answers, {n['changes']} changed ones ({n['open']} without a result to compare) and {n['refused']} refused ones, {bad} problem(s)"); sys.exit(bad > 0)
if __name__ == '__main__': main()
