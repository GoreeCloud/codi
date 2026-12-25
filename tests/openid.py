#!/usr/bin/env python3
"""std.openid with a sign-in service that follows the rules, and with one that cheats. Usage: tests/openid.py [seed]"""
import base64, hashlib, http.client, http.server, json, os, random, re, shutil, signal, socket, ssl, subprocess, sys, tempfile, threading, time, urllib.parse
from pathlib import Path
import net
from net import CODI, ROOT, Service, ok, run, until
from postgres import free_port

b64 = lambda b: base64.urlsafe_b64encode(b).decode().rstrip('='); unb64 = lambda t: base64.urlsafe_b64decode(t + '=' * (-len(t) % 4)); EVENT = 'http://schemas.openid.net/event/backchannel-logout'
def openssl(*a, data=b''): r = subprocess.run(['openssl', *map(str, a)], input=data, capture_output=True); assert r.returncode == 0, r.stderr; return r.stdout
class Key:
    """An RSA key of the service, signed with by openssl."""
    def __init__(self, t, name):
        self.name, self.file = name, t / f'{name}.key'; openssl('genrsa', '-out', self.file, '2048'); n = openssl('rsa', '-in', self.file, '-noout', '-modulus').decode().split('=')[1].strip(); self.jwk = {'kid': name, 'kty': 'RSA', 'alg': 'RS256', 'use': 'sig', 'n': b64(bytes.fromhex(n)), 'e': 'AQAB'}
    def token(self, claims, **head):
        a = b64(json.dumps({'alg': 'RS256', 'typ': 'JWT', 'kid': self.name, **head}).encode()) + '.' + b64(json.dumps(claims).encode()); return a + '.' + b64(openssl('dgst', '-sha256', '-sign', self.file, data=a.encode()))

