#!/usr/bin/env python3
"""Reads and writes many numbers in Codi, natively and on the web, and compares both with Python. Usage: tests/floats.py [how many] [seed]"""
import random, re, struct, subprocess, sys, tempfile
from decimal import Decimal, getcontext
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent; CODI = ROOT / 'target/release/codi'; many, seed = int(sys.argv[1]) if len(sys.argv) > 1 else 5000, int(sys.argv[2]) if len(sys.argv) > 2 else 1
R = random.Random(seed); getcontext().prec = 1200; bits = lambda f: struct.pack('>d', f); at = lambda n: struct.unpack('>d', struct.pack('>Q', n))[0]
PROGRAM = '''fn main() uses io {
    while true {
        let t = match read_line() { Some(l) => l, None => return }
        print("{t.parse_float() catch why { print(why); continue }}")
    }
}
'''
def digits(n): return ''.join(R.choice('0123456789') for _ in range(n))
def finite(): return at(R.getrandbits(63) % 0x7FF0000000000000)
def cases():
    yield from ('', '.', '+', '-', '-.', '+.e1', 'e', 'e1', '1e', '1e+', '1e-', '1.e1', '.1e1', '1..2', '1.2.3', '--1', '+-1', 'NaN', 'nan', 'inf', '-Infinity', '0x10', '0b1', '1f', '1_000', '1,5', '1 ', ' 1', '\t1', '1\0', '１', '٣', '1e400', '-1e400', '1e-400', '1e99999999999999999999', '1e-99999999999999999999', '0e99999999999999999999', '-0', '0', '00012.50', '9007199254740993', '1.7976931348623158e308', '1.7976931348623159e308', '2.4703282292062327e-324', '2.4703282292062328e-324', '0.' + '0' * 400 + '1', '1' + '0' * 308, '1' + '0' * 309, '9' * 400, '0.1' + '0' * 5000 + '1')
    for e in range(-1074, 1024): yield repr(2.0 ** e)  # the space between numbers changes at each of these
    for e in range(-30, 30): yield from (f'1e{e}', f'{R.randrange(1, 10 ** 6)}e{e}')
    for _ in range(many):
        k = R.randrange(6)
        if k == 0: yield repr(finite())
        elif k == 1: f = finite(); yield format((Decimal(f) + Decimal(at(struct.unpack('>Q', bits(f))[0] + 1 if f < 1.7e308 else 1))) / 2, 'E')[:R.choice((900, 25, 40))]  # halfway, or just beside it
        elif k == 2: yield R.choice(('', '-', '+')) + digits(R.randrange(20)) + R.choice(('', '.')) + digits(R.randrange(20)) + R.choice(('', f'e{R.randrange(-340, 340)}'))
        elif k == 3: yield str(R.randrange(-10 ** 20, 10 ** 20))
        elif k == 4: yield f'{R.uniform(-1000, 1000):.{R.randrange(12)}f}'
        else: yield ''.join(R.choice('0123456789+-.eE') for _ in range(R.randrange(1, 9)))
texts = [t for t in cases() if '\n' not in t]
def want(t):
    if not re.fullmatch(r'[+-]?([0-9]+\.?[0-9]*|\.[0-9]+)([eE][+-]?[0-9]+)?', t): return f"'{t}' is not a number"
    f = float(t); return 'number is too large for Float' if f in (float('inf'), float('-inf')) else f
def figures(s): m = re.fullmatch(r'-?([0-9]+)\.?([0-9]*)(?:e[+-]?[0-9]+)?', s); return (m[1] + m[2]).strip('0') if m else None
bad = 0
with tempfile.TemporaryDirectory() as d:
    d = Path(d); (d / 'n.codi').write_text(PROGRAM); subprocess.run([CODI, 'build', d / 'n.codi', '-o', d / 'n'], check=True, capture_output=True); subprocess.run([CODI, 'build', d / 'n.codi', '--target', 'web', '-o', d / 'n.wasm'], check=True, capture_output=True)
    got = [subprocess.run(c, input='\n'.join(texts + ['']).encode(), capture_output=True, timeout=300).stdout.decode().split('\n')[:-1] for c in ([d / 'n'], ['node', d / 'n.mjs'])]
    if any(len(g) != len(texts) for g in got): print('FAIL  lines are missing', len(texts), *map(len, got)); sys.exit(1)
    for t, n, w in zip(texts, *got):
        x = want(t); good = n == w and (n == x if isinstance(x, str) else figures(n) is not None and bits(float(n)) == bits(x) and figures(n) == figures(repr(x)))
        if not good: bad += 1; print(f'FAIL  {t[:80]!r}: native {n[:80]}, web {w[:80]}, wanted {x if isinstance(x, str) else repr(x)}') if bad <= 12 else None
print(f'{len(texts)} numbers read and written like Python does, natively and on the web, {bad} different'); sys.exit(bad > 0)
