#!/usr/bin/env python3
"""Talks to Codi programs over connections on this computer, politely and not. Usage: tests/net.py [conversations] [seed]"""
import os, random, re, resource, shutil, signal, socket, struct, subprocess, sys, tempfile, threading, time
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent; CODI = ROOT / 'target/release/codi'; done = bad = 0
def ok(good, what, more=''):
    global done, bad
    done += 1
    if not good: bad += 1; print(f'FAIL  {what}\n{str(more)[:2500]}')
    return good
def run(*a, **k):
    env = {**os.environ, **k.pop('env', {})}
    try: return subprocess.run([str(x) for x in a], cwd=ROOT, capture_output=True, timeout=k.pop('timeout', 120), env=env, **k)
    except subprocess.TimeoutExpired as e: return subprocess.CompletedProcess(a, 99, e.stdout or b'', b'no answer in time')
def until(f, seconds=10):
    end = time.monotonic() + seconds
    while not f():
        if time.monotonic() > end: return False
        time.sleep(.01)
    return True

class Service:
    """A running `service.codi`."""
    def __init__(self, program, address='127.0.0.1', at_once=16, limit=20000, files=None, family=socket.AF_INET, more=()):
        self.said = []; self.family = family; self.to = {'0.0.0.0': '127.0.0.1', '::': '::1'}.get(address, address)
        self.p = subprocess.Popen([str(program), address, '0', str(at_once), str(limit), *map(str, more)], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, preexec_fn=files and (lambda: resource.setrlimit(resource.RLIMIT_NOFILE, (files, files))))
        first = self.p.stdout.readline().split(); self.port = int(first[1]) if len(first) == 2 else 0
        self.reader = threading.Thread(target=lambda: self.said.extend(l.rstrip('\n') for l in self.p.stdout), daemon=True); self.reader.start()
    def call(self, timeout=60):
        s = socket.socket(self.family); s.settimeout(timeout); s.connect((self.to, self.port)); return s
    def files(self): return len(os.listdir(f'/proc/{self.p.pid}/fd'))
    def threads(self): return len(os.listdir(f'/proc/{self.p.pid}/task'))
    def work(self): x = Path(f'/proc/{self.p.pid}/stat').read_text().rsplit(')', 1)[1].split(); return (int(x[11]) + int(x[12])) / os.sysconf('SC_CLK_TCK')
    def trouble(self): return [l[9:] for l in self.said if l.startswith('trouble: ')]
    def end(self, sig=signal.SIGTERM, wait=20):
        self.p.send_signal(sig)
        try: self.p.wait(wait)
        except subprocess.TimeoutExpired: self.p.kill(); self.p.wait()
        self.reader.join(5); return self.p.returncode, self.p.stderr.read()
def everything(s):
    out = b''
    while piece := s.recv(65536): out += piece
    return out
def scatter(s, data, R):
    """Sends it in pieces that end anywhere."""
    at = 0
    while at < len(data):
        n = R.choice([1, 2, 3, 10, 100, 1000, 70000]); s.sendall(data[at:at + n]); at += n
        if R.random() < .05: time.sleep(R.random() / 200)
def orders(R):
    """Random orders, with the answers that they must get."""
    say, want = b'', b''
    for _ in range(R.choice([0, 1, 2, 5, 20])):
        end = R.choice([b'\n', b'\r\n']); k = R.random()
        if k < .4: t = bytes(R.choice(b'abc xyz{}"\\\t\xc3\xa9\xff\x00') for _ in range(R.randrange(190))); say += b'say ' + t + end; want += t + b'\n'
        elif k < .7: t = R.randbytes(R.choice([0, 1, 5, 4095, 8192, 70000])); say += b'back %d' % len(t) + end + t; want += t
        elif k < .9: n = [R.randrange(-10**6, 10**6) for _ in range(R.randrange(12))]; say += b' '.join([b'sum'] + [b'%d' % x for x in n]) + end; want += b'%d\n' % sum(n)
        else: n = R.randrange(60); say += b'large %d' % n + end; want += b'0123456789' * 1000 * n
    return say, want
