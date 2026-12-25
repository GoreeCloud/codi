#!/usr/bin/env python3
"""Writes random Codi programs, predicts their output with a Python model, and compares.
Usage: tests/fuzz.py [programs] [first seed]. Checks values, leaks, and (with gcc) memory errors."""
import copy, os, random, subprocess, sys, tempfile
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); CODI = os.path.join(ROOT, 'target/release/codi')

PRELUDE = r'''interface Item {
    fn label(self) -> Text
    fn add(var self, t: Text)
}
struct Rec: Item + Show + Order { name: Text, tags: List[Text], n: Int }
fn Rec.label(r: Rec) -> Text = if r.tags.len > 0 { r.tags[0] } else { r.name }
fn Rec.add(var r: Rec, t: Text) { r.tags.push(t) }
fn Rec.show(r: Rec) -> Text = "{r.name}:{show(r.tags)}:{r.n}"
fn Rec.before(r: Rec, other: Rec) -> Bool = r.name < other.name
fn label_of[T: Item](x: T) -> Text = x.label()
fn add_to[T: Item](var x: T, t: Text) -> T { let old = x
    x.add(t)
    return old }
fn later[T: Order](a: T, b: T) -> T = if a < b { b } else { a }
enum Shape { Empty, Word(Text), Many(List[Text], Int), Pair(Shape, Shape) }
fn show(l: List[Text]) -> Text = "[" + l.join(",") + "]"
fn showg(g: List[List[Text]]) -> Text { var o = ""
    for l in g { o += show(l) }
    return o }
fn showr[T: Show](r: T) -> Text = "{r}"
fn shows(s: Shape) -> Text = match s { Empty => "-", Word(t) => t, Many(l, n) => show(l) + text(n), Pair(a, b) => "(" + shows(a) + " " + shows(b) + ")" }
fn same(l: List[Text]) -> List[Text] = l
fn tail(l: List[Text], t: Text) -> List[Text] { var o = l
    o.push(t)
    return o }
fn keepall(l: List[Text]) -> List[Text] { let o = l
    return o }
struct Wrap { g: List[List[Text]] }
fn wrap(g: List[List[Text]]) -> Wrap = Wrap { g: g }
fn showm(m: Map[Text, List[Text]]) -> Text { var o = "\{"
    for e in m.entries() { o += e.key + "=" + show(e.value) + ";" }
    return o + "\}" }
fn extend(var l: List[Text], more: List[Text]) { for x in more { l.push(x) } }
fn replace[T](var a: T, b: T) -> T { let old = a
    a = b
    return old }
fn put(var m: Map[Text, List[Text]], k: Text, v: List[Text]) -> Map[Text, List[Text]] { let old = m
    m.set(k, v)
    return old }
fn empty() -> Map[Text, List[Text]] = Map.new()
fn pick[T](l: List[T], other: T) -> T = l.last().otherwise(other)
fn first(r: Rec) -> Text = if r.tags.len > 0 { r.tags[0] } else { r.name }
fn keep(s: Shape, l: List[Text]) -> Shape = match s { Many(x, n) => Shape.Many(x, n + 1), Pair(a, b) => a, _ => Shape.Many(l, l.len) }
fn may(l: List[Text], n: Int) -> List[Text]! { let held = "h{n}"
    if n % 3 == 0 { fail held + "!" }
    return tail(l, held) }
'''
# A model value: int, str, list, dict (Rec) or tuple (Shape).
def show(l): return '[' + ','.join(l) + ']'
def showg(g): return ''.join(map(show, g))
def showr(r): return f"{r['name']}:{show(r['tags'])}:{r['n']}"
def showm(m): return '{' + ''.join(f'{k}={show(v)};' for k, v in m.items()) + '}'
def shows(s): return {'E': lambda: '-', 'W': lambda: s[1], 'M': lambda: show(s[1]) + str(s[2]), 'P': lambda: f'({shows(s[1])} {shows(s[2])})'}[s[0]]()
def keep(s, l): return ('M', s[1], s[2] + 1) if s[0] == 'M' else s[1] if s[0] == 'P' else ('M', l, len(l))
SHOW = {'T': lambda c: c, 'L': lambda c: f'show({c})', 'G': lambda c: f'showg({c})', 'R': lambda c: f'showr({c})', 'S': lambda c: f'shows({c})', 'M': lambda c: f'showm({c})', 'I': lambda c: f'text({c})', 'F': lambda c: f'show({c}())'}
PSHOW = {'T': str, 'L': show, 'G': showg, 'R': showr, 'S': shows, 'M': showm, 'I': str, 'F': show}
TY = {'T': 'Text', 'L': 'List[Text]', 'G': 'List[List[Text]]', 'R': 'Rec', 'S': 'Shape', 'M': 'Map[Text, List[Text]]', 'I': 'Int', 'F': 'fn() -> List[Text]'}
class Gen:
    """Builds code and its result together: each method returns Codi source and runs the same step on the model."""
    def __init__(s, seed): s.r = random.Random(seed); s.vars = {}; s.frozen = []; s.out = []; s.k = 0; s.lines = []; s.inexpr = 0; s.recent = []
    def new(s, p='v'): s.k += 1; return f'{p}{s.k}'
    def pick(s, t): v = [n for n, x in s.vars.items() if x[0] == t]; return s.r.choice(v) if v else None
    def mut(s, t):
        v = [n for n, x in s.vars.items() if x[0] == t and x[2] and n not in s.frozen]
        hot = [n for n in v if n in s.recent[-3:]]  # prefer what the surrounding expression has just read
        return s.r.choice(hot if hot and s.r.random() < .8 else v) if v else None
    def e(s, t, d=0):
        r = s.r; c = r.random(); v = s.pick(t)
        if v and c < (0.35 if d < 3 else 0.9): s.recent.append(v); return v, copy.deepcopy(s.vars[v][1])
        if d < 3 and c < 0.5 and s.inexpr < 2:  # a block that changes something, then gives a value
            keepv = set(s.vars); s.inexpr += 1; st = s.change(d + 1); x, y = s.e(t, d + 1); s.inexpr -= 1
            for n in set(s.vars) - keepv: del s.vars[n]
            return '{ ' + st + '; ' + x + ' }', y
        deep = d >= 3
        if t == 'F':  # A stored function. It copies what it uses, so the model only has to remember its answer.
            if deep: return 'fn() = ["f"]', ['f']
            return s.fn('L', d, None)
        if d < 3 and c < 0.58 and s.inexpr < 2:  # a function made and called at once: it is made before its argument is worked out
            old = copy.deepcopy(s.vars); pt = s.r.choice('TLGRSMF'); a, b = s.e(pt, d + 1); now = s.vars; s.vars = old
            x, y = s.fn(t, d, (pt, b)); s.vars = now; return f'({x})({a})', y
        if t == 'I':
            if deep or c < .7: n = r.randrange(9); return str(n), n
            x, y = s.e('L', d + 1); return f'{P(x)}.len', len(y)
        if t == 'T':
            k = 0 if deep else r.randrange(9)
            if k == 0: w = r.choice(['a', 'bc', 'd']); return f'"{w}"', w
            if k == 1: x, y = s.e('I', d + 1); return f'"t{{{x}}}"', f't{y}'
            if k == 2: x, y = s.e('T', d + 1); a, b = s.e('T', d + 1); return f'({P(x)} + {P(a)})', y + b
            if k == 3: x, y = s.e('T', d + 1); a, b = s.e('T', d + 1); return f'"<{{{x}}}|{{{a}}}>"', f'<{y}|{b}>'
            if k == 4: x, y = s.e('R', d + 1); return f'{s.r.choice(["first", "label_of"])}({x})', y['tags'][0] if y['tags'] else y['name']
            if k == 5: x, y = s.e('R', d + 1); return (f'{P(x)}.name', y['name']) if s.r.random() < .5 else (f'"{{{x}}}"', showr(y))
            if k == 6: x, y = s.e('L', d + 1); a, b = s.e('T', d + 1); return f'{P(x)}.join({a})', b.join(y)
            if k == 7:
                n = s.mut('L')
                if n and s.vars[n][1]: return f'{n}.pop()', s.vars[n][1].pop()
            x, y = s.e('T', d + 1); return f'({x} + "xy").slice(1, 2)', (y + 'xy')[1:2]
        if t == 'L':
            k = 0 if deep else r.randrange(16)
            if k >= 14 or k == 11 and s.pick('F'): x, y = s.e('F', d + 1); return f'{P(x)}()', y
            if k == 12:
                x, y = s.e('L', d + 1); v = s.pick('T')
                if v: w = s.vars[v][1]; return f'{P(x)}.map(fn(z) = z + {v})', [z + w for z in y]
                return f'{P(x)}.sorted_by(fn(a, b) = a > b)', sorted(y, reverse=True)
            if k == 13: x, y = s.e('L', d + 1); return f'{P(x)}.filter(fn(z) = z.len > 1)', [z for z in y if len(z) > 1]
            if k == 8: x, y = s.e('M', d + 1); a, b = s.e('T', d + 1); m, n = s.e('L', d + 1); return f'{P(x)}.get({a}).otherwise({m})', y.get(b, n)
            if k == 9: x, y = s.e('G', d + 1); a, b = s.e('L', d + 1); return f'pick({x}, {a})', y[-1] if y else b
            if k == 10: x, y = s.e('M', d + 1); return f'{P(x)}.keys()', list(y)
            if k <= 1:
                xs = [s.e('T', d + 1) for _ in range(r.randrange(1, 4))]; return '[' + ', '.join(x for x, _ in xs) + ']', [y for _, y in xs]
            if k == 2: x, y = s.e('L', d + 1); return f'same({x})', y
            if k == 3: x, y = s.e('L', d + 1); a, b = s.e('T', d + 1); return f'tail({x}, {a})', y + [b]
            if k == 4: x, y = s.e('R', d + 1); return f'{P(x)}.tags', y['tags']
            if k == 5: x, y = s.e('T', d + 1); n = r.randrange(3); return f'[{x}; {n}]', [y] * n
            if k == 6:
                x, y = s.e('L', d + 1); a, b = s.e('I', d + 1)
                if b % 3: return f'(may({x}, {a}) catch [])', y + [f'h{b}']
                return f'(may({x}, {a}) catch why {{ [why, why + "?"] }})', [f'h{b}!', f'h{b}!?']
            x, y = s.e('T', d + 1); return f'({x} + ",q").split(",")', (y + ',q').split(',')
        if t == 'G':
            if not deep and r.random() < .3: x, y = s.e('L', d + 1); n = r.randrange(1, 3); return f'[{x}; {n}]', [list(y) for _ in range(n)]
            xs = [s.e('L', d + 1) for _ in range(r.randrange(1, 3))]; return '[' + ', '.join(x for x, _ in xs) + ']', [y for _, y in xs]
        if t == 'R':
            k = 9 if deep else r.randrange(10)
            if k == 0: x, y = s.e('R', d + 1); a, b = s.e('R', d + 1); return f'later({x}, {a})', b if y['name'] < b['name'] else y
            if k == 1: x, y = s.e('R', d + 1); a, b = s.e('R', d + 1); m, n = s.e('R', d + 1); l = sorted([y, b, n], key=lambda v: v['name']); return f'[{x}, {a}, {m}].sorted()[1]', l[1]
            if k == 2 and (n := s.mut('R')):
                a, b = s.e('T', d + 1)
                if n in s.vars: old = copy.deepcopy(s.vars[n][1]); s.vars[n][1]['tags'].append(b); return f'add_to(var {n}, {a})', old
            a, b = s.e('T', d + 1); x, y = s.e('L', d + 1); m, n = s.e('I', d + 1); return f'Rec {{ name: {a}, tags: {x}, n: {m} }}', {'name': b, 'tags': y, 'n': n}
        if t == 'M':
            if not deep and (n := s.mut('M')) and r.random() < .4:
                a, b = s.e('T', d + 1); x, y = s.e('L', d + 1)
                if n in s.vars: old = copy.deepcopy(s.vars[n][1]); s.vars[n][1][b] = y; return f'put(var {n}, {a}, {x})', old
            return 'empty()', {}
        k = r.randrange(2) if deep else r.randrange(5)
        if k == 0: return 'Shape.Empty', ('E',)
        if k == 1: x, y = s.e('T', d + 1); return f'Shape.Word({x})', ('W', y)
        if k == 2: x, y = s.e('L', d + 1); a, b = s.e('I', d + 1); return f'Shape.Many({x}, {a})', ('M', y, b)
        if k == 3: x, y = s.e('S', d + 1); a, b = s.e('S', d + 1); return f'Shape.Pair({x}, {a})', ('P', y, b)
        x, y = s.e('S', d + 1); a, b = s.e('L', d + 1); return f'keep({x}, {a})', keep(y, b)
    def fn(s, t, d, arg):
        """A function without a name that gives a value of type `t`. It can read everything around it and change only its own."""
        keepf, keepv = s.frozen, dict(s.vars); s.frozen = list(s.vars); s.inexpr += 1; head = 'fn()'
        if arg: p = s.new('p'); s.vars[p] = [arg[0], copy.deepcopy(arg[1]), False]; head = f'fn({p}: {TY[arg[0]]})'
        if s.r.random() < .5: x, y = s.e(t, d + 1); code = f'{head} = {x}'
        else:
            qt = s.r.choice('TLGRSM'); q = s.new('q'); x, y = s.e(qt, d + 1); s.vars[q] = [qt, y, True]; st = [f'var {q}: {TY[qt]} = {x}'] + [s.change(d + 1) for _ in range(s.r.randrange(1, 3))]
            x, y = s.e(t, d + 1); code = f'{head} -> {TY[t]} {{ ' + '; '.join(st) + f'; return {x} }}'
        s.frozen = keepf; s.inexpr -= 1; s.vars = {n: v for n, v in s.vars.items() if n in keepv}; return code, y
    def change(s, d=0):
        """One statement that changes a variable."""
        for _ in range(8):
            k = s.r.randrange(13); V = s.vars
            if k <= 2:
                t = s.r.choice('TLGRSMF'); n = s.mut(t)
                if n: x, y = s.e(t, d); V[n][1] = y; return f'{n} = {x}'
            if k == 3 and (n := s.mut('L')): x, y = s.e('T', d); V[n][1].append(y); return f'{n}.push({x})'
            if k == 4 and (n := s.mut('T')) and len(V[n][1]) < 200: x, y = s.e('T', d); V[n][1] += y; return f'{n} += {x}'
            if k == 5 and (n := s.mut('G')):
                x, y = s.e('T', d); g = V[n][1]
                c = [(i, j) for i in range(len(g)) for j in range(len(g[i]))]
                if c: i, j = s.r.choice(c); op = s.r.choice(['=', '+=']); g[i][j] = y if op == '=' else g[i][j] + y; return f'{n}[{i}][{j}] {op} {x}'
                g.append([y]); return f'{n}.push([{x}])'
            if k == 6 and (n := s.mut('R')):
                if s.r.random() < .5: x, y = s.e('T', d); V[n][1]['tags'].append(y); return f'{n}.tags.push({x})'
                x, y = s.e('T', d); V[n][1]['name'] = y; return f'{n}.name = {x}'
            if k == 7 and (n := s.mut('L')):
                x, y = s.e('T', d)
                if V[n][1]: i = s.r.randrange(len(V[n][1])); V[n][1][i] = y; return f'{n}[{i}] = {x}'
                V[n][1].append(y); return f'{n}.push({x})'
            if k == 8 and (n := s.mut('G')) and V[n][1]:
                x, y = s.e('L', d)
                if V[n][1]: i = s.r.randrange(len(V[n][1])); V[n][1][i] = y; return f'{n}[{i}] = {x}'
                V[n][1].append(y); return f'{n}.push({x})'
            if k == 9 and (n := s.mut('M')): a, b = s.e('T', d); x, y = s.e('L', d); V[n][1][b] = y; return f'{n}.set({a}, {x})'
            if k == 10 and (n := s.mut('M')) and V[n][1]: b = s.r.choice(list(V[n][1])); del V[n][1][b]; return f'{n}.remove("{b}")'
            if k == 11 and (n := s.mut('L')): x, y = s.e('L', d); V[n][1] += y; return f'extend(var {n}, {x})'
            if k == 12:
                t = s.r.choice('TLGRSMF'); n = s.mut(t)
                if n: x, y = s.e(t, d); V[n][1] = y; return f'replace(var {n}, {x})'
        return 'let _ = 0'
    def scope(s, f):
        keepv = set(s.vars); f()
        for n in set(s.vars) - keepv: del s.vars[n]
    def stmt(s, d=0):
        k = s.r.randrange(10); L = s.lines
        if k < 3: t = s.r.choice('TLGRSMIF'); x, y = s.e(t); n = s.new(); m = s.r.random() < .7; L.append(f'{"var" if m else "let"} {n}: {TY[t]} = {x}'); s.vars[n] = [t, y, m]
        elif k < 6: L.append(s.change())
        elif k == 6 and d < 2:  # match, possibly changing what it reads
            n = s.pick('S')
            if not n: return
            v = s.vars[n][1]; w = s.new('w'); u = s.new('u'); L.append(f'match {n} {{')
            for tag, pat in (('E', 'Empty'), ('W', f'Word({w})'), ('M', f'Many({w}, {u})'), ('P', f'Pair({w}, {u})')):
                if tag != v[0]: L.append(f'{pat} => {{}}'); continue
                L.append(f'{pat} => {{')
                def body():
                    for nm, ty, val in {'E': [], 'W': [(w, 'T', 1)], 'M': [(w, 'L', 1), (u, 'I', 2)], 'P': [(w, 'S', 1), (u, 'S', 2)]}[tag]: s.vars[nm] = [ty, copy.deepcopy(v[val]), False]
                    for _ in range(s.r.randrange(1, 4)): s.stmt(d + 1)
                    s.say()
                s.scope(body); L.append('}')
            L.append('}')
        elif k == 7 and d < 2:  # loop that runs once per element, unrolled in the model through `if`
            n = s.pick('L')
            if not n: return
            i = s.new('i'); a = s.new('a'); size = len(s.vars[n][1]); acc = s.new(); L.append(f'var {acc} = ""'); L.append(f'for {i} in {n} {{ let {a} = [{i}, {i} + "."]; {acc} += {a}.join("") }}')
            s.vars[acc] = ['T', ''.join(x + x + '.' for x in s.vars[n][1])[:], True]
        elif k == 9 and d < 2 and s.r.random() < .7:  # storage shared only through a call, then changed by position
            t = s.r.choice('LG'); x, y = s.e('T', 2); a, b = s.new(), s.new(); z = s.e('T', 2)
            if t == 'L': L += [f'var {a} = [{x}, {z[0]}]', f'var {b} = {s.r.choice(["same", "keepall"])}({a})', f'{a}[1] = "new"', f'{b}[0] += "+"']; s.vars[a] = ['L', [y, 'new'], True]; s.vars[b] = ['L', [y + '+', z[1]], True]
            else: L += [f'var {a} = [[{x}], [{z[0]}]]', f'let {b} = wrap({a})', f'{a}[1] = ["new"]', f'{a}[0][0] += "+"', f'print(showg({b}.g))', f'print(showg({a}))']; s.out += [showg([[y], [z[1]]]), showg([[y + '+'], ['new']])]
        elif k == 8 and d < 2:
            L.append('{'); s.scope(lambda: [s.stmt(d + 1) for _ in range(3)] and s.say()); L.append('}')
        else: s.say()
    def say(s):
        if s.vars:
            n = s.r.choice(list(s.vars)); t, y, _ = s.vars[n]; s.lines.append(f'print({SHOW[t](n)})'); s.out.append(PSHOW[t](y))
    def program(s):
        for t in 'TLGRSMF': x, y = s.e(t, 2); n = s.new(); s.lines.append(f'var {n}: {TY[t]} = {x}'); s.vars[n] = [t, y, True]
        for _ in range(s.r.randrange(8, 25)): s.stmt()
        for n, (t, y, _) in s.vars.items(): s.lines.append(f'print({SHOW[t](n)})'); s.out.append(PSHOW[t](y))
        return PRELUDE + 'fn main() uses io {\n' + '\n'.join(s.lines) + '\n}\n', '\n'.join(s.out) + '\n'
