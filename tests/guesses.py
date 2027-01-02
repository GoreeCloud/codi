#!/usr/bin/env python3
"""std.guesses next to a model of its rules, in memory, SQLite and PostgreSQL, with a clock that stands still. Usage: tests/guesses.py [steps] [seed]"""
import hashlib, ipaddress, os, random, shutil, sqlite3, subprocess, sys, tempfile, time
from pathlib import Path
import net
from net import CODI, ROOT, ok, run
from postgres import Postgres, programs

S = 10**9
class Model:
    """What docs/SIGNING-IN.md says, written down once more."""
    def __init__(self, rules): self.person, self.address, self.wait, self.most, self.forget = rules; self.known = {}
    def take(self, key, free, now):
        wrong, until, seen = self.known.get(key, (0, now, now))
        if now - seen >= self.forget * S or seen - now > self.most * S: wrong, until = 0, now
        if until > now: return until - now
        wrong += 1; over = wrong - free; self.known[key] = (wrong, now + (min(self.wait * 2**min(over - 1, 60), self.most) * S if over > 0 else 0), now)
        if wrong == 1: self.known = {k: v for k, v in self.known.items() if v[2] > now - self.forget * S}
        return 0
    def back(self, key):
        wrong, until, seen = self.known.get(key, (1, 0, 0))
        if wrong <= 1: self.known.pop(key, None)
        else: self.known[key] = (wrong - 1, seen, seen)
    def check(self, now, address, who, what):
        a, p = ('a', network(address)), ('p', who); held = self.take(a, self.address, now)
        if held: return f'wait {-(-held // S)}'
        held = self.take(p, self.person, now)
        if held: self.back(a); return f'wait {-(-held // S)}'
        if what == 'wrong': return 'wrong'
        self.back(a)
        if what == 'trouble': self.back(p); return 'trouble: no database'
        self.known.pop(p, None); return 'right'
def network(a):
    host = a[1:].split(']')[0] if a[0] == '[' else a.rsplit(':', 1)[0] if a.count(':') == 1 else a; ip = ipaddress.ip_address(host.split('%')[0])
    if ip.version == 6 and ip.ipv4_mapped: ip = ip.ipv4_mapped
    return str(ip) if ip.version == 4 else ':'.join(f'{(int(ip) >> s) & 0xffff:x}' for s in (112, 96, 80, 64)) + '::'

class Program:
    def __init__(self, program, store, rules, shim, port=0):
        self.clock = Path(tempfile.mkstemp()[1]); self.now = 1_800_000_000 * S; self.clock.write_text(str(self.now))
        self.p = subprocess.Popen([str(program), str(store), ','.join(map(str, rules))], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env={**os.environ, 'LD_PRELOAD': str(shim), 'CLOCK': str(self.clock), 'CODI_PG_PORT': str(port)})
    def later(self, ns): self.now += ns; self.clock.write_text(str(self.now))
    def say(self, line): self.p.stdin.write(line + '\n'); self.p.stdin.flush(); return self.p.stdout.readline().rstrip('\n')
    def end(self): out, err = self.p.communicate(timeout=60); self.clock.unlink(); return self.p.returncode, err

