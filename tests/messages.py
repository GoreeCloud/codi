#!/usr/bin/env python3
"""The messages of the compiler: every one has a number and an explanation, every example does what it says, and a program with many mistakes
shows all of them and nothing that only follows from them. Usage: tests/messages.py [programs] [seed]"""
import json, random, re, subprocess, sys, tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import said
ROOT = Path(__file__).resolve().parent.parent; CODI = str(ROOT / 'target/release/codi'); bad = went = 0
def ok(good, what, got=''):
    global bad, went; went += 1
    if not good: bad += 1; print(f'FAIL  {what}: {str(got)[:700]}')
def run(*a): p = subprocess.run([CODI, *map(str, a)], capture_output=True, text=True, timeout=60); return p.returncode, p.stdout, p.stderr
def found(f):
    """What the compiler finds in a file, from its JSON: line and number of each mistake."""
    code, o, e = run('check', f, '--json'); d = json.loads(o); ok(code == (0 if d['ok'] else 1) and not e and d['format'] == 1 and d['ok'] == (not d['errors']), f'the JSON for {f}', (code, e)); return d

# ---- the document ----
class Entry:
    def __init__(s, t):
        head, rest = t.split('\n', 1); s.number, s.title = head.split(' ', 1); rest = rest.split('\n## ')[0]; m = re.match(r'\n<!--\n(.*?)\n-->\n', rest, re.S); s.looks = m[1].split('\n'); text = rest[m.end():]
        s.examples = {k: re.search(k + r':\n\n```codi\n(.*?)```', text, re.S) for k in ('Refused', 'Works')}; s.text = text.strip()
DOC = (ROOT / 'docs/MESSAGES.md').read_text(); ALL = [Entry(t) for t in DOC.split('\n### ')[1:]]
def fits(look, msg): return re.fullmatch('.*'.join(map(re.escape, look.split('*'))), msg, re.S)
def numbers(msg):
    """Every number that claims a message with the most of its letters. There should be one."""
    hits = [(len(l.replace('*', '')), e.number) for e in ALL for l in e.looks if fits(l, msg)]; return sorted({n for k, n in hits if k == max(hits)[0]})
# Found in the source, but no messages of their own: parts of others, help, and what the C compiler says.
NOT = r'type|variable|function| and |-\*|did you mean .*|use (text|to_|names of).*|build text .*|its length.*|a (module|Secret stays).*|\*\.len|\* == \*|ct_text_eq.*|\*/\*|\*"\)|\s+\*.*= 0;\n|there is no \* named `\*`|.*\n(compiling the library )?\*? ?failed|can\'t start .*|'
def document():
    ok(len({e.number for e in ALL}) == len(ALL) and all(re.fullmatch(r'C\d{3}', e.number) for e in ALL), 'every number is there once'); shown = [said.plain(t) for _, _, t in said.said()]; ok(len(shown) > 200, 'the messages in the source are found', len(shown))
    # What setup.rs says is about an installation, never about a program. tests/setup.py looks at that.
    msgs = [(f'{f}:{l}', said.plain(t)) for f, l, t in said.said() if f != 'setup.rs' and not re.fullmatch(NOT, said.plain(t), re.S)]
    for at, m in msgs:
        n = numbers(m.replace('*', 'X1')); ok(len(n) == 1, f'the message in {at} has one number, so give it one in docs/MESSAGES.md', (m, n))
    for e in ALL:
        for l in e.looks: ok(any(fits(l, m.replace('*', 'X1')) for m in shown), f'{e.number}: a message like this is in the source', l)
        code, o, _ = run('explain', e.number.lower()); ok(code == 0 and o.startswith(f'{e.number}: {e.title}\n') and '```' not in o and '<!--' not in o, f'codi explain {e.number}', o)
    code, o, _ = run('explain'); ok(code == 0 and all(f'  {e.number}  {e.title}\n' in o for e in ALL), 'codi explain lists them all'); code, o, e = run('explain', 'C000'); ok(code == 2 and 'C000' in e and not o, 'an unknown number', e)
