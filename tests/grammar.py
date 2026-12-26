#!/usr/bin/env python3
"""Reads Codi with nothing but the grammar in docs/REFERENCE.md, and compares that with the compiler.

The splitting into tokens and the reading are written here a second time, from the text of the reference. So a rule that only the
compiler knows, or only the reference, shows up as a difference. Usage: tests/grammar.py [programs] [seed]"""
import random, re, subprocess, sys, tempfile, threading
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent; CODI = str(ROOT / 'target/release/codi')
WORDS = 'fn struct enum const test let var if else while for in match return fail try catch break continue and or not true false uses expect use pub'.split()
SIGNS = '-> => == != <= >= << >> .. += -= *= /= ( ) [ ] { } , : ; . = < > + - * / % & | ^ ! ?'.split()
HIDDEN = re.compile('[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f\u2028-\u202e\u2066-\u2069]|\r(?!\n)')
class Wrong(Exception): pass

# ---- tokens: (kind, text) ----
def tokens(s):
    out = []; i = 0; open_ = []
    if HIDDEN.search(s): raise Wrong('hidden')
    while i < len(s):
        c = s[i]
        if c == '\n':
            i += 1; last = out[-1] if out else None
            # Rule 104: a line goes on inside ( ) and [ ], after a sign that asks for more, and before a line that starts with a dot.
            if open_ and open_[-1] in '([' or last is None or last[0] == 'newline' or last[0] == 'sign' and last[1] not in (')', ']', '}', '!', '?') or last[0] == 'word' and last[1] in ('and', 'or', 'not'): continue
            out.append(('newline', '\n')); continue
        if c.isspace(): i += 1; continue
        if s.startswith('//', i): i = s.find('\n', i) if '\n' in s[i:] else len(s); continue
        if c in '0123456789':
            m = re.compile(r'0[xb][0-9A-Za-z_]*|[0-9][0-9_]*(\.[0-9][0-9_]*)?(e-?[0-9]+|e-)?').match(s, i); t = m[0].replace('_', '')
            if t[:2] in ('0x', '0b'):
                try: n = int(t[2:], 16 if t[1] == 'x' else 2)
                except ValueError: raise Wrong('number')
                if n > 2**63 - 1 or t[2:3] in '+-': raise Wrong('number')
                out.append(('number', t))
            elif m[1] or m[2]:
                try: x = float(t)
                except ValueError: raise Wrong('decimal')
                if x == float('inf'): raise Wrong('decimal')
                out.append(('decimal', t))
            else:
                if int(t) > 2**63 - 1: raise Wrong('number')
                out.append(('number', t))
            i = m.end(); continue
        if c == '_' or c.isalpha():
            j = i
            while j < len(s) and (s[j] == '_' or s[j].isalnum()): j += 1
            if not s[i:j].isascii(): raise Wrong('name')
            out.append(('word', s[i:j])); i = j; continue
        if c == '"':
            i += 1; plain = True
            while True:
                if i >= len(s) or s[i] == '\n': raise Wrong('text')
                if s[i] == '"': i += 1; break
                if s[i] == '\\':
                    if n := re.compile(r'\\u\{([0-9A-Fa-f]{1,6})\}').match(s, i):
                        if int(n[1], 16) > 0x10ffff or 0xd800 <= int(n[1], 16) < 0xe000: raise Wrong('escape')
                        i = n.end(); continue
                    if s[i + 1:i + 2] not in tuple('ntr0"\\{}'): raise Wrong('escape')
                    i += 2; continue
                if s[i] != '{': i += 1; continue
                plain = False; j = i = i + 1; deep = 1; quoted = False
                while j < len(s) and s[j] != '\n':
                    if s[j] == '\\' and quoted: j += 1
                    elif s[j] == '"': quoted = not quoted
                    elif not quoted and s[j] == '{': deep += 1
                    elif not quoted and s[j] == '}':
                        deep -= 1
                        if not deep: break
                    j += 1
                if deep or j >= len(s): raise Wrong('text')
                if not reads(s[i:j], 'Inside'): raise Wrong('inside')
                i = j + 1
            out.append(('plain' if plain else 'quoted', '')); continue
        x = next((x for x in SIGNS if s.startswith(x, i)), None)
        if not x: raise Wrong('sign')
        if x in ('(', '[', '{'): open_.append(x)
        elif x in (')', ']', '}'):
            if not open_ or open_.pop() + x not in ('()', '[]', '{}'): raise Wrong('bracket')
        elif x == '.':
            while out and out[-1][0] == 'newline': out.pop()
        out.append(('sign', x)); i += len(x)
    if open_: raise Wrong('bracket')
    return out + [('newline', '\n'), ('end', '')]