def outside(t):
    """Which addresses a program may not call that takes names from others. No address on the internet is called here."""
    import ipaddress
    program = t / 'outside'; r = run(CODI, 'build', 'tests/net/outside.codi', '-o', program); ok(r.returncode == 0, 'outside.codi builds', r.stderr)
    # The lists of IANA, and tunnels and groups, which lead somewhere else than they seem to.
    four = [ipaddress.ip_network(x) for x in '0.0.0.0/8 10.0.0.0/8 100.64.0.0/10 127.0.0.0/8 169.254.0.0/16 172.16.0.0/12 192.0.0.0/24 192.0.2.0/24 192.88.99.0/24 192.168.0.0/16 198.18.0.0/15 198.51.100.0/24 203.0.113.0/24 224.0.0.0/4 240.0.0.0/4'.split()]
    six = [ipaddress.ip_network(x) for x in '2001::/23 2001:db8::/32 2002::/16 3fff::/20'.split()]; wide = ipaddress.ip_network('2000::/3'); R = random.Random(7)
    def right(a):
        if a.version == 4: return not any(a in n for n in four)
        inner = a.packed[12:] if a in ipaddress.ip_network('::ffff:0:0/96') or a in ipaddress.ip_network('64:ff9b::/96') else None
        return right(ipaddress.IPv4Address(inner)) if inner else a in wide and not any(a in n for n in six)
    all4 = [ipaddress.IPv4Address(x) for n in four for x in (int(n[0]) - 1, int(n[0]), int(n[-1]), int(n[-1]) + 1) if 0 <= x < 1 << 32] + [ipaddress.IPv4Address(R.getrandbits(32)) for _ in range(20000)]
    all6 = [ipaddress.IPv6Address(x) for n in [*six, wide, *map(ipaddress.ip_network, ('::1/128', 'fc00::/7', 'fe80::/10', 'ff00::/8', '64:ff9b:1::/48', '100::/64'))] for x in (int(n[0]) - 1, int(n[0]), int(n[-1]), int(n[-1]) + 1) if 0 <= x < 1 << 128]
    all6 += [ipaddress.IPv6Address(x) for x in [R.getrandbits(128) for _ in range(2000)] + [1 << 125 | R.getrandbits(125) for _ in range(5000)]] + [ipaddress.IPv6Address(p + a.packed) for p in (bytes(10) + b'\xff\xff', b'\0\x64\xff\x9b' + bytes(8)) for a in all4[:3000]]
    everyone = all4 + all6; r = run(program, 'ask', input='\n'.join(map(str, everyone)).encode()); got = r.stdout.decode().split(); wrong = [(str(a), g) for a, g in zip(everyone, got) if (g == 'true') != right(a)]
    ok(len(got) == len(everyone) and not wrong and 'true' in got and 'false' in got, f'{len(everyone)} addresses, each inside or outside as it should be', (len(got), wrong[:10], r.stderr))
    odd = ['', 'example.com', 'localhost', '127.1', '2130706433', '0x7f.0.0.1', '9.9.9.9 ', ' 9.9.9.9', '9.9.9.9:53', '[2600::1]', 'fe80::1%lo', '2600::1%lo', '9.9.9.9/8', '09.9.9.9.9', '9' * 100]; r = run(program, 'ask', input='\n'.join(odd).encode()); ok(r.stdout.decode().split() == ['false'] * len(odd), 'what is not a plain address is not outside', list(zip(odd, r.stdout.decode().split())))
    # A computer that listens here is found without the rule, and not with it. It must not even notice.
    l = socket.create_server(('127.0.0.1', 0)); l.settimeout(1); port = str(l.getsockname()[1])
    for host in ('127.0.0.1', 'localhost', '127.1', '0', '0.0.0.0', '::ffff:127.0.0.1', '::1', '169.254.169.254', '10.0.0.1'):
        r = run(program, 'call', host, port); ok(r.returncode == 1 and b'private network' in r.stderr, f'{host} is not called', r.stderr)
    for way in ('http', 'http-open'):
        for host in ('127.0.0.1', 'localhost', '[::1]', '10.0.0.1'): r = run(program, way, host, port); ok(r.returncode == 1 and b'private network' in r.stderr and not r.stdout, f'{way}: {host} is not asked', r.stderr)
    for way in ('http-host', 'http-host-open', 'http-host-send'):
        r = run(program, way, '127.0.0.1', port); ok(r.returncode == 1 and b'private network' in r.stderr and not r.stdout, f'{way}: an overridden Host does not admit loopback', r.stderr)
    try: l.accept(); came = True
    except TimeoutError: came = False
    ok(not came, 'and nothing arrives there'); r = run(program, 'call-any', '127.0.0.1', port); ok(r.returncode == 0, 'without the rule it is called', r.stderr); l.accept()[0].close()
    # One that never says hello, and one that lets us in at once and only then is slow.
    start = time.monotonic(); r = run(program, 'slow', '127.0.0.1', port); took = time.monotonic() - start; ok(r.returncode == 1 and b'it took longer than 300 ms' in r.stderr and .2 < took < 10, 'nobody has to wait for a computer that never says hello', (took, r.stderr)); c, _ = l.accept(); c.settimeout(5); ok(everything(c) is not None, 'and the connection is closed'); c.close()
    p = subprocess.Popen([program, 'stay', '127.0.0.1', port], stdout=subprocess.PIPE, stderr=subprocess.PIPE); c, _ = l.accept(); time.sleep(1); c.sendall(b'late'); c.close(); ok(p.communicate(timeout=20)[0] == b'got late\n', 'the limit ends with the greeting'); l.close()