class Provider:
    """The sign-in service. `twist` says how it cheats; without it, it checks everything that a good one checks."""
    def __init__(self, t, certs, website, public):
        self.t, self.website, self.public, self.port = t, website, public, free_port(); self.issuer = f'https://localhost:{self.port}/realms/home'; self.keys = [Key(t, 'k1')]; self.codes = {}; self.seen = []; self.wrong = []; self.proofs = set(); self.twist = {}; self.who = {'sub': 'id-of-ada', 'name': 'Ada <3', 'email': 'ada@home.example', 'email_verified': True}
        me = self
        class Handler(http.server.BaseHTTPRequestHandler):
            protocol_version = 'HTTP/1.1'
            def log_message(self, *a): pass
            def say(self, status, body, **more):
                body = body if isinstance(body, bytes) else json.dumps(body).encode(); self.send_response(status); [self.send_header(k, v) for k, v in {'Content-Type': 'application/json', 'Content-Length': str(len(body)), **more}.items()]; self.end_headers(); self.wfile.write(body)
            def do_GET(self): me.seen.append(self.path); me.get(self)
            def do_POST(self): me.seen.append(self.path); me.post(self, dict(urllib.parse.parse_qsl(self.rfile.read(int(self.headers['Content-Length'])).decode(), strict_parsing=True)))
        self.handler, self.tls = Handler, ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER); self.tls.load_cert_chain(certs / 'good.pem', certs / 'good.key'); self.up()
    def up(self):
        self.server = http.server.ThreadingHTTPServer(('127.0.0.1', self.port), self.handler, bind_and_activate=False); self.server.allow_reuse_address = True; self.server.daemon_threads = True; self.server.server_bind(); self.server.server_activate()
        self.server.socket = self.tls.wrap_socket(self.server.socket, server_side=True, do_handshake_on_connect=False); self.server.handle_error = lambda *a: None; threading.Thread(target=self.server.serve_forever, args=(.05,), daemon=True).start()
    def down(self): self.server.shutdown(); self.server.server_close()
    def about(self): return {'issuer': self.issuer, 'authorization_endpoint': self.issuer + '/auth', 'token_endpoint': self.issuer + '/token', 'jwks_uri': self.issuer + '/certs', 'end_session_endpoint': self.issuer + '/logout', 'code_challenge_methods_supported': ['plain', 'S256'], 'authorization_response_iss_parameter_supported': True, **self.twist.get('about', {})}
    def get(self, h):
        path = urllib.parse.urlsplit(h.path).path.removeprefix('/realms/home'); answer = self.twist.get(path)
        if callable(answer): return answer(h)
        if path == '/.well-known/openid-configuration': return h.say(200, {k: v for k, v in self.about().items() if v is not None})
        if path == '/certs': return h.say(200, {'keys': [k.jwk for k in self.keys]})
        if path == '/auth': return h.say(303, b'', Location=self.website[1].removesuffix('/signed-in') + self.enter(self.issuer.removesuffix('/realms/home') + h.path))
        h.say(404, {})
    def enter(self, url):
        """What somebody does at the service: they sign in, and it leads them back."""
        at, q = url.split('?', 1); pairs = urllib.parse.parse_qsl(q, strict_parsing=True); p = dict(pairs); good = at == self.issuer + '/auth' and len(p) == len(pairs) and p.get('response_type') == 'code' and p.get('client_id') == self.website[0] and p.get('redirect_uri') == self.website[1] and p.get('code_challenge_method') == 'S256' and all(re.fullmatch('[A-Za-z0-9_-]{43}', p.get(k, '')) for k in ('state', 'nonce', 'code_challenge'))
        ok(good, 'the question to the service', url); code = b64(os.urandom(20)) + '+/&='; self.codes[code] = p; back = {'state': p['state'], 'code': code, 'iss': self.issuer, 'session_state': 'x', **self.twist.get('back', {})}; return '/signed-in' + '?' + urllib.parse.urlencode([(k, x) for k, v in back.items() if v is not None for x in (v if isinstance(v, list) else [v])])
    def proven(self, f):
        """Checks the signed statement of the website with openssl, as a service would."""
        a = f.get('client_assertion', ''); head, claims, sig = a.split('.'); h, c = json.loads(unb64(head)), json.loads(unb64(claims)); s = unb64(sig); whole = lambda b: (lambda x: b'\2' + bytes([len(x)]) + x)((b'\0' if (b.lstrip(b'\0') or b'\0')[0] > 127 else b'') + (b.lstrip(b'\0') or b'\0')); both = whole(s[:32]) + whole(s[32:]); (self.t / 'sig').write_bytes(b'\x30' + bytes([len(both)]) + both)
        spki = bytes.fromhex('3059301306072a8648ce3d020106082a8648ce3d03010703420004') + unb64(self.public['x']) + unb64(self.public['y']); (self.t / 'pub').write_bytes(b'-----BEGIN PUBLIC KEY-----\n' + base64.encodebytes(spki) + b'-----END PUBLIC KEY-----\n')
        r = subprocess.run(['openssl', 'dgst', '-sha256', '-verify', self.t / 'pub', '-signature', self.t / 'sig'], input=f'{head}.{claims}'.encode(), capture_output=True); now = time.time() + self.ahead; new = c['jti'] not in self.proofs; self.proofs.add(c['jti'])
        return r.returncode == 0 and new and h == {'alg': 'ES256', 'typ': 'JWT', 'kid': self.public['kid']} and c['iss'] == c['sub'] == self.website[0] and c['aud'] == self.issuer and abs(c['iat'] - now) < 10 and c['exp'] == c['iat'] + 60 and len(c['jti']) >= 20 and f['client_assertion_type'] == 'urn:ietf:params:oauth:client-assertion-type:jwt-bearer' and 'client_secret' not in f
    ahead = 0; lock = threading.Lock()
    def post(self, h, f):
        path = urllib.parse.urlsplit(h.path).path.removeprefix('/realms/home'); answer = self.twist.get(path)
        with self.lock: good = self.proven(f)
        if not good: self.wrong.append(('proof', f))
        if callable(answer): return answer(h)
        p = self.codes.pop(f.get('code'), None)
        if not p: return h.say(400, {'error': 'invalid_grant', 'error_description': 'Code not valid'})
        if set(f) != {'grant_type', 'code', 'redirect_uri', 'code_verifier', 'client_id', 'client_assertion_type', 'client_assertion'} or f['grant_type'] != 'authorization_code' or f['redirect_uri'] != p['redirect_uri'] or b64(hashlib.sha256(f['code_verifier'].encode()).digest()) != p['code_challenge']: self.wrong.append(('exchange', f))
        h.say(200, {'access_token': 'secret-access', 'token_type': 'Bearer', 'expires_in': 300, 'id_token': self.id_token(p['nonce'])})
    def id_token(self, nonce):
        now = int(time.time() + self.ahead); c = {'iss': self.issuer, 'aud': self.website[0], 'azp': self.website[0], 'iat': now, 'exp': now + 300, 'nonce': nonce, 'typ': 'ID', **self.who, **self.twist.get('claims', {})}; c = {k: v for k, v in c.items() if v is not None}
        make = self.twist.get('token'); return make(c) if make else self.keys[0].token(c, **self.twist.get('head', {}))
    def ended(self, who='id-of-ada', key=None, **more):
        now = int(time.time() + self.ahead); c = {'iss': self.issuer, 'aud': self.website[0], 'iat': now, 'exp': now + 120, 'jti': b64(os.urandom(9)), 'sub': who, 'sid': 's', 'events': {EVENT: {}}, 'typ': 'Logout', **more}; return (key or self.keys[0]).token({k: v for k, v in c.items() if v is not None})

