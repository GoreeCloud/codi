#!/usr/bin/env python3
"""docs/REFERENCE.md says what Codi code means. Here every example in it is run, and every rule has to show what works and what does not.
Usage: tests/reference.py [part of a rule's title]"""
import json, os, re, subprocess, sys, tempfile, collections
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent; CODI = str(ROOT / 'target/release/codi'); DOC = (ROOT / 'docs/REFERENCE.md').read_text(); bad = went = 0
def ok(good, what, got=''):
    global bad, went; went += 1
    if not good: bad += 1; print(f'FAIL  {what}: {str(got)[:900]}')
def call(*a, **k): return subprocess.run([*map(str, a)], capture_output=True, text=True, timeout=120, stdin=subprocess.DEVNULL, **k)

# ---- the document ----
KIND = re.compile(r'^(Works|Tested|Prints|Refused|Stops|Warned|Fails)(?:, `(.+?)`)?(?:, and ends with (\d+)|, with `codi test`)?(: see .*|:)$')
class Part:
    """A rule, or a part of what is always there: its text, and its examples as (kind, what is expected, code, output, exit code)."""
    def __init__(s, t):
        s.title, s.body = t.split('\n', 1); s.number = s.title.split(' ')[0] if re.match(r'\d{3} ', s.title) else None; s.examples = []; l = s.body.split('\n'); i = 0; kind = None
        while i < len(l):
            if m := KIND.match(l[i]):
                if m[4] != ':': [s.examples.append((m[1], m[2], (ROOT / 'docs' / f).resolve(), None, 0)) for f in re.findall(r'\]\((.*?)\)', m[4])]; kind = None
                else: kind = m
            elif l[i].startswith('```'):
                j = l.index('```', i + 1); code = '\n'.join(l[i + 1:j]) + '\n'; lang = l[i][3:]
                if lang in ('codi', 'text'): ok(kind, f'{s.title}: a line above each example says what it shows', code)
                if kind and kind[1] == 'Prints': k, w, c, _, e = s.examples[-1]; s.examples[-1] = (k, w, c, code, e)
                elif kind: s.examples.append((kind[1], kind[2], code, None, int(kind[3] or 0)))
                kind = None; i = j
            i += 1
RULES = [Part(t) for t in re.split(r'\n### ', re.sub(r'\n## .*', '', DOC))[1:]]
def files(code, d):
    """Writes an example down, and gives its main file and the names of all."""
    d.mkdir(); parts = re.split(r'^// ([\w/]+\.\w+)\n', code, flags=re.M)
    if len(parts) == 1:
        if not re.search(r'^(export )?fn main', code, re.M) : code = 'fn main() uses io {\n' + ''.join('    ' + l + '\n' if l else '\n' for l in code.split('\n')[:-1]) + '}\n'
        parts = ['', 'main.codi', code]
    for n, t in zip(parts[1::2], parts[2::2]): (d / n).parent.mkdir(parents=True, exist_ok=True); (d / n).write_text(t)
    return d / parts[-2], [d / n for n in parts[1::2]]
