#!/usr/bin/env python3
"""The encryption that a library uses on Android, against Go, OpenSSL and PostgreSQL. Usage: tests/safety.py [times] [seed]

Here it runs on an ordinary Java machine. tests/android.py runs the same checks on Android, with the opponents on this computer."""
import os, random, re, shutil, subprocess, sys, tempfile, threading, time
from pathlib import Path
import net, postgres, tls
from kotlin_here import kotlin_compiler, runtime
from net import CODI, ROOT, ok, run, until
from tls import CERTIFICATES, NOBODY, NAME, Peer

UNSAID = 'the other side is gone without saying that it was done, so something may be missing'

class Program:
    """A running copy of tests/net/Safe.kt. It answers one question after another."""
    def __init__(self, command, env=None):
        self.err = tempfile.TemporaryFile(); self.p = subprocess.Popen([str(x) for x in command], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=self.err, text=True, env={**os.environ, 'JAVA_TOOL_OPTIONS': '', '_JAVA_OPTIONS': '', **(env or {})})
    def say(self, what, *a): self.p.stdin.write(' '.join([what, *(str(x).encode().hex() for x in a)]) + '\n'); self.p.stdin.flush()
    def hear(self):
        for l in self.p.stdout:
            if m := re.fullmatch(r'(ok|no) ?([0-9a-f]*)', l.strip()): return ('' if m[1] == 'ok' else 'error: ') + bytes.fromhex(m[2]).decode()
            print('      it says:', l.rstrip()[:300])
        return f'it is gone: {self.end()[1][-3000:]}'
    def ask(self, *a): self.say(*a); return self.hear()
    def end(self):
        if self.p.stdin.closed: return self.p.returncode, ''
        self.p.stdin.close(); code = self.p.wait(60); self.err.seek(0); return code, '\n'.join(l for l in self.err.read().decode('utf-8', 'replace').splitlines() if not l.startswith('WARNING: linker'))

def certificates(t, peer):
    """Go makes them, and OpenSSL the one that is signed with SHA-1."""
    certs = t / 'certs'; certs.mkdir(); r = run(peer, 'certs', certs); ok(r.returncode == 0, 'the certificates are made', r.stderr); tls.old_certificate(t, certs); return certs