class Site(Service):
    def __init__(self, program, provider, port, files, shim=None, wrap=()):
        self.said = []; self.family = socket.AF_INET; self.to = '127.0.0.1'; self.port = port; self.clock = Path(tempfile.mkstemp()[1]); self.clock.write_text('0'); env = {**os.environ, 'CLOCK': str(self.clock)}
        if shim: env['LD_PRELOAD'] = str(shim)
        self.p = subprocess.Popen([*wrap, str(program), provider.issuer, provider.website[0], provider.website[1].removesuffix('/signed-in'), *map(str, files)], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=env); first = self.p.stdout.readline(); ok(first == f'port {port}\n', 'the website starts', first or self.p.stderr.read())
        self.reader = threading.Thread(target=lambda: self.said.extend(l.rstrip('\n') for l in self.p.stdout), daemon=True); self.reader.start()
class Browser:
    """Keeps cookies like a browser."""
    def __init__(self, site, trust): self.site, self.jar, self.tls = site, {}, trust
    def go(self, path, method='GET', body=None, cookies=None):
        c = http.client.HTTPSConnection('localhost', self.site.port, timeout=30, context=self.tls); jar = self.jar if cookies is None else cookies; h = {'Cookie': '; '.join(f'{k}={v}' for k, v in jar.items())} if jar else {}
        if body is not None: h['Content-Type'] = 'application/x-www-form-urlencoded'
        c.request(method, path, body, h); r = c.getresponse(); r.text = r.read().decode(); r.cookies = [v for k, v in r.getheaders() if k == 'Set-Cookie']; r.to = r.getheader('Location'); c.close()
        for v in r.cookies:
            name, _, rest = v.partition('=')
            if 'Max-Age=0' in v: self.jar.pop(name, None)
            else: self.jar[name] = rest.split(';')[0]
        return r
    def who(self): return re.search('<p id=who>(.*?)</p>', self.go('/').text)[1]
    def tries(self): return {k: v for k, v in self.jar.items() if 'sign-in-' in k}

