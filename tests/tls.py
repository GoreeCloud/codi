#!/usr/bin/env python3
"""Encrypted connections, against Go's own implementation (tests/net/peer) and in OpenSSL's. Usage: tests/tls.py [conversations] [seed]"""
import ctypes, os, random, re, shutil, socket, ssl, subprocess, sys, tempfile, threading, time
from pathlib import Path
import net
from net import CODI, ROOT, Service, ok, run, until

NOBODY = 'nobody that this program trusts has signed its certificate'; NAME = 'its certificate is for another name'; NOT_THAT = 'its certificate was signed with one that may not do that'
# What Codi must say about each certificate, by name and by address. None: it is good.
CERTIFICATES = {'good': None, 'direct': None, 'rsa': None, 'no-middle': NOBODY, 'expired': 'its certificate has expired', 'not-yet': 'its certificate is not valid yet', 'other-name': NAME, 'wildcard': NAME, 'only-subject': NAME, 'address-as-name': NAME,
    'stranger': NOBODY, 'self': 'it signed its own certificate', 'signed-by-leaf': NOT_THAT, 'for-clients': 'its certificate is not meant for servers', 'too-deep': NOT_THAT, 'outside-limits': ('its authority may not sign for this name', NAME),
    'forged': 'its certificate is not genuine', 'weak-key': 'a key in its certificates is too weak', 'weak-signature': 'its certificates are signed in a way that is too weak'}

class Peer:
    """A running part of the opponent."""
    def __init__(self, *a):
        self.p = subprocess.Popen([str(x) for x in a], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True); self.port = self.p.stdout.readline().strip(); self.said = []
        threading.Thread(target=lambda: self.said.extend(l.rstrip('\n') for l in self.p.stdout), daemon=True).start()
    def __enter__(self): return self
    def __exit__(self, *_): self.p.kill(); self.p.wait()

def old_certificate(t, certs):
    """One that was signed with SHA-1, which Go no longer does."""
    if shutil.which('openssl'):
        o = lambda *a, **k: run('openssl', *a, **k); (t / 'x').write_text('subjectAltName=DNS:localhost,IP:127.0.0.1\nextendedKeyUsage=serverAuth\n')
        o('req', '-x509', '-newkey', 'rsa:2048', '-nodes', '-keyout', t / 'old.key', '-out', t / 'old.pem', '-subj', '/CN=Old', '-days', '2'); o('req', '-newkey', 'rsa:2048', '-nodes', '-keyout', certs / 'weak-signature.key', '-out', t / 'csr', '-subj', '/CN=x')
        r = o('x509', '-req', '-in', t / 'csr', '-CA', t / 'old.pem', '-CAkey', t / 'old.key', '-CAcreateserial', '-sha1', '-days', '2', '-extfile', t / 'x', '-out', certs / 'weak-signature.pem'); ok(b'sha1' in o('x509', '-in', certs / 'weak-signature.pem', '-noout', '-text').stdout, 'a certificate with SHA-1', r.stderr)

def named(t):
    """The name, what to start a program with so that it finds it, and which certificates are good for it."""
    dots = 'api.test.localhost'; (t / 'hosts').write_text(f'127.0.0.1 localhost {dots}\n'); via = []
    try: socket.getaddrinfo(dots, 1)
    except OSError: via = ['unshare', '-rm', 'sh', '-c', f'mount --bind {t}/hosts /etc/hosts && exec "$@"', 'x']
    if via and (not shutil.which('unshare') or run(*via, 'true').returncode): print('skip  names with dots: none leads to this computer'); return dots, [], {}
    return dots, via, {'dots-wildcard': True, 'dots-capitals': True, 'dots-too-wide': False, 'dots-part': False, 'dots-longer': False, 'good': False}

