#!/usr/bin/env python3
"""std.http against Go's web server and client, Python, curl and a browser, and with damaged requests. Usage: tests/web.py [requests] [seed]"""
import email.utils, html, http.client, os, random, re, shutil, signal, socket, struct, subprocess, sys, tempfile, threading, time, urllib.parse
from pathlib import Path
import net
from net import CODI, ROOT, everything, ok, run, until
from tls import Peer

class Site(net.Service):
    """A running `echo.codi`."""
    def __init__(self, program, limit=20000, idle=5000, more=(), names='*'):
        self.said = []; self.family = socket.AF_INET; self.to = '127.0.0.1'
        self.p = subprocess.Popen([str(program), '0', str(limit), str(idle), names, *map(str, more)], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        first = self.p.stdout.readline().split(); self.port = int(first[1]) if len(first) == 2 else 0
        self.reader = threading.Thread(target=lambda: self.said.extend(l.rstrip('\n') for l in self.p.stdout), daemon=True); self.reader.start()

def answers(data):
    """All answers in what came back, as (status, body), read the plain way."""
    out = []
    while data:
        head, sep, rest = data.partition(b'\r\n\r\n')
        if not sep: return out + [('cut', data[:80])]
        lines = head.decode('latin-1').split('\r\n'); status = int(lines[0].split(' ')[1]); fields = {l.split(':', 1)[0].lower(): l.split(':', 1)[1].strip() for l in lines[1:]}
        if status == 100: data = rest; continue
        if fields.get('transfer-encoding') == 'chunked':
            body = b''
            while True:
                size, _, rest = rest.partition(b'\r\n'); n = int(size, 16); body += rest[:n]; rest = rest[n + 2:]
                if not n: break
        else: n = int(fields.get('content-length', 0)); body, rest = rest[:n], rest[n:]
        out.append((status, body)); data = rest
    return out
def raw(port, data, pieces=None):
    """Sends bytes as they are, says that this was all, and gives everything that comes back."""
    with socket.create_connection(('127.0.0.1', port), 20) as s:
        try:
            for p in pieces or [data]: s.sendall(p)
            s.shutdown(socket.SHUT_WR)
        except OSError: pass
        out = b''
        try:
            while piece := s.recv(65536): out += piece
        except OSError: pass
        return out
CANARY = b'GET /canary HTTP/1.1\r\nHost: canary\r\n\r\n'

# What has to be refused, and with which status. Behind each of them comes a second request that must never be answered.
H = b'Host: a\r\n'; big = b'x' * 9000
BAD = [(400, x) for x in (
    b'GET  / HTTP/1.1\r\n' + H, b'GET / HTTP/1.1 \r\n' + H, b' GET / HTTP/1.1\r\n' + H, b'GET /\r\n' + H, b'GET / x HTTP/1.1\r\n' + H, b'G@T / HTTP/1.1\r\n' + H, b'GET\t/ HTTP/1.1\r\n' + H, b'GET / http/1.1\r\n' + H, b'GET / HTTP/11\r\n' + H, b'GET /\xc3\xa9 HTTP/1.1\r\n' + H,
    b'GET x HTTP/1.1\r\n' + H, b'GET * HTTP/1.1\r\n' + H, b'GET /a#b HTTP/1.1\r\n' + H, b'CONNECT a:1 HTTP/1.1\r\n' + H, b'GET http://a HTTP/1.1\r\n' + H, b'GET http:///x HTTP/1.1\r\n' + H, b'GET http://a?b/c HTTP/1.1\r\n' + H, b'GET http://u@a/ HTTP/1.1\r\n' + H, b'GET http://a:b/ HTTP/1.1\r\n' + H, b'GET ftp://a/x HTTP/1.1\r\n' + H,
    b'GET /../x HTTP/1.1\r\n' + H, b'GET /a/.. HTTP/1.1\r\n' + H, b'GET /a/%2e%2E/x HTTP/1.1\r\n' + H, b'GET /./x HTTP/1.1\r\n' + H, b'GET /a%2fb HTTP/1.1\r\n' + H, b'GET /a%5Cb HTTP/1.1\r\n' + H, b'GET /a\\b HTTP/1.1\r\n' + H, b'GET /%00 HTTP/1.1\r\n' + H, b'GET /%0d%0a HTTP/1.1\r\n' + H, b'GET /%zz HTTP/1.1\r\n' + H, b'GET /%4 HTTP/1.1\r\n' + H, b'GET /% HTTP/1.1\r\n' + H,
    b'GET / HTTP/1.1\r\n', b'GET / HTTP/1.1\r\n' + H + H, b'GET / HTTP/1.1\r\nHost: a b\r\n', b'GET / HTTP/1.1\r\nHost: a/b\r\n', b'GET / HTTP/1.1\r\nHost: a@b\r\n', b'GET / HTTP/1.1\r\nHost:\r\n', b'GET / HTTP/1.1\r\nHost: a:b\r\n', b'GET / HTTP/1.0\r\nHost: a\r\nHost: b\r\n', b'GET / HTTP/1.1\r\nHost: [zz]\r\n',
    b'GET / HTTP/1.1\r\n' + H + b'X : y\r\n', b'GET / HTTP/1.1\r\n' + H + b' x: y\r\n', b'GET / HTTP/1.1\r\n' + H + b'X: y\r\n z\r\n', b'GET / HTTP/1.1\r\n' + H + b'X\r\n', b'GET / HTTP/1.1\r\n' + H + b': y\r\n', b'GET / HTTP/1.1\r\n' + H + b'X: a\x00b\r\n', b'GET / HTTP/1.1\r\n' + H + b'X: a\rb\r\n', b'GET / HTTP/1.1\r\n' + H + b'X: a\x7f\r\n', b'GET / HTTP/1.1\r\n' + H + b'X\xc3\xa9: a\r\n',
    b'GET / HTTP/1.1\n' + H, b'GET / HTTP/1.1\r\nHost: a\n', b'GET / HTTP/1.1\r\n' + H + b'X: y\n',
    b'POST / HTTP/1.1\r\n' + H + b'Content-Length: 3\r\nContent-Length: 3\r\n', b'POST / HTTP/1.1\r\n' + H + b'Content-Length: 3\r\nContent-Length: 4\r\n', b'POST / HTTP/1.1\r\n' + H + b'Content-Length: +3\r\n', b'POST / HTTP/1.1\r\n' + H + b'Content-Length: -3\r\n', b'POST / HTTP/1.1\r\n' + H + b'Content-Length: 0x3\r\n', b'POST / HTTP/1.1\r\n' + H + b'Content-Length: 3, 3\r\n', b'POST / HTTP/1.1\r\n' + H + b'Content-Length: 3 3\r\n', b'POST / HTTP/1.1\r\n' + H + b'Content-Length:\r\n', b'POST / HTTP/1.1\r\n' + H + b'Content-Length: 99999999999999999999\r\n',
    b'POST / HTTP/1.1\r\n' + H + b'Content-Length: 3\r\nTransfer-Encoding: chunked\r\n', b'POST / HTTP/1.1\r\n' + H + b'Transfer-Encoding: chunked\r\nContent-Length: 0\r\n', b'POST / HTTP/1.0\r\n' + H + b'Transfer-Encoding: chunked\r\n',
    # The same with a body that would be right, so that nothing else can be the reason.
    b'POST / HTTP/1.1\r\n' + H + b'Content-Length: 5\r\nTransfer-Encoding: chunked\r\n\r\n0\r\n', b'POST / HTTP/1.1\r\n' + H + b'Transfer-Encoding: chunked\r\nContent-Length: 5\r\n\r\n0\r\n', b'POST / HTTP/1.0\r\n' + H + b'Transfer-Encoding: chunked\r\n\r\n0\r\n')] + [
    (501, b'POST / HTTP/1.1\r\n' + H + b'Transfer-Encoding: x\r\nTransfer-Encoding: chunked\r\n\r\n0\r\n'), (501, b'POST / HTTP/1.1\r\n' + H + b'Transfer-Encoding: chunked\r\nTransfer-Encoding: x\r\n\r\n0\r\n'),
    (501, b'POST / HTTP/1.1\r\n' + H + b'Transfer-Encoding: gzip\r\n'), (501, b'POST / HTTP/1.1\r\n' + H + b'Transfer-Encoding: chunked, chunked\r\n'), (501, b'POST / HTTP/1.1\r\n' + H + b'Transfer-Encoding: x\r\nTransfer-Encoding: chunked\r\n'), (501, b'POST / HTTP/1.1\r\n' + H + b'Transfer-Encoding: "chunked"\r\n'), (501, b'POST / HTTP/1.1\r\n' + H + b'Transfer-Encoding:\r\n'), (501, b'POST / HTTP/1.1\r\n' + H + b'Transfer-Encoding: \x0bchunked\r\n'.replace(b'\x0b', b'x')),
    (505, b'GET / HTTP/2.0\r\n' + H), (505, b'GET / HTTP/1.2\r\n' + H), (505, b'GET / HTTP/0.9\r\n' + H), (417, b'POST / HTTP/1.1\r\n' + H + b'Expect: 200-ok\r\n'), (414, b'GET /' + big + b' HTTP/1.1\r\n' + H), (431, b'GET / HTTP/1.1\r\n' + H + b'X: ' + big + b'\r\n'), (431, b'GET / HTTP/1.1\r\n' + H + b'X: y\r\n' * 200), (431, b'GET / HTTP/1.1\r\n' + H + (b'X: ' + b'y' * 7000 + b'\r\n') * 12), (413, b'POST / HTTP/1.1\r\n' + H + b'Content-Length: 1000001\r\n')]
PIECES = [(400, x) for x in (b'3\nabc\r\n0\r\n\r\n', b'3\r\nabc\n0\r\n\r\n', b'3\r\nabcd\r\n0\r\n\r\n', b'3\r\nab\r\n0\r\n\r\n', b'0x3\r\nabc\r\n0\r\n\r\n', b'+3\r\nabc\r\n0\r\n\r\n', b'-3\r\nabc\r\n0\r\n\r\n', b' 3\r\nabc\r\n0\r\n\r\n', b'3 \r\nabc\r\n0\r\n\r\n', b'\r\nabc\r\n0\r\n\r\n', b'g\r\nabc\r\n0\r\n\r\n', b'3;a\nb\r\nabc\r\n0\r\n\r\n', b'3;\x00\r\nabc\r\n0\r\n\r\n', b'10000000000000003\r\nabc\r\n0\r\n\r\n', b'3\r\nabc0\r\n\r\n', b'3\r\nabc\r\n0\r\nbad trailer\r\n\r\n')] + [(413, b'F4241\r\n'), (413, b'3\r\nabc\r\nfffffffffffff\r\n'), (413, b'927C0\r\n' + b'x' * 600000 + b'\r\n927C0\r\n' + b'x' * 600000 + b'\r\n0\r\n\r\n')]
# What has to work: (request, method, path, query, body).
GOOD = [(b'GET / HTTP/1.1\r\n' + H, 'GET', b'/', b'', b''), (b'GET /a%20b/c?x=%zz&y HTTP/1.1\r\n' + H, 'GET', b'/a b/c', b'x=%zz&y', b''), (b'GET http://other/x?y HTTP/1.1\r\n' + H, 'GET', b'/x', b'y', b''), (b'GET HTTPS://other/x HTTP/1.1\r\n' + H, 'GET', b'/x', b'', b''), (b'OPTIONS * HTTP/1.1\r\n' + H, 'OPTIONS', b'*', b'', b''), (b'\r\nGET /..a/b../.c HTTP/1.1\r\n' + H, 'GET', b'/..a/b../.c', b'', b''), (b'GET /? HTTP/1.1\r\nHost: [::1]:80\r\n', 'GET', b'/', b'', b''),
    (b'GET //x?a?b HTTP/1.1\r\nhOsT:a:8080  \t\r\nX: \t \r\n', 'GET', b'//x', b'a?b', b''), (b"M-SEARCH!#$%&'*+.^_`|~ / HTTP/1.1\r\n" + H, "M-SEARCH!#$%&'*+.^_`|~", b'/', b'', b''), (b'POST /p HTTP/1.1\r\n' + H + b'Content-Length: 005\r\n\r\nab\r\nc', 'POST', b'/p', b'', b'ab\r\nc'), (b'POST /p HTTP/1.1\r\n' + H + b'Transfer-Encoding: Chunked\r\n\r\n3;a="b c";d\r\n\r\n\x00\r\n00A\r\n0123456789\r\n0;x\r\nT: v\r\n', 'POST', b'/p', b'', b'\r\n\x000123456789'), (b'GET /b HTTP/1.1\r\n' + H + b'Content-Length: 2\r\n\r\nok', 'GET', b'/b', b'', b'ok')]

def report(method, path, query, host, body): return f'method {method}\npath {path.hex()}\nquery {query.hex()}\nhost {host}\ntest \nbody {body.hex()}\n'.encode()

# An empty line between two requests, which Go does not take after a PUT.
KNOWN = [b'PUT /a HTTP/1.1\r\nHost: a\r\nContent-Length: 4\r\n\r\nab\r\n\r\n$', b'PUT /a HTTP/1.1\r\nHost: a\r\nContent-Length: 2\r\n\r\nab\r\nPUT /b HTTP/1.1\r\nHost: b\r\nContent-Length: 1\r\n\r\nc\r\n']
def without_empty_lines(ask, data, got, most):
    """What `ask` answers without the empty lines between requests. A line only counts as one if a request that is put in its place is answered:
    then everything before it is complete, and it is not part of a header or a body. Two in a row are not taken out."""
    good = lambda got: [x for x in got if x[0] == 200]; canary = (200, report('GET', b'/canary', b'', 'canary', b'')); start = 0
    while len(good(got)) < most:
        at = next((p for p in range(start, len(data)) if data[p:p + 2] == b'\r\n' and ask(data[:p] + CANARY) == good(got) + [canary]), None)
        if at is None: break
        data = data[:at] + data[at + 2:]; start = at + 1; before, got = got, ask(data + CANARY)
        if len(good(got)) <= len(good(before)): break
    return got

def mutated(R):
    """A request with a few bytes damaged, at the places where it hurts."""
    body = R.randbytes(R.choice([0, 1, 5, 20])); lines = [R.choice([b'GET', b'POST', b'PUT']) + b' ' + R.choice([b'/', b'/a/b', b'/a%20b?c=d', b'/x?', b'http://h/x', b'/%41;y']) + b' HTTP/1.' + R.choice([b'1', b'1', b'1', b'0']), b'Host: ' + R.choice([b'a', b'a.b:80', b'127.0.0.1'])]
    if R.random() < .5: lines.append(b'X-Test: ' + R.choice([b'v', b'a, b', b'', b'"q"']))
    if R.random() < .5:
        k = R.random(); lines.insert(R.randrange(1, len(lines) + 1), b'Content-Length: %d' % len(body) if k < .5 else b'Transfer-Encoding: chunked')
        if k >= .5: at = R.randrange(len(body) + 1); parts = [p for p in (body[:at], body[at:]) if p]; body = b''.join(b'%x\r\n' % len(p) + p + b'\r\n' for p in parts) + b'0\r\n' + R.choice([b'', b'', b'T: x\r\n']) + b'\r\n'
    else: body = b''
    if R.random() < .15: lines.insert(R.randrange(1, len(lines) + 1), R.choice([b'Content-Length: 5', b'Transfer-Encoding: chunked', b'Host: b', b'Connection: close', b'Connection: keep-alive', b'Transfer-Encoding: identity', b' folded', b'Expect: 100-continue']))
    data = bytearray(b'\r\n'.join(lines) + b'\r\n\r\n' + body); tail = b'\r\n'.join(lines[1:])
    for _ in range(R.choice([0, 1, 1, 1, 2, 3])):
        at = R.randrange(len(data)) if R.random() < .5 else R.choice([m.start() for m in re.finditer(rb'[\r\n: ,;%]', data)] or [0]); new = R.choice([b'\r', b'\n', b'\r\n', b' ', b'\t', b':', b',', b';', b'\x00', b'\x0b', b'%', b'0', b'1', b'a', b'\x85', b'\xa0', b'-', b'+', b'_', b'/', b'.', b'#', b'\\', b'"', b'{'])
        kind = R.randrange(3)
        if kind == 0: data[at:at] = new
        elif kind == 1: data[at:at + 1] = new
        else: del data[at]
        if not data: data = bytearray(b'x')
    return bytes(data)

if __name__ == '__main__':
    COUNT = int(sys.argv[1]) if len(sys.argv) > 1 else 3000; SEED = int(sys.argv[2]) if len(sys.argv) > 2 else random.randrange(1 << 32); R = random.Random(SEED)
    if not shutil.which('go'): print('skip  std.http: it is tested against Go, which is not here'); sys.exit(bool(os.environ.get('CI')))
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as t:
        t = Path(t); certs = t / 'certs'; certs.mkdir(); peer = t / 'peer'
        r = subprocess.run(['go', 'build', '-o', str(peer), '.'], cwd=ROOT / 'tests/net/peer', capture_output=True, text=True, env={**os.environ, 'GOFLAGS': '-mod=mod', 'GOTOOLCHAIN': 'local'}); ok(r.returncode == 0, 'the opponent builds', r.stderr); run(peer, 'certs', certs)
        def build(name, *more): r = run(CODI, 'build', f'tests/http/{name}.codi', '-o', t / name, *more); ok(r.returncode == 0, f'builds {name}', r.stderr.decode()); return t / name
        echo = build('echo'); go = lambda *a: run(peer, *a).stdout.decode().strip(); s = Site(echo)
        fetch = lambda path, method='GET', body=None, headers={}, port=None: (lambda c: (c.request(method, path, body, headers), c.getresponse())[1])(http.client.HTTPConnection('127.0.0.1', port or s.port, timeout=20))

        # Requests that mean one thing, whole and cut into pieces anywhere.
        for data, method, path, query, body in GOOD:
            data = data if b'\r\n\r\n' in data[2:] and not data.endswith(b'T: v\r\n') else data + b'\r\n'; host = 'other' if b'://other' in data else re.search(rb'(?i)host: ?(\S*)', data)[1].decode(); want = report(method, path, query, host, body)
            cuts = sorted(R.randrange(len(data)) for _ in range(6)); pieces = [data[a:b] for a, b in zip([0] + cuts, cuts + [len(data)])] + [CANARY]
            for p in (None, pieces): got = answers(raw(s.port, data + CANARY, p)); ok(len(got) == 2 and got[0] == (200, want) and got[1][0] == 200, f'a good request{", in pieces" if p else ""}: {data[:70]!r}', got)
        # Requests that are damaged. The one behind them is never answered.
        until(lambda: s.said.count('canary') == 2 * len(GOOD)); s.said.clear()
        for status, data in [(n, d + b'\r\n') for n, d in BAD] + [(n, b'POST / HTTP/1.1\r\n' + H + b'Transfer-Encoding: chunked\r\n\r\n' + d) for n, d in PIECES]:
            got = answers(raw(s.port, data + CANARY)); ok(len(got) == 1 and got[0][0] == status, f'refused with {status}: {data[:90]!r}', got)
        got = raw(s.port, b'\r\n\r\n' + CANARY); ok(got == b'', 'two empty lines end the connection, without an answer', got)
        time.sleep(.1); ok(s.said == [], 'nothing hides behind a damaged request, and nobody is told about it', s.said[:5])
        # Damaged at random: Codi may refuse what Go takes, but what both take they have to understand the same way.
        with Peer(peer, 'web') as g:
            same = refused = seen = 0; strict = []; lock = threading.Lock(); todo = iter(range(COUNT))
            def compare():
                global same, refused, seen
                while True:
                    with lock: i = next(todo, None)
                    if i is None: return
                    data = KNOWN[i] if i < len(KNOWN) else mutated(random.Random(f'{SEED} {i}')); a, b = answers(raw(s.port, data + CANARY)), answers(raw(g.port, data + CANARY)); mine, theirs = [x for x in a if x[0] == 200], [x for x in b if x[0] == 200]
                    # One empty line in front of a request does no harm, says the standard. Go stops at most of them, so it gets the same without that line.
                    if len(mine) > len(theirs): b = without_empty_lines(lambda d: answers(raw(g.port, d)), data, b, len(mine)); theirs = [x for x in b if x[0] == 200]
                    # Go hangs up when it finds the word "close" between spaces, also where it is only part of what the header lists.
                    says = re.findall(rb'(?i)\nconnection:([^\r\n]*)', data)
                    if 0 < len(theirs) < len(mine) and all(x[0] == 200 for x in b) and re.search(rb'(?i)(^|[ \t,])close([ \t,]|$)', b','.join(says)) and b'close' not in [x.strip(b' \t').lower() for v in says for x in v.split(b',')]: theirs = theirs + mine[len(theirs):]
                    with lock:
                        seen += 1; same += len(mine); refused += len(mine) < len(theirs)
                        if mine != theirs[:len(mine)]: strict.append((data, a, b))
            jobs = [threading.Thread(target=compare) for _ in range(12)]; [j.start() for j in jobs]; [j.join() for j in jobs]
        ok(not strict and seen == COUNT and same > COUNT / 3, f'{len(strict)} of {COUNT} damaged requests are understood in another way than by Go, seed {SEED}', f'{seen} compared, {same} taken by both, {refused} only by Go\n' + '\n'.join(map(str, strict[:4])))
        # Go's client, over connections that are used again.
        got = go('visit', s.port, COUNT, SEED); ok(re.fullmatch(r'wrong: 0, slowest: \d+ ms, connections: (\d+)', got) and int(got.split()[-1]) < COUNT / 4, 'random requests from Go', got)
        # Answers.
        for path, status, body in (('/fail', 500, b'Something went wrong\n'), ('/crash', 500, b'Something went wrong\n'), ('/go', 303, b''), ('/status?n=404', 404, b''), ('/status?n=204', 204, b''), ('/status?n=304', 304, b''), ('/status?n=700', 500, b'Something went wrong\n'), ('/status?n=100', 500, b'Something went wrong\n'), ('/large', 200, b'0123456789' * 500000), ('/param?b=1&a=%C3%A9+x%2By&a=2', 200, 'é x+y|1'.encode()), ('/param?a&=3', 200, b'|none'), ('/param?a=%zz', 200, b'none|none'), ('/json?%3Cb%3E"\'&', 200, None)):
            r = fetch(path); got = r.read(); ok(r.status == status and (body is None or got == body), f'answer to {path}', f'{r.status} {got[:200]}')
        ok(any(x.startswith('trouble: GET /fail: the reason is a secret') for x in s.said) and any('division by zero' in x for x in s.said), 'the reason goes to the owner, not to the caller', s.said[-5:])
        for name, value, good in (('X-A', 'fine; a="b"', True), ('X-A', 'é', True), ('X-A', 'a\r\nSet-Cookie: x=1', False), ('X-A', 'a\nb', False), ('X-A', 'a\0b', False), ('X A', 'v', False), ('X-A:', 'v', False), ('', 'v', False), ('X\r\nY', 'v', False), ('Content-Length', '5', False), ('transfer-encoding', 'chunked', False), ('Connection', 'close', False), ('X-A', ' v', False)):
            r = fetch('/header?' + urllib.parse.urlencode({'name': name, 'value': value})); ok(r.status == (200 if good else 500) and (not good or r.getheader(name).encode('latin-1').decode() == value) and not r.getheader('Set-Cookie'), f'header {name!r}: {value!r}', f'{r.status} {r.getheaders()}')
        r = fetch('/form', 'POST', urllib.parse.urlencode({'a': 'é&=+ x', 'b': '1'}), {'Content-Type': 'application/x-www-form-urlencoded; charset=utf-8'}); ok(r.read().decode() == 'é&=+ x|1', 'a form'); r = fetch('/form', 'POST', 'a=1', {'Content-Type': 'text/plain'}); ok(r.read() == b'none|none', 'not a form')
        r = fetch('/plain'); there = email.utils.parsedate_to_datetime(r.getheader('Date')).timestamp(); ok(abs(there - time.time()) < 5 and r.getheader('X-Content-Type-Options') == 'nosniff' and r.getheader('Content-Type') == 'text/plain; charset=utf-8', 'the usual headers', r.getheaders())
        # A mistake does not cost memory, so nobody can use one to bring the server down.
        size = lambda: int(re.search(r'VmRSS:\s*(\d+)', Path(f'/proc/{s.p.pid}/status').read_text())[1]) // 1024; body = b'x' * 900000; want = b'312'
        for round in range(3):
            for i in range(60): r = fetch(f'/mess?bad={i % 8}', 'POST', body); got = r.read(); ok((r.status, got) == ((500, b'Something went wrong\n') if i % 8 < 6 else (200, want)), 'a mistake in one of several tasks', got)
            if not round: before = size()
        ok(size() < before + 20, 'crashes do not use up memory', f'{before} MB, {size()} MB')
        # A server for this computer does not answer to other names, so a page from elsewhere can't have its own name lead here.
        for names, good, bad in (('', ['localhost', 'LocalHost:80', '127.0.0.1:1', '[::1]:80'], ['evil.example', 'localhost.evil.example', '127.0.0.1.evil.example:80', '192.168.1.1', 'localhos', '[::2]']), ('notes.home,Other', ['notes.home', 'NOTES.home:443', 'other'], ['localhost', '127.0.0.1', 'x.notes.home', 'home'])):
            s2 = Site(echo, names=names)
            for hosts, want in ((good, 200), (bad, 421)):
                for h in hosts: got = answers(raw(s2.port, b'GET /canary HTTP/1.1\r\nHost: ' + h.encode() + b'\r\n\r\n')); ok(got[0][0] == want, f'{names!r} asked as {h!r}', got)
            got = answers(raw(s2.port, b'GET http://evil.example/canary HTTP/1.1\r\nHost: ' + good[0].encode() + b'\r\n\r\n')); ok(got[0][0] == 421, 'the other way to say a name counts', got); ok(answers(raw(s2.port, b'GET /plain HTTP/1.0\r\n\r\n'))[0][0] == 200, 'an old caller says none')
            s2.end(); ok(s2.said.count('canary') == len(good) and sum('names' in x for x in s2.said) == len(bad) + 1, 'and the owner is told', s2.said)
        # What docs/HTTP.md shows is what works.
        shown = [x for x in re.findall(r'```codi\n(.*?)```', (ROOT / 'docs/HTTP.md').read_text(), re.S)]; ok(len(shown) > 2, 'docs/HTTP.md has examples')
        for i, x in enumerate(shown): (t / f'doc{i}.codi').write_text(x); r = run(CODI, 'check', t / f'doc{i}.codi'); ok(r.returncode == 0 and b'warning' not in r.stderr, f'example {i + 1} in docs/HTTP.md', r.stderr.decode()); r = run(CODI, 'format', '--check', t / f'doc{i}.codi'); ok(r.returncode == 0, f'example {i + 1} is formatted', r.stdout.decode())
        # Other tools.
        if shutil.which('curl'):
            curl = lambda *a, **k: run('curl', '-s', *a, **k).stdout; u = f'http://127.0.0.1:{s.port}'; (t / 'up').write_bytes(R.randbytes(900000)); got = curl('-T', t / 'up', '-H', 'Expect: 100-continue', f'{u}/x'); ok(got.endswith(b'body ' + (t / 'up').read_bytes().hex().encode() + b'\n'), 'curl sends a file, after it was told to go on', got[:200])
            (t / 'up').write_bytes(b'x' * 3000000); got = curl('-T', t / 'up', '-H', 'Expect: 100-continue', '-o', '/dev/null', '-w', '%{http_code} %{size_upload}', f'{u}/x'); ok(got == b'413 0', 'and is stopped before it sends too much', got); got = curl('-T', t / 'up', '-H', 'Expect:', '-o', '/dev/null', '-w', '%{http_code}', f'{u}/x'); ok(got == b'413', 'also when it does not ask first', got)
            ok(curl('-L', f'{u}/go') == b'hello', 'curl follows'); got = curl('--http1.0', '-i', f'{u}/plain'); ok(got.startswith(b'HTTP/1.1 200') and b'Connection: close' in got, 'an old caller', got)
        else: print('skip  curl: not here')
        browser = next((b for b in ('google-chrome', 'chromium', 'chrome') if shutil.which(b)), None)
        if browser: got = run(browser, '--headless', '--no-sandbox', '--disable-background-networking', '--no-first-run', '--disable-gpu', '--dump-dom', f'http://127.0.0.1:{s.port}/go').stdout; ok(b'hello' in got, 'a browser follows and shows it', got[:300])
        else: print('skip  a browser: not here')
        # Time and room.
        files, threads = s.files(), s.threads(); s2 = Site(echo, limit=600, idle=300)
        with s2.call() as c:
            start = time.monotonic(); got = b''
            for b in b'GET / HTTP/1.1\r\nHost: a\r\nX: ' + b'y' * 100:
                try: c.sendall(bytes([b])); time.sleep(.02)
                except OSError: break
            took = time.monotonic() - start; ok(.4 < took < 3, 'one that sends drop by drop is cut off', took)
        s3 = Site(echo, idle=300)
        with s3.call() as c: start = time.monotonic(); c.sendall(b'GET /plain HTTP/1.1\r\nHost: a\r\n\r\n'); got = everything(c); took = time.monotonic() - start; ok(got.endswith(b'hello') and .25 < took < 2, 'one that asks nothing more is let go', took)
        s3.end()
        s3 = Site(echo, idle=9000)
        with s3.call() as c: c.sendall(b'GET /plain HTTP/1.1\r\nHost: a\r\n\r\n'); c.recv(1000); start = time.monotonic(); code, _ = s3.end(); took = time.monotonic() - start; ok(code == 0 and took < 2, 'a connection that rests does not hold up the end', (code, took))
        with s.call(5) as c:
            c.sendall(b'POST /x HTTP/1.1\r\nHost: a\r\nContent-Length: 2\r\nExpect: 100-continue\r\n\r\n')
            try: got = c.recv(1000)
            except OSError: got = b'nothing'
            c.sendall(b'ok' + CANARY); c.shutdown(socket.SHUT_WR); rest = answers(everything(c)); ok(got == b'HTTP/1.1 100 Continue\r\n\r\n' and [x[0] for x in rest] == [200, 200], 'one that asks whether to go on is told so', (got, rest))
        start = time.monotonic(); got = raw(s2.port, b'GET /slow HTTP/1.1\r\nHost: a\r\n\r\n'); ok(got == b'' and time.monotonic() - start < 3 and until(lambda: any('took longer' in x for x in s2.trouble())), 'work that takes too long ends', (got, s2.said))
        idle = [s2.call() for _ in range(200)]; start = time.monotonic(); r = fetch('/plain', port=s2.port); ok(r.read() == b'hello' and time.monotonic() - start < 6, 'callers that say nothing do not keep others out for long', time.monotonic() - start); [c.close() for c in idle]; code, _ = s2.end(); ok(code == 0, 'ends well', code)
        c = s.call(); c.sendall(b'GET /plain HTTP/1.1\r\nHost: a\r\n\r\n'); time.sleep(.2); c.close(); ok(until(lambda: s.files() <= files + 1), 'connections are given back', f'{files} {s.files()}'); code, err = s.end(); ok(code == 0 and not err, 'and ends when asked to', f'{code} {err}')
        s = Site(build('echo', '--check-memory')); got = go('visit', s.port, COUNT // 6, SEED + 1); [raw(s.port, mutated(random.Random(f'm {SEED} {i}'))) for i in range(COUNT // 10)]; fetch('/fail').read(); code, err = s.end(); ok(got.startswith('wrong: 0') and code == 0 and 'all released' in err, 'all memory is given back', f'{got} {err}')
        s = Site(build('echo'), more=[certs / 'good.pem', certs / 'good.key']); got = go('visit', s.port, COUNT // 6, SEED + 2, certs); ok(got.startswith('wrong: 0'), 'the same, encrypted', got); s.end()

        # Mistakes, damaged requests and good ones at the same time, watched by the tools that see a wrong use of memory or a race.
        def storm(port, k):
            r = random.Random(f'storm {SEED} {k}')
            for i in range(COUNT // 100):
                path = r.choice(['/crash', '/fail', '/mess', '/status?n=700', '/plain'] + [f'/mess?bad={n}' for n in range(6)]); a = fetch(path, 'POST', b'' if path == '/crash' else b'x' * r.choice([0, 5, 9000]), port=port); a.read(); right = 200 if path in ('/mess', '/plain') else 500
                if a.status != right: wrong.append((path, a.status))
                raw(port, mutated(r))
        slow = []
        for name, flags in (('address', '-fsanitize=address,undefined -fno-sanitize-recover=all -O1 -g'), ('thread', '-fsanitize=thread -O1 -g')):
            (t / 'p.c').write_text('int main(void) { return 0; }\n')
            if run('gcc', *flags.split(), t / 'p.c', '-o', t / 'p').returncode or run(t / 'p').returncode: print(f'skip  the {name} sanitizer: not here'); continue
            os.environ.update(CODI_CC='gcc', CODI_CFLAGS=flags); s = Site(build('echo'), limit=150000); del os.environ['CODI_CC'], os.environ['CODI_CFLAGS']; wrong = []; jobs = [threading.Thread(target=storm, args=(s.port, k)) for k in range(8)]; [j.start() for j in jobs]; [j.join() for j in jobs]
            # The caller is gone when the mistake happens, so an error follows the crash.
            c = s.call(); c.sendall(b'GET /late HTTP/1.1\r\nHost: a\r\n\r\n'); time.sleep(.1); c.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, struct.pack('ii', 1, 0)); c.close(); ok(until(lambda: any(re.match('trouble: (the connection broke: |the other side (has )?closed)', x) for x in s.said)), 'an error after a mistake is told whole', s.said[-3:])
            got = go('visit', s.port, COUNT // 10, SEED + 3); code, err = s.end(wait=60); slow.append(f'{re.search(r"slowest: (.*?),", got)[1]} under the {name} sanitizer'); ok(not wrong and got.startswith('wrong: 0') and code == 0 and not err, f'mistakes, damage and good requests at once, under the {name} sanitizer', f'{wrong[:5]} {got} {code} {err[:1500]} {[x for x in s.said if "longer" in x][:3]}')

        # Codi as the one that asks.
        ask = build('ask'); say = lambda *a, **k: run(ask, *a, **k).stdout.decode('utf-8', 'surrogateescape').rstrip('\n')
        with Peer(peer, 'web') as g, Peer(peer, 'web', certs, 'good') as safe:
            for i in range(COUNT // 60):
                method = R.choice(['GET', 'POST', 'PUT', 'DELETE', 'PATCH']); path = '/' + urllib.parse.quote(''.join(R.choice('ab /é?%&#') for _ in range(R.randrange(12))), safe='/'); path = re.sub('/+', '/', path); query = urllib.parse.urlencode({'q': ''.join(R.choice('ab é&=+') for _ in range(R.randrange(8)))}); body = R.randbytes(R.choice([0, 1, 100, 70000])) if method in ('POST', 'PUT', 'PATCH') else b''; (t / 'body').write_bytes(body)
                for base, more in ((f'http://127.0.0.1:{g.port}', ()), (f'https://localhost:{safe.port}', (certs / 'root.pem',))) if i % 3 == 0 else ((f'http://127.0.0.1:{g.port}', ()),):
                    got = say(method, f'{base}{path}?{query}', t / 'body', *more); want = '200\n' + f'method {method}\npath {urllib.parse.unquote(path).encode().hex()}\nquery {query.encode().hex()}\nhost {base.split("//")[1]}\ntest v\nbody {body.hex()}'.replace('test v', 'test 76'); ok(got == want, f'Codi asks: {method} {base}{path}', f'{got[:400]}\n{want[:400]}')
            ok(say('GET', f'http://127.0.0.1:{g.port}/?pieces=30', '') == '200\n' + ''.join(f'piece {i};' for i in range(30)), 'an answer in pieces'); ok(say('GET', f'http://127.0.0.1:{g.port}/?status=404', '') == '404', 'a 404 is an answer'); ok(say('HEAD', f'http://127.0.0.1:{g.port}/', '') == '200', 'only the headers')
            got = say('GET', f'https://localhost:{safe.port}/', ''); ok(got == f"error: can't trust localhost, port {safe.port}: nobody that this program trusts has signed its certificate", 'https checks the certificate', got)
        big = net.python_server(lambda c: (c.recv(65536), c.sendall(b'HTTP/1.1 200 OK\r\nTransfer-Encoding: chunked\r\n\r\n9FFFFF\r\n' + b'x' * 10485759 + b'\r\n0\r\n\r\n'))); got = say('GET', f'http://127.0.0.1:{big}/', ''); ok(got.endswith('is larger than 10000000 bytes; `most` sets that limit'), 'an answer that is too large, in pieces', got[:200])
        # Servers that answer in strange ways. None: the text is an error.
        A = b'HTTP/1.1 200 OK\r\n'
        for data, want in ((A + b'Content-Length: 2\r\n\r\nok', '200\nok'), (A + b'\r\nto the end', '200\nto the end'), (b'HTTP/1.0 200\r\n\r\nx', '200\nx'), (b'HTTP/1.1 103 Early\r\nLink: x\r\n\r\nHTTP/1.1 100 Continue\r\n\r\n' + A + b'Content-Length: 1\r\n\r\ny', '200\ny'), (A + b'Transfer-Encoding: chunked\r\n\r\n2;x\r\nok\r\n0\r\nT: x\r\n\r\n', '200\nok'), (b'HTTP/1.1 204 No\r\n\r\n', '204'), (A + b'Content-Length: 5\r\n\r\nok', None), (A + b'Content-Length: 2\r\nContent-Length: 2\r\n\r\nok', None), (A + b'Content-Length: 2\r\nTransfer-Encoding: chunked\r\n\r\n0\r\n\r\n', None), (A + b'Transfer-Encoding: chunked\r\n\r\n2\r\nok\r\n', None), (A + b'Transfer-Encoding: gzip\r\n\r\n', None), (A + b'Content-Length: 99999999\r\n\r\n', None), (A + b'X: a\x00\r\n\r\n', None), (A + b' X: a\r\n\r\n', None), (b'HTTP/2 200\r\n\r\n', None), (b'HTTP/1.1 20 OK\r\n\r\n', None), (b'HTTP/1.1 2000 OK\r\n\r\n', None), (b'HTTP/1.1 101 Up\r\n\r\n', None), (b'<html>', None), (b'', None), (b'HTTP/1.1 100 Go\r\n\r\n' * 50, None), (A[:-2] + b'\n\r\n', None), (b'x' * 100000, None)):
            port = net.python_server(lambda c: (c.recv(65536), c.sendall(data))); got = say('GET', f'http://127.0.0.1:{port}/', ''); ok(got == want if want else got.startswith('error: '), f'a server that says {data[:60]!r}', got[:300])
        got = say('GET', f'http://127.0.0.1:{net.python_server(lambda c: time.sleep(3))}/', ''); ok(got == 'error: this took longer than 1000 ms', 'a server that says nothing', got)
        for url, want in (('ftp://a/', 'has to start with'), ('//a/', 'has to start with'), ('http://a b/', "can't be an address"), ('http://a/\r\nX: y', "can't be an address"), ('http://a/é', "can't be an address"), ('http://u:p@a/', 'does not belong'), ('http:///x', 'does not say which'), ('http://a:b/', 'does not say which'), ('http://a:99999999/', 'does not say which'), ('http://a:70000/', 'there is no such port'), ('http://a\\@b/', "can't be an address"), ('http://[::1/', 'does not say which')): got = say('GET', url, ''); ok(got.startswith('error: ') and want in got, f'the address {url!r}', got)
        # The small helpers, against Python's.
        words = [''.join(R.choice('abc <>&"\'%+/éü\n~-_.☃') for _ in range(R.randrange(25))) for _ in range(150)] + ['--', '']; times = [0, 951782400, 951868800, 1709164800, 4107542400] + [R.randrange(1 << 34) for _ in range(150)]
        got = run(ask, 'help', len(words), *words, *times).stdout.decode().split('\0'); want = [f'{urllib.parse.quote(w, safe="")}|{html.escape(w).replace("&#x27;", "&#39;")}|{w}' for w in words] + [email.utils.formatdate(x, usegmt=True) for x in times]; ok(got[:-1] == want, 'encode, escape, decode and date do what Python does', [x for x in zip(got, want) if x[0] != x[1]][:3])
    print(f'{COUNT} damaged requests and {COUNT * 4 // 3} from Go, {len(BAD) + len(PIECES)} tricks, curl, a browser and Codi as the one that asks: {net.done} checks, {net.bad} failed, seed {SEED}' + (f'; slowest request {", ".join(slow)}' if slow else ''))
    sys.exit(net.bad > 0)
