#!/usr/bin/env python3
"""std.postgres with a real PostgreSQL, with one that restarts and hangs up, and with servers that cheat. Usage: tests/postgres.py [amount] [seed]"""
import base64, hashlib, hmac, http.client, os, pwd, random, re, shutil, signal, socket, struct, subprocess, sys, tempfile, threading, time
from pathlib import Path
import net
from net import CODI, ROOT, ok, run, until

WORD = "it's geheim"
def quiet_port():
    """For a server on another device, such as a phone. Systems hand out ports from 32768 for calls, so one of those may be taken there."""
    while True:
        port = random.randrange(20000, 30000)
        with socket.socket() as s:
            try: s.bind(('127.0.0.1', port)); return port
            except OSError: pass
def free_port():
    with socket.socket() as s: s.bind(('127.0.0.1', 0)); return s.getsockname()[1]

def programs():
    """The folder with PostgreSQL's own programs, or None."""
    found = sorted(Path('/usr/lib/postgresql').glob('*/bin/initdb'), key=lambda p: int(p.parts[-3])) or [Path(x) for x in [shutil.which('initdb')] if x]; return found[-1].parent if found else None

class Postgres:
    """A server of our own. PostgreSQL refuses to run as root, so there it runs as `postgres` or `nobody`."""
    def __init__(self, bins, home, certs):
        self.bins, self.home, self.port = bins, home, free_port(); self.who = None
        if os.getuid() == 0: self.who = next(u for u in ('postgres', 'nobody') if any(p.pw_name == u for p in pwd.getpwall()))
        home.mkdir(); (home / 'word').write_text(WORD)
        for f in ('good.pem', 'good.key'): shutil.copy(certs / f, home / f); os.chmod(home / f, 0o600)
        if self.who: subprocess.run(['chown', '-R', self.who, home], check=True)
        self.call('initdb', '-D', home / 'd', '-U', 'boss', '-A', 'scram-sha-256', f'--pwfile={home}/word', '-E', 'UTF8', '--no-locale', '-N')
        rules = ['local all all scram-sha-256', 'host all old 127.0.0.1/32 md5', 'host all clear 127.0.0.1/32 password', 'host all anybody 127.0.0.1/32 trust', 'hostssl all secure 127.0.0.1/32 scram-sha-256', 'host all app,boss 127.0.0.1/32 scram-sha-256']
        conf = [f'port = {self.port}', "listen_addresses = '127.0.0.1'", f"unix_socket_directories = '{home}'", 'fsync = off', 'ssl = on', f"ssl_cert_file = '{home}/good.pem'", f"ssl_key_file = '{home}/good.key'", 'max_connections = 100', "log_statement = 'none'", "log_connections = off"]
        self.write('pg_hba.conf', '\n'.join(rules) + '\n'); self.write('postgresql.auto.conf', '\n'.join(conf) + '\n'); self.start()
        self.sql(f"create role app login password '{WORD.replace(chr(39), chr(39) * 2)}'; create role secure login password 'x'; create role anybody login; create role clear login password 'x'; set password_encryption = 'md5'; create role old login password 'x'", 'postgres'); self.sql('create database test owner app', 'postgres')
    def write(self, name, text): (self.home / 'd' / name).write_text(text)
    def call(self, tool, *a):
        c = [str(self.bins / tool), *map(str, a)]; c = ['runuser', '-u', self.who, '--', *c] if self.who else c
        r = subprocess.run(c, capture_output=True, text=True, cwd='/', stdin=subprocess.DEVNULL); assert r.returncode == 0, r.stderr + r.stdout; return r.stdout
    def start(self): self.call('pg_ctl', '-D', self.home / 'd', '-l', self.home / 'log', '-w', 'start')
    def stop(self, how='fast'): self.call('pg_ctl', '-D', self.home / 'd', '-m', how, '-w', 'stop')
    def sql(self, q, base='test'):
        """What PostgreSQL's own program says."""
        r = subprocess.run([self.bins / 'psql', '-h', '127.0.0.1', '-p', str(self.port), '-U', 'boss', '-d', base, '-qAtX', '-v', 'ON_ERROR_STOP=1', '-c', q], capture_output=True, text=True, env={**os.environ, 'PGPASSWORD': WORD}); assert r.returncode == 0, r.stderr; return r.stdout.strip()

