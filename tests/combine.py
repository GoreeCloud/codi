#!/usr/bin/env python3
"""Puts every kind of expression in every place where one can stand. What the compiler accepts has to build: if C refuses the code
that Codi made, that is a fault of Codi. Usage: tests/combine.py [programs] [seed]"""
import bisect, json, os, random, re, subprocess, sys, tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
CODI = str(Path(__file__).resolve().parent.parent / 'target/release/codi')
TOP = '''struct P { x: Int, t: Text, l: List[Int] }
struct B[T] { v: T }
enum E { Z, N(Int), T(Text, E) }
interface Say { fn say(self) -> Text }
struct Q: Say + Show + Order { n: Int }
fn Q.say(q: Q) -> Text = "q{q.n}"
fn Q.show(q: Q) -> Text = "Q{q.n}"
fn Q.before(a: Q, b: Q) -> Bool = a.n < b.n
fn Q.push(q: Q, n: Int) -> Int = q.n + n
fn none() {}
fn fnone(n: Int) -> ! { if n > 1 { fail "big" } }
fn fint(n: Int) -> Int! { if n > 1 { fail "big" }; return n }
fn ftext(n: Int) -> Text! { if n > 1 { fail "big" }; return "t{n}" }
fn flist(n: Int) -> List[Text]! { if n > 1 { fail "big" }; return ["t{n}"] }
fn id[T](x: T) -> T = x
fn grow(var n: Int) -> Int { n += 1; return n }
fn add(var l: List[Int]) -> Int { l.push(1); return l.len }
fn work[T](w: fn() -> T!) -> Bool { let _ = w() catch { return false }; return true }
const K = 7
const S = "s"
'''
HEAD = '''    var n = 1
    let t = "text"
    var vt = "x" + t
    var l = [1, 2]
    var vl = ["a", t]
    var p = P { x: 1, t: t, l: l }
    let e = E.T(t, E.N(1))
    let q = Q { n: 1 }
    let o: Text? = Option.Some(t)
    let f = fn(a: Int) = a + n
    var m: Map[Text, Int] = Map.new()
    let b = B { v: t }
'''
ATOMS = '''5|1.5|true|"a"|"a{n}"|n|t|l|p|e|q|o|f|K|S|m|b|vt|vl|p.x|p.t|p.l|l[0]|e == e|[]|[1, 2]|["a", t]|[0; 2]|P { x: n, t: t, l: l }|E.Z|E.N(n)|E.T(t, e)|Option.None|Option.Some(t)|B { v: t }|none()|fnone(n)|fint(n)|ftext(n)|flist(n)|q.say()
"{q}"|q < q|q.push(1)|t.len|l.pop()|l.push(1)|grow(var n)|add(var l)|m.get(t)|m.len|fn() = n|fn() = t|fn(a: Int) = a + n|f(n)|none|secret(t)|t.split("a")|l.map(fn(a) = "{a}")|o.otherwise(t)|break|return|-n|not true'''.replace('\n', '|').split('|')
# `@` and `$` are places for another expression.
AROUND = '''(@)~{ @ }~{ let z = @; z }~if n > 0 { @ } else { $ }~if n > 0 { @ } else { return }~if n > 0 { @ }~match n { 1 => @, _ => $ }~match e { Z => @, N(k) => $, T(_, _) => { return } }~try @~@ catch $~@ catch { $ }~@ catch why { print(why); $ }~@ catch { return }~@ catch {}~[@, $]~"{@}"
id(@)~B { v: @ }~B { v: @ }.v~Option.Some(@)~[@][0]~fn() = @~(fn() = @)()~work(fn() = @)~@ == $~@ + $~E.N(@)~text(@)~{ @; $ }~(@).len~[@; 2]~not @~@ and $~P { x: @, t: $, l: l }~{ var y = @; y = $; y }~secret(@)~id([@])'''.replace('\n', '~').split('~')
LINES = '''@~let x = @~var x = @~print(@)~vt = @~n = @~l = @~vl.push(@)~l.push(@)~if @ { none() }~while @ { break }~for i in @ { none() }~for i in 0..@ { none() }~return @~fail @~expect @~vt += @~match @ { _ => none() }~let _ = @~p.t = @~l[@] = $~vl[0] = @'''.split('~')
EACH = 200 # So many functions with one statement each in a program. About one in eight is accepted.

