#!/usr/bin/env python3
"""std.wireguard next to `ip` and `wg`, in a network of its own, and with damaged answers. Usage: tests/wireguard.py [damaged answers] [seed]"""
import base64, ipaddress, json, os, random, re, shutil, socket, struct, subprocess, sys, tempfile, time
from pathlib import Path
import net
from net import CODI, ROOT, ok
from secure import Side

def run(*a, **k): return net.run(*a, text=True, **k)

b64 = lambda b: base64.b64encode(b).decode()
def attr(kind, data): return struct.pack('<HH', 4 + len(data), kind) + data + bytes(-len(data) % 4)
def sock(ip, port): a = ipaddress.ip_address(ip); return struct.pack('<H', 2) + struct.pack('>H', port) + a.packed + bytes(8) if a.version == 4 else struct.pack('<H', 10) + struct.pack('>H', port) + bytes(4) + a.packed + bytes(4)
def allowed(n): n = ipaddress.ip_network(n); return attr(0x8000, attr(1, struct.pack('<H', 2 if n.version == 4 else 10)) + attr(2, n.network_address.packed) + attr(3, bytes([n.prefixlen])))
def peer(p, nets): return attr(0x8000, attr(1, p['key']) + attr(2, bytes(32)) + (attr(4, sock(*p['at'])) if p['at'] else b'') + attr(5, struct.pack('<H', p['alive'])) + attr(6, struct.pack('<qq', p['seen'], 5)) + attr(7, struct.pack('<Q', p['in'])) + attr(8, struct.pack('<Q', p['out'])) + attr(10, struct.pack('<I', 1)) + attr(0x8009, b''.join(map(allowed, nets))))
def told(name, port, key, peers):
    at = lambda a: '' if not a else f'{a[0]}:{a[1]}' if '.' in a[0] else f'[{a[0]}]:{a[1]}'
    return ' '.join([name, str(port), b64(key)] + [';'.join([b64(p['key']), ','.join(p['nets']), at(p['at']), str(p['alive']), str(p['seen']), str(p['in']), str(p['out'])]) for p in peers])

def made_up(R):
    """An interface as the kernel describes it, in one or more parts, and what Codi has to understand."""
    some = lambda: str(ipaddress.ip_network((R.getrandbits(32), R.randrange(33)), False) if R.random() < .5 else ipaddress.ip_network((R.choice([R.getrandbits(128), R.getrandbits(16) << 112 | R.getrandbits(16), R.getrandbits(8) << R.randrange(120)]), R.randrange(129)), False))
    host = lambda: str(ipaddress.IPv4Address(R.getrandbits(32))) if R.random() < .5 else str(ipaddress.IPv6Address(R.getrandbits(128) & ~(0xFFFFFFFF << R.randrange(96))))
    peers = [{'key': R.randbytes(32), 'nets': [some() for _ in range(R.randrange(6))], 'at': R.choice([None, (host(), R.randrange(1, 65536))]), 'alive': R.randrange(65536), 'seen': R.choice([0, 1798300000]), 'in': R.getrandbits(R.choice([1, 40, 62])), 'out': R.getrandbits(20)} for _ in range(R.randrange(5))]
    name, port, key = R.choice(['wg0', 'a', 'home-net_1.5678'][:3])[:15], R.randrange(65536), R.randbytes(32); head = attr(1, struct.pack('<I', 7)) + attr(2, name.encode() + b'\0')
    parts, now = [], b''
    for p in peers:
        cut = R.randrange(len(p['nets']) + 1) if R.random() < .4 else len(p['nets']); now += peer(p, p['nets'][:cut])
        if cut < len(p['nets']): parts.append(now); now = attr(0x8000, attr(1, p['key']) + attr(0x8009, b''.join(map(allowed, p['nets'][cut:]))))
    parts.append(now); start = attr(5, bytes(4)) + attr(6, struct.pack('<H', port)) + attr(7, bytes(4)) + attr(3, bytes(32)) + attr(4, key)
    return [bytes([0, 1, 0, 0]) + head + (start if i == 0 else b'') + (attr(0x8008, q) if q else b'') for i, q in enumerate(parts)], told(name, port, key, peers)