class Between:
    """Stands between a program and the server, and changes what the server says. `change` gets a piece and gives pieces, or None to hang up."""
    def __init__(self, port, change=lambda b: [b], heard=lambda b: True):
        self.l = socket.create_server(('127.0.0.1', 0)); self.port = self.l.getsockname()[1]; self.to, self.change, self.heard = port, change, heard; threading.Thread(target=self.serve, daemon=True).start()
    def serve(self):
        while True:
            try: a, _ = self.l.accept()
            except OSError: return
            b = socket.create_connection(('127.0.0.1', self.to)); [x.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1) for x in (a, b)]
            threading.Thread(target=self.up, args=(a, b), daemon=True).start(); threading.Thread(target=self.down, args=(b, a), daemon=True).start()
    def up(self, a, b):
        try:
            while p := a.recv(65536):
                if not self.heard(p): break
                b.sendall(p)
        except OSError: pass
        for s in (a, b): self.shut(s)
    def down(self, b, a):
        try:
            while p := b.recv(65536):
                out = self.change(p)
                for q in out or []: a.sendall(q)
                if out is None: break
        except OSError: pass
        for s in (a, b): self.shut(s)
    @staticmethod
    def shut(s):
        try: s.shutdown(socket.SHUT_RDWR)
        except OSError: pass
    def close(self): self.l.close()

def msg(kind, body=b''): return kind + struct.pack('>i', len(body) + 4) + body
OK, READY = msg(b'R', struct.pack('>i', 0)), msg(b'Z', b'I')
def take(c):
    """One message of the program that asks."""
    h = b''
    while len(h) < 5:
        p = c.recv(5 - len(h))
        if not p: raise OSError('gone')
        h += p
    n = struct.unpack('>i', h[1:])[0] - 4; b = b''
    while len(b) < n: b += c.recv(n - len(b))
    return h[:1], b
def hello(c): n = struct.unpack('>i', c.recv(4))[0]; return c.recv(n - 4)
def scram(c, word=WORD, rounds=4096, nonce=lambda n: n + 'theirs', sign=lambda s: s, stop=None, ways=b'SCRAM-SHA-256\0\0'):
    """The other side of SCRAM, written from RFC 5802 with Python's own functions, so that Codi is not only tested against PostgreSQL."""
    c.sendall(msg(b'R', struct.pack('>i', 10) + ways)); _, b = take(c); first = b[b.index(b'\0') + 5:].decode()[3:]; mine = first.split('r=')[1]; salt = b'salty salt'
    if stop == 'first': c.sendall(OK + READY); return True
    server = f'r={nonce(mine)},s={base64.b64encode(salt).decode()},i={rounds}'; c.sendall(msg(b'R', struct.pack('>i', 11) + server.encode())); _, b = take(c); last = b.decode(); bare, proof = last.rsplit(',p=', 1)
    said = f'{first},{server},{bare}'.encode(); salted = hashlib.pbkdf2_hmac('sha256', word.encode(), salt, rounds); key = hmac.digest(salted, b'Client Key', 'sha256'); mine_ = bytes(a ^ b for a, b in zip(base64.b64decode(proof), hmac.digest(hashlib.sha256(key).digest(), said, 'sha256')))
    if stop == 'last': c.sendall(OK + READY); return True
    v = hmac.digest(hmac.digest(salted, b'Server Key', 'sha256'), said, 'sha256'); c.sendall(msg(b'R', struct.pack('>i', 12) + b'v=' + base64.b64encode(sign(v)))); c.sendall(OK + READY); return mine_ == key
def rest(c):
    """Listens until the program that asks is gone. Closing earlier could throw away what was said last."""
    c.settimeout(3)
    while c.recv(65536): pass
def fake(talk):
    """A server that does what `talk` says. Gives its port and what `talk` gave back."""
    got = []; l = socket.create_server(('127.0.0.1', 0))
    def serve():
        c, _ = l.accept()
        try: got.append(talk(c))
        except (OSError, IndexError, ValueError, struct.error) as e: got.append(e)
        c.close(); l.close()
    threading.Thread(target=serve, daemon=True).start(); return l.getsockname()[1], got

