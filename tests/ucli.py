#!/usr/bin/env python3
"""Runs the Codi file tool and UCLI Tools' Python version side by side and compares output and exit code.
Usage: tests/ucli.py <UCLI-tools folder> <ucli-file program> [rounds] [seed]. Error wording is not compared."""
import json, os, random, socket, subprocess, sys, tempfile
from pathlib import Path
UCLI, TOOL = os.path.abspath(sys.argv[1]), os.path.abspath(sys.argv[2])
ROUNDS, SEED = int(sys.argv[3]) if len(sys.argv) > 3 else 25, int(sys.argv[4]) if len(sys.argv) > 4 else 1
sys.path.insert(0, UCLI); sys.dont_write_bytecode = True
import contextlib, io
from ucli.cli import main as ucli_main
count = {}; bad = 0
def python(args):
    out = io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
        try: code = ucli_main(['file', *args])
        except SystemExit as e: code = e.code
    return code, out.getvalue()
def both(args, cwd=None):
    global bad
    old = os.getcwd(); os.chdir(cwd or old)
    try: want = python(args); p = subprocess.run([TOOL, *args], capture_output=True)
    finally: os.chdir(old)
    got = p.returncode, p.stdout.decode('utf-8', 'surrogateescape'); k = args[0] + (' (refused)' if want[0] and not want[1] else '')
    count[k] = count.get(k, 0) + 1
    if got != want: bad += 1; print(f'DIFFERENT {args!r}\n  python {want[0]} {want[1][:400]}\n  codi   {got[0]} {got[1][:400]} {p.stderr[:300]}')
    if want[0] and not want[1] and want[0] != 2 and not p.stderr.startswith(b'ucli: "'): bad += 1; print('NO ERROR TEXT', args, p.stderr[:200])
NAMES = ['a', 'b.txt', 'B.txt', 'c.md', 'x y', 'naïve.txt', '日本語', '😀.txt', '-dash', '[x]', 'a-b', '.hidden', 'z', 'Z', 'q"uote', "it's", 'tab\tname', 'new\nline', 'A1', 'a1', 'long' * 20]
def tree(r, root, links):
    folders = [root]
    for _ in range(r.randrange(0, 25)):
        f = r.choice(folders) / r.choice(NAMES)
        if os.path.lexists(f): continue
        k = r.random()
        if k < .3: f.mkdir(); folders.append(f)
        elif k < .9 or not links: f.write_bytes(r.choice([b'', b'same', b'same', b'other', bytes(r.randrange(256) for _ in range(r.randrange(200))), b'big' * 50000]))
        elif k < .97: f.symlink_to(r.choice(['nowhere', str(r.choice(folders)), '..', 'a']))
        elif len(str(f)) < 90: os.mkfifo(f)
    return folders