def same_as_model(program, store, name, shim, port, steps, seed, clear):
    """Random people from random addresses, who are right, wrong, or meet trouble, while time goes on."""
    R = random.Random(seed); seen = {'wait': 0, 'wrong': 0, 'right': 0, 'trouble': 0}
    for round in range(4):
        clear(); person = R.randrange(1, 6); wait = R.choice([1, 7, 30]); most = max(wait, R.choice([wait, 100, 900])); rules = (person, R.randrange(1, 9), wait, most, max(most, R.choice([most, 3600]))); p, m = Program(program, store, rules, shim, port), Model(rules)
        for i in range(steps // 4):
            what = R.choices(['right', 'wrong', 'trouble'], [1, 9, 1])[0]; address = R.choice(['1.1.1.1:5', '1.1.1.1:77', '2.2.2.2', '[2001:db8::1]:9', '2001:DB8:0:0:ffff::', '[::ffff:1.1.1.1]:8']); who = R.choice(['ada', 'Ada', 'eve', "x'--", 'é'])
            if R.random() < .02: p.say(f'forgive {who}'); m.known.pop(('p', who), None)
            got, want = p.say(f'check {address} {who} {what}'), m.check(p.now, address, who, what); seen[(got or 'wait').split()[0].rstrip(':')] += 1
            if not ok(got == want, f'the same as the model, kept in {name}', f'seed {seed}, round {round}, step {i}, rules {rules}: {got}, not {want}'): break
            p.later(R.choice([0, 0, 1, S, R.randrange(3 * wait * S), R.randrange(most * S) if R.random() < .3 else 0, (rules[4] * S - R.randrange(2)) if R.random() < .02 else 0, -R.randrange(2 * most * S) if R.random() < .02 else 0]))
        code, err = p.end(); ok(code == 0 and not err, f'ends well, kept in {name}', err)
    ok(min(seen.values()) > 0, 'all answers happen', seen)

def a_day(program, store, name, shim, port, clear):
    """What somebody gets who never stops, with the rules that a program has at first."""
    rules = (5, 20, 30, 900, 86400); clear(); p = Program(program, store, rules, shim, port); start = p.now; tried = 0
    while p.now - start < 86400 * S and tried < 1000:
        r = p.say(f'check 9.9.{tried % 250}.{tried // 250} ada wrong')
        if r == 'wrong': tried += 1
        else: p.later(int(r.split()[1]) * S)
    ok(95 <= tried <= 110, f'guesses for one person from everywhere in a day, kept in {name}', tried); ok(p.say('check 8.8.8.8 eve right') == 'right', 'others notice nothing'); p.end(); clear(); p = Program(program, store, rules, shim, port); start = p.now; day = [tried]; tried = 0
    while p.now - start < 86400 * S and tried < 1000:
        r = p.say(f'check 9.9.9.9 p{tried} wrong')
        if r == 'wrong':
            tried += 1; r = p.say('check 9.9.9.9 me right')
            if r == 'right': continue
        p.later(int(r.split()[1]) * S)
    ok(110 <= tried <= 230, f'guesses from one address for everybody in a day, also of somebody with an account, kept in {name}', tried); p.end(); return day + [tried]

def at_once(program, store, name, shim, port, clear):
    for person, address, most in ((3, 100, 4), (100, 6, 7)): clear(); p = Program(program, store, (person, address, 30, 900, 3600), shim, port); r = p.say('many 200 1.2.3.4 ada'); ok(r == f'{most} of 200', f'two hundred at once, kept in {name}', r); code, err = p.end(); ok(code == 0 and not err, f'ends well, kept in {name}', err[-600:])

if __name__ == '__main__':
    STEPS = int(sys.argv[1]) if len(sys.argv) > 1 else 4000; SEED = int(sys.argv[2]) if len(sys.argv) > 2 else random.randrange(1 << 32)
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as t:
        t = Path(t); os.chmod(t, 0o755)
        def build(name, *more, env={}): r = run(CODI, 'build', 'tests/http/guessing.codi', '-o', t / name, *more, env={**os.environ, **env}); ok(r.returncode == 0, 'builds guessing', r.stderr.decode()); return t / name
        # A clock that says what is in a file, and does not go by itself.
        (t / 'c.c').write_text('#define _GNU_SOURCE\n#include <dlfcn.h>\n#include <stdio.h>\n#include <stdlib.h>\n#include <time.h>\nint clock_gettime(clockid_t c, struct timespec *t) { static int (*real)(clockid_t, struct timespec *); if (!real) real = (int (*)(clockid_t, struct timespec *))dlsym(RTLD_NEXT, "clock_gettime"); int r = real(c, t); char *p = getenv("CLOCK"); if (c != CLOCK_REALTIME || !p) return r; FILE *f = fopen(p, "r"); long long n = 0; if (f) { if (fscanf(f, "%lld", &n) != 1) n = 0; fclose(f); } if (n) { t->tv_sec = n / 1000000000; t->tv_nsec = n % 1000000000; } return r; }\n')
        shim = t / 'clock.so'; r = run('gcc', '-shared', '-fPIC', '-O1', t / 'c.c', '-o', shim, '-ldl')
        if r.returncode: print('skip  std.guesses: gcc is not here'); sys.exit(bool(os.environ.get('CI')))
        program = build('guessing'); base = t / 'g.db'
        def all_of(store, name, port, steps, clear): same_as_model(program, store, name, shim, port, steps, SEED, clear); at_once(program, store, name, shim, port, clear)
        all_of('memory', 'memory', 0, STEPS, lambda: None); day = a_day(program, 'memory', 'memory', shim, 0, lambda: None)
        def clear():
            if base.exists():
                with sqlite3.connect(base) as c: c.execute('drop table if exists codi_guesses')
        all_of(base, 'SQLite', 0, STEPS // 2, clear); a_day(program, base, 'SQLite', shim, 0, clear)
        # It is still there after a new start, it holds no name and no address, and what is old goes.
        clear(); rules = (2, 50, 60, 600, 3600); p = Program(program, base, rules, shim); [p.say('check 7.7.7.7 zoe wrong') for _ in range(3)]; [p.say(f'check 7.7.7.8 n{i} wrong') for i in range(5)]; p.end(); p = Program(program, base, rules, shim); ok(p.say('check 7.7.7.7 zoe right') == 'wait 60', 'a new start clears nothing'); raw = base.read_bytes(); ok(b'zoe' not in raw and b'7.7.7.7' not in raw and hashlib.sha256(b'zoe').hexdigest().encode() in raw, 'no names and no addresses are kept')
        rows = lambda: sqlite3.connect(base).execute('select count(*) from codi_guesses').fetchone()[0]; ok(rows() == 8, 'one line for each', rows()); p.later(3601 * S); p.say('check 1.1.1.1 new wrong'); ok(rows() == 2, 'what is old goes', rows()); p.say('forgive new'); p.say('check 3.3.3.3 fine right'); ok(rows() == 1, 'nothing is left of somebody who was right', rows()); p.end()
        for wait, want in ((3600 * S - 1, 'wait 60'), (3600 * S, 'wrong')): clear(); p = Program(program, base, (1, 50, 600, 600, 3600), shim); p.say('check 1.1.1.1 zoe wrong'); p.later(wait); p.say('check 1.1.1.1 zoe wrong'); got = p.say('check 1.1.1.1 zoe wrong'); ok(got == want.replace('60', '600'), f'forgotten after exactly the time that the rules say: {wait}', got); p.end()
        bins = programs()
        if bins and shutil.which('go'):
            certs = t / 'certs'; certs.mkdir(); subprocess.run(['go', 'build', '-o', str(t / 'peer'), '.'], cwd=ROOT / 'tests/net/peer', check=True, env={**os.environ, 'GOFLAGS': '-mod=mod', 'GOTOOLCHAIN': 'local'}); run(t / 'peer', 'certs', certs); pg = Postgres(bins, t / 'pg', certs)
            try: all_of('postgres', 'PostgreSQL', pg.port, STEPS // 4, lambda: pg.sql('drop table if exists codi_guesses'))
            finally: pg.stop('immediate')
        else: print('skip  guesses in PostgreSQL: it is not here')
        # Addresses, next to Python's own reading of them.
        p = Program(program, 'memory', (5, 20, 30, 900, 86400), shim); R = random.Random(SEED)
        for _ in range(3000):
            n = sum((R.choice([0, 0, 1, 0xffff, R.randrange(65536)])) << (16 * i) for i in range(8)); n = R.choice([n, n, 0xffff << 32 | n & 0xffffffff, n & 0xffffffff]); ip = ipaddress.IPv6Address(n); g = [f'{n >> s & 0xffff:x}' for s in range(112, -1, -16)]; dots = ':'.join(g[:6]) + ':' + str(ipaddress.IPv4Address(n & 0xffffffff)); a = R.choice([str(ip), ip.exploded, str(ip).upper(), f'[{ip}]:{R.randrange(1, 65536)}', ':'.join(g), ':'.join(x.zfill(4) for x in g).upper(), dots, f'[{dots}]:80', dots.replace('0:0:0:0:0:', '::', 1) if dots.startswith('0:0:0:0:0:') else dots])
            ok(p.say(f'network {a}') == network(a), f'the network of {a}')
        for a in ('198.51.236.nt-Type:applicat:11', '::1.2.3.n', 'a:b:g', '1.2.3.-4::', '::1.2.3.256', '12345::', '::1.2.3.4.5', '1:2:x', '[g::1]:80', '::é', '-1:-1:-1.-1.-1.-1'): ok(p.say(f'network {a}') == '?', f'{a} is no address', p.say(f'network {a}'))
        for _ in range(2000):  # Whatever is written there, there is an answer.
            a = ''.join(R.choice('0123456789abcfF:::..%[]-gzé') for _ in range(R.randrange(1, 40))); p.say(f'network {a}'); ok(p.say('network 1.2.3.4') == '1.2.3.4', f'{a} stops nothing')
        for a in ('1.2.3.4', '1.2.3.4:5', '[::ffff:1.2.3.4]:5', '::ffff:1.2.3.4', '::FFFF:1.2.3.4', '::', '::1', '::ffff:102:304', '::FFFF:0:1', '[0:0:0:0:0:FFFF:c0a8:00Ff]:7', '::fffe:102:304', '1::ffff:102:304', '64:ff9b::1.2.3.4', '::1.2.3.4', 'fe80::1%eth0', '1::', '1:2:3:4:5:6:7::'): ok(p.say(f'network {a}') == network(a), f'the network of {a}', p.say(f'network {a}'))
        # Whoever tries thousands of names does not push out what is known about one that is under attack.
        [p.say('check 5.5.5.5 ada wrong') for _ in range(6)]; start = time.time(); p.say('fill 6000'); spent = (time.time() - start) / 6; ok(p.say('check 5.5.5.6 ada right') == 'wait 30', 'many names do not clear the one that matters'); got = [p.say(f'check 6.6.6.{i} n0 wrong') for i in range(6)]; ok(got == ['wrong'] * 6, 'but the oldest of those with one wrong password', got); p.end()
        for bad in ((0, 1, 1, 1, 1), (1, 0, 1, 1, 1), (1, 1, 0, 1, 1), (1, 1, 5, 4, 9), (1, 1, 1, 86401, 86401), (1, 1, 1, 10, 9)): p = Program(program, 'memory', bad, shim); code, err = p.end(); ok(code != 0 and 'at least one wrong' in err, f'rules {bad} are refused', err)
        q = Program(build('guessing-m', '--check-memory'), 'memory', (3, 9, 5, 60, 600), shim); [q.say(f'check 1.1.1.{i % 3} a{i % 4} {["wrong", "right", "trouble"][i % 3]}') for i in range(60)]; q.say('many 50 1.1.1.1 x'); code, err = q.end(); ok(code == 0 and 'all released' in err, 'all memory is given back', err)
        for name, flags in (('address', '-fsanitize=address,undefined -fno-sanitize-recover=all -O1 -g'), ('thread', '-fsanitize=thread -O1 -g')):
            (t / 'p.c').write_text('int main(void) { return 0; }\n')
            if run('gcc', *flags.split(), t / 'p.c', '-o', t / 'p').returncode or run(t / 'p').returncode: print(f'skip  the {name} sanitizer: not here'); continue
            q = subprocess.run([build('guessing-' + name, env={'CODI_CC': 'gcc', 'CODI_CFLAGS': flags}), 'memory', '3,9,5,60,600'], input='many 100 1.1.1.1 x\ncheck 1.1.1.2 y wrong\n', capture_output=True, text=True); ok(q.returncode == 0 and q.stdout == '4 of 100\nwrong\n' and not q.stderr, f'fine under the {name} sanitizer', q.stdout + q.stderr[-1500:])
        print(f'guessing slowed down to {day[0]} a day for one person and {day[1]} from one address: {net.done} checks next to a model, in memory, SQLite{" and PostgreSQL" if bins else ""}, {net.bad} failed, {spent:.1f} ms each with many names, seed {SEED}'); sys.exit(net.bad > 0)