def examples(d):
    f = Path(d) / 'example.codi'
    for e in ALL:
        if m := e.examples['Refused']: f.write_text(m[1]); got = {x['number'] for x in found(f)['errors']}; ok(got == {e.number}, f'{e.number}: the first example is refused for this reason', got)
        if m := e.examples['Works']: f.write_text(m[1]); got = found(f); ok(got['ok'] and not got['warnings'], f'{e.number}: the second example works', got['errors'] + got['warnings']); code, o, _ = run('format', '--check', f); ok(code == 0, f'{e.number}: and it is laid out well', o)
def refused():
    """Every program in tests/fail has one mistake, so it gives one message."""
    for f in sorted((ROOT / 'tests/fail').glob('*.codi')):
        if not f.read_text().startswith('// expect: '): continue
        e = found(f)['errors']; ok(len({x['message'] for x in e}) == 1 and all(x['number'] != 'C000' for x in e), f'{f.name} gives one message', [(x['line'], x['message']) for x in e])

# ---- many mistakes at once ----
# Statements with one mistake, and what the compiler has to say about it. `@` is a number that no other statement has.
WRONG = [('let a@ = unknown@', 'C201'), ('let a@: Int = "text"', 'C301'), ('let a@ = 1 + 1.5', 'C302'), ('missing@(1)', 'C201'), ('let a@ = "abc".parse_int()', 'C501'), ('let a@ = add(1)', 'C306'), ('let a@ = add("x", 2)', 'C301'), ('fixed = 5', 'C401'), ('5 + 5', 'C311'),
    ('let a@ = Point { x: 1 }', 'C307'), ('let a@ = Point { x: 1, z: 2 }', 'C202'), ('let a@ = p.z', 'C202'), ('let a@ = names.lenght()', 'C202'), ('let a@ = Light.Blue', 'C202'), ('let a@ = names[0].x', 'C202'), ('let a@ =', 'C103'), ('let a@ = 1 +', 'C103'), ('let a@ 5', 'C102'), ('let = 5', 'C104'), ('let a@ = 5 6', 'C105'),
    ('let a@ = 99999999999999999999', 'C112'), ('let a@ = [1, 2', 'C101'), ('print("text)', 'C110'), ('let a@ = "a\\qb"', 'C111'), ('let A@ = 5', 'C108'), ('let a@ = 5 $', 'C113'), ('let a@ = 1 < 2 < 3', 'C116'), ('let a@: Unknown@ = 5', 'C201'), ('let a@ = []', 'C305'), ('let a@ = try 5', 'C503'),
    ('fail 5', 'C301'), ('for i in 5 { print(i) }', 'C408'), ('for i in unknown@ { print(i) }', 'C201'), ('if 5 { print("x") }', 'C301'), ('while unknown@ { print("x") }', 'C201'), ('let a@ = light("x")', 'C301'), ('match Light.Red { Red => print("r") }', 'C405'), ('let a@ = match Light.Red { Red => 1, Green => "x" }', 'C404'),
    ('match Light.Red { Rot => print("r"), _ => print("x") }', 'C202'), ('let a@ = if true { 1 } else { "x" }', 'C404'), ('let a@ = if true { 1 }', 'C404'), ('let a@ = names.map(fn(n) = n + 1)', 'C302'), ('let a@ = secret("x") + "y"', 'C302'), ('print(secret("x"))', 'C603'), ('let a@ = names.map(fn(n) -> Int { return "x" })', 'C301'),
    ('read_file("x") catch "y"', 'C601'), ('grow(count)', 'C402'), ('let a@ = add(1, var count)', 'C402'), ('p.x = 5', 'C401'), ('let a@ = "x"[0]', 'C309'), ('let a@ = print("x")', 'C310'), ('let a@ = Red', 'C201'), ('let a@ = "{unknown@}"', 'C201'), ('let a@ = "{1 2}"', 'C114'), ('let a@ = [1, "x"]', 'C301')]
