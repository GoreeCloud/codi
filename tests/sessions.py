#!/usr/bin/env python3
"""std.sessions, cookies, forms with files and forged requests, against Go, a real browser and PostgreSQL. Usage: tests/sessions.py [amount] [seed]"""
import hashlib, http.client, http.server, os, random, re, shutil, signal, socket, sqlite3, string, subprocess, sys, tempfile, threading, time, urllib.parse
from pathlib import Path
import net
from net import CODI, ROOT, Service, ok, run, until
from postgres import Postgres, free_port, programs
from tls import Peer

MINUTE, DAY = 60, 86400
class Site(Service):
    """A running `members.codi`. `later` moves its clock."""
    def __init__(self, program, store='memory', guests='', how='', shim=None, port=0):
        self.said = []; self.family = socket.AF_INET; self.to = '127.0.0.1'; self.clock = Path(tempfile.mkstemp()[1]); self.clock.write_text('0'); env = {**os.environ, 'CODI_PG_PORT': str(port), 'CLOCK': str(self.clock)}
        if shim: env['LD_PRELOAD'] = str(shim)
        self.p = subprocess.Popen([str(program), str(store), guests, how], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=env)
        first = self.p.stdout.readline().split(); self.port = int(first[1]) if len(first) == 2 else 0; ok(self.port > 0, f'the site starts, sessions in {store}', self.p.stderr.read() if not self.port else '')
        self.reader = threading.Thread(target=lambda: self.said.extend(l.rstrip('\n') for l in self.p.stdout), daemon=True); self.reader.start()
    def later(self, seconds): self.clock.write_text(str(int(self.clock.read_text()) + seconds))
class Answer:
    def __init__(self, r): self.status = r.status; self.headers = r.getheaders(); self.body = r.read(); self.cookies = [v for k, v in self.headers if k.lower() == 'set-cookie']
    def header(self, name): return next((v for k, v in self.headers if k.lower() == name.lower()), None)
def ask(port, method, path, body=None, headers={}):
    c = http.client.HTTPConnection('127.0.0.1', port, timeout=30); c.putrequest(method, path)
    if body is not None: c.putheader('Content-Length', str(len(body)))
    for k, v in headers.items() if isinstance(headers, dict) else headers: c.putheader(k, v)
    c.endheaders(body); r = Answer(c.getresponse()); c.close(); return r

class Browser:
    """Keeps cookies like a browser, and does what a person does."""
    def __init__(self, site): self.site = site; self.jar = {}
    def go(self, path, form=None, **more):
        headers = {'Cookie': '; '.join(f'{k}={v}' for k, v in self.jar.items())} if self.jar else {}; body = None
        if form is not None: body = urllib.parse.urlencode(form).encode(); headers.update({'Content-Type': 'application/x-www-form-urlencoded', 'Sec-Fetch-Site': 'same-origin'})
        r = ask(self.site.port, 'GET' if form is None else 'POST', path, body, {**headers, **more})
        for c in r.cookies:
            name, _, rest = c.partition('='); value = rest.split(';')[0]
            if 'Max-Age=0' in c: self.jar.pop(name, None)
            else: self.jar[name] = value
        return r
    def who(self): return re.search(r'<p id=who>(.*?)</p>', self.go('/').body.decode())[1]
    def enter(self, who): r = self.go('/in', {'who': who}); ok(r.status == 303, f'{who} signs in', r.body); return r
    def code(self): return next(iter(self.jar.values()), None)

