#!/usr/bin/env python3
"""std.openid with a real engine in a container that is thrown away. Usage: tests/identity.py IMAGE [where kc.sh is]

GoreeCloud Identity is built from Keycloak, so both images work. Everything listens on this computer only, all people and keys are
made up, and nothing is downloaded."""
import html, http.client, http.server, json, os, re, secrets, shutil, socket, subprocess, sys, tempfile, threading, time, urllib.parse
from pathlib import Path
import net
from net import CODI, ok, run, until
from postgres import free_port

class Browser:
    """Goes wherever it is led, and keeps the cookies of each place."""
    def __init__(self): self.jars = {}
    def one(self, url, form=None, cookies=None):
        u = urllib.parse.urlsplit(url); jar = self.jars.setdefault(u.port, {}); c = http.client.HTTPConnection(u.hostname, u.port, timeout=60); jar = jar if cookies is None else cookies
        h = {'Cookie': '; '.join(f'{k}={v}' for k, v in jar.items())} if jar else {}
        if form is not None: h['Content-Type'] = 'application/x-www-form-urlencoded'
        c.request('GET' if form is None else 'POST', u.path + (f'?{u.query}' if u.query else ''), None if form is None else urllib.parse.urlencode(form), h); r = c.getresponse(); r.text = r.read().decode(); r.url = url; r.to = r.getheader('Location'); c.close()
        for k, v in r.getheaders():
            if k.lower() == 'set-cookie':
                name, _, rest = v.partition('='); value = rest.split(';')[0]
                if 'max-age=0' in v.lower() or not value: self.jars[u.port].pop(name, None)
                else: self.jars[u.port][name] = value
        return r
    def go(self, url, form=None, stop=lambda url: False):
        r = self.one(url, form)
        for _ in range(12):
            if r.status not in (302, 303): return r
            to = urllib.parse.urljoin(r.url, r.to)
            if stop(to): r.url = to; return r
            r = self.one(to)
        raise Exception('led around in circles')