def together(jobs, at_once=64):
    """Runs functions in threads, and gives what went wrong in them."""
    wrong = []; todo = iter(list(enumerate(jobs))); lock = threading.Lock()
    def work():
        while True:
            with lock: j = next(todo, None)
            if j is None: return
            try:
                r = j[1]()
                if r: wrong.append((j[0], r))
            except Exception as e: wrong.append((j[0], repr(e)))
    t = [threading.Thread(target=work, daemon=True) for _ in range(at_once)]; [x.start() for x in t]; [x.join(300) for x in t]
    return wrong + (['a conversation never ended'] if any(x.is_alive() for x in t) else [])

def conversations(service, count, seed, rude=0.0):
    """Many conversations at once. A rude caller vanishes at some point, or resets the connection."""
    def one(i):
        R = random.Random(f'{seed} {i}'); say, want = orders(R); s = service.call()
        with s:
            if R.random() < rude:
                kind = R.randrange(4)
                try:
                    if kind == 0: s.sendall(say[:R.randrange(len(say) + 1)]); s.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, struct.pack('ii', 1, 0)); return
                    if kind == 1: s.sendall(b'large 500\n'); s.recv(10); return
                    if kind == 2: s.sendall(b'back 1000\nshort'); s.shutdown(socket.SHUT_WR); return None if everything(s) == b'' else 'an answer to half an order'
                    s.sendall(R.choice([b'crash\n', b'fail\n', b'back x\n', b'x' * 5000 + b'\n'])); return None if everything(s) == b'' else 'an answer to a bad order'
                except (ConnectionResetError, BrokenPipeError): return
            t = threading.Thread(target=scatter, args=(s, say, R), daemon=True); t.start(); got = b''
            while len(got) < len(want) and (piece := s.recv(65536)): got += piece
            t.join(60); s.shutdown(socket.SHUT_WR); got += everything(s)
            if got != want: return f'sent {say[:200]!r}, wanted {len(want)} bytes, got {len(got)}'
    return together([lambda i=i: one(i) for i in range(count)])

def python_server(act, family=socket.AF_INET):
    """Takes one call and does something with it. Gives the port."""
    l = socket.socket(family); l.bind(('127.0.0.1' if family == socket.AF_INET else '::1', 0)); l.listen(1); l.settimeout(60)
    def work():
        try:
            c, _ = l.accept(); c.settimeout(60)
            with c: act(c)
        except OSError: pass
        finally: l.close()
    threading.Thread(target=work, daemon=True).start(); return l.getsockname()[1]