def signing_in(program, store, name, shim, secret, port=0, R=random):
    """The life of sessions, the same wherever they are kept. `secret` gives everything that is stored."""
    s = Site(program, store, shim=shim, port=port); a, b, other = Browser(s), Browser(s), Browser(s); say = lambda what: f'{what}, kept in {name}'
    ok(a.who() == 'nobody' and not a.jar, say('a stranger is nobody, and gets no cookie'))
    r = a.enter('ada'); c = r.cookies[0] if len(r.cookies) == 1 else ''
    ok(re.fullmatch(r'__Host-session=[A-Za-z0-9_-]{43}; Path=/; SameSite=Lax; Max-Age=7776000; HttpOnly; Secure', c) and r.header('Cache-Control') == 'no-store', say('the cookie'), r.headers); ok(a.who() == 'ada', say('somebody stays signed in'))
    other.enter('<b>'); b.enter('ada'); ok(other.who() == '&lt;b&gt;' and b.who() == 'ada' and len({a.code(), b.code(), other.code()}) == 3, say('several at once'))
    listed = lambda x: [l.split(' ') for l in x.go('/all', {}).body.decode().splitlines()]; mine = listed(a); ids = {x[0] for x in mine}
    ok(len(mine) == 2 and all(x[1] == 'ada' for x in mine) and ids == {hashlib.sha256(x.code().encode()).hexdigest() for x in (a, b)}, say('the list of who is where'), mine)
    if secret: kept = secret(); ok(all(x.code().encode() not in kept and hashlib.sha256(x.code().encode()).hexdigest().encode() in kept for x in (a, b, other)), say('only a hash is kept'))
    # Codes that are wrong. An id from the list is not one either.
    code = a.code(); turned = code[:-1] + ('A' if code[-1] != 'A' else 'E')
    for bad in ('', 'x', code[:-1], code + 'A', turned, code.swapcase(), code + '=', ' ' + code[1:], mine[0][0], mine[0][0][:43], "' or 1=1 --", 'x' * 5000, '%00', code[:42] + '%'):
        ok(b'nobody' in ask(s.port, 'GET', '/', None, {'Cookie': f'__Host-session={bad}'}).body, say(f'a wrong code {bad[:50]!r}'))
    for header in (f'session={code}', f'__host-session={code}', f'__Host-session={code}; __Host-session={other.code()}', f'__Host-session={other.code()}; __Host-session={code}', f'__Host-session={code}, x'): ok(b'nobody' in ask(s.port, 'GET', '/', None, {'Cookie': header}).body, say('a code that comes in a wrong way'), header)
    ok(b'ada' in ask(s.port, 'GET', '/', None, {'Cookie': f'theme=dark; __Host-session={code};x=y'}).body, say('other cookies do no harm'))
    # Signing in again gives a new code, and the old one is worth nothing. So nobody can put a code of their own into the browser first.
    old = a.code(); a.enter('eve'); ok(a.who() == 'eve' and a.code() != old and b'nobody' in ask(s.port, 'GET', '/', None, {'Cookie': f'__Host-session={old}'}).body and len(listed(b)) == 1, say('a new code for each time'))
    planted = Browser(s); planted.jar['__Host-session'] = 'A' * 43; planted.enter('ada'); ok(planted.code() != 'A' * 43 and planted.who() == 'ada', say('a code that was put there is not taken'))
    ok(a.go('/in', {'who': ''}).status == 500 and a.who() == 'eve', say('somebody without a name'))
    # Signing out here, elsewhere and everywhere.
    old = a.code(); r = a.go('/out', {}); ok(r.status == 303 and r.cookies == ['__Host-session=; Path=/; SameSite=Lax; Max-Age=0; HttpOnly; Secure'] and a.who() == 'nobody' and b'nobody' in ask(s.port, 'GET', '/', None, {'Cookie': f'__Host-session={old}'}).body, say('signing out'), r.headers)
    theirs = listed(other)[0][0]; hers = [x[0] for x in listed(b)]; ok(len(hers) == 2 and b.go('/end-one', {'id': theirs}).body == b'false' and other.who() != 'nobody' and b.go('/end-one', {'id': 'nothing'}).body == b'false', say("somebody else's is left alone"))
    gone = hashlib.sha256(planted.code().encode()).hexdigest(); ok(b.go('/end-one', {'id': gone}).body == b'true' and planted.who() == 'nobody' and b.who() == 'ada', say('signing out one'))
    many = [Browser(s) for _ in range(5)]; [x.enter('ada') for x in many]; b.go('/end-all', {}); ok(b.who() == 'ada' and all(x.who() == 'nobody' for x in many) and other.who() != 'nobody', say('signing out everywhere else')); b.go('/end-all', {'me': '1'}); ok(b.who() == 'nobody', say('and here'))
    # Time. The clock of the program moves, not ours.
    if shim:
        x, y, z = Browser(s), Browser(s), Browser(s); x.enter('ada'); y.enter('ada'); z.enter('ada'); first = {l[0]: l for l in listed(x)}; me = hashlib.sha256(x.code().encode()).hexdigest(); ok(len(first) == 3, say('three of them'))
        s.later(3 * 3600); x.who(); ok({l[0]: l for l in listed(x)}[me] == first[me], say('a visit soon after is not written down')); s.later(3600); x.who(); now = {l[0]: l for l in listed(x)}
        ok(now[me][2] == first[me][2] and int(now[me][3]) - int(first[me][3]) >= 4 * 3600 * 10**9 and listed(x)[0][0] == me, say('a later one is, and the last one is first'), now)
        s.later(14 * DAY - 4 * 3600 - MINUTE); ok(y.who() == 'ada', say('just before the time without a visit is over')); s.later(2 * MINUTE); ok(len(listed(x)) == 2 and z.who() == 'nobody' and y.who() == 'ada' and x.who() == 'ada', say('and just after'))
        for i in range(7): s.later(10 * DAY); ok(x.who() == 'ada', say('visits keep it going'))
        left = 90 * DAY - (14 * DAY + MINUTE + 70 * DAY); s.later(left - 30); ok(x.who() == 'ada', say('just before all of the time is over')); s.later(60); ok(x.who() == 'nobody' and y.who() == 'nobody', say('and after that no visit helps'))
        [Browser(s).enter('old') for _ in range(20)]; s.later(15 * DAY); x.enter('ada'); ok(secret is None or secret(True) == 1, say('what is over is taken away'), secret and secret(True))
    # Many at once, each with a name of its own.
    wrong = []
    def visit(k):
        r = random.Random(k); me = Browser(s); who = f'p{k}'; inside = False
        for _ in range(25):
            what = r.randrange(6)
            if what == 0: me.enter(who); inside = True
            elif what == 1: me.go('/out', {}); inside = False
            elif what == 2 and inside: me.go('/end-all', {})
            elif me.who() != (who if inside else 'nobody'): wrong.append((k, inside))
    jobs = [threading.Thread(target=visit, args=(k,)) for k in range(12)]; [j.start() for j in jobs]; [j.join() for j in jobs]; ok(not wrong and not s.trouble()[1:], say('many at once'), f'{wrong[:5]} {s.trouble()[:3]}')
    b.enter('ada'); codes = b.jar; when = s.clock.read_text(); code, err = s.end(); ok(code == 0 and not err, say('ends well'), f'{code} {err}')
    s = Site(program, store, shim=shim, port=port); s.clock.write_text(when); again = Browser(s); again.jar = codes
    ok(again.who() == ('nobody' if name == 'memory' else 'ada'), say('after the program was started again')); s.end()

