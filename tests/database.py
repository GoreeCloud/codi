#!/usr/bin/env python3
"""std.sqlite against Python's own SQLite, and with programs that are killed, disks that are full, and crashes. Usage: tests/database.py [amount] [seed]"""
import http.client, os, random, re, shutil, signal, sqlite3, subprocess, sys, tempfile, threading, time
from urllib.parse import quote_from_bytes, unquote_to_bytes
from pathlib import Path
import net
from net import CODI, ROOT, ok, run, until

def look(path, q='select sum(money) from accounts', *a):
    """Asks Python's SQLite, which also cleans up after a program that was killed."""
    c = sqlite3.connect(path, timeout=20)
    try: return c.execute(q, a).fetchall()
    finally: c.close()
def healthy(path): return look(path, 'pragma integrity_check') == [('ok',)] and look(path, 'pragma foreign_key_check') == []
def value(v):
    if v is None: return 'null'
    if isinstance(v, int): return f'int {v}'
    if isinstance(v, float): return f'float {shown(v)}'
    return ('text ' + quote_from_bytes(v.encode(), safe='') if isinstance(v, str) else 'bytes ' + quote_from_bytes(v, safe=''))
def shown(f): return repr(f)
def some_value(R):
    k = R.randrange(6)
    if k == 0: return None
    if k == 1: return R.choice([0, 1, -1, 2**63 - 1, -2**63, R.randrange(-2**63, 2**63)])
    if k == 2: return R.choice([0.5, -0.0, 1e300, 5e-324, 3.0, R.uniform(-1e6, 1e6)])
    if k == 3: return R.randbytes(R.choice([0, 1, 5, 5000]))
    return ''.join(R.choice("abc '\"%_;-?:@$\\\n\té☃🙂") for _ in range(R.choice([0, 3, 20, 3000])))

def script(R, count, p):
    """Things to do for tests/sqlite/table.codi, and what Python's SQLite answers to them. `p` is open and gets the same."""
    p.execute('create table t (k text primary key, v)'); lines, want = [], []
    for i in range(count):
        k = f'k{R.randrange(40)}'; how = R.randrange(10)
        if how < 5:
            v = some_value(R); kind, _, text = value(v).partition(' '); lines.append(f'set {k} {kind} {text if text else "-" if v is None else ""}'); p.execute('insert into t values (?, ?) on conflict (k) do update set v = excluded.v', (k, v)); want.append('1')
        elif how < 7:
            lines.append(f'get {k}'); x = p.execute("select v, typeof(v), case when typeof(v) in ('text', 'blob') then length(v) end from t where k = ?", (k,)).fetchone(); want.append(f'{value(x[0])} {x[1]} {value(x[2])}' if x else 'none')
        elif how < 8: lines.append(f'drop {k}'); want.append(str(p.execute('delete from t where k = ?', (k,)).rowcount))
        elif how < 9: lines.append(f'fail {k}'); want.append('error: undone')
        else: lines.append('all'); want.append(';'.join(f'{x[0]}={value(x[1])}' for x in p.execute('select k, v from t order by typeof(v), v, k')))
    return lines, want
def differ(lines, got, want):
    """The first answers that are not the same."""
    norm = lambda s: re.sub(r'float (\S+?)(?=[; ]|$)', lambda m: f'float {float(m[1])!r}', s)
    wrong = [(l[:80], norm(g)[:200], w[:200]) for l, g, w in zip(lines, got, want) if norm(g) != w]; return wrong[:3] or (None if len(got) == len(want) else f'{len(got)} answers to {len(want)} questions')

