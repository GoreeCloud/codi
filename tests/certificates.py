#!/usr/bin/env python3
"""Certificates by name, and exchanged while a server runs. Usage: tests/certificates.py [callers] [seed]"""
import hashlib, os, random, re, shutil, socket, ssl, subprocess, sys, tempfile, threading, time
from pathlib import Path
import net
from net import CODI, ok, run, until

class Site(net.Service):
    def __init__(self, program, *a):
        self.said = []; self.p = subprocess.Popen([str(x) for x in (program, *a)], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True); first = self.p.stdout.readline().split(); self.port = int(first[1]) if len(first) == 2 else 0
        if not self.port: self.why = self.p.stderr.read()
        self.reader = threading.Thread(target=lambda: self.said.extend(l.rstrip('\n') for l in self.p.stdout), daemon=True); self.reader.start()
def make(folder, name, *names, days=30):
    """A certificate that signs itself. Which one arrives is all that counts here."""
    r = run('openssl', 'req', '-x509', '-newkey', 'ec', '-pkeyopt', 'ec_paramgen_curve:prime256v1', '-nodes', '-days', days, '-subj', f'/CN={name}', '-addext', 'subjectAltName=' + ','.join(f'DNS:{n}' for n in names), '-keyout', folder / f'{name}.key', '-out', folder / f'{name}.pem'); ok(r.returncode == 0, 'a certificate is made', r.stderr); return mark(folder / f'{name}.pem')
def mark(pem): return hashlib.sha256(ssl.PEM_cert_to_DER_cert(pem.read_text())).hexdigest()[:12]
def context(version=None):
    c = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT); c.check_hostname = False; c.verify_mode = ssl.CERT_NONE
    if version: c.minimum_version = c.maximum_version = version
    return c
def call(port, name, line='x', c=None):
    """Which certificate comes for a name, and what the server says."""
    try:
        with socket.create_connection(('127.0.0.1', port), 20) as s, (c or context()).wrap_socket(s, server_hostname=name) as t: t.sendall(line.encode() + b'\n'); return hashlib.sha256(t.getpeercert(True)).hexdigest()[:12], t.recv(1000).decode().strip()
    except ssl.SSLError as e: return 'refused', e.reason
    except OSError as e: return 'broken', str(e)