# ---- the grammar, read from the document ----
def grammar():
    doc = (ROOT / 'docs/REFERENCE.md').read_text(); return re.search(r'```grammar\n(.*?)```', doc, re.S)[1]
def rules(text):
    """Each rule as a tree: ('/', ...), ('seq', ...), ('*+?&!', x), ('is', word) or ('rule', name)."""
    out = {}
    for name, body in re.findall(r'^(\w+) += (.*(?:\n[ ]+.*)*)', text, re.M):
        t = re.findall(r"'[^']+'|\w+|[/()*+?&!]", body); i = 0
        def choice():
            nonlocal i; l = [seq()]
            while i < len(t) and t[i] == '/': i += 1; l.append(seq())
            return l[0] if len(l) == 1 else ('/', l)
        def seq():
            nonlocal i; l = []
            while i < len(t) and t[i] not in '/)': l.append(one())
            return l[0] if len(l) == 1 else ('seq', l)
        def one():
            nonlocal i; x = t[i]; i += 1
            if x in '&!': return (x, one())
            if x == '(': r = choice(); assert t[i] == ')', name; i += 1
            else: r = ('is', x[1:-1]) if x[0] == "'" else ('rule', x)
            while i < len(t) and t[i] in '*+?': r = (t[i], r); i += 1
            return r
        out[name] = choice(); assert i == len(t), name
    return out
KINDS = {'Number': lambda k, t: k == 'number', 'Decimal': lambda k, t: k == 'decimal', 'Quoted': lambda k, t: k in ('plain', 'quoted'), 'Plain': lambda k, t: k == 'plain', 'Newline': lambda k, t: k == 'newline', 'End': lambda k, t: k == 'end',
    'word': lambda k, t: k == 'word' and t not in WORDS, 'small': lambda k, t: k == 'word' and t not in WORDS and not 'A' <= t[0] <= 'Z', 'Capital': lambda k, t: k == 'word' and 'A' <= t[0] <= 'Z', 'Mixed': lambda k, t: k == 'word' and 'A' <= t[0] <= 'Z' and re.search('[a-z]', t)}
RULES = {}; READ = {}
def build():
    """Turns the rules into functions, each from a place in the tokens to the place behind it, or None."""
    READ.clear()
    def f(x):
        k, a = x
        if k == 'is': return lambda t, i, m: i + 1 if t[i][1] == a and t[i][0] in ('word', 'sign') else None
        if k == 'rule' and a in KINDS: k = KINDS[a]; return lambda t, i, m: i + 1 if k(*t[i]) else None
        if k == 'rule':
            def rule(t, i, m):
                j = m.get((a, i), 0)
                if j == 0: j = m[a, i] = READ[a](t, i, m)
                return j
            return rule
        if k in ('seq', '/'):
            l = [f(y) for y in a]
            def seq(t, i, m):
                for g in l:
                    i = g(t, i, m)
                    if i is None: return None
                return i
            def first(t, i, m):
                for g in l:
                    j = g(t, i, m)
                    if j is not None: return j
            return seq if k == 'seq' else first
        g = f(a)
        if k == '?': return lambda t, i, m: i if (j := g(t, i, m)) is None else j
        if k == '&': return lambda t, i, m: i if g(t, i, m) is not None else None
        if k == '!': return lambda t, i, m: i if g(t, i, m) is None else None
        def more(t, i, m):
            n = 0
            while (j := g(t, i, m)) is not None and j > i: i = j; n += 1
            return i if n or k == '*' else None
        return more
    for n, x in RULES.items(): READ[n] = f(x)
def reads(s, start='Program'):
    """Does the grammar accept this?"""
    try: t = tokens(s)
    except Wrong: return False
    return READ[start](t, 0, {}) == len(t)