def P(x): return x if x.replace('_', '').isalnum() and not x[0].isdigit() else f'({x})'

def main():
    count, first = int(sys.argv[1]) if len(sys.argv) > 1 else 200, int(sys.argv[2]) if len(sys.argv) > 2 else 1; bad = 0
    with tempfile.TemporaryDirectory() as tmp:
        for seed in range(first, first + count):
            src, want = Gen(seed).program(); f = os.path.join(tmp, 'p.codi'); open(f, 'w').write(src)
            # Formatting must not change what a program does, and formatting twice must change nothing.
            t = [subprocess.run([CODI, 'format', *x, f], capture_output=True, text=True) for x in ([], ['--check'])]
            if any(x.returncode for x in t): bad += 1; open(f'fuzz-{seed}.codi', 'w').write(src); print(f'FAIL  seed {seed} (formatter), saved as fuzz-{seed}.codi\n{t[0].stderr[:600]}{t[1].stdout[:200]}'); continue
            for name, extra, env in (('leak count', ['--check-memory'], {}), ('sanitizer', [], {'CODI_CC': 'gcc', 'CODI_CFLAGS': '-fsanitize=address,undefined -fno-sanitize-recover=all -O1'})):
                p = subprocess.run([CODI, 'run', f, *extra], capture_output=True, text=True, env={**os.environ, **env})
                if p.returncode or p.stdout != want:
                    bad += 1; keepf = f'fuzz-{seed}.codi'; open(keepf, 'w').write(src); print(f'FAIL  seed {seed} ({name}), saved as {keepf}\n{p.stderr[:900]}')
                    a, b = p.stdout.splitlines(), want.splitlines(); d = next((i for i in range(min(len(a), len(b))) if a[i] != b[i]), None)
                    if d is not None: print(f'  line {d + 1}: got {a[d][:200]}\n        want {b[d][:200]}')
                    break
            if bad >= 5: break
    print(f'{seed - first + 1} random programs, {bad} failed'); sys.exit(bad > 0)
if __name__ == '__main__': main()
