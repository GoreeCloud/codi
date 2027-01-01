#!/usr/bin/env python3
"""`net.nearby` in networks of its own, with devices that are polite, broken or hostile. Usage: tests/nearby.py [seed]"""
import base64, json, os, random, re, shutil, socket, struct, subprocess, sys, tempfile, time
from pathlib import Path

PORT = 7000
# How Linux numbers these. Older versions of Python have no names for them.
TTL, CARD, SAY_TTL = 2, 8, 12

# A socket for everybody and one for each address can share a port.
def place(address, port): s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1); s.bind((address, port)); return s
# The far side: another network, with the devices. Every question comes with how it came, and says what they do.
def devices():
    seen = []; r = random.Random(7); s = place('0.0.0.0', PORT)
    s.setsockopt(socket.IPPROTO_IP, SAY_TTL, 1); s.setsockopt(socket.IPPROTO_IP, CARD, 1); s.settimeout(.2); places = {}
    def say(data, who, address, port=PORT):
        if (address, port) not in places: places[address, port] = place(address, port)
        places[address, port].sendto(data, who)
    print('ready', flush=True)
    import select
    while True:
        if select.select([sys.stdin], [], [], 0)[0]:
            if not sys.stdin.readline(): return
            print(json.dumps(seen), flush=True); seen = []
        try: data, more, _, who = s.recvmsg(2048, 256)
        except TimeoutError: continue
        ttl = next(struct.unpack('i', d)[0] for l, k, d in more if k == TTL); card = socket.if_indextoname(next(struct.unpack('i', d[:4])[0] for l, k, d in more if k == CARD))
        what = data.split(b' ')[0].decode(); turn = sum(1 for x in seen if x[:2] == [what, card]); seen.append([what, card, ttl, who[0], len(data)])
        if card == 'far1': say(b'work', who, '10.78.0.2'); continue
        if card != 'far0': continue
        if what == 'hello': [say(f'I am {i}'.encode(), who, f'10.77.0.{i}') for i in (2, 3, 4)]
        if what == 'long': say(b'x' * 101, who, '10.77.0.2'); say(b'y' * 100, who, '10.77.0.3')
        if what == 'flood': [say(b'%d %d' % (turn, i), who, '10.77.0.2', PORT + i % 3) for i in range(300)]; say(b'quiet', who, '10.77.0.3')
        if what == 'late' and turn == 2: say(b'at last', who, '10.77.0.2')
        if what == 'two': say(b'one', who, '10.77.0.2'); say(b'two', who, '10.77.0.2'); say(b'one', who, '10.77.0.2', PORT + 1)
        if what == 'stranger':
            say(b'from outside', who, '192.0.2.9'); say(b'from inside', who, '10.77.0.2')
            # From port 0, which nobody honest has.
            body = b'nowhere'; raw = socket.socket(socket.AF_INET, socket.SOCK_RAW, socket.IPPROTO_UDP); raw.bind(('10.77.0.4', 0)); raw.sendto(struct.pack('>HHHH', 0, who[1], 8 + len(body), 0) + body, (who[0], 0)); raw.close()
        if what == 'noise' and not turn: [say(r.randbytes(r.choice([0, 1, 40, 600, 1200])), who, f'10.77.0.{2 + i % 5}') for i in range(35)]
if sys.argv[1:] == ['devices']: devices(); sys.exit()

import net, wireguard
from net import CODI, ok
def run(*a, **k): return net.run(*a, text=True, **k)