def packets(t, name, cc, flags, count, R, *more):
    """Packets, with a Codi service and a Codi program that asks."""
    six = socket.has_ipv6 and not run(sys.executable, '-c', "import socket; socket.socket(socket.AF_INET6).bind(('::1', 0))").returncode
    program = t / f'packets-{name}'; r = run(CODI, 'build', 'tests/net/packets.codi', '-o', program, *more, env={'CODI_CC': cc, 'CODI_CFLAGS': flags}); ok(r.returncode == 0, f'{name}: packets.codi builds', r.stderr.decode())
    def post(host='127.0.0.1', family=socket.AF_INET, port=None): s = socket.socket(family, socket.SOCK_DGRAM); s.settimeout(10); s.connect((host, port or serve.port)); return s
    def ask(s, data): s.send(data); return s.recv(65536)
    def serving(address='127.0.0.1', at_once=16, limit=20000, most=65535): return Service(program, 'serve', address, at_once, limit, most=most)
    class Service(globals()['Service']):
        def __init__(self, program, mode, address, at_once, limit, most):
            self.said = []; self.p = subprocess.Popen([str(x) for x in (program, mode, address, at_once, limit, most)], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, errors='replace')
            first = self.p.stdout.readline().split(); self.port = int(first[1]) if len(first) == 2 else 0
            self.reader = threading.Thread(target=lambda: self.said.extend(l.rstrip('\n') for l in self.p.stdout), daemon=True); self.reader.start()
    serve = serving(); wrong = []; seeds = [R.getrandbits(32) for _ in range(8)]
    # Packets can get lost, also on one computer, so a question that stays without an answer is asked again. A wrong answer never is.
    def caller(seed):
        r = random.Random(seed)
        with post() as s:
            s.settimeout(3)
            for _ in range(count):
                data = r.randbytes(4) + r.randbytes(r.choice([0, 1, 30, 508, 1232, 1500, 4096, 40000, 65499]))
                for turn in range(5):
                    s.send(data)
                    try:
                        # An answer to the turn before may still come.
                        while (got := s.recv(65536)) != b'got ' + data and turn: pass
                    except TimeoutError: continue
                    if got != b'got ' + data: wrong.append((len(data), len(got), got[:20]))
                    break
                else: wrong.append((len(data), 'no answer'))
    callers = [threading.Thread(target=caller, args=(x,)) for x in seeds]; [x.start() for x in callers]; [x.join() for x in callers]
    ok(not wrong, f'{name}: {len(wrong)} of {count * 8} packets went wrong', wrong[:3]); ok(not serve.trouble(), f'{name}: no trouble with polite packets', serve.trouble()[:3])
    with post() as s:
        host, port = s.getsockname(); got = ask(s, b'who'); ok(got == f'{host} {port}'.encode(), f'{name}: the sender is known', got); ok(ask(s, b'') == b'got ', f'{name}: an empty packet is one too')
        for x in (b'fail', b'nothing'): s.send(x)
        if not more: s.send(b'crash')
        ok(ask(s, b'after') == b'got after', f'{name}: it goes on after trouble, and nothing was sent for the three before')
        ok(until(lambda: 'asked to fail' in serve.trouble() and (bool(more) or any('division by zero' in x and 'packets.codi, line' in x for x in serve.trouble()))), f'{name}: trouble is told', serve.trouble())
    code, err = serve.end(); ok(code == 0 and serve.said[-1:] == ['ended'] and (not err or more), f'{name}: ends when asked to', f'{code} {serve.said[-3:]} {err[-2000:]}')
    if more: ok('all released' in err, f'{name}: all memory is given back', err)
    # Too long for this service: dropped, told, and the next one is fine.
    serve = serving(most=512)
    with post() as s:
        s.send(b'x' * 513); ok(ask(s, b'y' * 512) == b'got ' + b'y' * 512, f'{name}: only the packet that is too long is dropped'); ok(until(lambda: serve.trouble() == ['a packet is longer than 512 bytes']), f'{name}: and that is told', serve.trouble())
    serve.end()
    # One that takes too long, and one that must not hold up the end.
    serve = serving(at_once=2, limit=300)
    with post() as s: s.send(b'slow'); s.send(b'slow'); ok(until(lambda: serve.trouble() == ['this took longer than 300 ms'] * 2), f'{name}: work that takes too long is stopped', serve.trouble()); ok(ask(s, b'now') == b'got now', f'{name}: and others get their turn')
    code, err = serve.end(); ok(code == 0, f'{name}: ends after slow work', err[-2000:])
    # Two hundred that wait cost next to nothing, and don't slow each other down: one watches, and the others wait for their turn.
    serve = serving(at_once=200)
    with post() as s:
        ask(s, b'first'); time.sleep(.3); woken = lambda: sum(int(re.search(r'^voluntary_ctxt_switches:\s*(\d+)', Path(f'/proc/{serve.p.pid}/task/{x}/status').read_text(), re.M)[1]) for x in os.listdir(f'/proc/{serve.p.pid}/task')) if sys.platform == 'linux' else 0
        start = woken()
        for i in range(200): ask(s, b'%d' % i)
        ok(woken() - start < 200 * 20, f'{name}: a packet wakes only a few', (woken() - start) / 200)
    code, err = serve.end(); ok(code == 0, f'{name}: two hundred end together', err[-2000:])
    # Any of those who wait may be the one that is told to stop.
    late = 0
    for _ in range(12):
        serve = serving()
        with post() as s: ask(s, b'first')
        late += serve.end(wait=10)[0] != 0
    ok(not late, f'{name}: {late} of 12 did not stop')
    # The answer comes from the address that was asked. A socket that is connected does not even see another one.
    if sys.platform == 'linux':
        for address, asked in (('0.0.0.0', ('127.0.0.1', '127.0.0.5', '127.9.8.7')), ('::', ('::1', '127.0.0.6'))):
            if ':' in address and not six: continue
            serve = serving(address)
            for a in asked:
                with post(a, socket.AF_INET6 if ':' in a else socket.AF_INET) as s:
                    s.settimeout(3)
                    try: got = ask(s, b'who')
                    except OSError as e: got = repr(e).encode()
                    ok(got == f'{s.getsockname()[0]} {s.getsockname()[1]}'.encode(), f'{name}: {a} answers for itself on {address}', got)
            serve.end()
    # The one that asks. A stranger that answers first is not heard, even if it knows the port.
    def other(answers):
        l = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); l.bind(('127.0.0.1', 0)); l.settimeout(20)
        def work():
            try: data, who = l.recvfrom(65536); answers(l, data, who)
            except OSError: pass
        x = threading.Thread(target=work, daemon=True); x.start(); return l, x
    def said(mode, port, most, limit, text='hello', host='127.0.0.1'): r = run(program, mode, host, port, most, limit, text); return (r.stdout + r.stderr).decode(errors='replace').split('\n')[0].removeprefix('codi: ')
    def stranger(l, data, who):
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s: s.bind(('127.0.0.1', 0)); [s.sendto(b'a lie', who) for _ in range(5)]
        time.sleep(.2); l.sendto(b'the truth about ' + data, who)
    l, x = other(stranger); got = said('ask', l.getsockname()[1], 100, 10000); ok(got == 'answer the truth about hello', f'{name}: a stranger is not heard', got); x.join(5); l.close()
    l, x = other(lambda l, d, w: l.sendto(b'x' * 101, w)); got = said('ask', l.getsockname()[1], 100, 10000); ok(got == 'error: a packet is longer than 100 bytes', f'{name}: an answer that is too long is an error', got); l.close()
    l, x = other(lambda *a: None); start = time.monotonic(); got = said('ask', l.getsockname()[1], 100, 300); ok(got == 'error: this took longer than 300 ms' and time.monotonic() - start < 10, f'{name}: no answer', got); nobody = l.getsockname()[1]; l.close()
    got = said('ask', nobody, 100, 5000); ok(got.startswith('error: ') and 'refused' in got, f'{name}: nobody is there', got)
    l = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); l.bind(('127.0.0.1', 0)); l.settimeout(.5)
    for host in ('127.0.0.1', 'localhost', '0.0.0.0'): got = said('ask-outside', l.getsockname()[1], 100, 5000, host=host); ok('private network' in got, f'{name}: {host} gets no packet', got)
    try: l.recvfrom(100); came = True
    except TimeoutError: came = False
    ok(not came, f'{name}: and none arrives'); l.close()

