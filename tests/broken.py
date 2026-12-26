#!/usr/bin/env python3
"""Damages real Codi files at random and checks that the compiler copes.
Usage: tests/broken.py [files] [first seed]. Damaged code must be accepted or refused with a message. The compiler
must not crash or hang, and must not accept code that then fails in the C compiler."""
import json, random, re, resource, shutil, subprocess, sys, tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent; CODI = ROOT / 'target/release/codi'
TOKEN = re.compile(r'//[^\n]*|"(?:\\.|[^"\\\n])*"|\w+|->|=>|[-+*/=!<>]=|<<|>>|\.\.|\s+|.', re.S)
ODD = ['"', '{', '}', '(', ')', '[', ']', '\\', '\n', '\0', '\r', '\t', '.', '..', '?', '!', ',', ';', ':', '=', '-', '_', '$', '@', '#', "'", '`', '//', '"{', '}"', '0x', '0b', '1e', '1e-', '1e999',
    '9223372036854775807', '9223372036854775808', '-9223372036854775808', 'é', '名', '🙂', '\u202e', '\ufeff', 'fn', 'use', 'pub', 'uses', 'uses fs.', 'var', 'let', 'match', 'try', 'catch', 'if', 'else', 'for', 'in', 'while',
    'return', 'fail', 'break', 'continue', 'struct', 'enum', 'const', 'test', 'expect', 'not', 'and', 'or', 'true', 'Int', 'Float', 'Text', 'Bool', 'Nothing', 'List', 'List[', 'Secret[Text]', 'Option', 'Map', 'T', 'main', 'x', '_', '0', '1.5', '"a"', '[]', '{}', 'print', 'expose']

def damage(r, s, other):
    t = TOKEN.findall(s)
    for _ in range(r.choice([1, 1, 1, 2, 3, 8])):
        if not t: t = ['x']
        i, j = r.randrange(len(t)), r.randrange(len(t)); k = r.random()
        if k < .2: del t[i]
        elif k < .3: t.insert(i, t[j])
        elif k < .45: t[i], t[j] = t[j], t[i]
        elif k < .6: t[i] = r.choice(ODD)
        elif k < .7: t.insert(i, r.choice(ODD))
        elif k < .8: t[i] = t[j]
        elif k < .85: w = ''.join(t); return w[:r.randrange(len(w) + 1)] + r.choice(['', '', '\\', '"\\', '"{', '"{"\\', '/', '0x', '1e', '-', '.']) # The file ends anywhere.
        elif k < .88: del t[i:i + r.randrange(1, 30)]
        elif k < .92: # Empties a pair of brackets.
            o = [n for n, x in enumerate(t) if x in '([{' and x]
            if o:
                o = r.choice(o); n, deep = o + 1, 1
                while n < len(t) and deep: deep += (t[n] in ('(', '[', '{')) - (t[n] in (')', ']', '}')); n += 1
                del t[o + 1:n - 1]
        elif k < .95: t[i:i] = r.choice(other)[:r.randrange(1, 60)]
        else: # One character inside a token.
            w = t[i]; n = r.randrange(len(w) + 1); t[i] = w[:n] + r.choice(ODD)[:1] + w[n + r.randrange(2):]
    return ''.join(t)

def nudge(r, s):
    """Small changes that often leave valid code: names swapped for others in the file, and lines moved, repeated or lost."""
    for _ in range(r.choice([1, 1, 2, 3])):
        if r.random() < .7:
            t = TOKEN.findall(s); w = [i for i, x in enumerate(t) if re.match(r'[\w"]', x)]
            if not w: return s
            i = r.choice(w); like = [x for x in (t[k] for k in w) if x[0].isupper() == t[i][0].isupper() and x[0].isdigit() == t[i][0].isdigit()]; t[i] = r.choice(like); s = ''.join(t)
        else:
            l = s.split('\n'); i, j = r.randrange(len(l)), r.randrange(len(l)); k = r.random()
            if k < .4: l.insert(j, l[i])
            elif k < .7: del l[i]
            else: l[i], l[j] = l[j], l[i]
            s = '\n'.join(l)
    return s