LETTERS = string.ascii_letters + string.digits
def a_form(R):
    """A form with fields and files, as browsers write it."""
    mark = '----' + ''.join(R.choice(LETTERS) for _ in range(R.choice([1, 20, 60]))); out = b''; want = []
    for _ in range(R.choice([0, 1, 1, 2, 5])):
        name = ''.join(R.choice('ab é;=,.x') for _ in range(R.randrange(1, 8))); file = R.choice([None, None, '', 'a.txt', 'ü 1;x=y.png']); kind = R.choice(['', 'text/plain', 'image/png; a=b']); data = R.choice([b'', b'x', b'\r\n', b'--', b'\r\n--', b'\r\n--' + mark[:-1].encode(), R.randbytes(R.randrange(200)), b'\r\n\r\n', b'\r'])
        out += f'--{mark}\r\nContent-Disposition: form-data; name="{name}"'.encode() + (b'' if file is None else f'; filename="{file}"'.encode()) + (f'\r\nContent-Type: {kind}'.encode() if kind else b'') + b'\r\n\r\n' + data + b'\r\n'; want.append((name, file, kind, data))
    return mark, out + f'--{mark}--\r\n'.encode(), ''.join(f'n{n.encode().hex()} {"-" if f is None else "f" + f.encode().hex()} k{k.encode().hex()} d{d.hex()}\n' for n, f, k, d in want).encode()