if __name__ == '__main__':
    IMAGE = sys.argv[1]; HOME = sys.argv[2] if len(sys.argv) > 2 else '/opt/keycloak'; name = f'codi-identity-{secrets.token_hex(4)}'; engine, web, ear = free_port(), free_port(), free_port(); boss, word = secrets.token_urlsafe(16), secrets.token_urlsafe(16); at, home = f'http://localhost:{engine}/realms/home', f'http://localhost:{web}'
    ok(run('docker', 'image', 'inspect', IMAGE).returncode == 0, 'the image is here')
    with tempfile.TemporaryDirectory() as t:
        t = Path(t); os.chmod(t, 0o755); r = run(CODI, 'build', 'tests/http/entry.codi', '-o', t / 'entry'); ok(r.returncode == 0, 'builds entry', r.stderr.decode()); public = run(t / 'entry', t / 'web.key').stdout.decode(); run(t / 'entry', t / 'other.key')
        client = {'clientId': 'notes-web', 'enabled': True, 'publicClient': False, 'clientAuthenticatorType': 'client-jwt', 'standardFlowEnabled': True, 'implicitFlowEnabled': False, 'directAccessGrantsEnabled': False, 'redirectUris': [home + '/signed-in'], 'attributes': {'use.jwks.string': 'true', 'jwks.string': public, 'token.endpoint.auth.signing.alg': 'ES256', 'pkce.code.challenge.method': 'S256', 'post.logout.redirect.uris': home + '/', 'backchannel.logout.url': f'http://localhost:{ear}/ended', 'backchannel.logout.session.required': 'true'}}
        person = lambda who, sure: {'username': who, 'enabled': True, 'firstName': who.title(), 'lastName': 'Example', 'email': f'{who}@home.example', 'emailVerified': sure, 'credentials': [{'type': 'password', 'value': word, 'temporary': False}]}
        (t / 'import').mkdir(); (t / 'import/home.json').write_text(json.dumps({'realm': 'home', 'enabled': True, 'sslRequired': 'none', 'clients': [client], 'users': [person('ada', True), person('eve', False)]})); os.chmod(t / 'import', 0o755); os.chmod(t / 'import/home.json', 0o644)
        # The engine tells this ear when somebody was signed out, and it passes that on, first with one letter changed.
        heard = []
        class Ear(http.server.BaseHTTPRequestHandler):
            def log_message(self, *a): pass
            def do_POST(self):
                form = dict(urllib.parse.parse_qsl(self.rfile.read(int(self.headers['Content-Length'])).decode())); a, b, c = form['logout_token'].split('.'); send = lambda x: Browser().one(home + '/ended', {'logout_token': x}).status
                bad = [send(f'{a}.{b}.{c[:-6]}AAAAAA'), send(f'{a}.{b[:-6]}AAAAAA.{c}')]; heard.append((*bad, send(form['logout_token']))); self.send_response(200); self.send_header('Content-Length', '0'); self.end_headers()
        threading.Thread(target=http.server.ThreadingHTTPServer(('127.0.0.1', ear), Ear).serve_forever, daemon=True).start()
        env = {**os.environ, 'KC_BOOTSTRAP_ADMIN_USERNAME': 'boss', 'KC_BOOTSTRAP_ADMIN_PASSWORD': boss}
        r = subprocess.run(['docker', 'run', '--rm', '--detach', '--pull', 'never', '--name', name, '--network', 'host', '--memory', '1100m', '--cap-drop', 'ALL', '--security-opt', 'no-new-privileges', '--user', '0:0', '-e', 'KC_BOOTSTRAP_ADMIN_USERNAME', '-e', 'KC_BOOTSTRAP_ADMIN_PASSWORD', '-v', f'{t}/import:{HOME}/data/import:ro', '--entrypoint', f'{HOME}/bin/kc.sh', IMAGE,
                            'start-dev', '--db=dev-mem', '--import-realm', '--http-host=127.0.0.1', f'--http-port={engine}', f'--hostname=http://localhost:{engine}'], capture_output=True, text=True, env=env); ok(r.returncode == 0, 'the container starts', r.stderr); p = None
        try:
            def there():
                try: return Browser().one(at + '/.well-known/openid-configuration').status == 200
                except OSError: return False
            if not ok(until(there, 240), 'the engine answers', subprocess.run(['docker', 'logs', '--tail', '40', name], capture_output=True, text=True).stdout): sys.exit(1)
            said = []
            def site(key):
                p = subprocess.Popen([t / 'entry', at, 'notes-web', home, t / key, 'openid profile email'], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True); ok(p.stdout.readline() == f'port {web}\n', 'the website starts'); threading.Thread(target=lambda: said.extend(l.rstrip('\n') for l in p.stdout), daemon=True).start(); return p
            p = site('web.key'); who = lambda b: re.search('<p id=who>(.*?)</p>', b.one(home + '/').text)[1]
            def enter(b, name, password=word, to='/', stop=lambda url: False):
                r = b.go(f'{home}/in?to={urllib.parse.quote(to)}', stop=stop); f = re.search(r'<form[^>]*id="kc-form-login"[^>]*action="([^"]*)"', r.text) or re.search(r'action="([^"]*login-actions/authenticate[^"]*)"', r.text)
                return b.go(urllib.parse.urljoin(r.url, html.unescape(f[1])), {'username': name, 'password': password, 'credentialId': ''}, stop) if f else r
            a = Browser(); r = enter(a, 'ada', to='/?page=2'); me = who(a); ok(r.status == 200 and r.url == home + '/?page=2' and re.fullmatch('[0-9a-f-]{36}', me), 'somebody signs in with the real engine', (r.url, r.text[:300], said)); ok(until(lambda: f'in {me}|Ada Example|ada@home.example|/?page=2' in said), 'with name and address', said)
            b = Browser(); r = enter(b, 'eve'); her = who(b); ok(her not in (me, 'nobody') and until(lambda: f'in {her}|Eve Example|-|/' in said), 'an address that nobody has checked is not passed on', said)
            c = Browser(); r = enter(c, 'ada', 'wrong'); ok(who(c) == 'nobody' and 'authenticate' in r.text, 'a wrong password'); again = Browser(); again.jars[engine] = a.jars[engine]; r = again.go(home + '/in'); ok(who(again) == me, 'who is signed in there does not have to type anything', r.url)
            # An answer that somebody has caught.
            v = Browser(); r = enter(v, 'ada', stop=lambda url: url.startswith(home + '/signed-in')); caught = dict(v.jars[web]); ok('iss=' in r.url and 'code=' in r.url, 'the engine says who it is', r.url); x = Browser().one(r.url); ok(x.status == 400 and 'did not start in this browser' in x.text, 'not in another browser', x.text); x = v.one(r.url); ok(x.status == 303 and who(v) == me, 'in the right one', x.text); x = Browser().one(r.url, cookies=caught); ok(x.status == 400 and 'used already' in x.text, 'and only once', x.text)
            v = Browser(); r = enter(v, 'ada', stop=lambda url: url.startswith(home + '/signed-in')); name_, kept = next((k, x) for k, x in v.jars[web].items() if 'sign-in-' in k); parts = kept.split(':'); x = Browser().one(r.url, cookies={name_: ':'.join([parts[0], parts[1], 'x' * 43, parts[3]])}); ok(x.status == 400 and 'used already' in x.text, 'the engine refuses a wrong code word', (x.status, x.text))
            v = Browser(); r = enter(v, 'ada', stop=lambda url: url.startswith(home + '/signed-in')); name_, kept = next((k, x) for k, x in v.jars[web].items() if 'sign-in-' in k); parts = kept.split(':'); x = Browser().one(r.url, cookies={name_: ':'.join([parts[0], 'x' * 43, *parts[2:]])}); ok(x.status == 500 and until(lambda: any('belongs to another sign-in' in l for l in said)), 'a token for another question', (x.status, said[-2:]))
            # Signing out here and there.
            r = a.one(home + '/out', {}); ok(r.status == 303 and who(a) == 'nobody', 'signs out here'); r = a.go(r.to); f = re.search(r'<form[^>]*action="([^"]*logout-confirm[^"]*)"', r.text); hidden = dict(re.findall(r'name="([^"]*)"\s+value="([^"]*)"', r.text)); ok(f, 'the engine asks whether to sign out there too', r.text[:400]); r = a.go(urllib.parse.urljoin(r.url, html.unescape(f[1])), {k: html.unescape(x) for k, x in hidden.items()} | {'confirmLogout': 'yes'}); r = a.go(home + '/in'); ok('authenticate' in r.text and who(a) == 'nobody', 'and then asks for the password again', r.url)
            # The owner ends somebody's sign-in. The website hears of it from the engine, whose message was not changed on its way.
            b2 = Browser(); enter(b2, 'eve'); ok(who(b) == who(b2) == her, 'one person in two browsers'); k = http.client.HTTPConnection('127.0.0.1', engine, timeout=60); k.request('POST', '/realms/master/protocol/openid-connect/token', urllib.parse.urlencode({'grant_type': 'password', 'client_id': 'admin-cli', 'username': 'boss', 'password': boss}), {'Content-Type': 'application/x-www-form-urlencoded', 'Host': f'localhost:{engine}'}); token = json.loads(k.getresponse().read())['access_token']; heard.clear()
            k.request('POST', f'/admin/realms/home/users/{her}/logout', '', {'Authorization': f'Bearer {token}', 'Host': f'localhost:{engine}'}); r = k.getresponse(); r.read(); ok(r.status == 204 and until(lambda: heard) and heard[0] == (400, 400, 200) and who(b) == who(b2) == 'nobody' and who(v) == 'nobody' and who(again) in (me, 'nobody'), 'somebody whose sign-in the owner ends is signed out here too, and changed messages count for nothing', (r.status, heard, who(b)))
            # A website that only says that it is this one.
            p.terminate(); p.wait(); p = site('other.key'); x = Browser(); r = enter(x, 'ada'); ok(r.status == 500 and who(x) == 'nobody' and until(lambda: any('did not accept this website: status 40' in l for l in said)), 'a website with another key gets nothing', (r.status, said[-2:]))
        finally:
            if p: p.terminate(); p.wait()
            subprocess.run(['docker', 'rm', '--force', name], capture_output=True)
        ok(not subprocess.run(['docker', 'ps', '--all', '--quiet', '--filter', f'name={name}'], capture_output=True, text=True).stdout, 'nothing is left'); print(f'signing in with a real engine: {net.done} checks, {net.bad} failed'); sys.exit(net.bad > 0)