if __name__ == '__main__':
    COUNT = int(sys.argv[1]) if len(sys.argv) > 1 else 1500; SEED = int(sys.argv[2]) if len(sys.argv) > 2 else random.randrange(1 << 32); R = random.Random(SEED)
    if not shutil.which('go'):
        print('skip  encrypted connections: they are tested against Go, which is not here'); sys.exit(bool(os.environ.get('CI')))
    TSAN = '-fsanitize=thread -O1 -g'; ASAN = '-fsanitize=address,undefined -fno-sanitize-recover=all -O1 -g'; os.environ['ASAN_OPTIONS'] = 'detect_leaks=0'
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as t:
        t = Path(t); certs = t / 'certs'; certs.mkdir(); peer = t / 'peer'; root = certs / 'root.pem'
        r = subprocess.run(['go', 'build', '-o', str(peer), '.'], cwd=ROOT / 'tests/net/peer', capture_output=True, text=True, env={**os.environ, 'GOFLAGS': '-mod=mod', 'GOTOOLCHAIN': 'local'}); ok(r.returncode == 0, 'the opponent builds', r.stderr)
        r = run(peer, 'certs', certs); ok(r.returncode == 0, 'and makes certificates', r.stderr)
        # Our numbers are OpenSSL's.
        text = (ROOT / 'runtime/codi_net.h').read_text(); part = text[text.index('enum { CT_TLS_1_2'):text.index('struct ct_tls { void *ssl')]; (t / 'ours.h').write_text(part)
        if Path('/usr/include/openssl/ssl.h').exists(): r = run('cc', '-I', t, '-o', t / 'numbers', 'tests/net/openssl.c'); ok(r.returncode == 0, "the runtime's numbers are OpenSSL's", r.stderr.decode()[:1500])
        else: print("skip  comparing numbers with OpenSSL's header files: not here")
        old_certificate(t, certs)
        def build(name, src, flags='', *more): r = run(CODI, 'build', f'tests/net/{src}.codi', '-o', t / name, *more, env={'CODI_CC': 'gcc' if flags else 'cc', 'CODI_CFLAGS': flags}); ok(r.returncode == 0, f'builds {src} as {name}', r.stderr.decode()); return t / name
        client = build('client', 'client'); service = build('service', 'service')
        def ask(port, what='hello', trust=root, host='localhost', limit=20000, via=(), **k): return run(*via, client, host, port, what, limit, 'safe', *([trust] if trust else []), **k).stdout.decode('utf-8', 'surrogateescape').rstrip('\n')

        # Certificates.
        for name, want in CERTIFICATES.items():
            if not (certs / f'{name}.pem').exists() or not (certs / f'{name}.key').exists(): print(f'skip  the certificate {name}: it could not be made here'); continue
            with Peer(peer, 'serve', certs, name, 'any') as s:
                for i, host in enumerate(('localhost', '127.0.0.1')):
                    got = ask(s.port, host=host, trust=t / 'old.pem' if name == 'weak-signature' else root); w = want[i] if isinstance(want, tuple) else want
                    ok(got == ('hello' if not w else f"error: can't trust {host}, port {s.port}: {w}"), f'certificate {name}, for {host}', got)
                ok(until(lambda: len(s.said) == 2) and all(x.startswith('no' if want else 'got "hi') for x in s.said), f'a server with the certificate {name} hears ' + ('nothing' if want else 'what is said'), s.said)
        # A name with dots that leads to this computer: many systems know one, and otherwise the client gets a list of its own.
        dots, via, names = named(t)
        for name, good in names.items():
            with Peer(peer, 'serve', certs, name, 'any') as s: got = ask(s.port, host=dots, via=via); ok(got == ('hello' if good else f"error: can't trust {dots}, port {s.port}: {NAME}"), f'certificate {name}, for {dots}', got)
        with Peer(peer, 'serve', certs, 'self', 'any') as s:
            ok(ask(s.port, trust=certs / 'self.pem') == 'hello', 'one that signed itself, when just that is trusted'); ok(ask(s.port, trust=certs / 'direct.pem') != 'hello', 'but not when another is')
        with Peer(peer, 'serve', certs, 'direct', 'any') as s:
            ok(ask(s.port, trust=certs / 'direct.pem') == 'hello', 'the certificate of the server itself is enough'); got = ask(s.port, trust=None); ok(got.endswith(NOBODY), "the system's list does not know it", got)
            ok(ask(s.port, trust=None, env={'SSL_CERT_FILE': str(root)}) == 'hello', "but it does when the authority is on the system's list")
            fake = t / 'fake'; fake.mkdir(); (fake / 'libssl.so.3').write_text('no'); got = ask(s.port, env={'LD_LIBRARY_PATH': str(fake)}); ok(got == 'error: this system has no OpenSSL 3, which encrypted connections need', 'a system without OpenSSL', got)
            fake2 = t / 'fake2'; fake2.mkdir(); (t / 'e.c').write_text('int nothing;\n'); run('cc', '-shared', '-fPIC', t / 'e.c', '-o', fake2 / 'libssl.so.3'); got = ask(s.port, env={'LD_LIBRARY_PATH': str(fake2)}); ok(got == 'error: this system has no OpenSSL 3, which encrypted connections need', 'and one where it is not complete', got)

        # Ways to encrypt.
        for how, cert, good in (('tls10', 'rsa', None), ('tls11', 'rsa', None), ('rsa-exchange', 'rsa', None), ('cbc', 'rsa', None), ('tls12', 'rsa', 'TLS 1.2'), ('tls12', 'good', 'TLS 1.2'), ('tls13', 'good', 'TLS 1.3')):
            with Peer(peer, 'serve', certs, cert, how) as s:
                got = ask(s.port); ok(got == 'hello' if good else got.startswith(f'error: no safe connection to localhost, port {s.port}: '), f'a server with {how}, {cert}', got)
                if good: ok(until(lambda: s.said) and good in s.said[0] and s.said[0].endswith('"localhost"') and ('GCM' in s.said[0] or 'POLY1305' in s.said[0]), f'{how}: agreed on it, and said whom it wants', s.said)
        s = Service(service, more=[certs / 'good.pem', certs / 'good.key']); go = lambda *a: run(peer, *a).stdout.decode().strip()
        for how, good in (('tls10', None), ('tls11', None), ('rsa-exchange', None), ('cbc', None), ('tls12', 'TLS 1.2'), ('tls13', 'TLS 1.3'), ('again12', 'TLS 1.2'), ('again13', 'TLS 1.3')):
            got = go('ask', s.port, certs, how); ok(got.startswith('"hi\\n" <nil> ' + good) and got.endswith('resumed false') if good else got.startswith('refused: '), f'a caller with {how}', got)
        # Those who speak without encryption, or go without a word.
        with s.call() as c:
            got = b''
            try: c.sendall(b'say hi\n' * 50); got = net.everything(c)
            except ConnectionResetError: pass
            ok(b'hi' not in got and until(lambda: any(x.startswith('no safe connection') for x in s.trouble())), 'a caller without encryption gets nothing', got)
        go('ask', s.port, certs, 'cut'); ok(until(lambda: any(x.startswith('the other side is gone without') for x in s.trouble())), 'a caller who is cut off is not one who is done', s.trouble()[-3:])
        with Peer(peer, 'serve', certs, 'good', 'cut') as x: got = ask(x.port); ok(got == 'error: the other side is gone without saying that it was done, so something may be missing', 'a server that is cut off is not one that is done', got)
        l = net.python_server(lambda c: c.sendall(b'220 welcome\r\n')); got = ask(l); ok(got.startswith('error: no safe connection to localhost'), 'a server without encryption', got)
        l = net.python_server(lambda c: time.sleep(5)); got = ask(l, limit=150); ok(got == 'error: this took longer than 150 ms', 'a server that never answers', got); s.end()
        s = Service(service, at_once=2, limit=300, more=[certs / 'good.pem', certs / 'good.key']); slow = [s.call() for _ in range(6)]; got = go('ask', s.port, certs, 'tls13'); ok(got.startswith('"hi\\n"'), 'callers that never start to encrypt are cut off', got); [c.close() for c in slow]; s.end()
        # One changed byte, anywhere on the way: it is noticed, or it did not matter. It never changes what arrives.
        with Peer(peer, 'serve', certs, 'direct', 'tls13') as s:
            noticed = 0; places = list(range(0, 1100, 23)) + [R.randrange(1100) for _ in range(12)]
            for at in places:
                with Peer(peer, 'meddle', s.port, at) as m: got = ask(m.port)
                noticed += got.startswith('error: '); ok(got == 'hello' or got.startswith('error: '), f'byte {at} changed on the way', got)
            ok(noticed > len(places) * .6, 'most changes are noticed', f'{noticed} of {len(places)}')

        # Codi on both sides.
        for name, flags, *more in (('both', '', '--check-memory'), ('both-asan', ASAN), ('both-tsan', TSAN)):
            if flags and run('sh', '-c', f'echo "int main(void) {{ return 0; }}" > {t}/p.c && gcc {flags} {t}/p.c -o {t}/p && {t}/p').returncode: print(f'skip  {name}: not possible here'); continue
            r = run(build(name, 'secure', flags, *more), certs); out = r.stdout.decode(); ok(r.returncode == 0 and out.count('ok ') == 17 and 'FAIL' not in out and (b'all released' in r.stderr if more else not r.stderr), f'{name}: Codi with Codi', out + r.stderr.decode()[-2500:])
        # In a library, inside a program that has an OpenSSL of its own.
        r = run(CODI, 'build', 'tests/net/home.codi', '--library', '-o', t / 'home'); ok(r.returncode == 0, 'builds the library', r.stderr.decode()); lib = ctypes.CDLL(str(t / 'home/libhome.so'))
        class Text(ctypes.Structure): _fields_ = [('data', ctypes.c_char_p), ('len', ctypes.c_int64), ('owner', ctypes.c_void_p)]
        lib.home_safe.argtypes = [Text] * 3 + [ctypes.POINTER(Text)] * 2; answers = []
        def safe(chain, key):
            a = [Path(x).read_bytes() for x in (root, chain, key)]; got, why = Text(), Text(); code = lib.home_safe(*(Text(x, len(x), None) for x in a), ctypes.byref(got), ctypes.byref(why)); x = why if code else got; answers.append((code, x.data[:x.len].decode()))
        jobs = [threading.Thread(target=safe, args=(certs / 'good.pem', certs / 'good.key')) for _ in range(8)]; [j.start() for j in jobs]; [j.join() for j in jobs]; ok(answers == [(0, '100 lines, 790 bytes')] * 8, f'a library in Python, next to {ssl.OPENSSL_VERSION}', answers)
        answers.clear(); safe(certs / 'expired.pem', certs / 'expired.key'); ok(len(answers) == 1 and answers[0][0] == 1 and 'expired' in answers[0][1], 'and it is as strict', answers)
        # Conversations with Go.
        for name, flags, n in (('service', '', COUNT), ('service-asan', ASAN, COUNT // 4), ('service-tsan', TSAN, COUNT // 4)):
            if flags and run(t / 'p').returncode: print(f'skip  {name}: not possible here'); continue
            s = Service(build(name, 'service', flags) if flags else service, more=[certs / 'good.pem', certs / 'good.key']); go('talk', s.port, certs, 50, SEED); time.sleep(.2); files, threads = s.files(), s.threads(); got = go('talk', s.port, certs, n, SEED + 1)
            ok(got == 'wrong: 0', f'{name}: {n} conversations, seed {SEED}', got); ok(until(lambda: s.files() <= files and s.threads() <= threads), f'{name}: connections and threads are given back', f'{files} {threads}, now {s.files()} {s.threads()}')
            if not flags:
                memory = lambda: int(re.search(r'VmRSS:\s+(\d+)', Path(f'/proc/{s.p.pid}/status').read_text())[1]); go('talk', s.port, certs, COUNT, SEED + 2, 'polite'); before = memory(); go('talk', s.port, certs, 2 * COUNT, SEED + 3, 'polite'); ok(memory() - before < 3000, 'memory stays where it is', f'{before} kB, then {memory()} kB')
            code, err = s.end(); ok(code == 0 and not err, f'{name}: ends well', f'{code} {err[-2000:]}')
    print(f'{len(CERTIFICATES)} certificates, {len(places)} changed bytes and {COUNT * 9 // 2} encrypted conversations with Go: {net.done} checks, {net.bad} failed, seed {SEED}')
    sys.exit(net.bad > 0)