if __name__ == '__main__':
    COUNT = int(sys.argv[1]) if len(sys.argv) > 1 else 1500; SEED = int(sys.argv[2]) if len(sys.argv) > 2 else random.randrange(1 << 32); R = random.Random(SEED)
    if not shutil.which('go'): print('skip  std.sessions: it is tested against Go, which is not here'); sys.exit(bool(os.environ.get('CI')))
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as t:
        t = Path(t); os.chmod(t, 0o755); peer = t / 'peer'; certs = t / 'certs'; certs.mkdir()
        r = subprocess.run(['go', 'build', '-o', str(peer), '.'], cwd=ROOT / 'tests/net/peer', capture_output=True, text=True, env={**os.environ, 'GOFLAGS': '-mod=mod', 'GOTOOLCHAIN': 'local'}); ok(r.returncode == 0, 'the opponent builds', r.stderr); run(peer, 'certs', certs)
        def build(name, *more, env={}): r = run(CODI, 'build', 'tests/http/members.codi', '-o', t / name, *more, env={**os.environ, **env}); ok(r.returncode == 0, 'builds members', r.stderr.decode()); return t / name
        site = build('members')
        # A clock that this test can move.
        (t / 'c.c').write_text('#define _GNU_SOURCE\n#include <dlfcn.h>\n#include <stdio.h>\n#include <stdlib.h>\n#include <time.h>\nint clock_gettime(clockid_t c, struct timespec *t) { static int (*real)(clockid_t, struct timespec *); if (!real) real = (int (*)(clockid_t, struct timespec *))dlsym(RTLD_NEXT, "clock_gettime"); int r = real(c, t); char *p = getenv("CLOCK"); if (c != CLOCK_REALTIME || !p) return r; FILE *f = fopen(p, "r"); long n = 0; if (f) { if (fscanf(f, "%ld", &n) != 1) n = 0; fclose(f); } t->tv_sec += n; return r; }\n')
        shim = t / 'clock.so'; r = run('gcc', '-shared', '-fPIC', '-O1', t / 'c.c', '-o', shim, '-ldl'); shim = shim if r.returncode == 0 else print('skip  moving the clock: gcc is not here')

        # Where sessions are kept.
        signing_in(site, 'memory', 'memory', shim, None)
        base = t / 'site.db'
        def stored(count=False):
            with sqlite3.connect(base) as c: return c.execute("select count(*) from codi_sessions where who in ('old', 'ada')").fetchone()[0] if count else repr(c.execute('select * from codi_sessions').fetchall()).encode()
        signing_in(site, base, 'SQLite', shim, stored)
        bins = programs()
        if bins:
            pg = Postgres(bins, t / 'pg', certs)
            try: signing_in(site, 'postgres', 'PostgreSQL', shim, lambda count=False: int(pg.sql("select count(*) from codi_sessions where who in ('old', 'ada')")) if count else pg.sql('select * from codi_sessions').encode(), pg.port)
            finally: pg.stop('immediate')
        else: print('skip  sessions in PostgreSQL: it is not here')

        # Cookies.
        s = Site(site, guests='https://friend.example'); read = lambda *h: ask(s.port, 'GET', '/cookie', None, [('Cookie', x) for x in h]).body.decode('latin-1')
        for header, want in (('a=1', '=1'), ('b=2; a=1', '=1'), ('a=1;b=2', '=1'), ('  a = 1 ; b', '=1'), ('a=', '='), ('a=b=c', '=b=c'), ('a="x"', '="x"'), ('a', 'none'), ('A=1', 'none'), ('aa=1', 'none'), ('', 'none'), ('a=1; a=1', 'none'), ('a=1; b=2; a=3', 'none'), ('b="; a=1"', '=1"'), (';;a=1;;', '=1')): ok(read(header) == want, f'cookie {header!r}', read(header))
        ok(read('a=1', 'b=2') == 'none' and read() == 'none', 'cookies in two headers')
        put = lambda **k: ask(s.port, 'GET', '/set?' + urllib.parse.urlencode(k))
        for k, want in (({}, 'a=v; Path=/; SameSite=Lax; HttpOnly; Secure'), ({'seconds': 60}, 'a=v; Path=/; SameSite=Lax; Max-Age=60; HttpOnly; Secure'), ({'scripts': 1}, 'a=v; Path=/; SameSite=Lax; Secure'), ({'plain': 1}, 'a=v; Path=/; SameSite=Lax; HttpOnly'), ({'gone': 1, 'seconds': 5}, 'a=; Path=/; SameSite=Lax; Max-Age=0; HttpOnly; Secure')):
            r = put(name='a', value='v', **k); ok(r.cookies == [want] and r.header('Cache-Control') == 'no-store', f'sets {k}', r.headers)
        r = put(name='a', value='v', keep=1); ok([v for k, v in r.headers if k == 'Cache-Control'] == ['private'], 'what the page says about keeping it stays', r.headers); r = put(name='a', value="!#$%&'()*+-./:<=>?@[]^_`{|}~aZ9"); ok(r.cookies and r.cookies[0].startswith("a=!#$%&'()*+-./:<=>?@[]^_`{|}~aZ9; "), 'every letter that fits', r.cookies)
        for name, value in [('a', f'x{c}y') for c in ';, "\\\r\n\0\x7f\té'] + [('', 'v'), ('a b', 'v'), ('a=', 'v'), ('a;', 'v'), ('a\r\nX: y', 'v'), ('é', 'v')]: r = put(name=name, value=value); ok(r.status == 500 and not r.cookies, f'a cookie {name!r}: {value!r} is not sent', r.headers)
        ok(put(name='a', value='v', seconds=-1).status == 500 and put(name='a;b', value='v', gone=1).status == 500, 'nor one with a strange time, or to take away')
        r = ask(s.port, 'GET', '/'); ok(r.header('X-Frame-Options') == 'SAMEORIGIN', 'a page is not shown inside those of others', r.headers); r = ask(s.port, 'GET', '/framed'); ok(r.header('X-Frame-Options') is None and r.header('Content-Security-Policy'), 'unless it says who may', r.headers); ok(ask(s.port, 'GET', '/guard').header('X-Frame-Options') is None, 'only pages')

        with Peer(peer, 'members', 'https://friend.example') as g:
            # Requests from other websites.
            go = ask(g.port, 'POST', '/guard', b'').status != 501; seen = {200: 0, 403: 0}
            for _ in range(COUNT):
                host = R.choice(['site.example', 'site.example:8080', 'localhost']); method = R.choice(['POST', 'PUT', 'DELETE', 'PATCH', 'GET', 'HEAD', 'OPTIONS', 'ODD']); h = [('Host', host)]
                where = R.choice([None, None, 'same-origin', 'none', 'same-site', 'cross-site', 'Same-Origin', '', 'odd']); origin = R.choice([None, f'https://{host}', f'http://{host}', 'https://friend.example', 'http://friend.example', 'https://friend.example.evil', 'https://evil.example', 'null', '', f'https://{host}.evil', f'https://evil/{host}', host, f'https://x@{host}', f'https://{host}/', '://' + host])
                if where is not None: h.append(('Sec-Fetch-Site', where))
                if origin is not None: h.append(('Origin', origin))
                c = [None, None]
                for i, port in enumerate((s.port, g.port)):
                    k = http.client.HTTPConnection('127.0.0.1', port, timeout=20); k.putrequest(method, '/guard', skip_host=True); [k.putheader(*x) for x in h + [('Content-Length', '0')]]; k.endheaders(); c[i] = k.getresponse().status; k.close()
                mine = 'fine' if method in ('GET', 'HEAD', 'OPTIONS') or where in ('same-origin', 'none') or origin == 'https://friend.example' or (where is None and (origin is None or origin in (f'https://{host}', f'http://{host}'))) else 'forged'
                ok(c[0] == (200 if mine == 'fine' else 403), f'{method} from {origin!r}, {where!r}', c); seen[c[0]] += 1
                # Go takes an empty header for none, and reads an address more kindly. Codi may only be stricter.
                if go: ok(not (c[0] == 200 and c[1] == 403), f'Go refuses this too: {method} from {origin!r}, {where!r} to {host}', c); ok(c[0] == c[1] or '' in (where, origin) or '@' in str(origin) or str(origin).endswith('/') or '/' + host in str(origin), f'the same as Go: {method} from {origin!r}, {where!r} to {host}', c)
            if not go: print('skip  forged requests next to Go: this Go is too old')
            ok(min(seen.values()) > COUNT / 10, 'both happen', seen); ok(any('another website' in x for x in s.said), 'and the owner is told', s.said[:3])
            for h in ([('Sec-Fetch-Site', 'same-origin'), ('Sec-Fetch-Site', 'cross-site')], [('Origin', 'https://evil.example'), ('Origin', 'https://friend.example')]): ok(ask(s.port, 'POST', '/guard', b'', h).status == 403, 'one that says two things', h)
            # Forms with files.
            kinds = lambda mark: {'Content-Type': f'multipart/form-data; boundary={mark}'}; same = both = 0; first = None
            for i in range(COUNT):
                r = random.Random(f'{SEED} {i}'); mark, body, want = a_form(r); a, b = ask(s.port, 'POST', '/parts', body, kinds(mark)), ask(g.port, 'POST', '/parts', body, kinds(mark)); ok(a.status == 200 and a.body == want, f'a form, seed {SEED} {i}', f'{body!r}\n{a.body}\n{want}')
                if body.count(b'\r\n') > 1: ok(b.status == 200 and b.body == want, f'Go reads this form the same way, seed {SEED} {i}', f'{body!r}\n{b.body}\n{want}')
                bad = bytearray(body)
                for _ in range(r.choice([1, 1, 2, 3])):
                    at = r.randrange(len(bad)) if r.random() < .3 else r.choice([m.start() for m in re.finditer(rb'[\r\n":;=-]', bytes(bad))] or [0]); bad[at:at + r.randrange(2)] = r.choice([b'', b'\r', b'\n', b'\r\n', b'-', b'"', b';', b' ', b'\0', b':', b'=', b'x', b'\\'])
                    if not bad: bad = bytearray(b'x')
                a, b = ask(s.port, 'POST', '/parts', bytes(bad), kinds(mark)), ask(g.port, 'POST', '/parts', bytes(bad), kinds(mark)); ok(a.status in (200, 400), 'damage never brings it down', bytes(bad))
                # Codi takes what stands in front of a `\\` for a folder, as on Windows. Go does that only there.
                if a.status == b.status == 200 and b'\\' not in bad: both += 1; same += a.body == b.body; first = first or (a.body != b.body and (bytes(bad), a.body, b.body))
            ok(both > COUNT / 20 and same == both, f'{both - same} of {both} damaged forms are understood in another way than by Go, seed {SEED}', '\n'.join(map(str, first or [])))
        one = lambda head, data='x': f'--m\r\n{head}\r\n\r\n{data}\r\n--m--\r\n'.encode(); D = 'Content-Disposition: form-data; '
        for body in (b'', b'x', b'--m', b'--m\r\n', b'--m-', b'--m--x', one(''), one('X: y'), one(D + 'filename="a"'), one(D + 'name="a"; name="b"'), one(D + 'name="a"; filename="a"; filename="b"'), one(D + 'name=a'), one(D + 'name="a'), one(D + 'name="a";'), one(D + 'name="a" x'), one(D + 'name="a\\"'), one(D + 'name="a"; filename*=UTF-8\'\'a'), one(D + 'name="a"\r\n' + D + 'name="b"'), one(D + 'name="a"\r\n' + D + 'filename="b"'), one('Content-Disposition: attachment; name="a"'),
                     one(D + 'name="a"\r\nContent-Transfer-Encoding: base64'), one(D + 'name="a"\r\nX: ' + 'y' * 17000), one(D + 'name="a"')[:-6], one(D + 'name="a"').replace(b'\r\n', b'\n'), b'before\r\n' + one(D + 'name="a"'), (f'--m\r\n{D}name="a"\r\n\r\nx\r\n' * 1001 + '--m--').encode()): r = ask(s.port, 'POST', '/parts', body, kinds('m')); ok(r.status == 400 and r.body.startswith(b'damaged: '), f'a damaged form {body[:90]!r}', r.body)
        for k in ('multipart/form-data', 'multipart/form-data; boundary=', 'multipart/form-data; boundary=""', 'multipart/form-data; boundary=a b', 'multipart/form-data; boundary=m; boundary=m', 'multipart/form-data; boundary=' + 'm' * 71, 'multipart/mixed; boundary=m', 'text/plain'): ok(ask(s.port, 'POST', '/parts', one(D + 'name="a"'), {'Content-Type': k}).status == 400, f'a form that is said to be {k!r}')
        for n, want in ((70, 200), (71, 400)): ok(ask(s.port, 'POST', '/parts', one(D + 'name="a"').replace(b'--m', b'--' + b'm' * n), kinds('m' * n)).status == want, f'a mark of {n} letters')
        ok(ask(s.port, 'POST', '/parts', one(D + 'name="a"'), {'Content-Type': 'Multipart/Form-Data; charset=x; Boundary="m"'}).body == b'n61 - k d78\n', 'the mark in quotes')
        for sent, want in (('../../etc/passwd', 'passwd'), ('C:\\Users\\x\\a.txt', 'a.txt'), ('..', 'file'), ('a/..', 'file'), ('a/', ''), ('%22a%22.txt', '"a".txt'), ('a%0D%0Ab', 'file'), ('.x', '.x'), ('a\\..', 'file'), ('100%.txt', '100%.txt')): r = ask(s.port, 'POST', '/parts', one(f'{D}name="a"; filename="{sent}"'), kinds('m')); ok(r.body == f'n61 f{want.encode().hex()} k d78\n'.encode(), f'a file called {sent!r}', r.body)
        form = lambda *p: b''.join(f'--m\r\n{D}{n}\r\n\r\n{v}\r\n'.encode() for n, v in p) + b'--m--'
        for body, kind, want in ((form(('name="a"', 'é'), ('name="tick"', '1'), ('name="tick"', '2'), ('name="photo"; filename="a.b"\r\nContent-Type: image/png', 'xy')), 'multipart/form-data; boundary=m', 'c3a9|1,2|a.b image/png 7879'), (form(('name="photo"; filename=""\r\nContent-Type: x/y', ''), ('name="a"; filename="x"', '1')), 'multipart/form-data; boundary=m', f'{b"none".hex()}||none'), (form(('name="photo"', 'text'),), 'multipart/form-data; boundary=m', f'{b"none".hex()}||none'),
                                 (b'tick=1&a=%C3%A9&tick=2+3&tick=%zz', 'application/x-www-form-urlencoded', 'c3a9|1,2 3|none'), (b'tick=1', 'text/plain', f'{b"none".hex()}||none'), (form(('name="a"', '1'),)[:-3], 'multipart/form-data; boundary=m', f'{b"none".hex()}||none')): r = ask(s.port, 'POST', '/form', body, {'Content-Type': kind}); ok(r.body.decode() == want, f'values of a form {body[:60]!r}', r.body)
        code, err = s.end(); ok(code == 0 and not err, 'ends well', err)

        # A real browser: it signs in with a form, comes back later, and then visits a page that means harm.
        browser = next((b for b in ('google-chrome', 'chromium', 'chrome') if shutil.which(b)), None)
        if browser:
            class Evil(http.server.BaseHTTPRequestHandler):
                def do_GET(self): self.send_response(200); self.send_header('Content-Type', 'text/html'); self.end_headers(); self.wfile.write(f'<form method=post action="{Evil.to}"></form><script>document.forms[0].submit()</script>'.encode())
                def log_message(self, *a): pass
            evil = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Evil); threading.Thread(target=evil.serve_forever, daemon=True).start()
            for guests, harm in (('', False), ('*', True)):
                s = Site(site, guests=guests); home = t / f'chrome{harm}'; look = lambda host, port, path: run(browser, '--headless', '--no-sandbox', '--disable-background-networking', '--no-first-run', '--disable-gpu', f'--user-data-dir={home}', '--virtual-time-budget=3000', '--dump-dom', f'http://{host}:{port}{path}').stdout.decode()
                got = look('localhost', s.port, '/door'); ok('<p id="who">Zoë</p>' in got, 'a browser signs in', got); got = look('localhost', s.port, '/'); ok('<p id="who">Zoë</p>' in got, 'and is known when it comes back', got)
                Evil.to = f'http://localhost:{s.port}/out'; got = look('localhost', evil.server_port, '/'); after = look('localhost', s.port, '/'); ok(('nobody' in after) == harm, 'another page can sign somebody out only where that is allowed', f'{got}\n{after}')
                got = look('localhost', s.port, '/post'); want = [f'n{b"a%22b".hex()} - k d'.replace(b'a%22b'.hex(), b'a"b'.hex()), f'n{b"none".hex()} f k{b"application/octet-stream".hex()} d\n', f'n{b"photo".hex()} f{"a \"é\".bin".encode().hex()} k{b"image/png".hex()} d000d0a2d2dff']; ok(all(w in got for w in want), 'a browser sends files', got); s.end()
            evil.shutdown()
        else: print('skip  a browser: not here')

        # Memory, and tasks that work on the same sessions at once.
        s = Site(build('members', '--check-memory'), store=t / 'm.db'); b = Browser(s); b.enter('ada'); b.who(); b.go('/all', {}); b.go('/end-all', {'me': '1'}); [ask(s.port, 'POST', '/parts', a_form(R)[1], kinds('m')) for _ in range(20)]; code, err = s.end(); ok(code == 0 and 'all released' in err, 'all memory is given back', err)
        for name, flags in (('address', '-fsanitize=address,undefined -fno-sanitize-recover=all -O1 -g'), ('thread', '-fsanitize=thread -O1 -g')):
            (t / 'p.c').write_text('int main(void) { return 0; }\n')
            if run('gcc', *flags.split(), t / 'p.c', '-o', t / 'p').returncode or run(t / 'p').returncode: print(f'skip  the {name} sanitizer: not here'); continue
            signing_in(build('members', env={'CODI_CC': 'gcc', 'CODI_CFLAGS': flags}), 'memory', 'memory', None, None)
        # What docs/SIGNING-IN.md shows is what works.
        shown = re.findall(r'```codi\n(.*?)```', (ROOT / 'docs/SIGNING-IN.md').read_text(), re.S); ok(len(shown) > 1, 'docs/SIGNING-IN.md has examples')
        for i, x in enumerate(shown): (t / f'doc{i}.codi').write_text(x); r = run(CODI, 'check', t / f'doc{i}.codi'); ok(r.returncode == 0 and b'warning' not in r.stderr, f'example {i + 1} in docs/SIGNING-IN.md', r.stderr.decode()); r = run(CODI, 'format', '--check', t / f'doc{i}.codi'); ok(r.returncode == 0, f'example {i + 1} is formatted')
        # The first one is a whole site, so it has to work as one.
        port = free_port(); (t / 'members.codi').write_text(shown[0].replace('8080', str(port))); (t / 'hash.codi').write_text('use std.passwords\nfn main() -> ! uses io, random { print(try passwords.hash(secret("right"))) }\n')
        run(CODI, 'build', t / 'members.codi', '-o', t / 'doc'); word = run(CODI, 'run', t / 'hash.codi').stdout.decode().strip(); p = subprocess.Popen([t / 'doc'], cwd=t, stdout=subprocess.DEVNULL); site = type('Site', (), {'port': port}); b = Browser(site)
        def there():
            try: return ask(port, 'GET', '/').status == 200
            except OSError: return False
        if ok(until(there), 'the site of the guide starts'):
            with sqlite3.connect(t / 'site.db') as c: c.execute('insert into people values (?, ?)', ('ada', word))
            for name, password in (('ada', 'wrong'), ('ada', ''), ('eve', 'right'), ('', '')): ok(b.go('/in', {'name': name, 'password': password}).status == 403 and not b.jar, f'the site of the guide refuses {name!r} with {password!r}')
            ok(b.go('/in', {'name': 'ada', 'password': 'right'}, **{'Sec-Fetch-Site': 'cross-site'}).status == 403 and not b.jar, 'also from another website'); ok(b.go('/in', {'name': 'ada', 'password': 'right'}).status == 303 and b'Hello, ada!' in b.go('/').body, 'it lets the right one in'); b.go('/out', {}); ok(b'Hello' not in b.go('/').body, 'and out')
            got = [b.go('/in', {'name': 'ada', 'password': f'guess {i}'}) for i in range(7)]; ok([x.status for x in got] == [403] * 6 + [429] and got[6].header('Retry-After') == '30' and b'wait 30 seconds' in got[6].body, 'the site of the guide slows down guesses', [(x.status, x.body) for x in got]); r = b.go('/in', {'name': 'ada', 'password': 'right'}); ok(r.status == 429 and not b.jar, 'also the right one', r.status)
        p.terminate(); p.wait()
        print(f'signing in: sessions in memory, SQLite{" and PostgreSQL" if bins else ""}; {COUNT} requests from other websites and {2 * COUNT} forms next to Go{", and a real browser" if browser else ""}: {net.done} checks, {net.bad} failed, seed {SEED}')
        sys.exit(net.bad > 0)