# Statements without one. The second kind uses a name that a mistake would have made, which is no mistake of its own.
RIGHT = ['let b@ = 1', 'print("text")', 'count += 1', 'let b@ = names.map(fn(n) = n + "!")', 'let b@ = add(1, 2) + p.x', 'names.push("x")', 'grow(var count)', 'let b@ = "1".parse_int() catch 0', 'match Light.Red { Red => print("r"), Green => print("g") }', 'let b@ = if count > 1 { "a" } else { "b" }']
AFTER = ['print(a@)', 'let c@ = a@', 'let c@ = add(a@, 1)', 'let c@ = "{a@}"', 'if a@ == 1 { print("x") }', 'for i in 0..a@ { print(i) }', 'let c@ = [a@, 1]', 'a@.go()', 'let c@ = a@ + 1', 'match a@ { 1 => print("x"), _ => print("y") }', 'let c@ = Point { x: a@, y: 1 }']
# After these, the compiler goes on with something likely, so what follows is checked against that.
GUESSED = {'C101', 'C105', 'C110', 'C111', 'C112', 'C113'}
TOP = '''struct Point { x: Int, y: Int }
enum Light { Red, Green }
fn add(a: Int, b: Int) -> Int = a + b
fn grow(var n: Int) { n += 1 }
fn light(l: Light) -> Int = 1
'''
# Declarations with a mistake, and uses of them that nobody should hear of.
LOST = [('struct Lost@ { x: Unknown@ }', 'C201', ['let c@ = Lost@ { x: 1 }', 'let c@: List[Lost@] = []']), ('fn lost@(a Int) -> Int = a', 'C102', ['print(lost@(1))', 'let c@ = lost@']), ('fn lost@(a: Unknown@) -> Int = 5', 'C201', ['print(lost@(1))']), ('fn lost@(a: Int) -> Unknown@ = a', 'C201', ['let c@ = lost@(1) + 1']),
    ('const LOST@ = 1 + 1', 'C314', ['print(LOST@)', 'let c@ = LOST@ + 1']), ('enum Lost@ { One(Unknown@), Two }', 'C201', ['let c@ = Lost@.Two', 'let c@: Lost@? = Option.None']), ('struct Lost@ { x Int }', 'C102', ['let c@ = Lost@ { x: 1 }']), ('use std.lost@', 'C801', ['print(lost@.now())']), ('fn lost@(a: Int) -> Int = 5 5', 'C105', []),
    ('interface Lost@ { fn go() }', 'C705', []), ('struct Lost@: Unknown@ { x: Int }', 'C201', ['let c@ = Lost@ { x: 1 }'])]
class Maker:
    def __init__(s, seed): s.r = random.Random(seed); s.lines = TOP.split('\n')[:-1]; s.want = set(); s.k = 0; s.inner = 0; s.rate = s.r.choice([.05, .3, .7])
    def put(s, t, n=None): s.lines.append(t); (s.want.add((len(s.lines), n)) if n else None)
    def block(s, d, uses):
        r = s.r
        for _ in range(r.randrange(1, 6)):
            s.k += 1; k = r.random(); at = '    ' * d; name = lambda t: at + t.replace('@', str(s.k))
            if k < s.rate:
                t, n = r.choice(WRONG); n = 'C502' if t == 'fail 5' and s.inner else n; s.put(name(t), n)
                # What follows in the same block may use the name that this line did not make.
                if t.endswith(('=', '+')): s.put(at + f'let e{s.k} = 1') # Otherwise the next line would be the value.
                if t.startswith('let a@') and n not in GUESSED and '-> Int {' not in t: # That one says its type, whatever is wrong inside.
                     [s.put(name(x).replace('let c', f'let c{j}_')) for j, x in enumerate(r.sample(AFTER, r.randrange(3)))]
            elif k < s.rate + .1 and d < 4:
                a, b = r.choice([('if count > 1 {', '}'), ('for i in 0..3 {', '}'), ('while count < 5 {', '}'), ('names = names.filter(fn(n) -> Bool {', 'return true })'), ('match count { 1 => {', '}, _ => print("x") }'), (f'let d{s.k} = if count > 1 {{', '1 } else { 2 }'), (f'let d{s.k} = names.map(fn(n) -> Int {{', 'return 1 })')])
                # A function without a name can't change what is around it, so it gets variables of its own.
                s.put(at + a); (s.put(at + '    var count = 1'), s.put(at + '    var names = ["a"]')) if 'fn(' in a else None; s.inner += 'fn(' in a; s.block(d + 1, uses); s.inner -= 'fn(' in a; s.put(at + b)
            elif uses and k < s.rate + .2: s.put(name(r.choice(uses)))
            else: s.put(name(r.choice(RIGHT)))
    def program(s):
        r = s.r; uses = []
        for _ in range(r.choice([0, 0, 1, 3])): s.k += 1; t, n, u = r.choice(LOST); s.put(t.replace('@', str(s.k)), n); uses += [x.replace('Lost@', f'Lost{s.k}').replace('lost@', f'lost{s.k}').replace('LOST@', f'LOST{s.k}') for x in u]
        for i in range(r.randrange(1, 6)):
            s.put(f'fn work{i}(names_: List[Text]) -> ! uses io {{'); [s.put('    ' + t) for t in ('let fixed = 1', 'var count = 1', 'let p = Point { x: 1, y: 2 }', 'var names = names_')]; s.block(1, uses); s.put('}')
        s.put('fn main() uses io { print("done") }'); return '\n'.join(s.lines) + '\n'