if __name__ == '__main__':
    COUNT = int(sys.argv[1]) if len(sys.argv) > 1 else 600; SEED = int(sys.argv[2]) if len(sys.argv) > 2 else random.randrange(1 << 32); R = random.Random(SEED)
    TSAN = '-fsanitize=thread -O1 -g'; ASAN = '-fsanitize=address,undefined -fno-sanitize-recover=all -O1 -g'; QUIET = {'ASAN_OPTIONS': 'detect_leaks=0'}; os.environ.update(QUIET)
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as t:
        t = Path(t); (t / 'probe.c').write_text('int main(void) { return 0; }\n')
        def build(name, cc='cc', flags='', *more, src='tests/net/service.codi'):
            r = run(CODI, 'build', src, '-o', t / name, *more, env={'CODI_CC': cc, 'CODI_CFLAGS': flags}); ok(r.returncode == 0, f'builds {src} as {name}', r.stderr.decode()); return t / name
        # New compilers refuse a function that nobody named: Clang 16 and GCC 14. An older GCC keeps quiet, so Clang matters most
        # here. Also with all extensions of the C library, where the names are others.
        for cc in filter(shutil.which, ('gcc', 'clang')):
            for more in ('', ' -D_GNU_SOURCE'): build(f'strict-{cc}{len(more)}', cc, '-Werror=implicit-function-declaration' + more)
        # Conversations, with every kind of build.
        for name, flags, n in (('plain', '', COUNT), ('thread-sanitizer', TSAN, COUNT // 4), ('address-sanitizer', ASAN, COUNT // 4)):
            if flags and (not shutil.which('gcc') or run('gcc', *flags.split(), t / 'probe.c', '-o', t / 'probe').returncode or run(t / 'probe').returncode): print(f'skip  {name}: not possible here'); continue
            s = Service(build(name, 'gcc' if flags else 'cc', flags)); wrong = conversations(s, 20, SEED); time.sleep(.2); files, threads = s.files(), s.threads()
            wrong += conversations(s, n, SEED + 1); ok(not wrong, f'{name}: {len(wrong)} of {n} conversations went wrong, seed {SEED}', wrong[:3]); ok(not s.trouble(), f'{name}: no trouble with polite callers', s.trouble()[:3])
            wrong = conversations(s, n, SEED + 2, .5); ok(not wrong, f'{name}: {len(wrong)} of {n} conversations next to rude callers went wrong, seed {SEED}', wrong[:3])
            # One for certain, because with few callers chance can leave it out.
            with s.call() as c: c.sendall(b'crash\n'); everything(c)
            ok(until(lambda: any('division by zero' in x and 'service.codi, line' in x for x in s.trouble()), 5), f'{name}: a crash is told, with its line', s.trouble()[:5])
            ok(until(lambda: s.files() <= files and s.threads() <= threads), f'{name}: every connection and thread is given back', f'{files} files and {threads} threads, now {s.files()} and {s.threads()}')
            code, err = s.end(); ok(code == 0 and s.said[-1:] == ['ended'] and not err, f'{name}: ends when asked to', f'{code} {s.said[-3:]} {err[-2000:]}')
            packets(t, name, 'gcc' if flags else 'cc', flags, max(n // 8, 5), R)
        packets(t, 'memory', 'cc', '', 20, R, '--check-memory')
        # Memory, with callers that make it fail but not crash.
        s = Service(build('memory', 'cc', '', '--check-memory')); wrong = conversations(s, COUNT // 4, SEED + 3)
        for bad_order in (b'fail\n', b'back 10\nabc', b'x' * 300, b'sum 1 x\n', b'half'):
            with s.call() as c: c.sendall(bad_order); c.shutdown(socket.SHUT_WR); everything(c)
        code, err = s.end(); ok(code == 0 and not wrong and len(s.trouble()) == 5 and 'all released' in err, 'all memory is given back', f'{code} {wrong[:2]} {s.trouble()} {err}')

        plain = t / 'plain'
        # The one that was sent last arrives, even if the caller had more to say.
        s = Service(plain)
        for _ in range(50):
            with s.call() as c: c.sendall(b'say goodbye\nquit\n' + b'x' * 50000); got = everything(c)
            if got != b'goodbye\n': break
        ok(got == b'goodbye\n', 'the last words arrive', got)
        # Asked to stop: no new calls, but what was started is finished.
        c = s.call(); c.sendall(b'say one\n'); ok(c.recv(10) == b'one\n', 'before the end'); s.p.send_signal(signal.SIGINT); time.sleep(.2)
        try: late = s.call(5); late.sendall(b'say late\n'); got = everything(late)
        except OSError: got = b''
        c.sendall(b'say two\n'); ok(c.recv(10) == b'two\n' and got == b'' and s.p.poll() is None, 'a conversation goes on after the program is asked to stop', got); c.close()
        ok(until(lambda: s.p.poll() is not None) and s.p.returncode == 0, 'and then it ends', s.p.poll())
        s = Service(plain); c = s.call(); c.sendall(b'say one\n'); c.recv(10); s.p.send_signal(signal.SIGTERM); time.sleep(.2); start = time.monotonic(); code, _ = s.end(); ok(code == -signal.SIGTERM and time.monotonic() - start < 5, 'asked a second time, it ends at once', code); c.close()
        # Callers that take all the time there is do not keep others out for longer than the limit.
        s = Service(plain, at_once=4, limit=400); slow = [s.call() for _ in range(12)]; [c.sendall(b'say') for c in slow]; start = time.monotonic()
        with s.call() as c: c.sendall(b'say hello\nquit\n'); got = everything(c)
        took = time.monotonic() - start; ok(got == b'hello\n' and .8 < took < 5, 'slow callers are cut off', f'{got} after {took:.2f} s'); ok(until(lambda: s.trouble() == ['this took longer than 400 ms'] * 12), 'and that is told', s.trouble()); [c.close() for c in slow]
        with s.call() as c: c.sendall(b'large 100000\n'); time.sleep(1); ok(until(lambda: len(s.trouble()) == 13), 'one that does not listen is cut off too', s.trouble()[-2:])
        s.end()
        # Too few files: the others wait, and nothing breaks.
        s = Service(plain, at_once=3)
        for _ in range(10):
            with s.call() as c: c.sendall(b'fail\n'); everything(c)
        with s.call() as c: c.sendall(b'say hi\nquit\n'); ok(everything(c) == b'hi\n', 'a crash while it tells about trouble does not stop it either')
        ended = []
        for _ in range(3):
            def other(x): x.recv(5); x.sendall(b'ok'); ended.append(x.recv(5))
            port = python_server(other)
            with s.call() as c: c.sendall(b'call %d\n' % port); everything(c)
        ok(until(lambda: ended == [b''] * 3, 5) and s.p.poll() is None, 'a crash closes the connections that were made on the way', ended); s.end()
        s = Service(plain, at_once=60, files=40); crowd = [s.call() for _ in range(60)]; time.sleep(.3); before = s.work(); time.sleep(1); worked = s.work() - before; [c.sendall(b'say in\nquit\n') for c in crowd]; got = [everything(c) for c in crowd]; [c.close() for c in crowd]
        ok(got == [b'in\n'] * 60, 'with too many open files it waits until there is room', got[-3:]); ok(worked < .5, 'and does not work while it waits', f'{worked} s of 1 s'); code, err = s.end(); ok(code == 0, 'and still ends well', f'{code} {err}')
        # Addresses.
        six = socket.has_ipv6 and not run(sys.executable, '-c', "import socket; socket.socket(socket.AF_INET6).bind(('::1', 0))").returncode
        if not six: print('skip  IPv6: this computer has none')
        for address, family in (('0.0.0.0', socket.AF_INET), *((('::1', socket.AF_INET6), ('::', socket.AF_INET6), ('::', socket.AF_INET)) if six else ())):
            s = Service(plain, address, family=family); s.to = '127.0.0.1' if family == socket.AF_INET else '::1'
            with s.call() as c: c.sendall(b'who\nquit\n'); got = everything(c); ok(got.decode() == s.to, f'listens on {address}, and knows who calls', got)
            s.end()
        mine = next((l.split()[3].split('/')[0] for l in run('ip', '-o', '-4', 'addr').stdout.decode().splitlines() if ' lo ' not in l), None) if shutil.which('ip') else None
        if mine:
            s = Service(plain); s.to = mine
            try: s.call(5).close(); open_door = True
            except OSError: open_door = False
            ok(not open_door, 'on 127.0.0.1 nobody else gets in'); s.end()
        for a, want in ((('127.0.0.1', '0', '0', '5'), 'a server can do 1 to 250 things at once, not 0'), (('127.0.0.1', '0', '5', '0'), 'a connection needs some time, not 0 ms'), (('192.0.2.1', '0', '5', '5'), "can't listen on 192.0.2.1, port 0: Cannot assign requested address")):
            r = run(plain, *a); ok(r.returncode == 1 and want in r.stderr.decode(), want, r)

        # Codi as the one that calls.
        client = build('client', src='tests/net/client.codi'); said = lambda *a, **k: run(client, *a, **k).stdout.decode('utf-8', 'surrogateescape').rstrip('\n')
        ask = lambda act, what, limit=20000, host='127.0.0.1', family=socket.AF_INET: said(host, python_server(act, family), what, limit)
        data = b''.join(b'line %d\r\n' % i for i in range(20000)); got = ask(lambda c: scatter(c, data, R), 'all'); ok(got == data.decode().rstrip('\n'), 'reads all that a server sends', len(got))
        got = ask(lambda c: scatter(c, data[:5000] + b'\n', R), 'lines'); ok(got == ''.join(f'[{x}]' for x in (data[:5000] + b'\n').decode().replace('\r\n', '\n').split('\n')[:-1]), 'reads it as lines', got[-200:])
        def reset(c): c.sendall(b'a\n'); time.sleep(.2); c.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, struct.pack('ii', 1, 0))
        ok(ask(reset, 'lines') == 'error: the connection broke: Connection reset by peer', 'a reset is an error, not the end'); ok(ask(lambda c: c.recv(10), 'send') in ('error: the connection broke: Connection reset by peer', 'error: the connection broke: Broken pipe'), 'so is sending to nobody')
        ok(ask(lambda c: time.sleep(3), 'all', 100) == 'error: this took longer than 100 ms', 'a silent server is given up'); got = ask(lambda c: time.sleep(3), 'send', 300); ok(got == 'error: this took longer than 300 ms', 'and one that does not listen', got)
        ok(ask(lambda c: None, 'address') == '127.0.0.1', 'says who it talks to'); got = ask(lambda c: c.sendall(b'named'), 'all', host='localhost'); ok(got == 'named', 'finds a computer by name, whichever address works', got)
        if six: ok(ask(lambda c: c.sendall(b'six'), 'all', host='::1', family=socket.AF_INET6) == 'six', 'calls an IPv6 address')
        outside(t)
        got = said('no-such-computer.invalid', '1', 'all', '30000'); ok(got.startswith("error: can't reach no-such-computer.invalid, port 1: "), 'a name that does not exist', got)
        # A full queue: the system does not answer at all, as with a computer that is switched off.
        l = socket.socket(); l.bind(('127.0.0.1', 0)); l.listen(0); full = [socket.socket() for _ in range(4)]; [(x.setblocking(False), x.connect_ex(l.getsockname())) for x in full]; time.sleep(.1); start = time.monotonic(); got = said('127.0.0.1', l.getsockname()[1], 'all', 200)
        ok(got == 'error: this took longer than 200 ms' and time.monotonic() - start < 5, 'no answer to a call is given up', got); [x.close() for x in full]; l.close()
        # In a library.
        for name, flags in (('library', ''), ('library, thread sanitizer', TSAN), ('library, address sanitizer', ASAN)):
            if flags and (not shutil.which('gcc') or run('gcc', *flags.split(), t / 'probe.c', '-o', t / 'probe').returncode or run(t / 'probe').returncode): print(f'skip  {name}: not possible here'); continue
            d = t / name.replace(' ', '_').replace(',', ''); cc = 'gcc' if flags else 'cc'; r = run(CODI, 'build', 'tests/net/home.codi', '--library', '-o', d, env={'CODI_CC': cc, 'CODI_CFLAGS': flags}); ok(r.returncode == 0, f'{name}: builds', r.stderr.decode())
            r = run(cc, '-Wall', '-Wextra', '-Werror', *flags.split(), '-I', d, 'tests/net/use.c', d / 'libhome.a', '-lm', '-pthread', '-o', d / 'use'); ok(r.returncode == 0, f'{name}: links', r.stderr.decode()); r = run(d / 'use'); ok(r.returncode == 0 and r.stdout == b'all is well\n' and not r.stderr, f'{name}: works', (r.stdout + r.stderr[-2000:]).decode())
    print(f'{3 * COUNT} conversations, polite and rude, with a Codi service and a Codi client: {done} checks, {bad} failed, seed {SEED}')
    sys.exit(bad > 0)