def asks(program, name, far, R, cc_more):
    def ask(question, wait=300, most=2048, at_most=256, limit=20000, through='-', port=PORT):
        start = time.monotonic(); r = run(program, port, wait, most, at_most, limit, through, question); lines = r.stdout.split('\n')[:-1]
        if cc_more: ok('all released' in r.stderr, f'{name}: {question.split(" ")[0]} gives all memory back', r.stderr[-500:])
        if r.returncode or not lines: ok(False, f'{name}: {question.split(" ")[0]} ends well', r.stderr); return r.stderr, 0
        if lines[0].startswith('error '): return lines[0][6:], time.monotonic() - start
        got = [(a, int(p), int(l), base64.b64decode(d)) for a, p, l, d in (x.split(' ') for x in lines[:-1])]
        ok(lines[-1] == f'found {len(got)}' and all(l == len(d) for _, _, l, d in got), f'{name}: {question.split(" ")[0]}: every answer is whole', lines[-1]); return got, time.monotonic() - start
    def seen(): far.stdin.write('\n'); far.stdin.flush(); return json.loads(far.stdout.readline())
    seen(); polite = [('10.77.0.2', b'I am 2'), ('10.77.0.3', b'I am 3'), ('10.77.0.4', b'I am 4')]; short = lambda got: sorted((a, d) for a, _, _, d in got) if isinstance(got, list) else got
    got, took = ask('hello all'); ok(short(got) == polite + [('10.78.0.2', b'work')], f'{name}: every device in both networks is found once', got); ok(.3 <= took < 15, f'{name}: it takes the time that it was given', took)
    ok(all(p == PORT for _, p, _, _ in got), f'{name}: the port is told', got)
    s = seen(); count = {c: sum(1 for x in s if x[1] == c) for c in ('far0', 'far1', 'far2', 'far3', 'far5')}
    ok(count == {'far0': 3, 'far1': 3, 'far2': 3, 'far3': 0, 'far5': 0}, f'{name}: every card asks three times, also two in one network, but not one that is only for two or has a wrong address for everybody', count)
    ok({x[2] for x in s} == {1} and {x[4] for x in s} == {9}, f'{name}: no router may pass a question on', s[:3]); ok({(x[1], x[3]) for x in s} == {('far0', '10.77.0.1'), ('far1', '10.78.0.1'), ('far2', '10.77.0.9')}, f'{name}: each card asks with its own address', s[:9])
    got, _ = ask('hello all', through='work0'); s = seen(); ok(short(got) == [('10.78.0.2', b'work')] and {x[1] for x in s} == {'far1'}, f'{name}: only the network that was named is asked', (got, s))
    got, _ = ask('hello all', through='home0,work0'); s = seen(); ok(short(got) == polite + [('10.78.0.2', b'work')] and {x[1] for x in s} == {'far0', 'far1'}, f'{name}: or several of them', (got, s))
    for through, why in (('nothing0', 'this computer has no network `nothing0` where everybody can be asked'), ('home0,down0', 'this computer has no network `down0` where everybody can be asked'), ('lo', 'this computer has no network `lo` where everybody can be asked'), ('home', 'this computer has no network `home` where everybody can be asked'), ('', '`through` was given no network'), ('pair0', 'this computer is in no network where everybody can be asked'), ('odd0', 'this computer is in no network where everybody can be asked')):
        got, _ = ask('hello all', through=through); ok(got == why, f'{name}: through "{through}" is refused', got)
    ok(seen() == [], f'{name}: and then nobody is asked')
    got, _ = ask('long', most=100, through='home0'); ok(short(got) == [('10.77.0.3', b'y' * 100)], f'{name}: an answer that is too long is dropped, and harms no other', got)
    got, _ = ask('flood', wait=1500, through='home0'); ok(isinstance(got, list) and sum(a == '10.77.0.2' for a, *_ in got) == 8 and ('10.77.0.3', b'quiet') in short(got), f'{name}: one that sends without end leaves room for others', got)
    got, _ = ask('late', wait=900, through='home0'); ok(short(got) == [('10.77.0.2', b'at last')], f'{name}: who misses two questions hears the third', got)
    got, _ = ask('two', through='home0'); ok(sorted((p, d) for _, p, _, d in got) == [(PORT, b'one'), (PORT, b'two'), (PORT + 1, b'one')], f'{name}: different answers of one device all count', got)
    got, _ = ask('stranger', through='home0'); ok(short(got) == [('10.77.0.2', b'from inside')], f'{name}: nobody from outside is heard, and nobody from port 0', got)
    noise = random.Random(7); sent = [(f'10.77.0.{2 + i % 5}', noise.randbytes(noise.choice([0, 1, 40, 600, 1200]))) for i in range(35)]
    if name == 'plain': got, _ = ask('noise', wait=900, through='home0'); ok(short(got) == sorted(set(sent)), f'{name}: whatever they send arrives as it was sent', f'{len(got)} of {len(set(sent))}')
    got, took = ask('hello all', wait=30000, at_most=2, through='home0'); ok(isinstance(got, list) and len(got) == 2 and took < 15, f'{name}: enough answers end it early', (got, took))
    got, took = ask('nothing', wait=30000, limit=300); ok(got == 'this took longer than 300 ms' and took < 15, f'{name}: it ends when its result is no longer needed', (got, took))
    got, _ = ask('nothing', through='home0'); ok(got == [], f'{name}: silence is no error', got)
    got, _ = ask('x' * 1400, through='home0'); ok([x[4] for x in seen()[-3:]] == [1400] * 3, f'{name}: the longest question arrives', got)