def many(d, seed):
    m = Maker(seed); src = m.program(); f = Path(d) / f'm{seed}.codi'; f.write_text(src); got = found(f); have = {(x['line'], x['number']) for x in got['errors']}; f.unlink()
    more, less = sorted(have - m.want), sorted(m.want - have); show = lambda l: [(n, c, m.lines[n - 1].strip() if n <= len(m.lines) else '') for n, c in l[:4]]
    return len(m.want), None if have == m.want else f'seed {seed}: too many {show(more)}, missing {show(less)}, ' + str([x['message'] for x in got['errors'] if (x['line'], x['number']) in more][:3])

# Programs with mistakes that belong together. `//!` names the numbers that a line has to give; nothing else may be said.
TOGETHER = ['''
fn main() uses io {
    let a = if true {
        missing(1) //! C201
    } else if 5 { //! C301
        "x" + 1 //! C302
    } else { nowhere } //! C201
    print(a)
}''', '''
struct Inner { outer: Outer, x: Unknown } //! C201
enum Outer { None, One(Inner) }
fn look(o: Outer) uses io {
    match o {
        None => print("none")
        One(i) => print(i.nothing)
    }
    let made = Inner { outer: Outer.None }
    print(made.x)
}''', '''
enum Light { Red, Green }
fn main() uses io {
    match Light.Red {
        Rot => { //! C202
            print(missing) //! C201
        }
        Green(x) => print(missing) //! C306 C201
    }
    let word = match unknown { //! C201
        Red => { let a = missing //! C201
            a }
        _ => 1
    }
    print(word)
}''', '''
fn main() uses io {
    let a = 1 + //! C103
    let b = missing //! C201
    if b = 5 { //! C102
        print(missing2) //! C201
    } else {
        print(missing3) //! C201
    }
    for i on 0..5 { //! C102
        print(i)
        print(missing4) //! C201
    }
    print(a)
}''', '''
fn main() uses io {
    print(1, ] + (2 //! C101
    print("x")
}
print("y") //! C106
print("z")
let q = 5
fn other() -> Int = q''', '''
fn one() uses files { print("x") } //! C602
fn two(a: Unknown, b: Int) -> Int { //! C201
    let c = missing //! C201
    return a + b
}
fn three() -> Int { return two(1, 2) + two() }
fn four(names: List[Text]) -> Text {
    return "a //! C110
}
fn main() uses io {
    let l = [ //! C101
        1,
        2
    print(l.len)
}
''', '''
struct P { a: Int, b: Text }
fn take(a: Int, b: Text, c: Bool) -> Int = 1
fn main() uses io {
    print(take("x", 5, true)) //! C301 C301
    let p = P {
        a: "x", //! C301
        b: 5 //! C301
    }
    let q = P { a: missing, a: 5, c: 1 } //! C201 C202 C307
    print(p.a)
    print(q.a)
    let r = [
        missing, //! C201
        1,
        "x" //! C301
    ]
    return
    print("never") //! C406
    print("never")
}''', '''
fn open() uses io {
    print("x")
    if true {
        print("y")

fn main() uses io { //! C101
    print(missing) //! C201
}''']
def together(d):
    f = Path(d) / 't.codi'
    for src in TOGETHER:
        src = src.lstrip('\n'); f.write_text(src); want = [(i + 1, n) for i, l in enumerate(src.split('\n')) for n in (l.split('//!')[1].split() if '//!' in l else [])]
        got = found(f)['errors']; ok(sorted((x['line'], x['number']) for x in got) == sorted(want), 'mistakes that belong together', ([x for x in [(x['line'], x['number'], x['message']) for x in got] if x[:2] not in want], [w for w in want if w not in [(x['line'], x['number']) for x in got]]))