# ---- programs made from the grammar ----
class Maker:
    """Follows the rules at random. Signs such as & and ! only choose between readings, so what comes out is asked about like anything else."""
    least = {} # How many steps the shortest way through a rule takes.
    def __init__(s, r): s.r = r; s.out = []
    @classmethod
    def far(c, x):
        k, a = x
        if k in 'is*?&!' or k == 'rule' and a in KINDS: return 0
        if k == 'seq': return max(map(c.far, a), default=0)
        if k == '/': return min(map(c.far, a))
        return c.far(a) if k == '+' else c.least.get(a, 10**6)
    @classmethod
    def measure(c):
        for _ in range(60):
            for n, x in RULES.items(): c.least[n] = min(c.least.get(n, 10**6), c.far(x) + 1)
    way = {} # How many rules lie between two rules, at least.
    @classmethod
    def leads(c, x, goal):
        k, a = x
        if k in '&!' or k == 'is': return 10**6
        if k == 'rule': return 0 if a == goal else c.way.get((a, goal), 10**6) + 1
        return min(c.leads(y, goal) for y in a) if k in ('seq', '/') else c.leads(a, goal)
    @classmethod
    def ways(c):
        for g in list(RULES) + list(KINDS):
            for _ in range(12):
                for n, x in RULES.items(): c.way[n, g] = min(c.way.get((n, g), 10**6), c.leads(x, g))
    def aim(s, x, goal):
        """The shortest program that has this rule in it. Only the part for the rule itself is made at random."""
        k, a = x
        if k == 'rule' and a == goal: s.make(x, s.r.choice([5, 15, 20, 22, 24, 26])); return True
        if s.leads(x, goal) >= 10**6: s.make(x, 99); return False
        if k == 'rule': return s.aim(RULES[a], goal)
        if k == 'seq':
            best = min(a, key=lambda y: s.leads(y, goal)); did = False
            for y in a:
                if y is best and not did: did = s.aim(y, goal)
                else: s.make(y, 99)
            return did
        return s.aim(min(a, key=lambda y: s.leads(y, goal)) if k == '/' else a, goal)
    def make(s, x, d):
        k, a = x; r = s.r; end = d > 25
        if k == 'is': s.out.append(a)
        elif k == 'seq': [s.make(y, d) for y in a]
        elif k == '/': s.make(r.choice([y for y in a if not end or s.far(y) == s.far(x)]), d)
        elif k == '?': [s.make(a, d) for _ in range(not end and r.random() < .5)]
        elif k in '*+': [s.make(a, d) for _ in range((k == '+') + (0 if end else r.choice([0, 0, 1, 1, 2])))]
        elif k in '&!': pass
        elif a == 'Quoted' and not end and r.random() < .7:
            m = Maker(r); m.make(('rule', 'Inside'), d + 2); t = ' '.join(m.out); s.out.append('"a{' + t + '}"' if '\n' not in t else '"a"')
        elif a in KINDS: s.out.append({'Number': r.choice(['0', '7', '0x1f']), 'Decimal': '1.5', 'Quoted': '"a"', 'Plain': '"a"', 'Newline': '\n', 'End': '', 'word': r.choice(['a', 'B']), 'small': r.choice(['a', 'b', '_', 'self', 'export', 'interface']), 'Capital': r.choice(['A', 'A', 'Ab', 'Ab', 'T', 'Int', 'Float', 'Bool', 'Text', 'List', 'Secret', 'Nothing']), 'Mixed': 'Ab'}[a])
        else: s.make(RULES[a], d + 1)
    def near(s):
        """What was made, with one word gone, twice, moved or another one."""
        t = [x for x in s.out if x] or ['a']; r = s.r; i = r.randrange(len(t)); k = r.random(); any_ = lambda: r.choice(WORDS + SIGNS + ['a', 'A', 'Ab', '1', '1.5', '"a"', '"a{b}"', '"\\u{41}"', '"\\u{d800}"', '"\\u{4"', '\x1b', '"\u202e"', '\n', 'self', 'export', 'interface', 'Nothing', 'List', 'Int', '_', '-'])
        if k < .35: del t[i]
        elif k < .5: t[i:i] = [t[i]]
        elif k < .6: j = r.randrange(len(t)); t[i], t[j] = t[j], t[i]
        elif k < .8: t[i] = any_()
        else: t[i:i] = [any_()]
        s.out = t

