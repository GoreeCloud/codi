#!/usr/bin/env python3
"""Tasks in tasks, at random, must give what doing them one after another gives. Usage: tests/tasks.py [plans] [seed]"""
import os, random, shutil, subprocess, sys, tempfile
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent; CODI = ROOT / 'target/release/codi'
done = bad = 0; R = random.Random(); STOPS = ['division by zero', 'integer overflow', 'index outside the list']
def ok(good, what, more=''):
    global done, bad
    done += 1
    if not good: bad += 1; print(f'FAIL  {what}\n{str(more)[:2500]}')
def run(*a, **k):
    env = {**os.environ, **k.pop('env', {})}
    try: return subprocess.run([str(x) for x in a], cwd=ROOT, capture_output=True, text=True, timeout=600, env=env, **k)
    except subprocess.TimeoutExpired: return subprocess.CompletedProcess(a, 99, '', 'no answer after 600 seconds')

class Fails(Exception): pass
class Stops(Exception): pass
# This is all there is to it: one after another, and the first thing that goes wrong is the answer.
def model(p, shared='shared'):
    kind, *a = p
    if kind == 'value': return shared[:1] + a[0]
    if kind == 'fails': raise Fails(shared + a[0])
    if kind == 'stops': raise Stops(STOPS[a[0]])
    if kind == 'many': return '(' + ' '.join([model(x, 'm' + shared[1:6]) for x in a[1]]) + ')'
    if kind == 'pair': return f'<{model(a[0], shared)} {model(a[1], shared)}>'
    if kind == 'limit': return model(a[0], shared)
    try: return model(a[1], shared)
    except Fails as e: return f'{a[0]}:{e}'
def words(p):
    kind, *a = p
    if kind == 'many': return f'many {a[0]} {len(a[1])}' + ''.join(' ' + words(x) for x in a[1])
    return ' '.join([kind] + [words(x) if isinstance(x, tuple) else str(x) for x in a])
def plan(depth, trouble):
    x = R.random(); wait = R.choice([0, 0, 0, 1, 2, 5, -1, -4, -20])
    if depth and x < .5: return ('many', R.choice([1, 2, 3, 16, 50]), [plan(depth - 1, trouble) for _ in range(R.choice([0, 1, 2, 3, 5, 9]))])
    if depth and x < .62: return ('pair', plan(depth - 1, trouble), plan(depth - 1, trouble))
    if depth and x < .7: return ('limit', plan(depth - 1, trouble))
    if depth and x < .85: return ('else', R.choice('xyz'), plan(depth - 1, trouble))
    if R.random() < trouble: return ('stops', R.randrange(3), wait) if R.random() < .3 else ('fails', str(R.randrange(100)), wait)
    return ('value', str(R.randrange(100)), wait)
def answer(p):
    try: return f'0 {model(p)}'
    except Fails as e: return f'1 {e}'
    except Stops as e: return f'2 {e}'
def short(line): return '2 ' + line.rsplit(': ', 1)[1] if line.startswith('2 stopped at tests/tasks/plans.codi, line ') else line

def make(count, seed):
    """Random plans, each with the answer that it must give."""
    R.seed(seed); plans = [('many', 16, [plan(R.choice([0, 1, 1, 2, 3]), R.choice([0, .05, .2, .6])) for _ in range(R.choice([2, 4, 8, 20]))]) for _ in range(count)]
    return [words(p) for p in plans], [answer(p) for p in plans]

if __name__ == '__main__':
    COUNT = int(sys.argv[1]) if len(sys.argv) > 1 else 1000; SEED = int(sys.argv[2]) if len(sys.argv) > 2 else random.randrange(1 << 32)
    plans, want = make(COUNT, SEED); kinds = [sum(w[0] == k for w in want) for k in '012']
    def compare(name, r, n):
        got = r.stdout.splitlines(); wrong = [(p, w, g) for p, w, g in zip(plans[:n], want, got) if short(g) != w]
        ok(r.returncode == 0 and len(got) == n and not wrong and not r.stderr, f'{name}, seed {SEED}: {len(wrong)} of {n} differ', '\n'.join(map(str, wrong[:2])) + '\n'.join(got[:3])[:600] + r.stderr[-1800:])

    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as t:
        t = Path(t); (t / 'probe.c').write_text('int main(void) { return 0; }\n')
        TSAN = '-fsanitize=thread -O1 -g'; ASAN = '-fsanitize=address,undefined -fno-sanitize-recover=all -O1 -g'
        for name, cc, flags, n in (('gcc', 'gcc', '', COUNT), ('clang', 'clang', '', COUNT), ('thread sanitizer', 'gcc', TSAN, COUNT // 5), ('address sanitizer', 'gcc', ASAN, COUNT // 5)):
            if not shutil.which(cc) or run(cc, *flags.split(), t / 'probe.c', '-o', t / 'probe').returncode or run(t / 'probe').returncode: print(f'skip  {name}: not possible here'); continue
            d = t / name.replace(' ', '_'); r = run(CODI, 'build', 'tests/tasks/plans.codi', '--library', '-o', d, env={'CODI_CC': cc, 'CODI_CFLAGS': flags}); ok(r.returncode == 0, f'{name}: builds', r.stderr)
            r = run(cc, '-Wall', '-Wextra', '-Werror', *flags.split(), '-I', d, 'tests/tasks/use.c', d / 'libplans.a', '-lm', '-pthread', '-o', d / 'use'); ok(r.returncode == 0, f'{name}: the program that uses it builds', r.stderr)
            said = '\n'.join(plans[:n]) + '\n'; quiet = {'ASAN_OPTIONS': 'detect_leaks=0'}
            compare(name, run(d / 'use', input=said, env=quiet), n); compare(f'{name}, from four threads', run(d / 'use', 'together', input=said, env=quiet), n)
        d = t / 'blocks'; r = run(CODI, 'build', 'tests/tasks/plans.codi', '--library', '--check-memory', '-o', d); ok(r.returncode == 0, 'builds with a memory check', r.stderr)
        r = run('cc', '-DBLOCKS', '-I', d, 'tests/tasks/use.c', d / 'libplans.a', '-lm', '-pthread', '-o', d / 'use'); ok(r.returncode == 0, 'memory check: the program that uses it builds', r.stderr)
        calm = [p for p in plans if 'stops' not in p]; r = run(d / 'use', 'together', input='\n'.join(calm) + '\n'); ok(r.returncode == 0 and len(r.stdout.splitlines()) == len(calm) > COUNT // 9, f'{len(calm)} plans that fail or not give all memory back, seed {SEED}', r.stdout[-600:] + r.stderr)
        if shutil.which('node') and shutil.which('wasm-ld'):
            r = run(CODI, 'build', 'tests/tasks/plans.codi', '--library', '--target', 'web', '-o', t / 'web'); ok(r.returncode == 0, 'web: builds', r.stderr)
            compare('Node', run('node', 'tests/tasks/use.mjs', t / 'web/plans.mjs', input='\n'.join(plans[:COUNT // 3]) + '\n'), COUNT // 3)
        else: print('skip  Node: not possible here')
    print(f'{COUNT} random plans of tasks ({kinds[0]} work, {kinds[1]} fail, {kinds[2]} stop) give what one after another gives: {done} checks, {bad} failed')
    sys.exit(bad > 0)