if __name__ == '__main__':
    SEED = int(sys.argv[1]) if len(sys.argv) > 1 else random.randrange(1 << 32); R = random.Random(SEED)
    for tool in ('go', 'openssl'):
        if not shutil.which(tool): print(f'skip  std.openid: its test needs {tool}, which is not here'); sys.exit(bool(os.environ.get('CI')))
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as t:
        t = Path(t); certs = t / 'certs'; certs.mkdir(); r = subprocess.run(['go', 'build', '-o', str(t / 'peer'), '.'], cwd=ROOT / 'tests/net/peer', capture_output=True, text=True, env={**os.environ, 'GOFLAGS': '-mod=mod', 'GOTOOLCHAIN': 'local'}); ok(r.returncode == 0, 'the certificates are made', r.stderr); run(t / 'peer', 'certs', certs)
        def build(name, *more, env={}): r = run(CODI, 'build', 'tests/http/entry.codi', '-o', t / name, *more, env={**os.environ, **env}); ok(r.returncode == 0, 'builds entry', r.stderr.decode()); return t / name
        program = build('entry'); keys = json.loads(run(program, t / 'web.key').stdout)['keys']; ok(len(keys) == 1 and 'd' not in keys[0] and b64(hashlib.sha256(json.dumps({k: keys[0][k] for k in ('crv', 'kty', 'x', 'y')}, separators=(',', ':')).encode()).digest()) == keys[0]['kid'], 'the public key to register', keys)
        port = free_port(); p = Provider(t, certs, ('notes web', f'https://localhost:{port}/signed-in'), keys[0]); trust = ssl.create_default_context(cafile=str(certs / 'root.pem')); files = [t / 'web.key', 'openid profile email', certs / 'root.pem', certs / 'good.pem', certs / 'good.key']
        (t / 'c.c').write_text('#define _GNU_SOURCE\n#include <dlfcn.h>\n#include <stdio.h>\n#include <stdlib.h>\n#include <time.h>\nint clock_gettime(clockid_t c, struct timespec *t) { static int (*real)(clockid_t, struct timespec *); if (!real) real = (int (*)(clockid_t, struct timespec *))dlsym(RTLD_NEXT, "clock_gettime"); int r = real(c, t); char *p = getenv("CLOCK"); if (c != CLOCK_REALTIME || !p) return r; FILE *f = fopen(p, "r"); long n = 0; if (f) { if (fscanf(f, "%ld", &n) != 1) n = 0; fclose(f); } t->tv_sec += n; return r; }\n'); shim = t / 'clock.so'; ok(run('gcc', '-shared', '-fPIC', '-O1', t / 'c.c', '-o', shim, '-ldl').returncode == 0, 'a clock that can be moved')

        def life(s, moving):
            new = lambda: Browser(s, trust); later = lambda n: (s.clock.write_text(str(int(s.clock.read_text()) + n)), setattr(p, 'ahead', p.ahead + n))
            def enter(b, to=None): r = b.go('/in' + (f'?to={urllib.parse.quote(to)}' if to is not None else '')); return p.enter(r.to), r
            # The website starts without the service, and works as soon as it is there.
            p.down(); b = new(); ok(b.who() == 'nobody' and b.go('/in').status == 500 and until(lambda: s.trouble()), 'without the service, only signing in fails', s.said); p.up()
            back, r = enter(b, '/x?y=1&z=%20'); c = r.cookies; ok(r.status == 303 and len(c) == 1 and re.fullmatch(r'__Host-sign-in-[\w-]{12}=[\w-]{43}:[\w-]{43}:[\w-]{43}:%2Fx%3Fy%3D1%26z%3D%2520; Path=/; SameSite=Lax; Max-Age=600; HttpOnly; Secure', c[0]) and r.getheader('Cache-Control') == 'no-store' and 'scope=openid%20profile%20email' in r.to, 'the way to the service', (r.to, c))
            kept = c[0].split('=', 1)[1].split(':'); ok(kept[2] not in r.to and len(set(kept)) == 4, 'the code word stays here')
            tried = dict(b.jar); r = b.go(back); ok(r.status == 303 and r.to == '/x?y=1&z=%20' and b.who() == 'id-of-ada' and not b.tries() and len(r.cookies) == 2 and not p.wrong, 'somebody signs in', (r.status, r.text, r.cookies, p.wrong)); ok(until(lambda: 'in id-of-ada|Ada <3|ada@home.example|/x?y=1&z=%20' in s.said), 'and the website knows who', s.said)
            r = new().go(back, cookies=tried); ok(r.status == 400 and 'used already' in r.text and '__Host-session' not in str(r.cookies), 'an answer works once', r.text); other = new(); r = other.go(back); ok(r.status == 400 and other.who() == 'nobody' and 'did not start in this browser' in r.text, 'and only in the browser that asked', r.text)
            # Where to go after it.
            for to in ('//evil.example', '/\\evil.example', '\\/evil.example', 'https://evil.example', 'evil', '', '/a b', '/é', '/a\r\nSet-Cookie: x=y', '/\t/evil.example', '/' + 'x' * 500): b = new(); back, r = enter(b, to); ok(r.cookies[0].split(';')[0].endswith(':%2F'), f'to {to[:30]!r} is not even kept', r.cookies); r = b.go(back); ok(r.status == 303 and r.to == '/', f'to {to[:30]!r} leads home', r.to)
            for to in ('/', '/a//b', '/a?b=https://c', '/' + 'x' * 499, '/%2F%2Fevil', "/a.b.c;d='e'"): b = new(); back, _ = enter(b, to); r = b.go(back); ok(r.to == to, f'to {to[:30]!r}', r.to)
            b = new(); back, _ = enter(b); name = next(iter(b.tries())); b.jar[name] = b.jar[name].rsplit(':', 1)[0] + ':%2F%2Fevil.example'; r = b.go(back); ok(r.status == 303 and r.to == '/', 'also when the cookie was changed', r.to)
            # Several tabs at once, and never too many cookies.
            b = new(); backs = [enter(b)[0] for _ in range(4)]; ok(len(b.tries()) == 4 and [b.go(x).status for x in R.sample(backs, 4)] == [303] * 4 and not b.tries(), 'four tabs sign in at once'); [enter(b) for _ in range(11)]; ok(1 <= len(b.tries()) <= 4, 'old attempts go away', b.tries())
            b = new(); b.jar['sign-in-(bad)abcdef'] = 'x'; ok(b.go('/in').status == 303, 'a strange cookie does no harm')
            # Answers that are changed on their way.
            def refused(what, change=lambda u: u, status=400, says='', **twist):
                p.twist = twist; b = new(); r = b.go('/in'); ok(r.status == 303, f'on the way: {what}', r.text); r = b.go(change(p.enter(r.to))); p.twist = {}; ok(r.status == status and says in r.text and b.who() == 'nobody' and '__Host-session' not in str(r.cookies), f'refused: {what}', (r.status, r.text, s.said[-2:])); return b
            swap = lambda k, f: lambda u: u.split('?')[0] + '?' + urllib.parse.urlencode([(a, f(v) if a == k else v) for a, v in urllib.parse.parse_qsl(u.split('?')[1])]); early = 'did not start in this browser'
            for what, f in (('no state', lambda v: ''), ('half a state', lambda v: v[:20]), ('a longer state', lambda v: v + 'A'), ('a state with one letter changed', lambda v: v[:-1] + ('A' if v[-1] != 'A' else 'B')), ('another state', lambda v: b64(os.urandom(32)))): refused(what, swap('state', f), says=early)
            refused('two states', lambda u: u + '&state=x', says=early); refused('no state at all', lambda u: re.sub('state=[^&]*&', '', u, count=1), says=early); refused('nothing', lambda u: '/signed-in', says=early)
            for what, says, back in (('cancelled', 'cancelled', {'code': None, 'error': 'access_denied'}), ('trouble there', 'did not finish', {'code': None, 'error': 'temporarily_unavailable'}), ('an error and a code', 'cancelled', {'error': 'access_denied'}), ('no code', 'did not finish', {'code': None}), ('two codes', 'did not finish', {'code': ['a', 'b']}), ('a made-up code', 'used already', {'code': 'x&grant_type=password'})): b = refused(what, says=says, back=back); ok(not b.tries(), f'the attempt is over: {what}')
            for what, back in (('another service', {'iss': 'https://evil.example'}), ('no word of who it is', {'iss': None}), ('two services', {'iss': [p.issuer, 'https://evil.example']}), ('a longer address', {'iss': p.issuer + '/'})): refused(what, status=500, back=back)
            # A service that is wrong, or somebody who pretends to be it.
            text = lambda status, body, **h: lambda x: x.say(status, body, **h); stranger = Key(t, 'k1x'); pem = openssl('rsa', '-in', p.keys[0].file, '-pubout'); import hmac
            def by_hand(alg, sign): return lambda c: (lambda a: a + '.' + b64(sign(a.encode())))(b64(json.dumps({'alg': alg, 'kid': 'k1'}).encode()) + '.' + b64(json.dumps(c).encode()))
            now = time.time() + p.ahead
            for what, twist in (('a refusal of the website', {'/token': text(401, {'error': 'invalid_client'})}), ('a broken service', {'/token': text(500, b'<b>oops')}), ('a damaged answer', {'/token': text(200, b'{"id_token": ')}), ('no token', {'/token': text(200, {})}), ('a token that is a number', {'/token': text(200, {'id_token': 5})}), ('somebody else as the place to ask', {'/token': text(307, b'', Location='https://localhost:1/')}), ('a far too long answer', {'/token': text(200, b'"' + b'x' * 1100000)}), ('a slow answer', {'/token': lambda h: time.sleep(2.6)}),
                                ('a token without a signature', {'token': by_hand('none', lambda a: b'')}), ('a token signed with the public key as a password', {'token': by_hand('HS256', lambda a: hmac.new(pem, a, hashlib.sha256).digest())}), ('a token of a stranger', {'token': lambda c: stranger.token(c, kid='k1')}), ('a token with an unknown key', {'token': lambda c: stranger.token(c)}), ('a token with one letter changed', {'token': lambda c: p.keys[0].token(c)[:-8] + 'AAAAAAAA'}), ('a token that was changed', {'token': lambda c: (lambda x: f'{x[0]}.{b64(json.dumps({**c, "sub": "id-of-eve"}).encode())}.{x[2]}')(p.keys[0].token(c).split('.'))}),
                                *((f'{k} is {v!r}', {'claims': {k: v}}) for k, v in (('iss', 'https://evil.example'), ('iss', None), ('aud', 'other'), ('aud', None), ('aud', ['other']), ('azp', 'other'), ('exp', int(now) - 100), ('exp', None), ('nbf', int(now) + 900), ('nonce', None), ('nonce', 'x' * 43), ('nonce', 5), ('sub', None), ('sub', ''), ('sub', 5))), ('two readers and no word for whom', {'claims': {'aud': ['notes web', 'other'], 'azp': None}})): refused(what, status=500, **twist)
            s.said.clear(); [refused('nobody', status=500, claims={'sub': v}) for v in (None, '', 5)]; ok(until(lambda: sum('does not say who it is' in x for x in s.said) == 3), 'and the reason is that there is no name', s.said)
            stolen = []; b = new(); back, _ = enter(b); p.twist = {'token': lambda c: stolen.append(p.keys[0].token(c)) or stolen[0]}; b.go(back); p.twist = {'token': lambda c: stolen[0]}; b = new(); back, _ = enter(b); r = b.go(back); p.twist = {}; ok(r.status == 500 and b.who() == 'nobody', 'the token of another sign-in', r.status)
            for what, twist, who in (('two readers', {'claims': {'aud': ['other', 'notes web']}}, 'id-of-ada|Ada <3|ada@home.example|/'), ('an address that was not checked', {'claims': {'email_verified': False}}, 'id-of-ada|Ada <3|-|/'), ('an address that nobody says was checked', {'claims': {'email_verified': None}}, 'id-of-ada|Ada <3|-|/'), ('a text instead of yes', {'claims': {'email_verified': 'true'}}, 'id-of-ada|Ada <3|-|/'), ('only an ID', {'claims': {'sub': 'id-of-<b>', 'name': None, 'email': None, 'azp': None}}, 'id-of-<b>|-|-|/')): s.said.clear(); p.twist = twist; b = new(); back, _ = enter(b); r = b.go(back); p.twist = {}; ok(r.status == 303 and until(lambda: f'in {who}' in s.said), f'taken: {what}', s.said)
            # Signing out: here, and because the service says so.
            a, b, e = new(), new(), new(); [x.go(enter(x)[0]) for x in (a, b)]; p.who = {'sub': 'id-of-eve'}; e.go(enter(e)[0]); p.who = {'sub': 'id-of-ada', 'name': 'Ada <3', 'email': 'ada@home.example', 'email_verified': True}
            r = a.go('/out', 'POST', ''); ok(r.status == 303 and r.to == f'{p.issuer}/logout?client_id=notes%20web&post_logout_redirect_uri={urllib.parse.quote(f"https://localhost:{port}/", safe="")}' and a.who() == 'nobody' and b.who() == 'id-of-ada', 'signing out here leads to the service', r.to)
            tell = lambda body, method='POST': new().go('/ended', method, body if body is None else urllib.parse.urlencode(body)); good = p.ended(); inside = p.id_token('n' * 43)
            for what, body in (('nothing', {}), ('no token', {'logout_token': 'x'}), ('two tokens', [('logout_token', good), ('logout_token', good)]), ('the token of a sign-in', {'logout_token': inside}), *((f'{k} is {v!r}', {'logout_token': p.ended(**{k: v})}) for k, v in (('events', None), ('events', {}), ('events', {'other': {}}), ('events', EVENT), ('nonce', 'x'), ('aud', 'other'), ('iss', 'https://evil.example'), ('exp', int(now) - 100), ('exp', None), ('who', None), ('who', ''))), ('a stranger', {'logout_token': p.ended(key=stranger)}), ('one letter changed', {'logout_token': good[:-8] + 'AAAAAAAA'})): r = tell(body); ok(r.status == 400 and b.who() == 'id-of-ada', f'nobody is signed out by {what}', r.status)
            ok(tell(None, 'GET').status == 400 and tell({'logout_token': good}, 'GET').status == 400 and new().go('/ended?logout_token=' + good).status == 400, 'or without a form'); r = tell({'logout_token': good}); ok(r.status == 200 and r.getheader('Cache-Control') == 'no-store' and b.who() == 'nobody' and e.who() == 'id-of-eve', 'the service signs somebody out everywhere, and nobody else', (r.status, b.who(), e.who()))
            if not moving: return
            # What the service says about itself is kept for an hour. Wrong tokens don't make the website ask again and again.
            asked = lambda: sum(x.endswith('openid-configuration') for x in p.seen); b = new(); b.go(enter(b)[0]); n = asked(); [enter(new()) for _ in range(5)]; ok(asked() == n, 'it is not asked each time'); later(100); n = asked(); [tell({'logout_token': 'x'}) for _ in range(10)]; ok(asked() == n + 1, 'wrong tokens make it ask once in a minute', asked() - n)
            p.keys = [Key(t, 'k2')]; b = new(); back, _ = enter(b); r = b.go(back); ok(r.status == 500, 'a new key right after that is not seen yet', r.status); later(61); b = new(); r = b.go(enter(b)[0]); ok(r.status == 303 and b.who() == 'id-of-ada', 'but soon', r.status); later(3601); n = asked(); enter(new()); ok(asked() == n + 1, 'after an hour it asks again')
            # A service that says something wrong about itself.
            home = '/.well-known/openid-configuration'
            for what, twist in (('another name', {'about': {'issuer': 'https://evil.example'}}), ('no name', {'about': {'issuer': None}}), ('codes without protection', {'about': {'code_challenge_methods_supported': ['plain']}}), ('no word about that', {'about': {'code_challenge_methods_supported': None}}), *((f'{k}: {v}', {'about': {k: v}}) for k in ('authorization_endpoint', 'token_endpoint', 'jwks_uri', 'end_session_endpoint') for v in ('https://evil.example/x', p.issuer.replace('https', 'http') + '/x', p.issuer + '.evil.example/x', p.issuer + '/../x', p.issuer + '/x?y=z', p.issuer, None)), ('status 404', {home: text(404, {})}), ('damage', {home: text(200, b'{')}), ('a way elsewhere', {home: text(302, b'', Location=p.issuer + '/certs')}), ('far too much', {home: lambda h: h.say(200, json.dumps(p.about()).encode() + b' ' * 1100000)}), ('a slow answer', {home: lambda h: (time.sleep(2.6), h.say(200, p.about()))}), ('no keys', {'/certs': text(200, {'keys': []})}), ('damaged keys', {'/certs': text(200, b'x')})):
                later(3601); p.twist = twist; b = new(); r = b.go('/in'); p.twist = {}; ok(r.status == 500 and not b.jar, f'a service with {what} is not used', r.status)
            later(3601); p.twist = {'about': {'authorization_response_iss_parameter_supported': None}, 'back': {'iss': None}}; b = new(); r = b.go(enter(b)[0]); ok(r.status == 303, 'a service that never says who it is in its answers', r.status); b = new(); back, _ = enter(b); r = b.go(back + '&iss=' + 'https://evil.example'); p.twist = {}; ok(r.status == 500, 'unless it is another one', r.status)
            # Many at once.
            later(3601); wrong = []
            def visit(k):
                b = new()
                for _ in range(3):
                    if b.go(enter(b)[0]).status != 303 or b.who() != 'id-of-ada': wrong.append(k)
                    b.go('/out', 'POST', '')
            jobs = [threading.Thread(target=visit, args=(k,)) for k in range(12)]; [j.start() for j in jobs]; [j.join() for j in jobs]; ok(not wrong, 'twelve at once', wrong)
        s = Site(program, p, port, files, shim); life(s, True); ok(not p.wrong, 'every proof and every question was right', p.wrong[:2]); said = '\n'.join(s.said); code, err = s.end(); ok(code == 0 and not err, 'ends well', err)
        ok(not re.search(r'secret-access|eyJ|[\w-]{43}', said), 'nothing secret is said', re.findall(r'.*(?:secret-access|eyJ|[\w-]{43}).*', said)[:3])
        # Who it trusts.
        s = Site(program, p, port, [*files[:2], certs / 'good.pem', *files[3:]]); (t / 'other.pem').write_bytes((certs / 'root.pem').read_bytes()); s.end(); run(t / 'peer', 'certs', t / 'certs'); s = Site(program, p, port, [*files[:2], certs / 'root.pem', *files[3:]]); b = Browser(s, ssl.create_default_context(cafile=str(certs / 'root.pem'))); r = b.go('/in'); ok(r.status == 500 and until(lambda: any('trust' in x for x in s.trouble())), 'a service with the certificate of a stranger', s.said); s.end()
        p.down(); trust = ssl.create_default_context(cafile=str(certs / 'root.pem')); p.tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER); p.tls.load_cert_chain(certs / 'good.pem', certs / 'good.key'); p.up(); p.keys = [Key(t, 'k3')]; p.ahead = 0
        for bad in (['http://sign-in.example/realms/x'], ['https://sign-in.example/'], ['https://a@b/realms/x'], ['https://a/realms/../x'], ['http://localhost.evil.example/x'], ['ftp://x/y'], ['https://']): r = run(program, *bad, 'x', f'https://localhost:{port}', *files); ok(r.returncode != 0 and b"can't be the address" in r.stderr, f'{bad[0]} is no sign-in service', r.stderr)
        r = run(program, p.issuer, 'x', 'http://notes.example:1', *files); ok(r.returncode != 0 and b'come back' in r.stderr, 'and nobody comes back without encryption', r.stderr); r = run(program, p.issuer, '', f'https://localhost:{port}', *files); ok(r.returncode != 0 and b'needs the name' in r.stderr, 'a website without a name', r.stderr); openssl('genrsa', '-out', t / 'rsa.key', '2048'); r = run(program, p.issuer, 'x', f'https://localhost:{port}', t / 'rsa.key', *files[1:]); ok(r.returncode != 0 and b'Rs256' in r.stderr, 'an RSA key', r.stderr)
        # A real browser. For it, the service and this website are two different sites, as they are later.
        browser = next((b for b in ('google-chrome', 'chromium', 'chrome') if shutil.which(b)), None)
        if browser:
            p.website = ('notes web', f'https://127.0.0.1:{port}/signed-in'); s = Site(program, p, port, files); look = lambda path: run(browser, '--headless', '--no-sandbox', '--disable-background-networking', '--no-first-run', '--disable-gpu', '--ignore-certificate-errors', f'--user-data-dir={t}/chrome', '--virtual-time-budget=3000', '--dump-dom', f'https://127.0.0.1:{port}{path}').stdout.decode()
            got = look('/'); ok('nobody' in got, 'a browser comes', got); got = look('/in?to=/'); ok('<p id="who">id-of-ada</p>' in got, 'signs in at the service, and comes back', got); got = look('/'); ok('<p id="who">id-of-ada</p>' in got, 'and is still known later', got); s.end(); p.website = ('notes web', f'https://localhost:{port}/signed-in')
        else: print('skip  a browser: not here')
        # Memory, and the tools that see a wrong use of it.
        s = Site(build('entry-m', '--check-memory'), p, port, files, shim); life(s, False); code, err = s.end(); ok(code == 0 and 'all released' in err, 'all memory is given back', err)
        for name, flags in (('address', '-fsanitize=address,undefined -fno-sanitize-recover=all -O1 -g'), ('thread', '-fsanitize=thread -O1 -g')):
            (t / 'p.c').write_text('int main(void) { return 0; }\n')
            if run('gcc', *flags.split(), t / 'p.c', '-o', t / 'p').returncode or run(t / 'p').returncode: print(f'skip  the {name} sanitizer: not here'); continue
            s = Site(build('entry-' + name, env={'CODI_CC': 'gcc', 'CODI_CFLAGS': flags}), p, port, files); life(s, False); code, err = s.end(wait=60); ok(code == 0 and not err, f'ends well under the {name} sanitizer', err[-1500:])
        ok(not p.wrong, 'every proof and every question was right', p.wrong[:2]); print(f'signing in through a service that follows the rules, and one that cheats: {net.done} checks, {net.bad} failed, seed {SEED}'); sys.exit(net.bad > 0)