def example(a):
    """What is wrong with this example, as a list."""
    where, (kind, want, code, out, end), d = a; no = []
    if isinstance(code, Path): main = code; every = []
    else: main, every = files(code, d)
    p = call(CODI, 'check', main, '--json'); got = json.loads(p.stdout); errors = {e['number'] for e in got['errors']}; warned = {w['number'] for w in got['warnings']}
    if kind == 'Refused': return [] if errors == {want} else [f'{where}: should be refused with {want}: {errors or "it is accepted"} {[e["message"] for e in got["errors"]]}']
    if errors or warned != ({want} if kind == 'Warned' else set()): return [f'{where}: {errors | warned} {[(e["line"], e["message"]) for e in got["errors"] + got["warnings"]]}']
    if kind != 'Refused' and not where.startswith('1'): # Chapter 1 is about what may be written, also if nobody should.
        t = call(CODI, 'format', '--check', *[f for f in every if f.suffix == '.codi']); no += [f'{where}: `codi format` would write it differently: {main}'] if t.returncode else []
    if kind == 'Warned': return no
    if kind == 'Tested': p = call(CODI, 'test', main.name, cwd=main.parent); return no + ([] if p.stdout == out else [f'{where}: printed {p.stdout!r}, not {out!r}'])
    web = d / 'web.wasm'; b = call(CODI, 'build', main, '-o', d / 'native'); w = call(CODI, 'build', main, '--target', 'web', '-o', web)
    if b.returncode: return no + [f'{where}: does not build: {b.stderr}']
    runs = [('natively', call(d / 'native'))] + ([('on the web', call('node', web.with_suffix('.mjs')))] if not w.returncode else [])
    if w.returncode: no.append(f'{where}: does not build for the web: {w.stderr}')
    for how, p in runs:
        if kind == 'Works': good = p.stdout == out and p.returncode == end and not p.stderr
        elif kind == 'Fails': good = p.stderr == want + '\n' and p.returncode == 1 and not p.stdout
        else: good = want in p.stderr and p.returncode == 101 and re.search(r'line \d+', p.stderr)
        if not good: no.append(f'{where}, {how}: exit code {p.returncode}, printed {p.stdout!r}, said {p.stderr!r}, but should be {out or want!r}')
    return no