if __name__ == '__main__':
    CALLERS = int(sys.argv[1]) if len(sys.argv) > 1 else 600; SEED = int(sys.argv[2]) if len(sys.argv) > 2 else random.randrange(1 << 32); R = random.Random(SEED)
    if not shutil.which('openssl'): print('skip  certificates by name: openssl is not here'); sys.exit(bool(os.environ.get('CI')))
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as t:
        t = Path(t)
        def build(out, *more, **env): r = run(CODI, 'build', 'tests/net/names.codi', '-o', t / out, *more, env=env); ok(r.returncode == 0, 'builds', r.stderr.decode()); return t / out
        def folder(name, **names):
            f = t / name; f.mkdir(); out = {}
            for k, v in names.items(): out[k] = make(f, k, *v); k == 'others' or (f / f'{k}.names').write_text(' '.join(v))
            return f, out
        program = build('names'); sites = dict(others=['others.test'], a=['a.test', 'www.a.test'], b=['b.test'], stars=['*.a.test', '*.deep.b.test'], long=['x' * 63 + '.' + 'y' * 63 + '.test'])
        one, m = folder('one', **sites); two, n = folder('two', **sites)
        table = [('a.test', 'a'), ('A.Test', 'a'), ('www.a.test', 'a'), ('other.a.test', 'stars'), ('b.test', 'b'), ('x.deep.b.test', 'stars'), (sites['long'][0], 'long'), ('x.y.a.test', None), ('deep.b.test', None), ('www.b.test', None), ('c.test', None), ('test', None), ('aa.test', None), ('a.test.evil', None), (None, None)]
        for others in ('yes', 'no'):
            s = Site(program, others, one); ok(s.port, 'starts', getattr(s, 'why', ''))
            for v in (None, ssl.TLSVersion.TLSv1_2, ssl.TLSVersion.TLSv1_3):
                for name, want in table:
                    got = call(s.port, name, c=context(v)); right = m[want] if want else m['others'] if others == 'yes' else 'refused'; ok(got[0] == right and (right == 'refused' or got[1] == 'hello x') and (right != 'refused' or 'UNRECOGNIZED_NAME' in got[1]), f'{name} gets {want}', (got, right))
                    if right != 'refused': got = call(s.port, name, 'asked', context(v)); ok(got[1] == f'asked for <{(name or "").lower()}>', f'the server hears that {name} was asked for', got)
            ok(call(s.port, 'b.test')[0] == m['b'], 'whoever was turned away changes nothing')
            # Names that are none. OpenSSL lets them pass, so the server has to.
            for odd in (b'a.test b.test', b' a.test ', b'*.a.test', b'a.test.', b'a..test', b'.a.test', b'a_b.a.test', b'\xff.a.test', b'x' * 254):
                hello = subprocess.run(['openssl', 's_client', '-connect', f'127.0.0.1:{s.port}', '-servername', odd, '-showcerts'], input=b'', capture_output=True, timeout=20).stdout; got = hashlib.sha256(ssl.PEM_cert_to_DER_cert('-----BEGIN' + hello.decode('latin-1').split('-----BEGIN')[1].split('-----END')[0] + '-----END CERTIFICATE-----\n')).hexdigest()[:12] if b'-----BEGIN' in hello else 'refused'; ok(got == (m['others'] if others == 'yes' else 'refused'), f'{odd[:20]} is no name', got)
                if others == 'yes': heard = subprocess.run(['openssl', 's_client', '-quiet', '-connect', f'127.0.0.1:{s.port}', '-servername', odd], input=b'asked\n', capture_output=True, timeout=20).stdout; want = b'a.test.' if odd == b'a.test.' else b'a..test' if odd == b'a..test' else b'.a.test' if odd == b'.a.test' else b'?'; ok(heard == b'asked for <' + want + b'>\n', f'and the server hears {want} for {odd[:20]}', heard)
            # Exchanged. A conversation that is open keeps the old one.
            with socket.create_connection(('127.0.0.1', s.port), 20) as c, context().wrap_socket(c, server_hostname='a.test') as open_one:
                got = call(s.port, 'a.test', f'exchange {two}'); ok(got == (m['a'], 'done'), 'the certificates are exchanged', got); ok([call(s.port, x)[0] for x in ('a.test', 'b.test', 'z.a.test')] == [n['a'], n['b'], n['stars']], 'from the next call on, all of them are new'); open_one.sendall(b'still here\n'); ok(open_one.recv(100) == b'hello still here\n', 'whoever is connected stays so')
            # Whatever is wrong with new ones, the listener goes on.
            def spoiled(what, change, word):
                f = t / f'{others}-{what.replace(" ", "-")}'; shutil.copytree(one, f); change(f); got = call(s.port, 'a.test', f'exchange {f}'); ok(got[0] == n['a'] and word in got[1], f'refused: {what}', got); ok(call(s.port, 'a.test') == (n['a'], 'hello x') and call(s.port, 'z.a.test')[0] == n['stars'], f'and nothing has changed: {what}')
            for what, change, word in [('half a certificate', lambda f: (f / 'a.pem').write_text((f / 'a.pem').read_text()[:300]), "a.test: the certificate can't be used"), ('no certificate', lambda f: (f / 'b.pem').write_text(''), 'b.test: there is no certificate'), ('a key of another one', lambda f: shutil.copy(f / 'b.key', f / 'a.key'), 'a.test: the key does not belong'), ('a damaged key', lambda f: (f / 'a.key').write_text('x'), "a.test: the key of the certificate can't be read"),
                ('a name that it does not have', lambda f: (f / 'a.names').write_text('a.test c.test'), 'a.test: the certificate is not for c.test'), ('a star that it does not have', lambda f: (f / 'a.names').write_text('*.b.test'), '*.b.test: the certificate is not for *.b.test'), ('a name twice', lambda f: (f / 'b.names').write_text('a.test'), 'two certificates for a.test'), ('large letters', lambda f: (f / 'a.names').write_text('A.test'), "`A.test` can't be the name"), ('a star inside', lambda f: (f / 'a.names').write_text('a.*.test'), "can't be the name"), ('only a star', lambda f: (f / 'a.names').write_text('*'), "can't be the name"), ('an empty name', lambda f: (f / 'a.names').write_text('a.test  b'), "can't be the name")]: spoiled(what, change, word)
            code, err = s.end(); ok(code == 0 and not err, 'ends well', (code, err))
        # OpenSSL's own memory is not counted by Codi, so this looks at the whole program. It takes what it needs during the
        # first few hundred, and has to stay there.
        s = Site(program, 'yes', one); size = lambda: int(re.search(r'VmRSS:\s*(\d+)', Path(f'/proc/{s.p.pid}/status').read_text())[1]) // 1024
        def swaps_of(n): return all(call(s.port, 'a.test', f'exchange {(two, one)[i % 2]}')[1] == 'done' for i in range(n))
        good = swaps_of(400); before = size(); good = swaps_of(400) and good; ok(good and size() - before < 4, '400 exchanges leave nothing behind', f'{before} MB, then {size()} MB'); s.end()
        # Exchanged all the time while many call. Each has to get one that is whole, old or new, for the name it asked for.
        os.environ['ASAN_OPTIONS'] = 'detect_leaks=0'  # What OpenSSL sets up once for the whole program stays, as in tests/tls.py.
        kinds = [('--check-memory', '')] + [(k, f) for k, f in (('address', '-fsanitize=address,undefined -fno-sanitize-recover=all -O1 -g'), ('thread', '-fsanitize=thread -O1 -g'))]
        for kind, flags in kinds:
            if flags:
                (t / 'p.c').write_text('int main(void) { return 0; }\n')
                if run('gcc', *flags.split(), t / 'p.c', '-o', t / 'p').returncode or any(run(t / 'p').returncode for _ in range(5)): print(f'skip  the {kind} sanitizer: not here'); continue
            p = build(f'names-{kind.strip("-")}', *([] if flags else [kind]), **({'CODI_CC': 'gcc', 'CODI_CFLAGS': flags} if flags else {})); s = Site(p, 'no', one); wrong = []; swaps = [0]; busy = [0]; going = [True]
            def swap():
                while going[0]:
                    got = call(s.port, 'b.test', f'exchange {(one, two)[swaps[0] % 2]}')
                    if got[1] == 'done': swaps[0] += 1
                    elif 'exchanged already' in got[1]: busy[0] += 1
                    else: wrong.append(got)
            def ask(k):
                r = random.Random(f'{SEED} {k}')
                for _ in range(CALLERS // 12):
                    name, want = r.choice(table); got = call(s.port, name); good = (m[want], n[want]) if want else ('refused',)
                    if got[0] not in good or (want and got[1] != 'hello x'): wrong.append((name, got))
            jobs = [threading.Thread(target=ask, args=(k,)) for k in range(12)]; swappers = [threading.Thread(target=swap) for _ in range(2)]; [j.start() for j in jobs + swappers]; [j.join() for j in jobs]; going[0] = False; [j.join() for j in swappers]
            ok(not wrong and swaps[0] > 3, f'{CALLERS} calls during {swaps[0]} exchanges, under {kind}', (wrong[:4], swaps, busy)); code, err = s.end(wait=60); ok(code == 0 and ('all released' in err if not flags else not err), f'and nothing is lost, under {kind}', (code, err[:1500]))
    print(f'certificates by name: {net.done} checks, {net.bad} failed, seed {SEED}'); sys.exit(net.bad > 0)