def shown(d):
    """What people see: each mistake with its place, the same one only once, and no more than fifty."""
    f = Path(d) / 's.codi'; f.write_text('fn main() uses io {\n    print(no)\n    print(no)\n\tprint(no)\n    print(nö)\n}\n'); code, o, e = run('check', f)
    ok(code == 1 and not o and e == f'''error C201: there is no variable named `no`
  --> {f}:2:11
   2 |     print(no)
     |           ^
     = also in line 3, 4

error C109: `nö` contains letters outside A-Z
  --> {f}:5:11
   5 |     print(nö)
     |           ^
     = help: names use A-Z, a-z, 0-9 and _ for now; any language works inside text and comments

error C201: there is no variable named `nö`
  --> {f}:5:11
   5 |     print(nö)
     |           ^

5 error(s). `codi explain C201` says more about the first one.
''', 'mistakes as text', e)
    f.write_text('fn main() uses io {\n' + ''.join(f'    print(no{i})\n' for i in range(80)) + '}\n'); code, o, e = run('check', f); ok(e.count('error C201') == 50 and '... and 30 more' in e and '80 error(s)' in e, 'at most fifty', e[-300:]); ok(len(found(f)['errors']) == 80, 'but JSON has all of them')
    f.write_text('fn quiet() uses io {}\nfn main() uses io { print("\\"\\t{1}é") }\n'); got = found(f); ok(got['ok'] and [(w['number'], w['line'], w['text']) for w in got['warnings']] == [('C951', 1, 'fn quiet() uses io {}')], 'warnings in JSON', got); code, o, e = run('check', f); ok(code == 0 and e.startswith('warning C951: ') and o.startswith('ok: '), 'and as text', e)
    f.write_text('fn main() uses io {\n\tprint("a\\\\\\"é")\tx\n}\n'); got = found(f)['errors'][0]; ok((got['text'], got['line'], got['column']) == ('\tprint("a\\\\\\"é")\tx', 2, 18), 'signs that JSON writes in its own way', got)
    for name, want in (('cuont', 'count'), ('Count', 'count'), ('counts', 'count'), ('prnt', None), ('xouny1', None), ('zzz', None), ('co', None)):
        f.write_text(f'fn main() uses io {{\n    let count = 1\n    print(count + {name})\n}}\n'); got = found(f)['errors'][0]; ok(got['help'] == (want and f'did you mean `{want}`?'), f'a suggestion for {name}', got)
    code, o, e = run('run', f, '--json'); ok(code == 2 and 'codi check' in e, '--json without check', e)
    p = Path(d) / 'pack'; p.mkdir(); (p / 'codi.package').write_text('package pack 1\n'); (p / 'pack.codi').write_text('fn main() {}\n'); got = found(p / 'pack.codi')['errors']; ok(len(got) == 1 and got[0]['number'] == 'C804', 'a package file with a mistake', got)

if __name__ == '__main__':
    n, seed = int(sys.argv[1]) if len(sys.argv) > 1 else 400, int(sys.argv[2]) if len(sys.argv) > 2 else 1
    with tempfile.TemporaryDirectory() as d:
        document(); examples(d); refused(); together(d); shown(d); planted = 0
        with ThreadPoolExecutor(4) as ex:
            for k, why in ex.map(lambda i: many(d, seed * 100000 + i), range(n)): planted += k; ok(not why, 'a program with many mistakes', why)
    print(f'{len(ALL)} numbers, {n} programs with {planted} mistakes in them, seed {seed}: {went} checks, {bad} failed'); sys.exit(bad > 0)