def complete():
    """Nothing is left out: every rule shows both sides, and all words, signs, messages and built-in functions are here."""
    rules = [r for r in RULES if r.number]; ok(len(rules) > 80 and len({r.number for r in rules}) == len(rules) and [r.number for r in rules] == sorted(r.number for r in rules), 'the rules are numbered in their order')
    for r in rules:
        kinds = collections.Counter(e[0] for e in r.examples); ok(kinds['Works'] + kinds['Tested'], f'rule {r.title} shows what works', kinds)
        ok(bool(kinds['Refused'] + kinds['Stops']) != ('There is nothing to refuse here.' in r.body), f'rule {r.title} shows what does not work, or says that there is nothing', kinds)
        ok(all(e[3] for e in r.examples if e[0] in ('Works', 'Tested')), f'rule {r.title} says what its programs print')
    # Links inside the page.
    prose = re.sub(r'`[^`\n]*`', '', re.sub(r'^```.*?^```', '', DOC, flags=re.S | re.M))
    heads = {re.sub(r'[^\w\- ]', '', h.lower().replace('`', '')).replace(' ', '-') for h in re.findall(r'^#+ (.*)$', DOC, re.M)}
    for l in re.findall(r'\]\(#(.*?)\)', prose): ok(l in heads, f'the link #{l} leads somewhere')
    for l in re.findall(r'\]\(([^#)][^)#]*)', prose): ok((ROOT / 'docs' / l.replace('%20', ' ')).exists(), f'the link {l} leads to a file')
    # Every message about the language belongs to a rule. The others are about packages and files, other languages, and the compiler itself.
    numbers = set(re.findall(r'^### (C\d{3})', (ROOT / 'docs/MESSAGES.md').read_text(), re.M)); shown = {e[1] for r in rules for e in r.examples if e[0] in ('Refused', 'Warned')}; other = {'C207', 'C804', 'C805', 'C806', 'C902', 'C999'}
    ok(shown | other == numbers and not shown & other, 'every message has a rule that shows it', (sorted(numbers - shown - other), sorted(shown & other)))
    # Words and signs, from the compiler.
    lexer = (ROOT / 'src/lexer.rs').read_text(); words = set(re.findall(r'"(\w+)"', re.search(r'KEYWORDS.*?= &\[(.*?)\];', lexer, re.S)[1])); signs = set(re.findall(r'"([^"]+)"', re.search(r'SYMS.*?= &\[(.*?)\];', lexer, re.S)[1]))
    listed = set(re.findall(r'`(\w+)`', next(r for r in rules if r.number == '103').body.strip().split('\n\n')[0])); ok(listed == words, 'rule 103 lists the reserved words', listed ^ words)
    grammar = re.search(r'```grammar\n(.*?)```', DOC, re.S)[1]; quoted = set(re.findall(r"'([^']+)'", grammar)); ok(words <= quoted and signs <= quoted, 'the grammar uses every word and sign', (words | signs) - quoted)
    listed = set(re.search(r'meaning: `(.*?)`', next(r for r in rules if r.number == '110').body)[1].split()); ok(listed == signs, 'rule 110 lists the signs', listed ^ signs)
    # Permissions and built-in functions.
    gen = (ROOT / 'src/gen.rs').read_text(); effects = set(re.findall(r'\("([\w.]+)", "', re.search(r'EFFECTS.*?= &\[(.*?)\];', gen, re.S)[1])); told = {n for r in rules if r.number == '904' for x in re.findall(r'^\| (`.*?) \|', r.body, re.M) for n in re.findall(r'`([\w.]+)`', x)}; ok(effects == told, 'rule 904 lists the permissions', effects ^ told)
    here = '\n'.join(re.findall(r'```built-in\n(.*?)```', DOC, re.S)).split('\n'); built = set(re.findall(r'"(\w+)"', re.search(r'BUILTINS.*?= &\[(.*?)\];', gen, re.S)[1]))
    listed = set(re.findall(r'`(\w+)`', next(r for r in rules if r.number == '203').body.split('The same goes')[0])); ok(listed == built, 'rule 203 lists the built-in functions', listed ^ built)
    ok({re.match(r'fn (\w+)[\[(]', l)[1] for l in here if re.match(r'fn \w+[\[(]', l)} == built | {'args', 'env_var', 'read_line', 'read_input'}, 'the built-in functions are listed')
    # What the prelude shares, word for word up to its body.
    have = [re.sub(r' (= .*|\{.*)$', '', l.removeprefix('pub ')) if l.startswith('pub fn') else l.removeprefix('pub ') for l in (ROOT / 'std/prelude.codi').read_text().split('\n') if l.startswith('pub ')]
    have = [re.sub(r' \{ (?!pub).*', '', l) if l.startswith('struct') else l for l in have]; extra = {'Text': 'len byte slice find trim split parse_int parse_float'.split(), 'List': 'len push pop join'.split()}
    for l in have: ok(l in here, f'this is listed: {l}')
    for l in here:
        m = re.match(r'fn (\w+)\.(\w+)', l); ok(not l or l in have or re.match(r'fn \w+[\[(]', l) or m and m[2] in extra.get(m[1], []), f'this exists: {l}')
    # And each of them is used in an example.
    code = '\n'.join(e[2] for r in RULES for e in r.examples if isinstance(e[2], str) and e[0] != 'Refused')
    for l in here:
        if m := re.match(r'fn (?:\w+\.)?(\w+)', l): ok(m[1] in ('args', 'env_var', 'read_input', 'write_file', 'clock_ms', 'print_error') or re.search(r'\b' + m[1] + r'\b', code), f'an example uses {m[1]}')

with tempfile.TemporaryDirectory() as d:
    want = sys.argv[1] if len(sys.argv) > 1 else ''; todo = [(r.title, e) for r in RULES if want in r.title for e in r.examples]
    if not want: complete()
    with ThreadPoolExecutor(os.cpu_count()) as pool:
        for (t, e), no in zip(todo, pool.map(example, [(t, e, Path(d) / str(i)) for i, (t, e) in enumerate(todo)])): went += 1; bad += bool(no); [print('FAIL ', x[:900]) for x in no]
print(f'{sum(1 for r in RULES if r.number)} rules of the language, {len(todo)} examples: {went} checks, {bad} failed'); sys.exit(bad > 0)