def damage(R, parts):
    parts = list(parts); i = R.randrange(len(parts)); b = bytearray(parts[i])
    for _ in range(R.randrange(1, 4)):
        how = R.randrange(4)
        if how == 0 and b: b[R.randrange(len(b))] = R.randrange(256)
        elif how == 1: del b[R.randrange(len(b) + 1):]
        elif how == 2: b[R.randrange(len(b) + 1):0] = R.randbytes(R.randrange(1, 9))
        elif len(b) > 8: at = R.randrange(len(b) // 4) * 4; b[at:at + 2] = struct.pack('<H', R.choice([0, 1, 3, 4, 5, 65535, len(b)]))
    parts[i] = bytes(b); return parts

# In a network of its own: as root of its own users where the system allows that, else with sudo.
def apart():
    for how in (['unshare', '-Urn'], ['sudo', '-n', 'unshare', '-n']):
        if subprocess.run(how + ['true'], capture_output=True).returncode == 0: return how

def copies(pid, what):
    """How often this is in the memory of a program, or a piece of it: memory that was given back is partly used again."""
    pieces = [what[i:i + 7] for i in range(0, len(what) - 6)]; count = [0] * len(pieces)
    with open(f'/proc/{pid}/mem', 'rb', 0) as mem:
        for line in open(f'/proc/{pid}/maps'):
            place, rights = line.split()[:2]; start, end = (int(x, 16) for x in place.split('-'))
            if 'rw' not in rights or end - start > 1 << 30: continue  # The address sanitizer sets terabytes aside.
            try: mem.seek(start); data = mem.read(end - start)
            except OSError: continue
            for at in range(0, len(data), 65536):  # Most of it is empty.
                part = data[at:at + 65542].strip(b'\0') and data[at:at + 65542]
                for i, piece in enumerate(pieces if part else ()): count[i] += part.count(piece)
    return max(count)
HEARS = "import socket,sys; print('here',flush=True); sys.stdin.readline(); s=socket.socket(socket.AF_INET,socket.SOCK_DGRAM); s.bind(('10.8.0.2',9)); s.settimeout(20); print('ready',flush=True); d,a=s.recvfrom(99); s.sendto(d[::-1],a); sys.stdin.readline()"
def talk(program):
    """Two interfaces, each with a key that only its own program has, in two networks. What one says has to reach the other."""
    a, b = Side(program), Side(program); far = subprocess.Popen(['unshare', '-n', sys.executable, '-c', HEARS], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True); far.stdout.readline(); there = ['nsenter', '-t', str(far.pid), '-n']; run('ip', 'link', 'set', 'lo', 'up')
    made = [a.ask('create', 'wg-c'), b.ask('create', 'wg-d'), a.ask('key', 'wg-c', '51830'), b.ask('key', 'wg-d', '51831')]; key = [a.ask('read', 'wg-c').split(' ')[2], b.ask('read', 'wg-d').split(' ')[2]]
    made += [a.ask('peer', 'wg-c', f'{key[1]};10.8.0.2/32;127.0.0.1:51831;0'), b.ask('peer', 'wg-d', f'{key[0]};10.8.0.1/32;127.0.0.1:51830;0'), a.ask('address', 'wg-c', '10.8.0.1/24'), a.ask('up', 'wg-c')]
    # An interface keeps sending from where it was made, so the other network has no way to this one except through it.
    moved = [run('ip', 'link', 'set', 'wg-d', 'netns', far.pid), run(*there, 'ip', 'addr', 'add', '10.8.0.2/24', 'dev', 'wg-d'), run(*there, 'ip', 'link', 'set', 'wg-d', 'up')]; far.stdin.write('\n'); far.stdin.flush(); far.stdout.readline(); got = b''
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.settimeout(20); s.sendto(b'hello', ('10.8.0.2', 9))
        try: got = s.recv(99)
        except OSError as e: got = str(e).encode()
    ok(made == ['done'] * 8 and not any(m.returncode for m in moved) and got == b'olleh', 'two interfaces that Codi set up talk to each other', (made, got, [m.stderr for m in moved]))
    one = a.ask('read', 'wg-c').split(' ')[3].split(';'); ok(abs(int(one[4]) - time.time()) < 60 and int(one[5]) > 0 and int(one[6]) > 0, 'and the last handshake and what was sent and received are told', one)
    # From now on the other end is a stranger.
    a.ask('drop', 'wg-c', key[1])
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.settimeout(1)
        try: s.sendto(b'hello', ('10.8.0.2', 9)); s.recv(99); got = 'an answer'
        except OSError: got = ''
    ok(got == '', 'a peer that was removed gets nothing'); far.stdin.close(); far.wait(); a.ask('remove', 'wg-c'); a.end(); b.end()

def kernel(codi, plain):
    ip = lambda *a: run('ip', *a); links = lambda: {l['ifname'] for l in json.loads(ip('-j', 'link').stdout)}; wg = shutil.which(os.environ.get('WG', 'wg')); ask = codi.ask
    key = lambda: b64(os.urandom(31) + b'\x01'); K = [key() for _ in range(4)]
    if ask('create', 'wg-a') != 'done': print('skip  WireGuard in the kernel: not here'); net.bad += bool(os.environ.get('CI')); return
    ok('wg-a' in links() and json.loads(ip('-j', '-d', 'link', 'show', 'wg-a').stdout)[0]['linkinfo']['info_kind'] == 'wireguard', '`ip` sees the interface, of the kind wireguard')
    ok(ask('create', 'wg-a') == "error: can't make the interface `wg-a`: File exists" and ask('exists', 'wg-a') == 'true' and ask('exists', 'wg-b') == 'false', 'a second one of the same name is refused')
    ok(ask('read', 'wg-a') == 'wg-a 0 -', 'a new interface has no key, port or peers', ask('read', 'wg-a'))
    ok([ask('address', 'wg-a', a) for a in ('10.7.0.1/24', 'fd07::1/64')] == ['done'] * 2 and ask('up', 'wg-a') == 'done', 'addresses are added')
    seen = json.loads(ip('-j', 'addr', 'show', 'wg-a').stdout)[0]; have = {(a['local'], a['prefixlen']) for a in seen['addr_info']}
    ok({('10.7.0.1', 24), ('fd07::1', 64)} <= have and 'UP' in seen['flags'], '`ip` sees both addresses, and that it is up', seen)
    ok('dev wg-a' in ip('route', 'get', '10.7.0.9').stdout, 'the network is reached through it')
    ok(ask('key', 'wg-a', '51820') == 'done' and ask('read', 'wg-a').split(' ')[1] == '51820' and len(base64.b64decode(ask('read', 'wg-a').split(' ')[2])) == 32, 'the key and the port are set, and only the public key comes back')
    if wg: private = run(wg, 'show', 'wg-a', 'private-key').stdout.strip(); ok(run(wg, 'show', 'wg-a', 'public-key').stdout.strip() == ask('read', 'wg-a').split(' ')[2] and private not in ask('read', 'wg-a') and private != '(none)', '`wg` shows the same public key')
    else: print('skip  comparing with `wg`: not here')

    ok(ask('peer', 'wg-a', f'{K[0]};10.7.0.2/32,fd07::2/128;192.0.2.7:51820;25') == 'done' and ask('peer', 'wg-a', f'{K[1]};;[2001:db8::7]:443;0') == 'done', 'peers are added')
    ok(sorted(ask('read', 'wg-a').split(' ')[3:]) == sorted([f'{K[0]};10.7.0.2/32,fd07::2/128;192.0.2.7:51820;25;0;0;0', f'{K[1]};;[2001:db8::7]:443;0;0;0;0']), 'peers are read back', ask('read', 'wg-a'))
    if wg:
        rows = {r.split('\t')[0]: r.split('\t')[2:4] + [r.split('\t')[7]] for r in run(wg, 'show', 'wg-a', 'dump').stdout.splitlines()[1:]}
        ok(rows == {K[0]: ['192.0.2.7:51820', '10.7.0.2/32,fd07::2/128', '25'], K[1]: ['[2001:db8::7]:443', '(none)', 'off']}, '`wg` shows the same peers', rows)
        secret = key(); shared = subprocess.run([wg, 'set', 'wg-a', 'peer', K[0], 'preshared-key', '/dev/stdin'], input=secret, text=True); ok(shared.returncode == 0 and 'done' == ask('key', 'wg-a', '51821') and len(ask('read', 'wg-a').split(' ')) == 5, 'a key that is shared with a peer does no harm')
        # `--check-memory` writes over all memory that is given back, so this looks at a program without it. The address sanitizer
        # keeps that memory readable for a while. WireGuard changes a few bits at both ends of a private key, so only the middle is the same.
        other = Side(plain); other.ask('key', 'wg-a', '51822'); private = run(wg, 'show', 'wg-a', 'private-key').stdout.strip(); found = [copies(other.p.pid, base64.b64decode(k)[1:31]) for k in (private, secret)]
        for line in (('key', 'wg-b', '1'), ('read', 'wg-a')): other.ask(*line); found += [copies(other.p.pid, x) for k in (private, secret) for x in (base64.b64decode(k)[1:31], k.encode()[4:40])]
        ok(found == [1, 0] + [1, 0, 0, 0] * 2, 'the private key is in memory once, as the program holds it, and no other copy is left', found); other.end()
    ok(ask('peer', 'wg-a', f'{K[0]};10.7.0.3/32;;0') == 'done' and f'{K[0]};10.7.0.3/32;192.0.2.7:51820' in ask('read', 'wg-a'), 'setting a peer again replaces its addresses')
    ok(ask('peer', 'wg-a', f'{K[1]};10.7.0.3/32;;0') == 'done' and f'{K[0]};;192.0.2.7' in ask('read', 'wg-a'), 'an address belongs to one peer')
    ok(ask('drop', 'wg-a', K[1]) == 'done' and ask('drop', 'wg-a', K[2]) == 'done' and [p.split(';')[0] for p in ask('read', 'wg-a').split(' ')[3:]] == [K[0]], 'peers are removed')

    want = [f'{K[2]};10.7.0.5/32,fd07:0:0:0::5/128;;0', f'{K[3]};10.7.0.6/32;192.0.2.8:9;0']; names = lambda: sorted(p.split(';')[0] + p.split(';')[1] for p in ask('read', 'wg-a').split(' ')[3:])
    ok(ask('only', 'wg-a', *want) == 'true' and names() == sorted([K[2] + '10.7.0.5/32,fd07::5/128', K[3] + '10.7.0.6/32']), '`keep_only` removes others and adds what is missing', names())
    ok(ask('only', 'wg-a', *want) == 'false' and ask('only', 'wg-a', *reversed(want)) == 'false', 'and changes nothing the second time')
    ok(ask('only', 'wg-a', want[1], f'{K[2]};10.7.0.6/32;;0').startswith('error: the address 10.7.0.6/32 is wanted for two') and ask('only', 'wg-a', want[0], want[0]) == 'error: a peer is wanted twice' and len(names()) == 2, 'two owners of one address are refused, and nothing changes')
    ok(ask('only', 'wg-a', f'{K[2]};10.7.0.6/32;;0', f'{K[3]};10.7.0.5/32;;0') == 'true' and names() == sorted([K[2] + '10.7.0.6/32', K[3] + '10.7.0.5/32']), 'two peers can swap their addresses', names())
    ok(ask('only', 'wg-a') == 'true' and names() == [], 'no peers wanted means none')
    many = [f'10.{i // 256}.{i % 256}.0/24' for i in range(1000)]; ok(ask('peer', 'wg-a', f"{K[0]};{','.join(many)};;0") == 'done' and sorted(ask('read', 'wg-a').split(' ')[3].split(';')[1].split(',')) == sorted(many), 'a peer with 1000 networks, which the system tells in several parts')
    ok(ask('peer', 'wg-a', f"{K[0]};{','.join(many)},11.0.0.0/24;;0") == 'error: a peer can have 1000 addresses, not 1001', 'more are refused')
    crowd = [f'{key()};10.9.{i // 256}.{i % 256}/32;;0' for i in range(300)]; ok(ask('only', 'wg-a', *crowd) == 'true' and names() == sorted(p.split(';')[0] + p.split(';')[1] for p in crowd) and ask('only', 'wg-a', *crowd) == 'false', '300 peers')

    before = run('ip', '-j', 'addr').stdout
    for line, why in {'create a/b': 'an interface has a name', 'create ' + 'x' * 16: 'an interface has a name', 'create ..': 'an interface has a name', 'create wg\u00e9': 'an interface has a name', 'address wg-a 10.7.0.1': '`10.7.0.1` needs a length', 'address wg-a 10.7.0.300/24': '`10.7.0.300` is not an address', 'key wg-a 65536': 'a port is a number',
                      'peer wg-a short;10.7.0.2/32;;0': 'a public key of WireGuard is', f'peer wg-a {K[0]};10.7.0.2/24;;0': '`10.7.0.2/24` is one address', f'peer wg-a {K[0]};;192.0.2.7;0': '`192.0.2.7` does not end in a port', f'peer wg-a {K[0]};;2001:db8::7:443;0': '`2001:db8::7:443` needs the form', f'peer wg-a {K[0]};;[192.0.2.7]:443;0': '`[192.0.2.7]:443` needs', f'peer wg-a {K[0]};;192.0.2.7:443;70000': '`keep_alive` is a number',
                      'read wg-b': "can't read the interface `wg-b`: No such device", 'up wg-b': "can't read the interface `wg-b`", 'remove lo': "can't read the interface `lo`: Operation not supported", 'down lo': "can't read the interface `lo`", 'address lo 10.1.1.1/8': "can't read the interface `lo`"}.items():
        got = ask(*line.split(' ')); ok(got.startswith('error: ' + why), 'refuses: ' + line[:44], got)
    ok(run('ip', '-j', 'addr').stdout == before, 'and nothing changed')
    ok(ask('down', 'wg-a') == 'done' and 'UP' not in json.loads(ip('-j', 'link', 'show', 'wg-a').stdout)[0]['flags'] and ask('remove', 'wg-a') == 'done' and links() == {'lo'}, 'the interface is stopped and removed')

if __name__ == '__main__':
    if sys.argv[1:2] == ['kernel']:
        codi = Side(sys.argv[2]); kernel(codi, sys.argv[3]); code, err = codi.end(); talk(sys.argv[2]); ok(code == 0 and 'all released' in err, 'the program ends well and releases all memory', err); print(f'next to the kernel: {net.done} checks, {net.bad} failed'); sys.exit(0)
    AMOUNT = int(sys.argv[1]) if len(sys.argv) > 1 else 3000; SEED = int(sys.argv[2]) if len(sys.argv) > 2 else random.randrange(1 << 32); R = random.Random(SEED)
    with tempfile.TemporaryDirectory() as t:
        t = Path(t); r = run(CODI, 'build', 'tests/wireguard/oracle.codi', '-o', t / 'codi', '--check-memory'); ok(r.returncode == 0, 'builds', r.stderr) or sys.exit(1)
        keeps = {'CODI_CC': 'gcc', 'CODI_CFLAGS': '-fsanitize=address,undefined -fno-sanitize-recover=all -O1'}; r = run(CODI, 'build', 'tests/wireguard/oracle.codi', '-o', t / 'plain', env=keeps)
        if r.returncode: print('skip  searching the memory that was given back: no address sanitizer here'); r = run(CODI, 'build', 'tests/wireguard/oracle.codi', '-o', t / 'plain'); ok(r.returncode == 0, 'builds without counting memory', r.stderr)
        codi = Side(t / 'codi'); wrong = []; refused = 0; say = lambda parts: codi.ask('understand', *[b64(p) if p else '-' for p in parts])
        for _ in range(AMOUNT // 10):
            parts, want = made_up(R); got = say(parts); wrong += [(parts, want, got)] if got != want else []
        ok(not wrong, f'{AMOUNT // 10} made-up interfaces are understood', wrong[:1])
        for _ in range(AMOUNT):
            got = say(damage(R, made_up(R)[0])); refused += got.startswith('error: the system described'); wrong += [got] if got == 'it is gone' or not got else []
            if wrong: break
        ok(not wrong and refused > AMOUNT // 4, f'{AMOUNT} damaged ones do no harm, and {refused} of them are refused', wrong[:1])
        # Outside of a network of its own: nobody but root may change anything.
        if os.getuid():
            before = run('ip', '-j', 'link').stdout; got = [codi.ask('create', 'codi-no'), codi.ask('read', 'codi-no')]; ok(got[0] == "error: can't make the interface `codi-no`: this program is not allowed to change network settings" and got[1].startswith('error: ') and run('ip', '-j', 'link').stdout == before, 'without the right of the system it fails, and nothing changes', got)
        code, err = codi.end(); ok(code == 0 and 'all released' in err, 'the program ends well and releases all memory', err)
        how = apart()
        if how: r = subprocess.run([*how, sys.executable, __file__, 'kernel', t / 'codi', t / 'plain'], capture_output=True, text=True, env={**os.environ, 'CODI': str(CODI)}); print(r.stdout, end=''); ok(r.stdout.rstrip().endswith(' 0 failed'), 'the part next to the kernel', r.stderr[-900:])
        else: print('skip  WireGuard in the kernel: this system gives no network apart'); net.bad += bool(os.environ.get('CI'))
        for i, text in enumerate(re.findall(r'```codi\n(.*?)```', (ROOT / 'docs/WIREGUARD.md').read_text(), re.S)): (t / 'page.codi').write_text(text); r = run(CODI, 'check', t / 'page.codi'); ok(r.returncode == 0 and 'warning' not in r.stderr + r.stdout, f'example {i + 1} of docs/WIREGUARD.md', r.stderr + r.stdout)
        (t / 'web.codi').write_text('use std.wireguard\nfn main() uses io, system.network { wireguard.create("wg0") catch why { print(why) } }\n'); r = run(CODI, 'build', t / 'web.codi', '--target', 'web', '-o', t / 'web.wasm', env={'CODI_CC': 'clang', 'CODI_CFLAGS': ''})
        if 'wasm-ld' in r.stderr or not shutil.which('node'): print('skip  a web page: no linker for the web, or no node, here')
        else: ok(run('node', t / 'web.mjs').stdout == "can't make the interface `wg0`: network settings can only be changed on Linux\n", 'a web page is told that it can do none of this')
    print(f'WireGuard: {net.done} checks, seed {SEED}, {net.bad} failed'); sys.exit(1 if net.bad else 0)