def power_cut(tape, at, into, R):
    """The disk as it can look when the power fails after `at` steps. What was forced onto it is there. All else may be lost, in any
    combination, also half of a write. A file can lose its name, or get one back, until its folder was forced onto the disk."""
    safe, now, names, seen = {}, {}, {}, {}; loose = []; said = b''  # names: on the disk; seen: as the program sees them; loose: changes of names
    def put(b, op):
        kind, off, d = op
        if kind == 'cut': del b[off:]; b.extend(bytes(off - len(b)))
        else: b.extend(bytes(max(0, off + len(d) - len(b)))); b[off:off + len(d)] = d
    for what, a, b, off, data in tape[:at]:
        if what == 'said': said += data
        elif what == 'make': n = len(safe); seen[a] = n; safe[n] = bytearray(); now[n] = []; loose.append((a, n))
        elif what in ('write', 'cut'): now[seen[a]].append((what, off, data))
        elif what == 'sync' and a in seen:
            for op in now[seen[a]]: put(safe[seen[a]], op)
            now[seen[a]] = []
        elif what == 'sync': names.update(loose); loose = []
        elif what == 'unlink': seen.pop(a, None); loose.append((a, None))
        elif what == 'rename': seen[b] = seen.pop(a); loose += [(a, None), (b, seen[b])]
    names.update(x for x in loose if R.random() < .5)
    for name, n in names.items():
        if n is None: continue
        d = bytearray(safe[n])
        for op in now[n]:
            if op[0] == 'write' and R.random() < .3: op = ('write', op[1], op[2][:R.randrange(len(op[2]) // 512 + 1) * 512])
            if R.random() < .5: put(d, op)
        (into / Path(name).name).write_bytes(d)
    return said
def read_tape(f): return [(a[0], a[1], a[2], int(a[3]), bytes.fromhex(a[4])) for a in (l.split('\t') for l in f.read_text().splitlines())]

if __name__ == '__main__':
    AMOUNT = int(sys.argv[1]) if len(sys.argv) > 1 else 100; SEED = int(sys.argv[2]) if len(sys.argv) > 2 else random.randrange(1 << 32); R = random.Random(SEED)
    OWN = os.environ.get('CODI_SQLITE') == 'own'  # the one that comes along on Android, instead of the one of the system
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as t:
        t = Path(t)
        def build(name, *more, env={}, to=None): r = run(CODI, 'build', f'tests/sqlite/{name}.codi', '-o', to or t / name, *more, env=env); ok(r.returncode == 0, f'builds {name}', r.stderr.decode()); return to or t / name
        bank, table, shop = build('bank'), build('table'), build('shop'); r = run('gcc', '-shared', '-fPIC', '-O1', '-Wall', '-Werror', 'tests/sqlite/fault.c', '-o', t / 'fault.so', '-ldl'); ok(r.returncode == 0, 'the tool that lets the system fail builds', r.stderr.decode())
        (t / 'own').mkdir(); (t / 'own/sqlite3.h').write_text(re.search(r'/\*+ Begin file sqlite3\.h \*+/(.*?)/\*+ End of sqlite3\.h \*+/', (ROOT / 'third_party/sqlite/sqlite3.c').read_text(), re.S)[1])
        for header, whose in (('/usr/include', 'of the system'), (t / 'own', 'that comes along')):
            if not (Path(header) / 'sqlite3.h').exists(): print(f"skip  SQLite's header file {whose}: not here"); continue
            ours = re.search(r'#define CT_SQL_LIST.*?enum \{ CT_SQL_PRAGMA[^\n]*\n', (ROOT / 'runtime/codi_db.h').read_text(), re.S)[0]; (t / 'ours.h').write_text('#include <stdint.h>\n' + ours); r = run('gcc', '-Wall', '-Werror', '-Wno-unused-variable', '-I', header, '-I', t, '-c', 'tests/sqlite/sqlite.c', '-o', t / 'x.o'); ok(r.returncode == 0, f"the numbers are those of the SQLite {whose}", r.stderr.decode())
        fault = lambda at=None, how=0, count='', **more: {**({'FAULT_AT': str(at), 'FAULT_HOW': str(how)} if at else {}), 'FAULT_COUNT': str(count), 'LD_PRELOAD': str(t / 'fault.so'), **more}

        # The same things done by Codi and by Python have to leave the same behind.
        a, b = t / 'codi.db', t / 'python.db'; p = sqlite3.connect(b, isolation_level=None); lines, want = script(R, AMOUNT * 10, p)
        r = run(table, a, input='\n'.join(lines).encode() + b'\n'); got = r.stdout.decode().split('\n')[:-1]
        wrong = differ(lines, got, want); ok(not wrong, 'Codi and Python get the same answers', f'{wrong} {r.stderr[-500:]}')
        ok(look(a, 'select k, v, typeof(v) from t order by k') == p.execute('select k, v, typeof(v) from t order by k').fetchall() and healthy(a), 'and leave the same behind'); p.close()

        # A file is private, a path is only a path, and other files are refused.
        ok(oct(a.stat().st_mode & 0o777) == '0o600', 'a new database belongs to its owner alone', oct(a.stat().st_mode)); (t / 'in').mkdir()
        for name in (':memory:', 'file:x.db?mode=memory', 'a b.db'): r = subprocess.run([table, name], input=b'set a int 1\n', capture_output=True, cwd=t / 'in'); ok(r.returncode == 0 and (t / 'in' / name).stat().st_size > 0, f'{name!r} is a file', r.stderr)
        (t / 'text').write_text('hello ' * 500); (t / 'cut').write_bytes(a.read_bytes()[:3000])
        for name, why in ((t, 'it is not a file'), (t / 'text', 'file is not a database'), (t / 'no/x.db', 'No such file or directory'), ('', 'this is not a path')): r = run(table, name); ok(r.returncode == 1 and why in r.stderr.decode(), f'refuses {why}', r.stderr)
        ok((t / 'text').read_text() == 'hello ' * 500, 'and leaves them alone'); r = run(table, a, input=b'', env=fault(FAULT_NO_SQLITE='1')); ok(r.returncode == 0 if OWN else r.returncode == 1 and b'this system has no SQLite, which `std.sqlite` needs' in r.stderr, 'without the SQLite of the system it works with its own' if OWN else 'without SQLite it says so', r.stderr)
        r = run(CODI, 'test', 'tests/sqlite/language.codi'); ok(r.returncode == 0, 'what the language says about databases holds', r.stdout + r.stderr)
        run(table, a, input=b'set gone text MARKERMARKER\nset gone2 text x\n'); ok(b'MARKERMARKER' in a.read_bytes(), 'a mark'); run(table, a, input=b'drop gone\n'); ok(b'MARKERMARKER' not in a.read_bytes(), 'what is deleted is written over')
        # A copy, also while somebody writes, that never replaces anything.
        r = run(table, a, input=f'copy {t}/copy.db\ncopy {t}/copy.db\ncopy {t}/no/copy.db\ncopy {t}\nfail z\n'.encode()); got = r.stdout.decode().split('\n'); ok(got[0] == 'copied' and all(x.startswith('error: ') for x in got[1:4]) and look(t / 'copy.db', 'select k, v from t order by k') == look(a, 'select k, v from t order by k') and healthy(t / 'copy.db') and oct((t / 'copy.db').stat().st_mode & 0o777) == '0o600', 'a copy', got)

        # One failure at every place where one can happen: the money is right, and what was said to be done is done.
        few = ('4', '3', '1'); n = t / 'n'; run(bank, t / 'count.db', *few, env=fault(count=n)); total = int(n.read_text()); ok(total > 30, 'there are enough places for a failure', total); states = set()
        for how, name in ((0, 'killed'), (5, 'input/output error'), (28, 'no space'), (122, 'quota')):
            for at in range(1, total + 1):
                f = t / f'f{how}_{at}.db'; r = run(bank, f, *few, env=fault(at, how)); done = [int(x) for x in re.findall(rb'done (\d+)', r.stderr)]; there = f.exists() and f.stat().st_size > 0
                if not there and not done: continue
                try: moves = [x[0] for x in look(f, 'select id from moves')] if look(f, "select name from sqlite_master where name = 'moves'") else []; money = look(f)[0][0] if moves or look(f, "select name from sqlite_master where name = 'accounts'") else 1000; well = healthy(f)
                except sqlite3.Error as e: moves, money, well = [], str(e), False
                states.add(len(moves)); ok(well and money == 1000 and set(done) <= set(moves) and len(moves) <= len(done) + 1 and (how == 0 or r.returncode in (0, 1)), f'{name} at {at} of {total}', f'{done} {moves} {money} {well} {r.returncode} {r.stderr[-300:]}')
                r = run(bank, f, '10', '2', '1'); ok(r.returncode == 0 and look(f) == [(1000,)], f'and it goes on after {name} at {at}', r.stderr[-300:])
        ok(states == {0, 1, 2, 3}, 'failures came before, in the middle and after', states)
        # The power fails at every step, with several ways for the disk to look after that.
        run(bank, t / 'power.db', *few, env=fault(FAULT_LOG=str(t / 'tape'))); tape = read_tape(t / 'tape'); states = set(); ok(len(tape) > 50 and sum(x[0] == 'sync' for x in tape) > 10 and sum(x[0] == 'said' for x in tape) >= 3, 'everything that reaches the disk is seen', len(tape))
        for at in range(len(tape) + 1):
            for i in range(4):
                d = t / 'power'; shutil.rmtree(d, ignore_errors=True); d.mkdir(); done = {int(x) for x in re.findall(rb'done (\d+)', power_cut(tape, at, d, R))}; f = d / 'power.db'
                if not done and (not f.exists() or not f.stat().st_size): continue
                try: moves = {x[0] for x in look(f, 'select id from moves')} if look(f, "select name from sqlite_master where name = 'moves'") else set(); money = look(f)[0][0] if look(f, "select name from sqlite_master where name = 'accounts'") else None; well = healthy(f)
                except sqlite3.Error as e: moves, money, well = set(), str(e), False
                states.add(len(moves)); ok(well and (money == 1000 or not done and not moves and money is None) and done <= moves and len(moves) <= len(done) + 1, f'the power fails after step {at} of {len(tape)}', f'{done} {moves} {money} {well}')
        ok(states == {0, 1, 2, 3}, 'the power failed before, in the middle and after', states)
        rows = len(look(a, 'select * from t')); run(table, a, input=f'copy {t}/powercopy.db\n'.encode(), env=fault(FAULT_LOG=str(t / 'tape'))); tape = [x for x in read_tape(t / 'tape') if not x[1].startswith(str(a))]; seen = set()
        for at in range(len(tape) + 1):
            for i in range(8):
                d = t / 'power'; shutil.rmtree(d, ignore_errors=True); d.mkdir(); said = b'copied' in power_cut(tape, at, d, R); f = d / 'powercopy.db'; there = f.exists() and f.stat().st_size > 0; seen.add((said, there))
                try: whole = there and healthy(f) and len(look(f, 'select * from t')) == rows
                except sqlite3.Error: whole = False
                ok(whole or not there and not said, f'a copy when the power fails after step {at} of {len(tape)}', (said, there))
        ok(seen >= {(False, False), (True, True)}, 'the power failed before and after the copy', seen)
        # The same for a copy: it is whole, or it is not there.
        run(table, a, input=f'copy {t}/c.db\n'.encode(), env=fault(count=n)); total = int(n.read_text())
        for how in (0, 5, 28):
            for at in range(1, total + 1):
                f = t / f'c{how}_{at}.db'; r = run(table, a, input=f'copy {f}\n'.encode(), env=fault(at, how)); said = r.stdout.startswith(b'copied'); whole = f.exists() and f.stat().st_size > 0
                ok((not said or whole) and (not whole or healthy(f) and len(look(f, 'select * from t')) == len(look(a, 'select * from t'))) and (how == 0 or said or not f.exists() and not Path(f'{f}.part').exists()), f'a copy with failure {how} at {at} of {total}', f'{r.stdout} {r.stderr} {whole}')
        # Killed at any moment, over and over, on the same file, with several tasks at work.
        f = t / 'killed.db'; first = 1; said = set(); start = time.monotonic(); run(bank, t / 'pace.db', '1', '30', '1'); pace = max(.06, (time.monotonic() - start) / 3)  # some disks are slow
        for i in range(AMOUNT // 2):
            p = subprocess.Popen([bank, f, str(first), '4000', str(R.choice([1, 4]))], stderr=subprocess.PIPE); time.sleep(R.random() * pace); p.kill(); out = p.communicate()[1]; first += 4000; said |= {int(x) for x in re.findall(rb'done (\d+)\n', out)}
        there = {x[0] for x in look(f, 'select id from moves')}; ok(healthy(f) and look(f) == [(1000,)] and said <= there and len(said) > AMOUNT, f'killed {AMOUNT // 2} times: no money and no finished move is lost', f'{len(said)} {len(said - there)} {look(f)}')
        # Several programs with several tasks each.
        f = t / 'many.db'; ps = [subprocess.Popen([bank, f, str(1000 * i + 1), str(AMOUNT), '6'], stderr=subprocess.PIPE) for i in range(4)]; outs = [p.communicate(timeout=300)[1] for p in ps]; done = sum(len(re.findall(rb'done \d+', o)) for o in outs)
        ok(all(p.returncode == 0 for p in ps) and healthy(f) and look(f) == [(1000,)] and look(f, 'select count(*) from moves') == [(done,)] and done > AMOUNT * 3, 'four programs at once', [o[-200:] for o in outs])
        # One that wants a single turn gets it, while three others change the file without a pause.
        turns = build('turns'); f = t / 'turns.db'; run(turns, f, 'one'); hogs = [subprocess.Popen([turns, f, 'many']) for _ in range(3)]; time.sleep(.5); waits = [int(run(turns, f, 'one').stdout or 99999) for _ in range(12)]; [p.kill() for p in hogs]; [p.wait() for p in hogs]; ok(max(waits) < 2500, 'everybody gets a turn', waits)
        # Somebody else holds the file: it waits, and says so when that takes too long.
        c = sqlite3.connect(a, isolation_level=None, check_same_thread=False); c.execute('begin exclusive'); start = time.monotonic(); r = run(table, a, input=b'set a int 1\n'); took = time.monotonic() - start; ok(b'the database is busy: something else has used it for too long' in r.stdout + r.stderr and 4.5 < took < 12, 'waits five seconds and gives up', f'{took} {r.stdout} {r.stderr}')
        threading.Timer(1, lambda: c.execute('rollback')).start(); start = time.monotonic(); r = run(table, a, input=b'set a int 1\n'); took = time.monotonic() - start; ok(r.stdout == b'1\n' and .8 < took < 4, 'and goes on when it is free', f'{took} {r.stdout} {r.stderr}'); c.close()
        # Damaged files give errors, never a crash.
        whole = a.read_bytes()
        for i in range(AMOUNT):
            d = bytearray(whole)
            for _ in range(R.choice([1, 5, 50])): d[R.randrange(100 if R.random() < .3 else len(d))] = R.randrange(256)
            f = t / 'damaged.db'; f.write_bytes(d[:R.choice([len(d), R.randrange(len(d))])]); r = run(table, f, input=b'all\nset a int 1\nget k1\ndrop k2\n'); ok(r.returncode in (0, 1) and b'stopped' not in r.stderr, 'a damaged file', f'{i} {r.returncode} {r.stderr[-300:]}')

        # A web server, with crashes in the middle of changes, from many callers at once.
        def visit(port, k, count, bought, wrong):
            r = random.Random(f'{SEED} {k}')
            for i in range(count):
                path = r.choice(['/buy', '/buy', '/crash', '/fail', '/stock']); c = http.client.HTTPConnection('127.0.0.1', port, timeout=120); c.request('POST', path, f'me {k}'); a = c.getresponse(); body = a.read().decode(); c.close()
                if path == '/buy' and a.status == 200: bought.append(int(body))
                elif path == '/stock' and a.status == 200 and sum(map(int, body.split())) == 100000: pass
                elif not (path in ('/crash', '/fail') and a.status == 500): wrong.append((path, a.status, body))
        kinds = [('', shop, {})]
        for name, flags in (('address', '-fsanitize=address,undefined -fno-sanitize-recover=all -O1 -g'), ('thread', '-fsanitize=thread -O1 -g')):
            (t / 'p.c').write_text('int main(void) { return 0; }\n')
            if run('gcc', *flags.split(), t / 'p.c', '-o', t / 'p').returncode or run(t / 'p').returncode: print(f'skip  the {name} sanitizer: not here'); continue
            kinds.append((f' under the {name} sanitizer', build('shop', env={'CODI_CC': 'gcc', 'CODI_CFLAGS': flags}, to=t / f'shop_{name}'), {}))
        for name, program, env in kinds:
            f = t / f'shop{len(name)}.db'; p = subprocess.Popen([program, f], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True); port = int(p.stdout.readline().split()[1]); errors = []; reader = threading.Thread(target=lambda: errors.extend(p.stderr)); reader.start(); bought, wrong = [], []
            jobs = [threading.Thread(target=visit, args=(port, k, AMOUNT // (2 if name else 1), bought, wrong)) for k in range(8)]; [j.start() for j in jobs]; [j.join() for j in jobs]; p.send_signal(signal.SIGTERM); code = p.wait(60); reader.join(); bad = [e for e in errors if not re.match(r'POST /(crash: stopped at .*: division by zero|fail: changed my mind)\n', e)]
            rows = [x[0] for x in look(f, 'select id from orders')]; ok(not wrong and not bad and code == 0 and sorted(bought) == sorted(rows) and look(f, 'select count from stock') == [(100000 - len(rows),)] and healthy(f), f'a web server with a database that crashes{name}', f'{wrong[:3]} {"".join(bad)[:2500]} {code} {len(bought)} {len(rows)}')
        # Memory.
        r = run(build('bank', '--check-memory'), t / 'memory.db', '1', str(AMOUNT), '1'); ok(r.returncode == 0 and b'memory: all released' in r.stderr, 'all memory is given back', r.stderr[-300:])
        # What docs/SQLITE.md shows is what works.
        doc = ROOT / 'docs/SQLITE.md'; shown_ = re.findall(r'```codi\n(.*?)```', doc.read_text(), re.S) if doc.exists() else []; ok(len(shown_) > 2, 'docs/SQLITE.md has examples')
        for i, x in enumerate(shown_): (t / f'doc{i}.codi').write_text(x); r = subprocess.run([CODI, 'run', f'doc{i}.codi'], cwd=t, capture_output=True, stdin=subprocess.DEVNULL); ok(r.returncode == 0 and b'warning' not in r.stderr, f'example {i + 1} in docs/SQLITE.md', r.stderr.decode() + r.stdout.decode()); r = run(CODI, 'format', '--check', t / f'doc{i}.codi'); ok(r.returncode == 0, f'example {i + 1} is formatted', r.stdout.decode())
    print(f'databases next to Python\'s SQLite, killed and failing at every place, and in a web server that crashes: {net.done} checks, {net.bad} failed{", with SQLite that comes along" if OWN else ""}, seed {SEED}'); sys.exit(net.bad > 0)