def check(t, start, peer, certs, bring=lambda p: None, server=None, times=300, seed=1, java=False):
    """`start` gives a Program, and `bring` makes a port of this computer reachable for it."""
    R = random.Random(seed); root, old = ((certs / 'root.pem').read_text(), (t / 'old.pem').read_text() if (t / 'old.pem').exists() else ''); read = lambda n: (certs / n).read_text(); p = start(); went = 0
    def ask(port, what='hi', trust=root, host='localhost', limit=20000): bring(port); return p.ask('ask', host, port, what, limit, trust).rstrip('\n')
    for name, want in CERTIFICATES.items():
        if not (certs / f'{name}.pem').exists() or not (certs / f'{name}.key').exists(): print(f'skip  the certificate {name}: it could not be made here'); continue
        with Peer(peer, 'serve', certs, name, 'any') as s:
            for i, host in enumerate(('localhost', '127.0.0.1')):
                got = ask(s.port, host=host, trust=old if name == 'weak-signature' else root); w = want[i] if isinstance(want, tuple) else want
                ok(got == ('hello' if not w else f"error: can't trust {host}, port {s.port}: {w}"), f'certificate {name}, for {host}', got); went += 1
            ok(until(lambda: len(s.said) == 2) and all(x.startswith('no' if want else 'got "hi') for x in s.said), f'a server with the certificate {name} hears ' + ('nothing' if want else 'what is said'), s.said)
    with Peer(peer, 'serve', certs, 'self', 'any') as s:
        ok(ask(s.port, trust=read('self.pem')) == 'hello', 'one that signed itself, when just that is trusted'); ok(ask(s.port, trust=read('direct.pem')) != 'hello', 'but not when another is')
    with Peer(peer, 'serve', certs, 'direct', 'any') as s:
        ok(ask(s.port, trust=read('direct.pem')) == 'hello', 'the certificate of the server itself is enough'); got = ask(s.port, trust=''); ok(got.endswith(NOBODY), "the system's list does not know it", got)
        ok(ask(s.port, trust='nothing') == 'error: there is no certificate in the text to trust', 'a text without a certificate'); half = root[:len(root) // 2]; got = ask(s.port, trust=half); ok(got == "error: the certificates to trust can't be read: they are damaged", 'half a certificate', got)
        got = ask(s.port, trust=root.replace('MII', 'MIJ', 1)); ok(got == "error: the certificates to trust can't be read: they are damaged", 'a damaged one', got)

    # A name with dots. On Android it may not be known, because the name service of this computer has to know it.
    dots, via, names = tls.named(t); q = start(*via) if names else p
    for name, good in names.items():
        with Peer(peer, 'serve', certs, name, 'any') as s:
            bring(s.port); got = q.ask('ask', dots, s.port, 'hi', 20000, root).rstrip('\n')
            if not java and got.startswith(f"error: can't find {dots}"): print(f'skip  names with dots: Android says {got}'); break
            ok(got == ('hello' if good else f"error: can't trust {dots}, port {s.port}: {NAME}"), f'certificate {name}, for {dots}', got)
            if good: ok(until(lambda: s.said) and s.said[0].endswith(f'"{dots}"'), 'the server hears that name', s.said)
    if q is not p: q.end()

    for how, cert, good in (('tls10', 'rsa', None), ('tls11', 'rsa', None), ('rsa-exchange', 'rsa', None), ('cbc', 'rsa', None), ('tls12', 'rsa', 'TLS 1.2'), ('tls12', 'good', 'TLS 1.2'), ('tls13', 'good', 'TLS 1.3')):
        with Peer(peer, 'serve', certs, cert, how) as s:
            got = ask(s.port)
            if how == 'tls13' and got != 'hello' and not java and check.api < 29: print('      this Android has no TLS 1.3'); continue
            ok(got == 'hello' if good else got.startswith(f'error: no safe connection to localhost, port {s.port}: '), f'a server with {how}, {cert}', got)
            if good: ok(until(lambda: s.said) and good in s.said[0] and s.said[0].endswith(('"localhost"', '""') if check.api < 26 else '"localhost"') and ('GCM' in s.said[0] or 'POLY1305' in s.said[0]), f'{how}: agreed on it, and said whom it wants', s.said)
    with Peer(peer, 'serve', certs, 'good', 'cut') as x: got = ask(x.port); ok(got == 'error: ' + UNSAID, 'a server that is cut off is not one that is done', got)
    with Peer(peer, 'serve', certs, 'good', 'any') as x: got = ask(x.port, 'last'); ok(got == 'hello' or mute() and got == 'error: the encryption broke: this version of Android reads nothing any more after `finish`', 'reading goes on after `finish`', got)
    l = net.python_server(lambda c: c.sendall(b'220 welcome\r\n')); got = ask(l); ok(got.startswith('error: no safe connection to localhost'), 'a server without encryption', got)
    l = net.python_server(lambda c: time.sleep(5)); got = ask(l, limit=400); ok(got == 'error: this took longer than 400 ms', 'a server that never answers', got)
    with Peer(peer, 'serve', certs, 'direct', 'any') as s:
        noticed = 0; places = list(range(0, 1100, 23)) + [R.randrange(1100) for _ in range(12)]
        for at in places:
            with Peer(peer, 'meddle', s.port, at) as m: got = ask(m.port)
            noticed += got.startswith('error: '); ok(got == 'hello' or got.startswith('error: '), f'byte {at} changed on the way', got)
        ok(noticed > len(places) * .6, 'most changes are noticed', f'{noticed} of {len(places)}')

    # Codi on both sides, over and over.
    good, key = read('good.pem'), read('good.key'); talk = lambda n, chain=good, k=key: p.ask('talk', n, root, chain, k)
    got = talk(times); ok(got == f'{times} and {times}' or mute() and got == 'error: ' + UNSAID, f'{times} lines to itself', got); got = talk(1, read('expired.pem'), read('expired.key')); ok(got.startswith('error: no safe connection: ') and ('certificate' in got or not java), 'and it is as strict', got)
    got = talk(1, 'nothing'); ok(got == 'error: there is no certificate in the text', 'a listener without a certificate', got); got = talk(1, good, 'nothing'); ok(got.startswith("error: the key of the certificate can't be read"), 'and without a key', got)
    got = talk(1, good, read('direct.key')); ok(got == 'error: the key does not belong to the certificate', 'and with the wrong one', got); got = talk(1, read('rsa.pem'), read('rsa.key')); ok(got == '1 and 1' or mute() and got == 'error: ' + UNSAID, 'an RSA key', got); got = talk(1, read('rsa.pem'), key); ok(got == 'error: the key does not belong to the certificate', 'a key of another kind', got)
    [talk(1) for _ in range(20)]; count = lambda: (int(p.ask('threads')), int(p.ask('files'))); before = count(); [talk(1) for _ in range(40)]; ok(until(lambda: all(a <= b + 3 for a, b in zip(count(), before))), 'connections and threads are given back', f'{before}, then {count()}')
    tidy = lambda: min(int(p.ask('tidy')) for _ in range(5)); before = tidy(); [talk(1) for _ in range(200)]; now = tidy(); ok(now - before < 400000, 'and so is what Java keeps', f'{before} bytes, then {now}')
    if server:
        port, user, word = server; bring(port); got = p.ask('total', port, user, word, root, 60); ok(got == str(60 * 59), 'PostgreSQL, with a password', got)
        got = p.ask('total', port, user, word + 'x', root, 1); ok('password' in got and got.startswith('error: '), 'PostgreSQL, with a wrong password', got); got = p.ask('total', port, user, '', root, 1); ok('password authentication failed' in got, 'and with an empty one', got)
    got = p.ask('secrets', 'grün'); ok(got == ('' if java else 'signatures are not available on Android yet'), 'random values and passwords', got)
    code, err = p.end(); ok(code == 0 and 'WARNING' not in err and 'JNI' not in err, 'the program ends well', f'{code} {err[-3000:]}'); return went, len(places)
check.api = 99
def mute():
    """Android 7 forgets a connection as soon as this side is done, so it can't say goodbye. The other side then hears the truth: it can't know if that was all."""
    return check.api < 26

def large(start, certs):
    """Two programs, and 10 MB in both directions at once."""
    one, two = start(), start(); root, chain, key = ((certs / f).read_text() for f in ('root.pem', 'good.pem', 'good.key')); port = postgres.quiet_port(); one.say('serve', port, 1, chain, key); time.sleep(3)
    got = two.ask('ask', 'localhost', port, 'large', 60000, root); ok(got == '10000000', '10 MB in both directions at once', got); said = one.hear(); ok(said == '100 lines\n' or mute() and said == UNSAID + '\n', 'and the other side is content', said); one.end(); two.end()

def serving(start, peer, certs, reach=lambda port: port, java=False):
    """Codi listens, and Go calls. `reach` gives the port that leads to one of the program. These callers say that they are done before they
    get an answer. Android then ends the other direction too, and so does Java with TLS 1.2, unless the answer was quicker."""
    p = start(); chain, key = ((certs / f'good.{x}').read_text() for x in ('pem', 'key')); hows = (('tls10', None), ('tls11', None), ('rsa-exchange', None), ('cbc', None), ('tls12', 'TLS 1.2'), ('any', 'TLS 1'), ('again12', 'TLS 1.2'), ('cut', None))
    port = postgres.quiet_port(); calls = sum(2 if h.startswith('again') else 1 for h, _ in hows); p.say('serve', port, calls, chain, key); there = reach(port); time.sleep(3)
    for how, good in hows:
        r = subprocess.run([peer, 'ask', str(there), certs, how], capture_output=True, text=True, timeout=60); got = r.stdout.strip()
        if how != 'cut': early = not java or good == 'TLS 1.2'; ok((got.startswith(('"" ', '"say hi\\n" ') if early else '"say hi\\n" ') and '<nil> ' + good in got and got.endswith('resumed false')) if good else got.startswith('refused: '), f'a caller with {how}', got + r.stderr[-500:])
    said = p.hear().splitlines(); ok(len(said) == calls and all(x.startswith('no safe connection: ') for x in said[:4]) and all(re.fullmatch(r'\d+ lines', x) or x == 'the encryption broke: the other side is done, and on this system that ends both directions' for x in said[4:-1]) and said[-1].startswith('the other side is gone without'), 'what the listener heard', said); p.end()

if __name__ == '__main__':
    TIMES = int(sys.argv[1]) if len(sys.argv) > 1 else 300; SEED = int(sys.argv[2]) if len(sys.argv) > 2 else random.randrange(1 << 32); kotlinc = kotlin_compiler()
    if not shutil.which('go') or not kotlinc or not shutil.which('java'): print("skip  the encryption for Android: it needs Go, Java and a Kotlin compiler"); sys.exit(bool(os.environ.get('CI')))
    quiet = {'JAVA_TOOL_OPTIONS': '', '_JAVA_OPTIONS': ''}
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as t:
        t = Path(t); t.chmod(0o755); peer = t / 'peer'; r = subprocess.run(['go', 'build', '-o', str(peer), '.'], cwd=ROOT / 'tests/net/peer', capture_output=True, text=True, env={**os.environ, 'GOFLAGS': '-mod=mod', 'GOTOOLCHAIN': 'local'}); ok(r.returncode == 0, 'the opponent builds', r.stderr)
        certs = certificates(t, peer); o = t / 'o'; r = run(CODI, 'build', 'tests/net/safe.codi', '--library', '--kotlin', 'com.example.safe', '--check-memory', '-o', o, env={'CODI_CFLAGS': '-DCT_JAVA_TLS'}); ok(r.returncode == 0, 'the library builds', r.stderr)
        r = run(*kotlinc, '-no-reflect', '-Werror', '-Xexplicit-api=strict', '-jvm-target', '1.8', '-d', t / 'strict.jar', o / 'Safe.kt', env=quiet); ok(r.returncode == 0, 'its Kotlin file compiles without warnings', r.stderr)
        r = run(*kotlinc, '-include-runtime' if len(kotlinc) == 1 else '-no-reflect', '-d', t / 'use.jar', o / 'Safe.kt', 'tests/net/Safe.kt', env=quiet); ok(r.returncode == 0, 'and so does the program', r.stderr)
        # Java refuses old and weak things by itself. Here it has to leave that to Codi's own checks.
        (t / 'lenient').write_text('jdk.tls.disabledAlgorithms=\njdk.certpath.disabledAlgorithms=\njdk.tls.legacyAlgorithms=\n')
        java = lambda *more, via=(): Program([*via, 'java', '-Xcheck:jni', f'-Djava.security.properties={t}/lenient', *more, f'-Djava.library.path={o}', '-cp', os.pathsep.join([str(t / 'use.jar'), *runtime(kotlinc)]), 'SafeKt'])
        bins = postgres.programs(); server = postgres.Postgres(bins, t / 'pg', certs) if bins else print('skip  PostgreSQL: not here')
        try: went, places = check(t, lambda *via: java(via=via), peer, certs, server=(server.port, 'app', postgres.WORD) if server else None, times=TIMES, seed=SEED, java=True)
        finally:
            if server: server.stop()
        serving(java, peer, certs, java=True); large(java, certs)
        # The system's own list decides when nothing else is given.
        r = run('keytool', '-importcert', '-noprompt', '-file', certs / 'root.pem', '-keystore', t / 'list', '-storepass', 'nothing', '-alias', 'root', env=quiet); ok(r.returncode == 0, 'a list for the system', r.stdout + r.stderr); p = java(f'-Djavax.net.ssl.trustStore={t}/list', '-Djavax.net.ssl.trustStorePassword=nothing')
        with Peer(peer, 'serve', certs, 'direct', 'any') as s: got = p.ask('ask', 'localhost', s.port, 'hi', 20000, ''); ok(got == 'hello\n', "an authority on the system's list is enough", got)
        with Peer(peer, 'serve', certs, 'other-name', 'any') as s: got = p.ask('ask', 'localhost', s.port, 'hi', 20000, ''); ok(got.endswith(NAME), 'but the name still has to be right', got)
        p.end()
    print(f"Android's way to encrypt, on Java: {went} certificates, {places} changed bytes and PostgreSQL: {net.done} checks, {net.bad} failed, seed {SEED}"); sys.exit(net.bad > 0)