def pattern(r): return ''.join(r.choice(['*', '?', 'a', 'b', '.txt', '.', '[', ']', '[a-z]', '[!a-c]', '[]x]', '[!]]', '-', '[a-', '[z-a]', '[a-c-e]', '[--z]', '!', '日', '[ï日]', '[a-zA-Z0-9]', '**', '[!', '\\', 'x']) for _ in range(r.randrange(0, 6)))
def breakages(good):
    def change(f): o = json.loads(json.dumps(good)); f(o); return json.dumps(o)
    row = lambda k, v: lambda o: o['files'][0].__setitem__(k, v)
    yield from (change(row('path', p)) for p in ('../secret', '/secret', 'C:/secret', 'a/../b', 'a//b', 'a\\b', '', '.', 'x' * 4097, 'x' * 4096, 'é' * 4096, 'a\0b', 5, None, 'new'))
    yield from (change(row('bytes', v)) for v in (True, -1, 1.0, '3', None, 268435457, 10**30, 7))
    yield from (change(row('sha256', v)) for v in ('bad', 'A' * 64, 'a' * 64, 'g' * 64, 'a' * 65, 4, None))
    for k, v in (('schema_version', True), ('schema_version', 2), ('schema_version', 1.0), ('schema_version', '1'), ('kind', 'other'), ('kind', None), ('files', {}), ('files', None), ('files', []), ('files', [1]), ('extra', 1)): yield change(lambda o: o.__setitem__(k, v))
    yield change(lambda o: o.pop('kind')); yield change(lambda o: o['files'].append(o['files'][0])); yield change(lambda o: o['files'][0].__setitem__('more', 1)); yield change(lambda o: o['files'][0].pop('bytes'))
    yield change(lambda o: o['files'].append({**o['files'][0], 'path': o['files'][0]['path'] + '/inside'})); yield change(lambda o: o['files'].reverse()); yield change(lambda o: o['files'].pop())
    s = json.dumps(good)
    yield from ('', ' ', 'null', '[]', '{}', '{"schema_version":1,"schema_version":1}', s + 'x', s[:-1], s[:len(s) // 2], ' \n\t' + s + '\r\n', '\ufeff' + s, s.replace(':', ' : ').replace(',', ' ,\n'), s.replace('1', '01', 1), s.replace('"kind"', '"k\\u0069nd"'), s.replace('"kind"', "'kind'"), s.replace('files', 'fi\tles'), '[' * 5000, '{"a":' * 300, s.replace('1', '1e0', 1), s.replace('1', '-0', 1), '"\\ud800"', '"\\x"', 'nul', 'NaN', '1.', '.5', '+1', '-', '[1,]', '{"a":1,}', '{"a" 1}')
def main():
    r = random.Random(SEED)
    with tempfile.TemporaryDirectory() as t:
        t = Path(t)
        for n in range(ROUNDS):
            root = t / f'r{n}'; root.mkdir(); links = n % 3 == 0; folders = tree(r, root, links); files = [Path(p) / f for p, _, fs in os.walk(root) for f in fs]
            for c in ('usage', 'duplicates', 'manifest'): both([c, str(root)]); both([c, '.'], root); both([c, f'./{root.name}//./'], t)
            for _ in range(12):
                # Two known differences are left out; see examples/ucli-file/README.md.
                p = pattern(r)
                if not p.startswith('-') and '[a-[' not in p: both(['find', str(root), p])
            for f in files[:8] + folders[:3] + [root / 'missing', root / 'missing/../x']:
                for c in ('stat', 'hash'):
                    if not str(f.name).startswith('-'): both([c, str(f)])
                both(['compare', str(f), str(r.choice(files or [root]))])
            both(['stat', '.'], root); both(['stat', '//' + str(root)]); both(['stat', '///' + str(root) + '/']); both(['stat', '/'])
            code, text = python(['manifest', str(root)])
            if code == 0 and json.loads(text)['files']:
                m = t / f'm{n}.json'; m.write_text(text); both(['verify-manifest', str(root), str(m)]); good = json.loads(text)
                if n % 5 == 1:
                    for b in breakages(good): m.write_text(b, encoding='utf-8'); both(['verify-manifest', str(root), str(m)])
                    m.write_bytes(b'{"a":"\xff"}'); both(['verify-manifest', str(root), str(m)]); m.write_bytes(b' ' * 4194305); both(['verify-manifest', str(root), str(m)])
                m.write_text(text); (r.choice([f for f in files if f.is_file()])).write_bytes(b'changed'); (root / 'added now').write_bytes(b'x'); both(['verify-manifest', str(root), str(m)])
                l = t / f'l{n}'; l.symlink_to(m); both(['verify-manifest', str(root), str(l)]); both(['verify-manifest', str(l), str(m)])
            ln = t / f'rl{n}'; ln.symlink_to(root); [both([c, str(ln)]) for c in ('usage', 'manifest', 'stat', 'duplicates')]; both(['usage', str(ln) + '/'])
        # Limits and names that are not valid UTF-8.
        big = t / 'big'; big.mkdir(); [(big / f'{i:05}').write_bytes(b'') for i in range(10000)]
        both(['usage', str(big)]); both(['manifest', str(big)]); both(['duplicates', str(big)]); (big / 'one more').write_bytes(b''); both(['usage', str(big)]); both(['manifest', str(big)])
        raw = t / 'raw'; raw.mkdir(); open(os.fsencode(raw) + b'/bad\xff\xfename', 'wb').write(b'1'); open(os.fsencode(raw) + b'/\xc3', 'wb').write(b'1')
        for c in ('usage', 'manifest', 'duplicates'): both([c, str(raw)])
        both(['find', str(raw), '*']); both(['find', str(raw), 'bad??name'])
        code, text = python(['manifest', str(raw)]); m = t / 'raw.json'; m.write_text(text); both(['verify-manifest', str(raw), str(m)])
        huge = t / 'huge'; huge.mkdir(); f = open(huge / 'h', 'wb'); f.truncate(268435457); f.close()
        both(['hash', str(huge / 'h')]); both(['manifest', str(huge)]); both(['usage', str(huge)]); os.truncate(huge / 'h', 268435456); both(['hash', str(huge / 'h')])
        for a in ([], ['stat'], ['nonsense', 'x'], ['compare', 'x'], ['stat', 'a', 'b']): both(a or ['--nothing'])
    total = sum(count.values()); print(f'{total} comparisons with Python UCLI, {bad} different'); print('  ' + ', '.join(f'{k} {v}' for k, v in sorted(count.items())))
    sys.exit(bad > 0)
main()