def fill(r, t, deep): return re.sub(r'[@$]', lambda _: r.choice(ATOMS) if not deep or r.random() < .25 else fill(r, r.choice(AROUND), deep - 1), t)
def function(r, i):
    result, end = r.choice([('!', ''), ('Text!', '    return t\n')]); line = fill(r, r.choice(LINES), r.choice([0, 1, 1, 2, 3]))
    return f'fn w{i}(sure: Bool) -> {result} uses io, secrets {{\n{HEAD}    while sure {{\n        {line}\n    }}\n{end}}}\n'
def whole(fs): return TOP + ''.join(fs) + 'fn main() uses io, secrets {\n' + ''.join(f'    {re.match(r"fn (w[0-9]+)", f)[1]}(false) catch ' + ('{}' if '-> !' in f else '""') + '\n' for f in fs) + '}\n'
def program(a):
    """How many statements were accepted, and what went wrong."""
    seed, d = a; r = random.Random(seed); f = Path(d) / f'{seed}.codi'; fs = [function(r, i) for i in range(EACH)]
    for _ in range(8): # Leaves out what is refused.
        s = whole(fs); f.write_text(s); p = subprocess.run([CODI, 'check', str(f), '--json'], capture_output=True, text=True)
        if 'panicked' in p.stderr or not p.stdout: return 0, f'seed {seed}: the compiler crashed: {p.stderr[:300]}'
        errs = json.loads(p.stdout)['errors']
        if not errs: break
        if wrong := [e for e in errs if e['number'] in ('C000', 'C999')]: return 0, f'seed {seed}: {wrong[0]}'
        starts = [i for i, l in enumerate(s.split('\n'), 1) if re.match(r'fn w\d', l)]
        # The same message in several lines is given once, and its help lists the others.
        lines = [e['line'] for e in errs] + [int(n) for e in errs for m in re.findall(r'\blines? ([\d, and]+)', f'{e.get("help") or ""} {e["message"]}') for n in re.findall(r'\d+', m)]
        out = {bisect.bisect(starts, l) - 1 for l in lines}; fs = [x for i, x in enumerate(fs) if i not in out]
    def builds(fs): f.write_text(whole(fs)); return subprocess.run([CODI, 'build', str(f), '-o', f'{f}.out'], capture_output=True, text=True).returncode == 0
    if errs: return 0, f'seed {seed}: some mistakes stay, whatever is left out: {errs[0]}'
    if builds(fs): ran = subprocess.run([f'{f}.out'], capture_output=True, text=True); os.unlink(f'{f}.out'); f.unlink(); return len(fs), None if ran.returncode == 0 else f'seed {seed}: it does not run: {ran.stderr[:200]}'
    while len(fs) > 1: half = fs[:len(fs) // 2]; fs = fs[len(fs) // 2:] if builds(half) else half
    return 0, f'seed {seed}: accepted, but the C code is wrong: ' + fs[0].split('while sure {')[1].split('\n    }')[0].strip()
def main():
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 20; seed = int(sys.argv[2]) if len(sys.argv) > 2 else 1
    with tempfile.TemporaryDirectory() as d, ThreadPoolExecutor(os.cpu_count()) as pool: got = list(pool.map(program, [(seed * 10**6 + i, d) for i in range(n)]))
    bad = [e for _, e in got if e]; [print('FAIL ', e) for e in bad]; count = sum(k for k, _ in got)
    if count < n: bad.append(''); print('FAIL  hardly anything was accepted')
    print(f'{count} combinations of expressions build and {n * EACH - count} are refused, {len(bad)} problem(s)'); sys.exit(bool(bad))
if __name__ == '__main__': main()
