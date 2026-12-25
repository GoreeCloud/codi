#!/usr/bin/env python3
"""std.http with bodies that pass bit by bit, as a server, as the one that asks, and as both at once. Usage: tests/streams.py [requests] [seed] [megabytes]"""
import os, random, re, select, socket, ssl, subprocess, sys, tempfile, threading, time
from pathlib import Path
import net
from net import CODI, ROOT, everything, ok, run, until
from web import BAD, CANARY, H, PIECES, Site, answers, mutated

class Flow(Site):
    """A running `flow.codi`."""
    def __init__(self, program, pause=20000, idle=5000, most=1 << 40, behind='http://127.0.0.1:1', more=()):
        self.said = []; self.family = socket.AF_INET; self.to = '127.0.0.1'
        self.p = subprocess.Popen([str(x) for x in (program, 0, pause, idle, most, behind, *more)], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        first = self.p.stdout.readline().split(); self.port = int(first[1]) if len(first) == 2 else 0
        self.reader = threading.Thread(target=lambda: self.said.extend(l.rstrip('\n') for l in self.p.stdout), daemon=True); self.reader.start()
    def most_memory(self): return int(re.search(r'VmHWM:\s*(\d+)', Path(f'/proc/{self.p.pid}/status').read_text())[1]) // 1024
    def raw(self, data, pieces=None, wait=30):
        with self.call(wait) as c:
            try:
                for p in pieces or [data]: c.sendall(p); pieces and time.sleep(.001)
                c.shutdown(socket.SHUT_WR)
            except OSError: pass
            out = b''
            try:
                while p := c.recv(65536): out += p
            except OSError: pass
            return out
def chunked(body, R):
    out = b''; at = 0
    while at < len(body): n = R.choice([1, 2, 15, 16, 300, 70000]); p = body[at:at + n]; out += b'%x' % len(p) + R.choice([b'', b';a=b', b';x="y z"']) + b'\r\n' + p + b'\r\n'; at += n
    return out + b'0\r\n' + R.choice([b'', b'T: v\r\n']) + b'\r\n'
def post(path, body, R, way):
    head = b'POST ' + path + b' HTTP/1.1\r\n' + H
    return head + (b'Content-Length: %d\r\n\r\n' % len(body) + body if way else b'Transfer-Encoding: chunked\r\n\r\n' + chunked(body, R))
def both_ways(c, data):
    """Sends and gets at the same time over an encrypted connection. Python's may not be used by two threads at once."""
    c.setblocking(False); at = 0; out = b''
    while True:
        if not c.pending(): select.select([c], [c] if at < len(data) else [], [], 30)
        try: at += c.send(data[at:at + 65536]) if at < len(data) else 0
        except (ssl.SSLWantReadError, ssl.SSLWantWriteError): pass
        try: p = c.recv(1 << 20)
        except (ssl.SSLWantReadError, ssl.SSLWantWriteError): continue
        if not p: return out
        out += p
def whole(data):
    """Whether an answer in pieces has its end."""
    head, _, rest = data.partition(b'\r\n\r\n'); return b'chunked' in head and (rest == b'0\r\n\r\n' or rest.endswith(b'\r\n0\r\n\r\n'))
def large(port, path, megabytes, up):
    """Sends or gets that much, and says how much arrived and how long it took."""
    block = b'0123456789abcdef' * 65536; start = time.monotonic()
    with socket.create_connection(('127.0.0.1', port), 60) as c:
        if up:
            def send():
                for _ in range(megabytes): c.sendall(block)
            c.sendall(b'POST ' + path + b' HTTP/1.1\r\n' + H + b'Connection: close\r\nContent-Length: %d\r\n\r\n' % (megabytes << 20)); t = threading.Thread(target=send); t.start()
        else: c.sendall(b'GET ' + path + b' HTTP/1.1\r\n' + H + b'Connection: close\r\n\r\n')
        n = 0; last = b''
        while p := c.recv(1 << 20): n += len(p); last = (last + p)[-200:]
        if up: t.join()
    return n, last, time.monotonic() - start

if __name__ == '__main__':
    COUNT = int(sys.argv[1]) if len(sys.argv) > 1 else 600; SEED = int(sys.argv[2]) if len(sys.argv) > 2 else random.randrange(1 << 32); MB = int(sys.argv[3]) if len(sys.argv) > 3 else 1024; R = random.Random(SEED); speed = []
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as t:
        t = Path(t)
        def build(out='flow', *more): r = run(CODI, 'build', 'tests/http/flow.codi', '-o', t / out, *more); ok(r.returncode == 0, 'builds', r.stderr.decode()); return t / out
        flow = build(); behind = Flow(flow); s = Flow(flow, behind=f'http://127.0.0.1:{behind.port}')

        # Whole requests, cut anywhere, alone and passed on to a second server. The one behind them has to be answered as well.
        for i in range(COUNT):
            body = R.randbytes(R.choice([0, 1, 17, 5000, 70000, 200000])); path = R.choice([b'/echo', b'/echo?sized', b'/pass/echo', b'/pass/echo?sized', b'/body?most=200000']); data = post(path, body, R, R.random() < .5) + CANARY
            cuts = sorted(R.randrange(len(data)) for _ in range(5)); got = answers(s.raw(data, [data[a:b] for a, b in zip([0] + cuts, cuts + [len(data)])] if R.random() < .5 else None))
            ok(len(got) == 2 and got[0] == (200, body) and got[1][0] == 404, f'{path} with {len(body)} bytes', [(a, b[:80]) for a, b in got])
        ok(until(lambda: s.said.count('canary') >= COUNT, 5) and s.said.count('canary') == COUNT, 'each second request was seen once', s.said.count('canary')); s.said.clear()
        # What is damaged is refused in the same way as when the body is read first, and nothing hides behind it.
        for status, data in [(n, d + b'\r\n') for n, d in BAD if n != 413] + [(n, b'POST /count HTTP/1.1\r\n' + H + b'Transfer-Encoding: chunked\r\n\r\n' + d) for n, d in PIECES if n != 413]:
            got = answers(s.raw(data + CANARY)); ok(len(got) == 1 and got[0][0] == status, f'refused with {status}: {data[:90]!r}', got)
        time.sleep(.1); ok(s.said == [], 'nothing hides behind a damaged request', s.said[:5])
        for way in (0, 1):
            small = Flow(flow, most=1000); got = [answers(small.raw(post(b'/count', b'x' * n, R, way) + CANARY)) for n in (1000, 1001)]; ok(got[0][0] == (200, b'1000') and len(got[1]) == 1 and got[1][0][0] == 413, 'the most that a request may bring', got); small.end()
        # Damaged at random, straight and through a second server: no answer may be given twice, and none to what was never asked.
        for i in range(COUNT):
            data = mutated(random.Random(f'{SEED} {i}')); a, b = (answers(s.raw(re.sub(rb'^(\r\n)?(\w+ )(/\S*)', lambda m: (m[1] or b'') + m[2] + p, data, count=1) + CANARY)) for p in (b'/count', b'/pass/count'))
            ok([x[0] for x in a] == [x[0] for x in b] and [x for x in a if x[0] == 200] == [x for x in b if x[0] == 200], 'the same with and without a second server', (data, a, b))
        s.said.clear(); behind.said.clear()

        # More than fits into memory, in both directions.
        for path, up in ((b'/count', 1), (b'/pass/count', 1), (b'/make?n=%d' % (MB << 20), 0), (b'/make?n=%d&says=%d' % (MB << 20, MB << 20), 0), (b'/pass/make?n=%d' % (MB << 20), 0)):
            n, last, took = large(s.port, path, MB, up); ok(last.endswith(b'%d' % (MB << 20)) if up else n > MB << 20 and (b'says' in path or last.endswith(b'\r\n0\r\n\r\n')), f'{MB} MB, {path}', (n, last)); speed.append(f'{path.split(b"?")[0].decode()} {MB / took:.0f} MB/s')
        ok(max(s.most_memory(), behind.most_memory()) < 60, f'{MB} MB pass without being held', f'{s.most_memory()} MB, {behind.most_memory()} MB')

        # An end that is missing must not look like an end, also not after a second server.
        for path, first in ((b'/half', b'half'), (b'/crash?zero=0', b'half'), (b'/make?n=100&says=200', b'0123'), (b'/make?n=2000&says=100', None)):
            for p in (path, b'/pass' + path):
                got = s.raw(b'GET ' + p + b' HTTP/1.1\r\n' + H + b'\r\n' + CANARY); head, _, rest = got.partition(b'\r\n\r\n'); size = re.search(rb'Content-Length: (\d+)', head); ok(got.count(b'HTTP/1.1') <= 1 and not whole(got) and (not size or len(rest) < int(size[1])) and (first is None or first in rest), f'{p} is seen to be cut off', got[:300])
        for way, p in ((w, p) for w in (0, 1) for p in (b'/told', b'/pass/told', b'/echo')):
            data = post(p, b'y' * 5000, R, way); behind.said.clear(); got = s.raw(data[:-2000]); ok(b'5000' not in got and got.count(b'HTTP/1.1 200') == (p == b'/echo') and not whole(got), f'a body that is cut off is never whole: {p}', got[:300])
            if p == b'/pass/told': ok(until(lambda: behind.said, 5) and len(behind.said) == 1 and behind.said[0].startswith('lost: '), 'and the second server knows it too', behind.said)
        s.said.clear()
        # Mistakes of the program.
        for path, status in ((b'/fail', 500), (b'/nothing', 500), (b'/crash?zero=1', 200), (b'/early', 403)):
            got = answers(s.raw(post(path, b'12345', R, 1) + CANARY)); ok(len(got) == 1 and got[0][0] == status and b'secret' not in got[0][1], f'{path} gives {status}, and what follows an unread body is not answered', got)
        got = s.raw(post(b'/again', b'', R, 1)); ok(got.count(b'HTTP/1.1') == 1 and got.endswith(b'one'), 'one answer for one request', got); got = answers(s.raw(post(b'/twice', b'abc', R, 1))); ok(got[0][0] == 500, 'a body can be read once', got); got = answers(s.raw(post(b'/body?most=2', b'abc', R, 1))); ok(got[0][0] == 500, 'and be too large for the program', got)
        for word in ('the reason is a secret', 'it got no answer', 'answered before', 'read before', 'larger than 2 bytes'): ok(until(lambda: any(word in x for x in s.said), 5), f'the owner is told: {word}', s.said)
        s.said.clear(); got = answers(s.raw(b'POST /canary HTTP/1.1\r\n' + H + b'Origin: http://evil.example\r\nContent-Length: 3\r\n\r\nabc')); ok(got[0][0] == 403 and 'canary' not in s.said, 'another website is refused before anything is read', got)
        # Old callers, and those who only want to know about it.
        got = s.raw(b'GET /make?n=1000 HTTP/1.0\r\n\r\n'); head, _, rest = got.partition(b'\r\n\r\n'); ok(len(rest) == 1000 and b'Transfer-Encoding' not in head and b'Connection: close' in head, 'an old caller gets no pieces', head)
        got = s.raw(b'HEAD /make?n=1000&says=1000 HTTP/1.1\r\n' + H + b'\r\nHEAD /make?n=5 HTTP/1.1\r\n' + H + b'\r\n' + CANARY); ok(got.count(b'HTTP/1.1 200') == 2 and got.count(b'HTTP/1.1 404') == 1 and b'0123' not in got and b'Content-Length: 1000' in got, 'HEAD has no body', got)
        for path, told in ((b'/count', True), (b'/early', False)):
            with s.call(5) as c:
                c.sendall(b'POST ' + path + b' HTTP/1.1\r\n' + H + b'Content-Length: 3\r\nExpect: 100-continue\r\n\r\n'); got = c.recv(1000); ok(got.startswith(b'HTTP/1.1 100') == told, f'only one whose body is wanted is told to go on: {path}', got)

        # News arrive when they happen, and end when the program is asked to.
        news = Flow(flow); via = Flow(flow, behind=f'http://127.0.0.1:{news.port}')
        for f, path in ((news, b'/news'), (via, b'/pass/news')):
            with f.call(5) as c: start = time.monotonic(); c.sendall(b'GET ' + path + b' HTTP/1.1\r\n' + H + b'\r\n'); got = b''; [got := got + c.recv(4096) for _ in range(9) if b'data: 2' not in got]; ok(b'data: 2' in got and time.monotonic() - start < 1.5, f'news arrive when they happen: {path}', (got, time.monotonic() - start))
        with news.call(10) as c: c.sendall(b'GET /news HTTP/1.1\r\n' + H + b'\r\n'); c.recv(100); time.sleep(.2); start = time.monotonic(); jobs = []; j = threading.Thread(target=lambda: jobs.append(news.end())); j.start(); got = everything(c); j.join(); ok(b'data: over' in got and whole(got) and jobs[0][0] == 0 and time.monotonic() - start < 3, 'news end when the program is asked to stop', (got[-80:], jobs))
        with via.call(10) as c: c.sendall(post(b'/count', b'abc', R, 1)); c.recv(1000); start = time.monotonic(); code, err = via.end(); took = time.monotonic() - start; ok(code == 0 and took < 1.5, 'a connection that rests does not hold up the end', (code, err, took))

        # Encrypted. What follows a body can be in the same record as its end, so the server has it already when it starts to wait for more.
        r = run('openssl', 'req', '-x509', '-newkey', 'ec', '-pkeyopt', 'ec_paramgen_curve:prime256v1', '-nodes', '-days', '2', '-subj', '/CN=a', '-keyout', t / 'key.pem', '-out', t / 'cert.pem'); ok(r.returncode == 0, 'a certificate is made', r.stderr)
        safe = Flow(flow, behind=f'http://127.0.0.1:{behind.port}', more=(t / 'cert.pem', t / 'key.pem')); trust = ssl.create_default_context(cafile=t / 'cert.pem'); trust.check_hostname = False
        for way, path, size in ((w, p, n) for w in (0, 1) for p in (b'/echo', b'/pass/echo?sized') for n in (0, 9, 3000000)):
            body = R.randbytes(size); data = post(path, body, R, way) + CANARY + b'GET /make?n=5 HTTP/1.1\r\n' + H + b'Connection: close\r\n\r\n'
            with trust.wrap_socket(safe.call(30)) as c: got = answers(both_ways(c, data)); ok([x[0] for x in got] == [200, 404, 200] and got[0][1] == body and got[2][1] == b'01234', f'encrypted: {path} with {size} bytes', [(a, b[:80]) for a, b in got])
        with trust.wrap_socket(safe.call(10)) as c: c.sendall(post(b'/count', b'abc', R, 1)); c.recv(1000); start = time.monotonic(); code, err = safe.end(); took = time.monotonic() - start; ok(code == 0 and took < 1.5, 'an encrypted connection that rests does not hold up the end', (code, err, took))

        # Time. A steady sender may take as long as it needs, one that sends drop by drop may not, and one that has stopped is let go.
        slow = Flow(flow, pause=600, idle=300)
        with slow.call(10) as c:
            c.sendall(b'POST /count HTTP/1.1\r\n' + H + b'Content-Length: 40000\r\n\r\n'); [(c.sendall(b'x' * 1000), time.sleep(.03)) for _ in range(40)]; got = c.recv(1000); ok(b'200 OK' in got and got.endswith(b'40000'), 'a steady sender has more time than one pause', got)
        for name, data in (('drops', [b'x'] * 200), ('drops in pieces', [b'1\r\n', b'x\r\n'] * 200)):
            with slow.call(10) as c:
                c.sendall(b'POST /count HTTP/1.1\r\n' + H + (b'Content-Length: 5000\r\n\r\n' if 'in' not in name else b'Transfer-Encoding: chunked\r\n\r\n')); start = time.monotonic(); got = b''
                for d in data:
                    try: c.sendall(d); time.sleep(.02)
                    except OSError: break
                took = time.monotonic() - start
                try: got = c.recv(1000)
                except OSError: pass
                ok(took < 3 and (not got or b'408' in got), f'one that sends {name} is cut off', (took, got))
        with slow.call(10) as c: c.sendall(b'POST /count HTTP/1.1\r\n' + H + b'Content-Length: 50\r\n\r\nabc'); start = time.monotonic(); got = everything(c); ok(b'408' in got and time.monotonic() - start < 3, 'one that stops in the middle is told so', got)
        with slow.call(10) as c:
            c.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 4096); c.sendall(b'GET /make?n=900000000 HTTP/1.1\r\n' + H + b'\r\n'); ok(until(lambda: any('took longer' in x for x in slow.said), 8), 'one that no longer reads is let go', slow.said)
        code, err = slow.end(); ok(code == 0, 'ends well', (code, err))
        files = s.files(); [s.raw(post(b'/pass/echo', b'z' * 90000, R, 0)[:-n]) for n in (1, 5, 80000)]; ok(until(lambda: s.files() <= files + 1), 'connections are given back', (files, s.files())); code, err = s.end(); ok(code == 0 and not err, 'and ends when asked to', (code, err)); behind.end()

        # Memory and races, with everything at once.
        def storm(f, k, wrong):
            r = random.Random(f'storm {SEED} {k}')
            for i in range(max(6, COUNT // 40)):
                body = r.randbytes(r.choice([0, 5, 9000, 150000])); p = r.choice([b'/echo', b'/pass/echo', b'/half', b'/pass/half', b'/crash?zero=0', b'/early', b'/fail', b'/twice']); got = f.raw(post(p, body, r, r.random() < .5), wait=100)
                if p.endswith(b'/echo') and answers(got)[:1] != [(200, body)]: wrong.append((p, len(body), got[:80]))
                f.raw(post(p, body, r, 0)[:r.randrange(1, 400)], wait=100); f.raw(mutated(r), wait=100)
        kinds = [('--check-memory', '', '')] + [(name, flags, 'gcc') for name, flags in (('address', '-fsanitize=address,undefined -fno-sanitize-recover=all -O1 -g'), ('thread', '-fsanitize=thread -O1 -g'))]
        for name, flags, cc in kinds:
            if cc:
                (t / 'p.c').write_text('int main(void) { return 0; }\n')
                if run('gcc', *flags.split(), t / 'p.c', '-o', t / 'p').returncode or run(t / 'p').returncode: print(f'skip  the {name} sanitizer: not here'); continue
                os.environ.update(CODI_CC='gcc', CODI_CFLAGS=flags)
            f = build('watched', *([] if cc else [name])); os.environ.pop('CODI_CC', 0); os.environ.pop('CODI_CFLAGS', 0)
            b = Flow(f, pause=60000); a = Flow(f, pause=60000, behind=f'http://127.0.0.1:{b.port}'); wrong = []; jobs = [threading.Thread(target=storm, args=(a, k, wrong)) for k in range(8)]; [j.start() for j in jobs]; [j.join() for j in jobs]; ends = [x.end(wait=60) for x in (a, b)]
            ok(not wrong and all(c == 0 and ('all released' in e if not cc else not e) for c, e in ends), f'everything at once, watched for {name}', (wrong[:3], [(c, e[:1500]) for c, e in ends]))
    print(f'bodies that pass bit by bit: {net.done} checks, {net.bad} failed, seed {SEED}, {", ".join(speed)}'); sys.exit(net.bad > 0)
