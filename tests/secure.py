#!/usr/bin/env python3
"""std.random, std.passwords, std.signatures, std.tokens, std.sealing and std.outdated against Go, Argon2, OpenSSL and Wycheproof's collection. Usage: tests/secure.py [amount] [seed]"""
import base64, ctypes, json, os, random, re, shutil, subprocess, sys, tempfile, time
from pathlib import Path
import net
from net import CODI, ROOT, ok, run

hexed = lambda b: (b if isinstance(b, bytes) else b.encode()).hex() or '-'; plain = lambda h: b'' if h == '-' else bytes.fromhex(h)
CLOSED = "error: this can't be opened: it was changed, or sealed with another key or for something else"; written = lambda key: base64.urlsafe_b64encode(key).decode().rstrip('=')
class Side:
    """A program that answers one line after another."""
    def __init__(self, *command, **env): self.p = subprocess.Popen([str(c) for c in command], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env={**os.environ, **env})
    def ask(self, *a):
        try: self.p.stdin.write(' '.join(map(str, a)) + '\n'); self.p.stdin.flush(); return self.p.stdout.readline().rstrip('\n')
        except BrokenPipeError: return 'it is gone'
    def end(self): out, err = self.p.communicate(timeout=60); return self.p.returncode, err

if __name__ == '__main__':
    AMOUNT = int(sys.argv[1]) if len(sys.argv) > 1 else 100; SEED = int(sys.argv[2]) if len(sys.argv) > 2 else random.randrange(1 << 32); R = random.Random(SEED); PASSWORD = b'password'
    with tempfile.TemporaryDirectory() as t:
        t = Path(t); r = run(CODI, 'build', 'tests/secure/oracle.codi', '-o', t / 'codi', '--check-memory'); ok(r.returncode == 0, 'builds', r.stderr) or sys.exit(1); codi = Side(t / 'codi')

        # Signatures that programs have got wrong before.
        same, count = [], 0
        for line in (ROOT / 'tests/secure/vectors.txt').read_text().splitlines():
            w = line.split(' ')
            if w[0] == 'K': kind, form, *key = w[1:]
            elif w[0] == 'T':
                got = codi.ask('check', form, w[3], w[4], kind, *key); count += 1
                if got != {'v': 'true', 'i': 'false'}.get(w[2], got) or got not in ('true', 'false'): same.append((kind, form, w[1], w[2], got))
        ok(not same and count > 1200, f"{count} signatures from Wycheproof's collection", same[:5])

        # Sealed data that programs have got wrong before.
        same, count = [], 0
        for line in (ROOT / 'tests/secure/vectors.txt').read_text().splitlines():
            w = line.split(' ')
            if w[0] == 'S': got = codi.ask('open', written(plain(w[3])), '01' + plain(w[4]).hex() + plain(w[7]).hex(), w[5]); count += 1; same += [(w[1], w[2], got)] if got != {'v': w[6], 'i': CLOSED}[w[2]] else []
        ok(not same and count == 66, f"{count} sealed texts from Wycheproof's collection", same[:5])

        # AES-128-CBC that programs have got wrong before, and SHA-1 from its standard, FIPS 180.
        NO = "error: this can't be opened"; same, count = [], 0
        for line in (ROOT / 'tests/secure/vectors.txt').read_text().splitlines():
            w = line.split(' ')
            if w[0] == 'C': got = codi.ask('old-open', *w[3:5], w[6]); count += 1; same += [(w[1], w[2], got)] if got != {'v': w[5], 'i': NO}[w[2]] or w[2] == 'v' and codi.ask('old-lock', *w[3:6]) != w[6] else []
        ok(not same and count == 72, f"{count} texts of AES-128-CBC from Wycheproof's collection", same[:5] or count)
        for text, want in ((b'abc', 'a9993e364706816aba3e25717850c26c9cd0d89d'), (b'', 'da39a3ee5e6b4b0d3255bfef95601890afd80709'), (b'abcdbcdecdefdefgefghfghighijhijkijkljklmklmnlmnomnopnopq', '84983e441c3bd26ebaae4aa1f95129e5e54670f1'), (b'a' * 1000000, '34aa973cd4c4daa4f61eeb2bdbad27316534016f')): got = codi.ask('sha1', hexed(text)); ok(got == want, f'SHA-1 of {len(text)} bytes', got)
        for n in (0, 1, 15, 17, 24, 32): what = hexed(bytes(n)); got = codi.ask('old-lock', what, '00' * 16, '-'), codi.ask('old-open', what, '00' * 16, '00' * 16), codi.ask('old-lock', '00' * 16, what, '-'), codi.ask('old-open', '00' * 16, what, '00' * 16); ok(got == (f'error: the key of AES-128-CBC has 16 bytes, and this one has {n}',) * 2 + (f'error: the start of AES-128-CBC has 16 bytes, and this one has {n}',) * 2, f'a key or a start of {n} bytes', got)

        if not shutil.which('go'): print('skip  signatures next to Go: not here'); net.bad += bool(os.environ.get('CI'))
        else:
            r = subprocess.run(['go', 'build', '-o', str(t / 'peer'), '.'], cwd=ROOT / 'tests/secure/peer', capture_output=True, text=True, env={**os.environ, 'GOFLAGS': '-mod=mod', 'GOTOOLCHAIN': 'local'}); ok(r.returncode == 0, 'the opponent builds', r.stderr); go = Side(t / 'peer')
            w = go.ask('keys').split(' '); kinds = ('es256', 'rs256', 'ed25519'); private, public = dict(zip(kinds, w[0:6:2])), dict(zip(kinds, w[1:6:2])); numbers = dict(zip(kinds, (x.split(':') for x in w[8:]))); mine = {}
            for k in kinds:
                got = codi.ask('new', k, '-').split(' '); ok(len(got) == 2 and go.ask('check', got[0], '-', got[1]) == 'true', f'{k}: Go takes a new key and what it signs', got)
                got = codi.ask('sign', private[k], hexed('hi')).split(' '); ok(got[0] == public[k] and go.ask('check', got[0], hexed('hi'), got[1]) == 'true', f"{k}: Codi signs with Go's key", got); ok(codi.ask('read', public[k]) == public[k], f'{k}: a public key comes back as it was')
                if k != 'ed25519': old = w[6 + (k == 'rs256')]; ok(codi.ask('sign', old, '-').split(' ')[0] == public[k], f'{k}: the older form of a private key')
            wrong = []
            for i in range(AMOUNT * 5):
                k = R.choice(kinds); data = R.randbytes(R.choice([0, 1, 32, 1000, 70000])); form = R.choice(['raw', 'der']) if k == 'es256' else 'raw'; s = bytearray(plain(go.ask('sign', k, hexed(data), form))); a = codi.ask('check', form, hexed(data), hexed(bytes(s)), k, *numbers[k])
                bad = bytearray(s); how = R.randrange(4)
                if how == 0: bad[R.randrange(len(bad))] ^= 1 << R.randrange(8)
                elif how == 1: bad = bad[:R.randrange(len(bad))]
                elif how == 2: bad += R.randbytes(R.choice([1, 40]))
                else: bad = bytearray(R.randbytes(len(bad)))
                b = codi.ask('check', form, hexed(data), hexed(bytes(bad)), k, *numbers[k]); c = codi.ask('check', form, hexed(data + b'x'), hexed(bytes(s)), k, *numbers[k])
                if (a, b, c) != ('true', 'false', 'false'): wrong.append((k, form, how, a, b, c))
                m = codi.ask('sign', private[k], hexed(data)).split(' ')
                if go.ask('check', m[0], hexed(data), m[-1]) != 'true': wrong.append((k, 'mine', m))
            ok(not wrong, f'{AMOUNT * 5} random signatures in both directions, and as many that were changed', wrong[:3])
            # Keys that are damaged are refused, or are other keys. They never crash anything.
            for i in range(AMOUNT * 3):
                k = R.choice(kinds); which = R.choice([private, public]); d = bytearray(plain(which[k])); [d.__setitem__(R.randrange(len(d)), R.randrange(256)) for _ in range(R.choice([1, 3, 30]))]; got = codi.ask('sign' if which is private else 'read', hexed(bytes(d)), *(['-'] if which is private else [])); ok(got.startswith('error: ') or re.fullmatch('[0-9a-f]+( [0-9a-f]+)?', got), 'a damaged key', got)

            # Sealed data in both directions, and changed in every way.
            wrong = []
            for i in range(AMOUNT * 5):
                key = R.randbytes(32); data, about = R.randbytes(R.choice([0, 1, 15, 16, 17, 1000, 70000])), R.randbytes(R.choice([0, 1, 16, 300])); s, m = plain(go.ask('lock', key.hex(), hexed(data), hexed(about))), codi.ask('seal', written(key), hexed(data), hexed(about))
                a = (codi.ask('open', written(key), hexed(s), hexed(about)), go.ask('unlock', key.hex(), m, hexed(about)), len(plain(m)) - len(data)); bad, other = bytearray(s), about; how = R.randrange(5)
                if how == 0: bad[R.randrange(1, len(bad))] ^= 1 << R.randrange(8)
                elif how == 1: bad = bad[:R.randrange(29, len(bad))] if len(bad) > 29 else bad + b'x'
                elif how == 2: bad += R.randbytes(R.choice([1, 40]))
                elif how == 3: other = about + b'x'
                else: key = R.randbytes(32)
                b = codi.ask('open', written(key), hexed(bytes(bad)), hexed(other))
                if a != (hexed(data), hexed(data), 29) or b != CLOSED: wrong.append((how, len(data), [str(x)[:60] for x in a], b[:90]))
            ok(not wrong, f'{AMOUNT * 5} sealed texts in both directions, and as many that were changed', wrong[:3])

            # Outdated methods in both directions. Data that was changed can still open, so both have to come to the same.
            wrong = []
            for i in range(AMOUNT * 5):
                key, start = R.randbytes(16).hex(), R.randbytes(16).hex(); data = R.randbytes(R.choice([0, 1, 15, 16, 17, 31, 32, 1000, 70000])); s = go.ask('old-lock', key, start, hexed(data)); a = codi.ask('old-lock', key, start, hexed(data)), codi.ask('old-open', key, start, s)
                bad = bytearray(plain(s)); how = R.randrange(4)
                if how == 0: bad[R.randrange(len(bad))] ^= 1 << R.randrange(8)
                elif how == 1: bad = bad[:16 * R.randrange(1, len(bad) // 16 + 1)]
                elif how == 2: bad = bytearray(R.randbytes(16 * R.choice([1, 2, 5])))
                else: key = R.randbytes(16).hex()
                b = codi.ask('old-open', key, start, hexed(bytes(bad))), go.ask('old-open', key, start, hexed(bytes(bad))).replace('no', NO); c = codi.ask('old-open', key, start, hexed(bytes(bad)[:len(bad) - R.randrange(1, 16)]))
                if a != (s, hexed(data)) or b[0] != b[1] or c != NO or codi.ask('sha1', hexed(data)) != go.ask('sha1', hexed(data)): wrong.append((how, len(data), [x[:60] for x in a + b], c[:60]))
            ok(not wrong, f'{AMOUNT * 5} texts of AES-128-CBC and SHA-1 in both directions, and as many that were changed', wrong[:3])

            # Tokens that Go makes, and that Codi makes.
            keys = hexed(go.ask('list')); good = {'iss': 'https://id.example', 'aud': 'notes', 'sub': 'grün', 'exp': 1000600, 'iat': 999999, 'realm': {'roles': ['a']}, 'roles': ['family', 'admin']}
            for k in kinds:
                tok = go.ask('token', k, k, hexed(json.dumps(good, ensure_ascii=False))); got = codi.ask('token', keys, hexed(tok)); ok(got == 'grün family,admin', f'{k}: a token from Go', got)
                h, c, s = tok.split('.'); c2 = base64.urlsafe_b64encode(json.dumps({**good, 'sub': 'root'}).encode()).decode().rstrip('='); got = codi.ask('token', keys, hexed(f'{h}.{c2}.{s}')); ok(got == 'error: the signature of this token is wrong', f'{k}: the same with other claims', got)
                for other in kinds:
                    if other != k: got = codi.ask('token', keys, hexed(go.ask('token', k, other, hexed(json.dumps(good))))); ok(got == 'error: this token is signed with a key that is not known here', f'{k} in the name of {other}', got)
                for i in range(AMOUNT):
                    b = list(tok); at = R.randrange(len(b)); b[at] = R.choice([x for x in 'ABCabc019-_.=+/ é"' if x != b[at]]); got = codi.ask('token', keys, hexed(''.join(b))); ok(got.startswith('error: '), 'a token with another letter', got)
            for other in ('enc', 'oaep'): got = codi.ask('token', keys, hexed(go.ask('token', 'rs256', other, hexed(json.dumps(good))))); ok(got == 'error: this token is signed with a key that is not known here', 'a key that is not for signing', got)
            r = run(CODI, 'build', 'tests/secure/maker.codi', '-o', t / 'maker'); ok(r.returncode == 0, 'the program that makes tokens builds', r.stderr)
            for k in kinds:
                r = run(t / 'maker', input=plain(private[k])); tok = r.stdout.decode().strip(); got = go.ask('open', public[k], tok).split('\t'); ok(json.loads(got[0]) == {'alg': {'es256': 'ES256', 'rs256': 'RS256', 'ed25519': 'EdDSA'}[k], 'typ': 'JWT', 'kid': 'k1'} and json.loads(got[1]) == {'iss': 'me', 'n': 5, 'name': 'grün "x"'}, f'{k}: Go opens a token from Codi', f'{got} {r.stderr}')
            ok(go.end()[0] == 0, 'the opponent ends well')

        # Passwords, next to the Argon2 of the system.
        for h in ('$argon2id$v=19$m=262144,t=2,p=1$c29tZXNhbHQ$eP4eyR+zqlZX1y5xCFTkw9m5GYx0L5YWwvCFvtlbLow', '$argon2id$v=19$m=256,t=2,p=2$c29tZXNhbHQ$bQk8UB/VmZZF4Oo79iDXuL5/0ttZwg2f/5U52iv1cDc', '$argon2id$v=19$m=65536,t=4,p=1$c29tZXNhbHQ$kCXUjmjvc5XMqQedpMTsOv+zyJEf5PhtGiUghW9jFyw'):
            ok(codi.ask('password', hexed(PASSWORD), hexed(h)) == 'true' and codi.ask('password', hexed('Password'), hexed(h)) == 'false', "a password from Argon2's own tests")
        try: lib = ctypes.CDLL('libargon2.so.1')
        except OSError: lib = None; print('skip  passwords next to the Argon2 of the system: not here')
        if lib:
            z, u = ctypes.c_size_t, ctypes.c_uint32; lib.argon2id_hash_encoded.argtypes = [u, u, u, ctypes.c_char_p, z, ctypes.c_char_p, z, z, ctypes.c_char_p, z]; lib.argon2id_verify.argtypes = [ctypes.c_char_p, ctypes.c_char_p, z]
            for i in range(AMOUNT):
                w = R.randbytes(R.choice([1, 8, 30, 500])); salt = R.randbytes(R.choice([8, 16, 30])); out = ctypes.create_string_buffer(400); lanes = R.choice([1, 1, 2, 4]); code = lib.argon2id_hash_encoded(R.choice([1, 2, 5]), R.choice([64, 1000, 7168]), lanes, w, len(w), salt, len(salt), R.choice([16, 32, 64]), out, 400)
                ok(code == 0 and codi.ask('password', hexed(w), hexed(out.value)) == 'true' and codi.ask('password', hexed(w + b'x'), hexed(out.value)) == 'false', 'a hash from another program', out.value)
            seen = set()
            for i in range(10): w = R.randbytes(R.choice([1, 20, 4096])); h = codi.ask('hash', hexed(w)); seen.add(h); ok(lib.argon2id_verify(h.encode(), w, len(w)) == 0, 'another program takes a hash from Codi', h)
            h = [codi.ask('hash', hexed('same')) for _ in range(2)]; ok(h[0] != h[1], 'the same password has another hash each time')
        for i in range(AMOUNT * 5):
            d = bytearray(b'$argon2id$v=19$m=256,t=2,p=1$c29tZXNhbHQ$nf65EOgLrQMR/uIPnA4rEsF5h7TKyQwu9U1bMCHGi/4'); d[R.randrange(len(d))] = R.choice(b'$=,0123456789abcXYZ/+\0 -') ; got = codi.ask('password', hexed(PASSWORD), hexed(bytes(d))); ok(got == 'false' or got.startswith('error: ') or bytes(d).endswith(b'$nf65EOgLrQMR/uIPnA4rEsF5h7TKyQwu9U1bMCHGi/4') and bytes(d).startswith(b'$argon2id$v=19$m=256,t=2,p=1$c29tZXNhbHQ') , 'a damaged hash', f'{bytes(d)} {got}')

        k = written(R.randbytes(32)); big = R.randbytes(3000000); ok(codi.ask('open', k, codi.ask('seal', k, hexed(big), '-'), '-') == hexed(big), 'three million sealed bytes'); once = {plain(codi.ask('seal', k, '-', '-'))[1:13] for _ in range(1000)}; ok(len(once) == 1000, 'the random bytes are never the same'); ok(codi.ask('many', k, 2000) == '2000', '2,000 tasks seal with one key')
        for i in range(AMOUNT * 5):
            b = list(k); at = R.randrange(43); b[at] = R.choice('=+/ .~@[`{:,^') if at < 42 or R.random() < .5 else R.choice('BCDFGHJKLN'); got = codi.ask('seal', ''.join(b), '-', '-') if ' ' not in b else CLOSED
            if ' ' not in b: ok(got == 'error: this is not a key that `sealing.new_key` made', 'a damaged key', (''.join(b), got))

        signs = 'ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_'; good = ''.join(s for s in signs if not codi.ask('seal', k[:42] + s, '-', '-').startswith('error: ')); ok(good == signs[::4], 'a key has only one form, whatever its last letter', good)

        # Many at once take turns, so that a crowd at the door can't use up all memory.
        ok(codi.ask('crowd', 12) == '12', 'twelve passwords at once'); most = int(re.search(r'VmHWM:\s+(\d+)', Path(f'/proc/{codi.p.pid}/status').read_text())[1]) // 1024; ok(most < 300, 'and only two of them take memory at a time', f'{most} MB'); start = time.monotonic(); got = codi.ask('hurry', 300); took = time.monotonic() - start; ok(got == 'error: this took longer than 300 ms' and took < 3, 'and they stop when nobody waits any more', f'{got} {took}')

        # Random values: all kinds of numbers, none more often than others, and never the same twice.
        d = plain(codi.ask('random', 500000)); n = [d.count(bytes([i])) for i in range(256)]; x = sum((k - len(d) / 256) ** 2 for k in n) / (len(d) / 256); ok(150 < x < 400, 'every byte comes up equally often', x)
        for most in (2, 3, 6, 100): got = [int(v) for v in codi.ask('numbers', 20000, most).split(',')]; x = sum((got.count(i) - 20000 / most) ** 2 for i in range(most)) / (20000 / most); ok(set(got) == set(range(most)) and x < most + 8 * (2 * most) ** .5, f'numbers up to {most}', x)
        code, err = codi.end(); ok(code == 0 and 'memory: all released' in err, 'all memory is given back', err[-500:])

        r = run('gcc', '-shared', '-fPIC', '-O1', '-Wall', 'tests/secure/fault.c', '-o', t / 'fault.so', '-ldl'); ok(r.returncode == 0, 'the tool that lets the system fail builds', r.stderr); bad = lambda *a, **e: Side(t / 'codi', LD_PRELOAD=str(t / 'fault.so'), **e)
        s = bad(SHORT='1'); a, b = plain(s.ask('random', 1000)), plain(s.ask('random', 1000)); ok(len(a) == len(b) == 1000 and a != b and a.count(0) < 30, 'random values that come in small pieces', a[:50]); s.end()
        s = bad(NO_GETRANDOM='1'); a, b = plain(s.ask('random', 1000)), plain(s.ask('random', 1000)); ok(len(a) == len(b) == 1000 and a != b and a.count(0) < 30, 'an old kernel', a[:50]); s.end()
        s = bad(NO_GETRANDOM='1', NO_RANDOM='1'); got = s.ask('random', 5); code, err = s.end(); ok(got == '' and code != 0 and 'this system gives no random values' in err, 'without random values the program stops', f'{got} {code} {err}')
        s = bad(NO_CRYPTO='1'); got = s.ask('new', 'es256', '-'); ok(got == 'error: this system has no OpenSSL 3, which signatures need' and not s.ask('hash', hexed('x')).startswith('error'), 'without OpenSSL it says so, and passwords still work', got); got = s.ask('seal', k, '-', '-'); ok(got == 'error: this system has no OpenSSL 3, which sealing needs', 'and so does sealing', got); got = s.ask('sha1', '-'), s.ask('old-lock', '00' * 16, '00' * 16, '-'); ok(got == ('error: this system has no OpenSSL 3, which outdated methods need',) * 2, 'and so do outdated methods', got); s.end()
        if Path('/usr/include/openssl/evp.h').exists():
            ours = re.search(r'#define CT_SIGN_LIST.*?enum \{ CT_MEM_INFO[^\n]*\n', (ROOT / 'runtime/codi_secure.h').read_text(), re.S)[0] + re.search(r'#define CT_SEAL_LIST.*?enum \{ CT_TAG_GET[^\n]*\n', (ROOT / 'runtime/codi_secure.h').read_text(), re.S)[0] + re.search(r'#define CT_OLD_LIST.*?enum \{ CT_OLD_BLOCK[^\n]*\n', (ROOT / 'runtime/codi_secure.h').read_text(), re.S)[0]; (t / 'ours.h').write_text('#include <stddef.h>\n' + ours); r = run('gcc', '-Wall', '-Wno-unused', '-Wno-cast-function-type', '-I', t, '-c', 'tests/secure/openssl.c', '-o', t / 'x.o'); ok(r.returncode == 0, "the names and numbers are OpenSSL's own", r.stderr.decode())
        else: print("skip  OpenSSL's header files: not here")

        # Under the sanitizers, a part of the same.
        for name, flags in (('address', '-fsanitize=address,undefined -fno-sanitize-recover=all -O1 -g'), ('thread', '-fsanitize=thread -O1 -g')):
            (t / 'p.c').write_text('int main(void) { return 0; }\n')
            if run('gcc', *flags.split(), t / 'p.c', '-o', t / 'p').returncode or run(t / 'p').returncode: print(f'skip  the {name} sanitizer: not here'); continue
            r = run(CODI, 'build', 'tests/secure/oracle.codi', '-o', t / name, env={'CODI_CC': 'gcc', 'CODI_CFLAGS': flags}, timeout=300); ok(r.returncode == 0, f'builds for the {name} sanitizer', r.stderr); s = Side(t / name); w = s.ask('new', 'es256', '00ff').split(' '); ok(len(w) == 2, 'signs', w)
            [s.ask('new', x, hexed('x')) for x in ('rs256', 'ed25519')]; m = s.ask('seal', k, '616263', '64'); ok((s.ask('open', k, m, '64'), s.ask('open', k, m, '65'), s.ask('seal', 'x', '-', '-')[:6], s.ask('many', k, 300)) == ('616263', CLOSED, 'error:', '300'), 'sealing works'); m = s.ask('old-lock', '00' * 16, '11' * 16, '616263'); ok((s.ask('old-open', '00' * 16, '11' * 16, m), s.ask('old-open', '01' * 16, '11' * 16, m[:-2]), s.ask('old-lock', '-', '-', '-')[:6], s.ask('sha1', '616263')) == ('616263', NO, 'error:', 'a9993e364706816aba3e25717850c26c9cd0d89d'), 'outdated methods work'); ok(s.ask('crowd', 6) == '6' and s.ask('hash', '61').startswith('$argon2id$') and s.ask('hurry', 200).startswith('error: this took') and len(s.ask('random', 5000)) == 10000 and s.ask('read', w[0]) == w[0], 'works'); code, err = s.end(); ok(code == 0 and not err, f'clean under the {name} sanitizer', err[-3000:])

        # A library keeps the names of Argon2 to itself, so that two of them fit into one program.
        (t / 'door.codi').write_text('use std.passwords\nexport fn right(word: Text, hash: Text) -> Bool! = passwords.check(secret(word), hash)\nexport fn made(word: Text) -> Text! uses random = passwords.hash(secret(word))\n'); (t / 'gate.codi').write_text((t / 'door.codi').read_text())
        for n in ('door', 'gate'): r = run(CODI, 'build', t / f'{n}.codi', '--library', '-o', t / 'l'); ok(r.returncode == 0, 'a library with passwords', r.stderr); r = run('nm', '-g', '--defined-only', t / f'l/lib{n}.a'); names = [l.split()[-1] for l in r.stdout.decode().split('\n') if len(l.split()) == 3]; ok(names and all(x.startswith(f'{n}_') for x in names), 'shows only its own names', [x for x in names if not x.startswith(f'{n}_')])
        (t / 'two.c').write_text('#include "door.h"\n#include "gate.h"\nint main(void) { codi_text w = { "a", 1, 0 }, h, e; bool b = false; return door_made(w, &h, &e) || gate_right(w, h, &b, &e) || !b; }\n'); r = run('gcc', '-I', t / 'l', t / 'two.c', t / 'l/libdoor.a', t / 'l/libgate.a', '-lm', '-pthread', '-o', t / 'two'); ok(r.returncode == 0 and run(t / 'two').returncode == 0, 'two such libraries in one program', r.stderr)

        # On the web there are random values, but no passwords and signatures.
        if shutil.which('node'):
            r = run(CODI, 'build', 'tests/secure/oracle.codi', '--target', 'web', '-o', t / 'o.wasm'); ok(r.returncode == 0, 'builds for the web', r.stderr); r = run('node', t / 'o.mjs', input=b'random 3000\nrandom 3000\nnumbers 50 3\nhash 61\nnew es256 -\nseal ' + k.encode() + b' - -\nsha1 -\n'); got = r.stdout.decode().split('\n')
            ok(len(got[0]) == 6000 and got[0] != got[1] and plain(got[0]).count(0) < 40 and set(got[2].split(',')) == {'0', '1', '2'} and got[3:7] == ["error: passwords can't be hashed on the web target", 'error: signatures are not available on the web target', 'error: sealing is not available on the web target', 'error: outdated methods are not available on the web target'], 'on the web', f'{got[2:]} {r.stderr}')
        # What the two documents show is what works.
        for name, least in (('PASSWORDS-AND-SIGNATURES', 3), ('SEALING', 3)): doc = ROOT / f'docs/{name}.md'; here = re.findall(r'```codi\n(.*?)```', doc.read_text(), re.S); ok(len(here) >= least, f'docs/{name}.md has examples'); shown = here if name == 'PASSWORDS-AND-SIGNATURES' else shown + here
        for i, x in enumerate(shown): (t / f'doc{i}.codi').write_text(x); r = subprocess.run([CODI, 'run', f'doc{i}.codi'], cwd=t, capture_output=True, stdin=subprocess.DEVNULL); ok(r.returncode == 0 and b'warning' not in r.stderr, f'example {i + 1} in the two documents', r.stderr.decode() + r.stdout.decode()); r = run(CODI, 'format', t / f'doc{i}.codi', '--check'); ok(r.returncode == 0, f'example {i + 1} is formatted')
    print(f"random values, passwords, signatures, tokens and sealed data next to Go, Argon2 and Wycheproof: {net.done} checks, {net.bad} failed, seed {SEED}"); sys.exit(net.bad > 0)