def example(r, short, goals):
    import broken
    k = r.random()
    if k < .8:
        m = Maker(r); m.aim(('rule', 'Program'), r.choice(goals))
        if k > .4: [m.near() for _ in range(r.choice([1, 1, 2]))]
        return ' '.join(m.out)
    return broken.nudge(r, r.choice(short)) if k < .95 else broken.damage(r, r.choice(short), r.choice(short))
def compiler(files):
    """Which of these files the compiler can read."""
    p = subprocess.run([CODI, 'format', '--check', *map(str, files)], capture_output=True, text=True, timeout=120)
    if 'panicked' in p.stderr or p.returncode not in (0, 1): print('FAIL  the compiler crashed', p.stderr[:400]); sys.exit(1)
    return set(re.findall(r'^  --> (.*?):\d+:\d+$', p.stderr, re.M)), set(re.findall(r'internal error.*', p.stderr)), p.stderr
# These are about more than how code is written down. The reference has rules of their own for them.
BEYOND = r'nested too deeply|is listed twice|over 500 calls'
def main():
    RULES.update(rules(grammar())); build(); Maker.measure(); Maker.ways(); n = int(sys.argv[1]) if len(sys.argv) > 1 else 3000; r = random.Random(sys.argv[2] if len(sys.argv) > 2 else '1'); bad = 0; count = [0, 0]
    real = [f for f in sorted(ROOT.rglob('*.codi')) if 'target' not in f.parts and ' ' not in str(f)]; texts = [f.read_text() for f in real]; short = [t for t in texts if len(t) < 6000]
    with tempfile.TemporaryDirectory() as d:
        def ask(batch):
            nonlocal bad
            files = [Path(d) / f'{i}.codi' for i in range(len(batch))]; [f.write_text(t) for f, t in zip(files, batch)]; no, inner, said = compiler(files)
            if inner: bad += 1; print('FAIL ', *list(inner)[:2])
            for f, t in zip(files, batch):
                a, b = str(f) not in no, reads(t); count[a] += 1
                if a == b or not a and re.search(BEYOND, '\n'.join(re.findall(r'error [^\n]*\n  --> ' + re.escape(str(f)), said))): continue
                bad += 1
                if bad < 6: Path(f'/tmp/grammar{bad}.codi').write_text(t); print(f'FAIL  the {"compiler" if a else "grammar"} takes this and the {"grammar" if a else "compiler"} does not: /tmp/grammar{bad}.codi\n' + '\n'.join(re.findall(r'(?:error [^\n]*\n  --> ' + re.escape(str(f)) + r'[^\n]*\n[^\n]*)', said)[:2]))
        # Characters by their number: right at the limits, and just beyond them.
        marks = [r'\u{0}', r'\u{10ffff}', r'\u{10FFFF}', r'\u{110000}', r'\u{d7ff}', r'\u{d800}', r'\u{dfff}', r'\u{e000}', r'\u{000041}', r'\u{0000041}', r'\u{}', r'\u{g}', r'\u{ 41}', r'\u{41 }', r'\u{+41}', r'\u41', r'\u', r'\U{41}', r'\u{41']
        ask(texts + [f'fn main() uses io {{\n    print("a{x}b")\n}}\n' for x in marks] +
            # A function without a name goes on as far as it can, so what follows it belongs to it, and is a second comparison.
            [f'fn f() = {x}\n' for x in ('fn() = 1 < 2 < 3', 'fn() = 1 < [{}] <= -[3]', 'fn() = 1 < 2', '(fn() = 1 < 2) < 3', '1 == 2 == 3', 'not 1 < 2 < 3', '1 < 2 and 2 < 3')]); batch = []; goals = list(RULES) + list(KINDS); goals.remove('Inside')
        for i in range(n):
            batch.append(example(r, short, goals))
            if len(batch) == 200 or i == n - 1: ask(batch); batch = []
    print(f'{count[0] + count[1]} files read twice, {count[1]} of them well formed, {bad} difference(s)'); return bad
if __name__ == '__main__':
    sys.setrecursionlimit(200000); threading.stack_size(512 << 20); out = []; t = threading.Thread(target=lambda: out.append(main())); t.start(); t.join(); sys.exit(1 if not out or out[0] else 0)