def redeclare(r, s):
    """Changes what one declaration says, and leaves the rest of the program as it was: a value, a field, a type or a promise is gone, twice or another one."""
    heads = [m for m in re.finditer(r'^[ ]*(?:pub |export )*(?:fn|struct|enum|interface) [^\n]*', s, re.M)]
    for _ in range(r.choice([1, 1, 1, 2, 3])):
        if not heads: return s
        m = r.choice(heads); t = TOKEN.findall(m[0]); k = r.random(); spans = []; deep = []
        for i, x in enumerate(t): # Every item between commas, in every pair of brackets.
            if x in ('(', '[', '{'): deep.append([i + 1])
            elif x == ',' and deep: spans.append((deep[-1][-1], i, i + 1)); deep[-1].append(i + 1)
            elif x in (')', ']', '}') and deep: spans.append((deep.pop()[-1], i, i))
        spans = [x for x in spans if x[0] < x[1]]; types = [i for i, x in enumerate(t) if x[0].isupper()]
        if k < .55 and spans:
            a, b, end = r.choice(spans); w = r.random(); c, d, _ = r.choice(spans)
            if w < .6: del t[a:end]
            elif w < .8: t[a:a] = t[a:b] + [', ']
            else: t[a:b] = t[c:d]
        elif k < .85 and types: t[r.choice(types)] = r.choice([t[r.choice(types)], 'Int', 'Text', 'List[Int]', 'Nothing', 'Bool', 'Self', 'T', 'Show', 'Order', 'fn(Int) -> Int', 'Secret[Text]', 'Text!'])
        elif k < .93 and '->' in t: i = t.index('->'); del t[i:i + 3]
        else: s = s[:m.start()] + s[m.end():]; heads = [m for m in re.finditer(r'^[ ]*(?:pub |export )*(?:fn|struct|enum|interface) [^\n]*', s, re.M)]; continue
        s = s[:m.start()] + ''.join(t) + s[m.end():]; heads = [m for m in re.finditer(r'^[ ]*(?:pub |export )*(?:fn|struct|enum|interface) [^\n]*', s, re.M)]
    return s

SOUP = 'fn fn main test let let var if if else else while for in match match return fail try catch break and or not true uses use pub export struct enum interface const'.split() + list('((()))[[]]{{{{}}}},,::;..==<>+-*/!?_') + ['=>', '=>', '->', '==', '+=', '..', 'a', 'b', 'x', 'T', 'Some', 'None', 'Int', 'Text', 'List', 'Point', 'print', '1', '2.5', '"t"', '"{a}"', '"', '"{', 'self', '//'] + ['\n'] * 12
def soup(r):
    """A short heap of words and signs, in which almost nothing is where it belongs. Pieces of real code keep it from ending at once."""
    o = []; rate = r.choice([.9, .7, .4])
    for _ in range(r.randrange(1, 30)): o += [r.choice(SOUP)] if r.random() < rate else r.choice(['=> {', '} =>', '{ x } =>', '} } fn g ( ) {', 'fn f ( a : Int ) -> Int {', 'fn main ( ) uses io {', 'match a {', 'Some ( x ) => {', 'if a {', '} else {', 'struct Point {', 'enum E {', 'let a =', 'a . b ( fn ( x ) =', 'for i in 0 .. 5 {', 'interface S {', 'a catch why {']).split()
    return ' '.join(o)
STARTS = ['fn f ( ) { ', 'fn f ( ) { match a { ', 'fn f ( ) { let a = match a { ', 'struct S { ', 'enum E { ', 'interface S { ', '', 'fn f ( ) { if a { ', 'fn f ( ) { a ( ']; FEW = ['{', '}', '(', ')', '=>', 'x', ',', '\n', 'let', 'else', 'fn']
def few(r): return r.choice(STARTS) + ' '.join(r.choice(FEW) for _ in range(r.randrange(2, 7)))
# These made the compiler run for ever once.
KNOWN = ['fn{match v5{w52}=>{', 'fn f ( ) { match a { x } => {']
def heaps(d, count, seed, all=None):
    """Checks many of these. Each gets an answer within two seconds, with a number, and in little memory."""
    def one(i):
        r = random.Random(f'{seed} {i}'); s = all[i] if all else KNOWN[i] if i < len(KNOWN) else few(r) if i % 2 else soup(r); f = Path(d) / f'soup{i}.codi'; f.write_text(s)
        try: p = subprocess.run([CODI, 'check', f, '--json'], capture_output=True, timeout=10, preexec_fn=lambda: resource.setrlimit(resource.RLIMIT_AS, (1 << 30, 1 << 30))); f.unlink()
        except subprocess.TimeoutExpired: f.unlink(); return i, s, 'no answer after 10 seconds'
        if p.returncode == 0: return None
        try: e = json.loads(p.stdout)['errors']
        except ValueError: return i, s, f'ended with {p.returncode}: {p.stderr[-300:]!r}'
        return None if e and not any(x['number'] in ('C000', 'C999') or not x['message'] for x in e) else (i, s, f'a message without a number: {e[:2]}')
    with ThreadPoolExecutor(4) as ex: return [x for x in ex.map(one, range(len(all) if all else count)) if x]