if __name__ == '__main__':
    AMOUNT = int(sys.argv[1]) if len(sys.argv) > 1 else 100; SEED = int(sys.argv[2]) if len(sys.argv) > 2 else random.randrange(1 << 32); R = random.Random(SEED)
    bins = programs()
    if not bins or not shutil.which('go'): print('skip  std.postgres: PostgreSQL and Go are needed for this'); sys.exit(bool(os.environ.get('CI')))
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as t:
        t = Path(t); os.chmod(t, 0o755); certs = t / 'certs'; certs.mkdir(); peer = t / 'peer'
        r = subprocess.run(['go', 'build', '-o', str(peer), '.'], cwd=ROOT / 'tests/net/peer', capture_output=True, text=True, env={**os.environ, 'GOFLAGS': '-mod=mod', 'GOTOOLCHAIN': 'local'}); ok(r.returncode == 0, 'the tool that makes certificates builds', r.stderr); run(peer, 'certs', certs)
        def build(name, *more, env={}, to=None): r = run(CODI, 'build', f'tests/postgres/{name}.codi', '-o', to or t / name, *more, env=env); ok(r.returncode == 0, f'builds {name}', r.stderr.decode()); return to or t / name
        shop, ask = build('shop'), build('ask'); pg = Postgres(bins, t / 'pg', certs)
        try:
            def say(q='', user='app', word=WORD, how='plain', host='127.0.0.1', port=None): r = run(ask, host, port or pg.port, how, user, word, q); return r.stdout.decode('utf-8', 'surrogateescape').rstrip('\n') if r.returncode == 0 and not r.stderr else f'CRASHED {r.returncode} {r.stderr[-400:]}'
            # What a crashed task had counted of the program's own settings stays counted, so leaks are looked for where nothing crashes.
            os.environ['ASAN_OPTIONS'] = 'detect_leaks=0'; r = run(CODI, 'test', 'tests/postgres/language.codi', env={'CODI_PG_PORT': str(pg.port), 'CODI_CC': 'gcc', 'CODI_CFLAGS': '-fsanitize=address,undefined -fno-sanitize-recover=all -O1 -g', 'ASAN_OPTIONS': 'detect_leaks=1'}); ok(r.returncode == 0 or b'sanitize' in r.stderr and b'cannot find' in r.stderr, 'the language tests under the address sanitizer', (r.stdout + r.stderr).decode()[-2500:])
            r = run(CODI, 'test', 'tests/postgres/language.codi', '--check-memory', env={'CODI_PG_PORT': str(pg.port)}); ok(r.returncode == 0 and b'memory: all released' in r.stdout + r.stderr, 'the language tests', (r.stdout + r.stderr).decode()[-2500:])
            # Signing in.
            for user, word, want in (('app', WORD, '?column?: 1'), ('app', 'wrong', 'error: the database did not let this program in: password authentication failed for user "app" (28P01)'), ('app', '', 'error: the database asks for a password'), ('old', 'x', 'error: the database wants the password in an old and unsafe way; use scram-sha-256 there'), ('clear', 'x', 'error: the database wants the password in an old and unsafe way; use scram-sha-256 there'),
                ('anybody', '', '?column?: 1'), ('anybody', 'x', 'error: the database let this program in without asking for the password, so it may not be the right one; leave the password out if that is meant to be'), ('secure', 'x', 'error: the database did not let this program in: no pg_hba.conf entry for host "127.0.0.1", user "secure", database "test", no encryption (28000)')): got = say('', user, word); ok(got == want, f'{user} with {word!r}', got)
            for word in ('grün 🙂', 'a,b=c', '"', 'x' * 900, ' spaces '): pg.sql(f"alter role secure password '{word}'"); got = say('', 'secure', word, certs / 'root.pem', 'localhost'); ok(got == '?column?: 1', f'the password {word[:20]!r}', got)
            # Encryption.
            got = say("select ssl, version from pg_stat_ssl where pid = pg_backend_pid()", how=certs / 'root.pem', host='localhost'); ok(got == "ssl,version: true,'TLSv1.3'", 'it is encrypted', got)
            for how, host, want in (('safe', 'localhost', 'nobody that this program trusts has signed its certificate'), (certs / 'root.pem', '127.0.0.2', "can't reach|127.0.0.2")): got = say('', how=how, host=host); ok(got.startswith('error: ') and re.search(want, got), f'not with {how} at {host}', got)
            for body in (b'S' + msg(b'E', b'Mfooled\0\0'), b'S' * 2 + OK + READY, b'N', b'E', b'', b'x'): port, got_ = fake(lambda c: (hello(c), c.sendall(body), time.sleep(.3))); got = say('', how='safe', port=port); ok(got.startswith('error: ') and 'fooled' not in got, f'an answer of {body[:8]!r} to the wish for encryption', got)
            # Servers that cheat.
            plain = lambda c: hello(c)
            def cheat(name, talk, want): port, back = fake(talk); got = say('', port=port); ok(got.startswith('error: ') and re.search(want, got), f'a server that {name}', f'{got} {back}'); return back
            port, back = fake(lambda c: (hello(c), scram(c), [take(c) for _ in range(5)], [c.sendall(x) for x in (msg(b'1'), msg(b'2'), msg(b'T', b'\0\1a\0' + struct.pack('>ihihih', 0, 0, 25, -1, -1, 0)), msg(b'D', b'\0\1\0\0\0\2ok'), msg(b'C', b'SELECT 1\0'), READY)], rest(c))[1]); got = say('', port=port); ok(got == "a: 'ok'" and until(lambda: back) and back[0] is True, 'one written in Python that follows the rules', f'{got} {back}')
            cheat('does not know the password', lambda c: (hello(c), scram(c, word='guess')), 'could not prove that it knows the password'); cheat('proves it wrongly', lambda c: (hello(c), scram(c, sign=lambda s: s[:-1] + bytes([s[-1] ^ 1]))), 'could not prove'); cheat('proves nothing', lambda c: (hello(c), scram(c, sign=lambda s: b'')), 'could not prove')
            cheat('leaves out the end', lambda c: (hello(c), scram(c, stop='last')), 'left out a step'); cheat('leaves out the middle', lambda c: (hello(c), scram(c, stop='first')), 'left out a step'); cheat('does not ask', lambda c: (hello(c), c.sendall(OK + READY), time.sleep(.2)), 'without asking for the password'); cheat('says nothing about it', lambda c: (hello(c), c.sendall(READY), rest(c)), 'left out a step'); cheat('lets a program in twice', lambda c: (hello(c), c.sendall(READY + OK + READY), rest(c)), 'left out a step|without asking')
            cheat('takes a weak password store', lambda c: (hello(c), scram(c, rounds=1)), 'not safe, with 1 rounds'); cheat('wants endless work', lambda c: (hello(c), scram(c, rounds=2000000000)), 'not safe'); cheat('answers an old question', lambda c: (hello(c), scram(c, nonce=lambda n: 'x' + n)), 'another question'); cheat('adds nothing of its own', lambda c: (hello(c), scram(c, nonce=lambda n: n)), 'another question'); cheat('knows only other ways', lambda c: (hello(c), scram(c, ways=b'SCRAM-SHA-256-PLUS\0\0')), 'does not know')
            for body in (msg(b'R', b'\0'), msg(b'R', struct.pack('>i', 11)), b'R\0\0\0\3', b'R\xff\xff\xff\xff', b'R\x7f\xff\xff\xff', msg(b'E'), msg(b'E', b'M'), msg(b'E', b'Mno end'), msg(b'R', struct.pack('>i', 10)), b'HTTP/1.1 400 Bad\r\n\r\n', b'\0' * 100, b''): cheat(f'says {body[:20]!r}', lambda c: (hello(c), c.sendall(body), time.sleep(.1)), '.')
            got = say('', how='safe', port=fake(lambda c: (hello(c), c.sendall(b'N'), rest(c)))[0]); ok(got.endswith('does not offer encryption; set `plain` to true if the network is safe'), 'a server without encryption', got)
            column = lambda name, kind: name + b'\0' + struct.pack('>ihihih', 0, 0, kind, -1, -1, 0)
            def answer(*says): return lambda c: (hello(c), scram(c), [take(c) for _ in range(5)], c.sendall(b''.join(says) + READY), rest(c))
            one, end = msg(b'T', b'\0\1' + column(b'a', 25)), msg(b'C', b'SELECT 1\0')
            for name, says in (('two fields for one column', (one, msg(b'D', b'\0\2\0\0\0\1x\0\0\0\1y'), end)), ('no field for one column', (one, msg(b'D', b'\0\0'), end)), ('a row without columns', (msg(b'D', b'\0\1\0\0\0\1x'), end)), ('a field longer than its row', (one, msg(b'D', b'\0\1\0\0\0\5x'), end)), ('a negative length', (one, msg(b'D', b'\0\1\xff\xff\xff\xfex'), end)), ('more columns than it describes', (msg(b'T', b'\0\2' + column(b'a', 25)), end)), ('half a row', (one, msg(b'D', b'\0\1\0\0'), end))): cheat(f'gives {name}', answer(*says), "sent something that can't be read")
            for kind, text, want in ((20, b'5', '5'), (20, b'five', "'five'"), (701, b'x', "'x'"), (701, b'1e3', '1000.0'), (17, b'\\x0g', "'\\x0g'"), (17, b'\\x000', "'\\x000'"), (17, b'\\x', 'bytes 0'), (17, b'\\xAB', "'\\xAB'"), (17, b'\\x0:', "'\\x0:'"), (17, b'\\x00ff10', 'bytes 3'), (16, b't', 'true')): got = say('', port=fake(answer(msg(b'T', b'\0\1' + column(b'a', kind)), msg(b'D', b'\0\1' + struct.pack('>i', len(text)) + text), end))[0]); ok(got == f'a: {want}', f'{text!r} as a value of kind {kind}', got)
            for n in range(4): cheat(f'says that a message has {n} bytes', lambda c, n=n: (hello(c), c.sendall(b'N' + struct.pack('>i', n) + b'\0' * 9), rest(c)), 'this is not a message from PostgreSQL')
            # What comes before the encryption could be from anybody, so it must never be taken for an answer.
            after = []
            def early(c): hello(c); c.sendall(b'S' + msg(b'R', struct.pack('>i', 0)) + READY + answers); c.settimeout(2); after.append(c.recv(4096)); rest(c)
            answers = one + msg(b'D', b'\0\1\0\0\0\5early') + end + READY; got = say('', how='safe', port=fake(early)[0]); ok(got.startswith('error: ') and 'early' not in got and after and after[0][:1] in (b'\x16', b'') and b'user' not in after[0], 'answers from before the encryption', f'{got} {after}')
            last = []
            def polite(c): hello(c); scram(c); [take(c) for _ in range(5)]; c.sendall(one + end + READY); last.append(take(c))
            got = say('', port=fake(polite)[0]); ok(until(lambda: last) and last[0] == (b'X', b''), 'a goodbye at the end', f'{got} {last}')
            start = time.monotonic(); cheat('says nothing', lambda c: (hello(c), time.sleep(6)), 'took longer than 3000 ms to let this program in'); ok(time.monotonic() - start < 5, 'and that takes no longer than allowed')
            # Answers that are cut into single bytes, and damaged ones.
            all_kinds = "select g, g % 2 = 0 as even, repeat('é', g) as t, null as n, g / 7.0::float8 as f, decode(repeat('00ff', g), 'hex') as b from generate_series(1, 40) g"; right = say(all_kinds); ok(len(right.split('\n')) == 40, 'an answer of every kind', right[:300]); b = Between(pg.port, lambda p: [p[i:i + 1] for i in range(len(p))]); ok(say(all_kinds, port=b.port) == right, 'byte by byte'); b.close(); b = Between(pg.port, lambda p: [p[i:i + 7] for i in range(0, len(p), 7)]); ok(say(all_kinds, port=b.port) == right, 'seven bytes at a time'); b.close()
            kinds = {'same': 0, 'other': 0, 'error': 0}
            def one(i):
                R = random.Random(f'{SEED} damage {i}'); left = [R.randrange(6000) if R.random() < .7 else R.randrange(700)]; how = R.randrange(3)
                def damage(p):
                    n = left[0]; left[0] -= len(p)
                    if not 0 <= n < len(p): return [p]
                    return [p[:n] + bytes([p[n] ^ 1 << R.randrange(8)]) + p[n + 1:]] if how == 0 else [p[:n] + p[n + 1:], b''] if how == 1 else ([p[:n]] and None)
                b = Between(pg.port, damage); got = say(all_kinds, port=b.port); b.close(); kinds['same' if got == right else 'error' if got.startswith('error: ') else 'other'] += 1; ok(not got.startswith('CRASHED'), f'a damaged answer, {i}', got)
            todo = iter(range(AMOUNT * 3)); jobs = [threading.Thread(target=lambda: [one(i) for i in iter(lambda: next(todo, None), None)]) for _ in range(24)]; [j.start() for j in jobs]; [j.join() for j in jobs]
            ok(kinds['error'] > AMOUNT, 'most damage is noticed', kinds)
            # Hanging up at the worst moment.
            pg.sql('create table if not exists marks (n bigint); grant all on marks to app; truncate marks')
            (t / 'commit.codi').write_text('use std.postgres\nfn main() -> ! uses io, net.connect, env {\n    var to = postgres.at("127.0.0.1", "test", "app").with_password(secret("it\'s geheim"))\n    to.port = try args()[0].parse_int()\n    to.plain = true\n    try postgres.open(to, fn(db) -> ! {\n        let a = db.change(fn(t) = t.run("insert into marks values (1)")) catch why { print(why); postgres.Done { changed: 0 } }\n        print("{(try db.run("insert into marks values (2)")).changed}")\n    })\n}\n'); r = run(CODI, 'build', t / 'commit.codi', '-o', t / 'commit'); ok(r.returncode == 0, 'builds', r.stderr)
            for after in (False, True):
                state = {'cut': False}
                def heard(p): state['cut'] = state['cut'] or b'commit' in p; return after or not state['cut']
                b = Between(pg.port, lambda p: None if state['cut'] and not state.setdefault('done', False) and not state.update(done=True) else [p], heard); r = run(t / 'commit', b.port); out = r.stdout.decode(); b.close(); ok('it is not known whether this change was made' in out, f'the line is cut {"after" if after else "before"} the end of a change arrives', out + r.stderr.decode())
            ok(pg.sql('select count(*) from marks where n = 1') == '1', 'and that is true: once it was made, and once not')
            b = Between(pg.port, lambda p: [p.replace(b'COMMIT\0', b'REVOKE\0')]); r = run(t / 'commit', b.port); b.close(); ok('this change was given up after an earlier error' in r.stdout.decode(), 'an end that is no commit', r.stdout.decode() + r.stderr.decode())
            # A web server with many callers, some of whom make it crash, while connections are cut and the database restarts.
            pg.sql('drop table if exists stock, orders; create table stock (count bigint not null); create table orders (id bigint generated always as identity primary key, who text not null); alter table stock owner to app; alter table orders owner to app')
            def visit(port, k, count, bought, wrong, rough):
                r = random.Random(f'{SEED} {k}')
                for i in range(count):
                    path = r.choice(['/buy', '/buy', '/crash', '/fail', '/stock', '/sleep']); c = http.client.HTTPConnection('127.0.0.1', port, timeout=120); c.request('POST', path, f'me {k}'); a = c.getresponse(); body = a.read().decode(); c.close()
                    if path == '/buy' and a.status == 200: bought.append(int(body))
                    elif path == '/stock' and a.status == 200 and sum(map(int, body.split())) == 100000: pass
                    elif not (path in ('/crash', '/fail', '/sleep') or rough) or a.status != 500: wrong.append((path, a.status, body))
            builds = [('', shop)]
            for name, flags in (('address', '-fsanitize=address,undefined -fno-sanitize-recover=all -O1 -g'), ('thread', '-fsanitize=thread -O1 -g')):
                (t / 'p.c').write_text('int main(void) { return 0; }\n')
                if run('gcc', *flags.split(), t / 'p.c', '-o', t / 'p').returncode or run(t / 'p').returncode: print(f'skip  the {name} sanitizer: not here'); continue
                builds.append((f' under the {name} sanitizer', build('shop', env={'CODI_CC': 'gcc', 'CODI_CFLAGS': flags}, to=t / f'shop_{name}')))
            expected = r'POST /(crash: stopped at .*: division by zero|fail: changed my mind|sleep: this took longer than 50 ms)\n'
            for name, program in builds:
                for rough in (False, True):
                    pg.sql('truncate stock, orders; insert into stock values (100000)'); how, host = (certs / 'root.pem', 'localhost') if rough else ('', '127.0.0.1'); p = subprocess.Popen([program, str(pg.port), host, how, '5'], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True); port = int((p.stdout.readline() + ' 0').split()[1]); errors = []; reader = threading.Thread(target=lambda: errors.extend(p.stderr)); reader.start(); bought, wrong = [], []
                    jobs = [threading.Thread(target=visit, args=(port, k, AMOUNT // (4 if name else 2), bought, wrong, rough)) for k in range(12)]; [j.start() for j in jobs]; most = 0
                    while any(j.is_alive() for j in jobs):
                        time.sleep(.05); most = max(most, int(pg.sql("select count(*) from pg_stat_activity where usename = 'app' and (state != 'active' or query not like '%pg_sleep%')")))
                        if rough: pg.sql("select pg_terminate_backend(pid) from pg_stat_activity where usename = 'app' order by random() limit 1"); time.sleep(.1)
                    if rough: pg.stop('immediate'); pg.start(); visit(port, 99, 20, bought, wrong, False)
                    p.send_signal(signal.SIGTERM); code = p.wait(60); reader.join(); bad = [e for e in errors if not re.match(expected, e) and not (rough and re.match(r'POST /\w+: .*(connection|terminat|57P0|hung up|encryption|not known)', e))]; rows = sorted(int(x) for x in pg.sql('select id from orders').split()); stock = int(pg.sql('select count from stock'))
                    ok(not wrong and not bad and code == 0 and set(bought) <= set(rows) and (rough or len(bought) == len(rows)) and stock == 100000 - len(rows), f'a web server with a database{" that is cut off and restarts" if rough else ""}{name}', f'{wrong[:3]} {"".join(bad)[:2000]} {code} {len(bought)} {len(rows)} {stock}'); ok(rough or most <= 6, 'no more connections than allowed', most)
                    ok(until(lambda: pg.sql("select count(*) from pg_stat_activity where usename = 'app'") == '0'), 'all connections are closed at the end')
            # After a hard stop, PostgreSQL says where its journal ends.
            # A damaged answer can change the server's half of the one-time word. Only the server can notice that.
            log = (pg.home / 'log').read_text(); left = re.sub(r'.*(invalid input syntax for type date|invalid byte sequence|LOG:  invalid .* (?:at|LSN) [0-9A-F]+/[0-9A-F]+|FATAL:  invalid SCRAM response\n.*DETAIL:  Nonce does not match\.).*', '', log); ok('PANIC' not in log and 'invalid' not in left, 'PostgreSQL never got something that it could not read', re.findall(r'.*(?:PANIC|invalid).*\n.*', left)[:5])
            # What docs/POSTGRES.md shows.
            doc = ROOT / 'docs/POSTGRES.md'; shown = re.findall(r'```codi\n(.*?)```', doc.read_text(), re.S) if doc.exists() else []; ok(len(shown) > 1, 'docs/POSTGRES.md has examples')
            for i, x in enumerate(shown): (t / f'doc{i}.codi').write_text(x); r = run(CODI, 'check', t / f'doc{i}.codi'); ok(r.returncode == 0 and b'warning' not in r.stderr, f'example {i + 1} in docs/POSTGRES.md', r.stderr.decode() + r.stdout.decode()); r = run(CODI, 'format', '--check', t / f'doc{i}.codi'); ok(r.returncode == 0, f'example {i + 1} is formatted', r.stdout.decode())
            version = pg.sql('show server_version').split()[0]
        finally: pg.stop('immediate')
    print(f'PostgreSQL {version}, also cut off, restarted, damaged and faked: {net.done} checks, {net.bad} failed, seed {SEED}'); sys.exit(net.bad > 0)