def inside(seed):
    R = random.Random(seed); ip = lambda *a: subprocess.run(['ip', *a], check=True)
    far = subprocess.Popen(['unshare', '-n', sys.executable, '-c', f'import subprocess, sys\nprint("here", flush=True); sys.stdin.readline()\nimport os; os.execv(sys.executable, [sys.executable, {str(Path(__file__).resolve())!r}, "devices"])'], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, bufsize=1); far.stdout.readline()
    there = lambda *a: subprocess.run(['nsenter', '-t', str(far.pid), '-n', *a], check=True)
    # `pair0` has room for two only, and `odd0` a wrong address for everybody.
    for near, away, own, theirs in (('home0', 'far0', '10.77.0.1/24', ['10.77.0.%d/24' % i for i in range(2, 7)] + ['192.0.2.9/32']), ('work0', 'far1', '10.78.0.1/24', ['10.78.0.2/24']), ('home1', 'far2', '10.77.0.9/24', []), ('pair0', 'far3', '10.79.0.0/31', ['10.79.0.1/31']), ('down0', 'far4', '10.80.0.1/24', []), ('odd0', 'far5', '10.81.0.1/24', ['10.81.0.2/24'])):
        ip('link', 'add', near, 'type', 'veth', 'peer', 'name', away); ip('link', 'set', away, 'netns', str(far.pid)); ip('addr', 'add', own, 'broadcast', {'pair0': '10.79.0.1', 'odd0': '10.81.255.255'}.get(near, '+'), 'dev', near)
        if near != 'down0': ip('link', 'set', near, 'up')
        for a in theirs: there('ip', 'addr', 'add', a, 'dev', away)
        there('ip', 'link', 'set', away, 'up')
    # The kernel would drop some of this by itself. Codi must not depend on that.
    for where, cards in ((lambda *a: subprocess.run(a, check=True), ('all', 'default', 'home0', 'home1', 'work0')), (there, ('all', 'default', 'far0', 'far1', 'far2'))):
        for c in cards: where('sh', '-c', f'echo 0 > /proc/sys/net/ipv4/conf/{c}/rp_filter')
    ip('link', 'set', 'lo', 'up'); ip('route', 'add', '192.0.2.9', 'dev', 'home0'); far.stdin.write('\n'); far.stdin.flush()
    if far.stdout.readline() != 'ready\n': ok(False, 'the devices are there'); return
    # A new pair of cards needs a moment before the first packet gets through.
    probe = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); probe.settimeout(.3)
    for _ in range(50):
        try: probe.sendto(b'two', ('10.77.0.2', PORT)); probe.recv(99); break
        except OSError: time.sleep(.1)
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as t:
        t = Path(t); (t / 'probe.c').write_text('int main(void) { return 0; }\n')
        for name, flags, *more in (('plain', ''), ('address-sanitizer', '-fsanitize=address,undefined -fno-sanitize-recover=all -O1 -g'), ('thread-sanitizer', '-fsanitize=thread -O1 -g'), ('memory', '', '--check-memory')):
            if flags and (not shutil.which('gcc') or run('gcc', *flags.split(), t / 'probe.c', '-o', t / 'probe').returncode or run(t / 'probe').returncode): print(f'skip  {name}: not possible here'); continue
            r = run(CODI, 'build', 'tests/net/nearby.codi', '-o', t / name, *more, env={'CODI_CC': 'gcc' if flags else 'cc', 'CODI_CFLAGS': flags}); ok(r.returncode == 0, f'{name}: nearby.codi builds', r.stderr)
            if not r.returncode: asks(t / name, name, far, R, more)
        for cc in filter(shutil.which, ('gcc', 'clang')):
            for extra in ('', ' -D_GNU_SOURCE'): r = run(CODI, 'build', 'tests/net/nearby.codi', '-o', t / 'strict', env={'CODI_CC': cc, 'CODI_CFLAGS': '-Werror=implicit-function-declaration -Wall -Wno-unused' + extra}); ok(r.returncode == 0 and 'nearby' not in r.stderr, f'{cc}{extra} accepts it', r.stderr)
        r = run('unshare', '-n', t / 'plain', PORT, 300, 100, 10, 9000, '-', 'hello'); ok(r.stdout == 'error this computer is in no network where everybody can be asked\n', 'without any network it says so', r.stdout + r.stderr)
        # The example of the guide, and a web page, which can do none of this.
        for i, text in enumerate(x for x in re.findall(r'```codi\n(.*?)```', (net.ROOT / 'docs/NETWORKING.md').read_text(), re.S) if 'net.nearby' in x): (t / 'page.codi').write_text(text); r = run(CODI, 'check', t / 'page.codi'); ok(r.returncode == 0 and 'warning' not in r.stdout + r.stderr, f'example {i + 1} of docs/NETWORKING.md', r.stdout + r.stderr)
        (t / 'web.codi').write_text('use std.net\nfn main() uses io, net.connect {\n    let got = net.nearby(7).ask("x") catch why { print(why); return }\n}\n'); r = run(CODI, 'build', t / 'web.codi', '--target', 'web', '-o', t / 'web.wasm', env={'CODI_CC': 'clang', 'CODI_CFLAGS': ''})
        if 'wasm-ld' in r.stderr or not shutil.which('node'): print('skip  a web page: no linker for the web, or no node, here')
        else: ok(run('node', t / 'web.mjs').stdout == 'connections are not available on the web target\n', 'a web page is told that it can do none of this', r.stderr)
    far.stdin.close(); far.wait(10)

if __name__ == '__main__':
    if sys.argv[1:2] == ['inside']: inside(int(sys.argv[2])); print(f'devices nearby: {net.done} checks, {net.bad} failed'); sys.exit(net.bad > 0)
    how = wireguard.apart()
    if not how: print('skip  devices nearby: this needs a network of its own'); print('devices nearby: skipped'); sys.exit(bool(os.environ.get('CI')))
    os.environ['ASAN_OPTIONS'] = 'detect_leaks=0'; keep = ['env', f'PATH={os.environ["PATH"]}', 'ASAN_OPTIONS=detect_leaks=0'] if how[0] == 'sudo' else []
    sys.exit(subprocess.run([*how, *keep, sys.executable, str(Path(__file__).resolve()), 'inside', sys.argv[1] if len(sys.argv) > 1 else '1']).returncode)