def run(*a, **k): return subprocess.run(a, capture_output=True, timeout=10, **k)

def trouble(top, f, compilers):
    """What went wrong with this file, if anything, and whether it is valid code."""
    try:
        for a in (['check', top], ['format', '--check', f], ['permissions', top]):
            p = run(CODI, *map(str, a)); e = p.stderr.decode(errors='replace')
            if a[0] == 'check': valid = p.returncode == 0
            if p.returncode not in (0, 1, 2) or 'internal error' in e or 'panicked' in e or 'C000' in e or 'C999' in e or p.returncode and not e and a[0] != 'format': return f'{a[0]} ended with {p.returncode}: {e[-300:]}', valid
        c = run(CODI, 'emit-c', str(top), '--tests') if valid and compilers else None
        if c and c.returncode == 0:
            inc = ['-I', str(ROOT / 'third_party/hacl'), '-I', str(ROOT / 'third_party/hacl/include')] if b'Hacl_' in c.stdout else []
            for cc in compilers:
                p = run(*cc, '-std=gnu11', '-w', '-fsyntax-only', *inc, '-x', 'c', '-', input=c.stdout)
                if p.returncode: return f'accepted, but {cc[0]} refused it: ' + p.stderr.decode(errors='replace')[:400], valid
        return '', valid
    except subprocess.TimeoutExpired as e: return f'no answer after 10 seconds: {e.cmd[:2]}', False

def main():
    COUNT, SEED = int(sys.argv[1]) if len(sys.argv) > 1 else 200, int(sys.argv[2]) if len(sys.argv) > 2 else 1
    with tempfile.TemporaryDirectory() as d:
        d = Path(d)
        for n in ('examples', 'tests', 'bench'): shutil.copytree(ROOT / n, d / n)
        files = sorted(p for p in d.rglob('*.codi') if p.stat().st_size < 40000); other = [TOKEN.findall(p.read_text()) for p in files]
        fails, good = [f for f in files if 'fail' in f.parts], [f for f in files if 'fail' not in f.parts]
        compilers = [c for c in (['gcc'], ['clang', '--target=wasm32', '-ffreestanding', '-fbracket-depth=8192']) if shutil.which(c[0])]; bad = took = 0; f = None
        for seed in range(SEED, SEED + COUNT):
            r = random.Random(seed)
            # Valid results are built on for a while, so the damage reaches past the first error.
            if not f or r.random() < .08:
                if f: f.write_bytes(whole)
                f = r.choice(fails if r.random() < .15 else good); whole = f.read_bytes(); base = whole.decode()
            s = (nudge(r, base) if (k := r.random()) < .55 else redeclare(r, base) if k < .75 else damage(r, base, other)).encode()
            if r.random() < .02: n = r.randrange(len(s) + 1); s = s[:n] + bytes([r.randrange(128, 256)]) + s[n:]
            f.write_bytes(s)
            # A part of a bigger program is checked through its main file, unless it can be built by itself.
            top = f if re.search(rb'^(fn main\(|export fn )', whole, re.M) else next((m for m in (f.parent / 'main.codi', f.parent.parent / 'main.codi') if m.exists()), f)
            why, valid = trouble(top, f, compilers)
            if why:
                bad += 1; keep = Path(tempfile.gettempdir()) / f'codi-broken-{seed}.codi'; keep.write_bytes(s); print(f'FAIL case {seed} ({f.relative_to(d)}), saved as {keep}\n  {why}')
            elif valid: took += 1; base = s.decode()
        odd = heaps(d, COUNT * 10, SEED); bad += len(odd)
        for i, s, why in odd[:3]: print(f'FAIL heap {i}: {s!r}\n  {why}')
        print(f'{COUNT} damaged files handled, {took} of them still valid, and {COUNT * 10} heaps of words, {bad} problem(s)'); sys.exit(bad > 0)
if __name__ == '__main__': main()
