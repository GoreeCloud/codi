#!/usr/bin/env python3
"""Puts the package for Linux together, the same bytes every time.

    release/package.py BUILT FOLDER [--trial]

BUILT has what `release/build.sh` made on both kinds of processor: x86_64/ and aarch64/. FOLDER gets codi-VERSION-linux.tar.gz.
Everything in the package comes from BUILT and from the revision that is checked out. `--trial` is for tests: it also takes changes
that are not committed and a single processor, and TRACE.json then says so."""
import hashlib, io, json, re, subprocess, sys, tarfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BOTH = ['aarch64', 'x86_64']

def git(*a): return subprocess.run(['git', '-C', str(ROOT), *a], capture_output=True, text=True, check=True).stdout.strip()
def sha(b): return hashlib.sha256(b).hexdigest()
def one(pattern, text, what):
    m = re.search(pattern, text, re.M)
    if not m: raise SystemExit(f'{what} is not where it was; look at release/package.py')
    return m[1]

def foreign():
    """The code from others that is in the package, as third_party/README.md has it, with what the build environment adds."""
    t = (ROOT / 'third_party/README.md').read_text(); script = (ROOT / 'release/build.sh').read_text(); rust = one(r'^IMAGE=rust:([\d.]+)-', script, 'the version of Rust')
    return [
        {'name': 'HACL*, SHA-2', 'version': one(r'hacl-star\) revision `(\w{40})`', t, 'the revision of HACL*'), 'license': 'MIT', 'in': 'the compiler, and programs that hash files'},
        {'name': 'Argon2', 'version': one(r'phc-winner-argon2\), release `(\d{8})`', t, 'the release of Argon2'), 'license': 'CC0-1.0 OR Apache-2.0', 'in': 'programs that use std.passwords'},
        {'name': 'SQLite', 'version': one(r'sqlite-amalgamation-\d+\.zip\), version (\d+\.\d+\.\d+)', t, 'the version of SQLite'), 'license': 'public domain', 'in': 'libraries for Android'},
        {'name': 'Rust standard library', 'version': rust, 'license': 'MIT OR Apache-2.0, and others that NOTICES.txt has', 'in': 'the compiler'},
        {'name': 'musl', 'version': one(r'musl (\d+\.\d+\.\d+)', (ROOT / 'release/build.sh').read_text(), 'the version of musl'), 'license': 'MIT', 'in': 'the compiler'}]

def notices(rust):
    hacl = one(r'\A/\*(.*?)\*/', (ROOT / 'third_party/hacl/Hacl_Hash_SHA2.c').read_text().replace('\n', '\x00'), 'the license of HACL*').replace('\x00', '\n'); line = '\n' + '=' * 78 + '\n'
    return ('Codi has code from others in it. Codi itself is under the license in LICENSE.\n' + line + 'HACL* (SHA-2)' + line + '\n' + re.sub(r'^ \* ?', '', hacl, flags=re.M).strip() + '\n'
        + line + 'Argon2' + line + '\n' + (ROOT / 'third_party/argon2/LICENSE').read_text().strip() + '\n' + line + 'SQLite' + line + '\nSQLite is in the public domain. See https://sqlite.org/copyright.html\n'
        + line + 'musl' + line + '\n' + (ROOT / 'release/musl.txt').read_text().strip() + '\n' + line + 'The standard library of Rust' + line + '\n' + rust.strip() + '\n')

def files(built, trial):
    """The files of the package without the list of checksums, by name: whether it is a program, and what is in it."""
    dirty = bool(git('status', '--porcelain')); version = one(r'^version = "([\d.]+)"', (ROOT / 'Cargo.toml').read_text(), 'the version')
    here = [a for a in BOTH if (built / a / 'codi').is_file()]
    if not trial and dirty: raise SystemExit('there are changes that are not committed, so nobody could build this package again')
    if not trial and here != BOTH: raise SystemExit(f'both processors are needed, and only these are here: {here}')
    if not here: raise SystemExit(f'there is no compiler in {built}')
    out = {f'{a}/codi': (True, (built / a / 'codi').read_bytes()) for a in here}
    for a in here:
        if f'codi {version} stage-0'.encode() not in out[f'{a}/codi'][1]: raise SystemExit(f'the compiler for {a} is not version {version}')
    tools = {a: (built / a / 'tools.txt').read_text().splitlines() if (built / a / 'tools.txt').is_file() else ['unknown'] for a in here}; rust = {(built / a / 'rust.txt').read_text() if (built / a / 'rust.txt').is_file() else 'unknown' for a in here}
    if not trial and (['unknown'] in tools.values() or 'unknown' in rust): raise SystemExit('release/build.sh did not make this: it is not known which tools did')
    if len(rust) != 1: raise SystemExit('the notices of Rust are not the same for both processors')
    out['install'] = (True, (ROOT / 'release/install').read_bytes()); out['LICENSE'] = (False, (ROOT / 'LICENSE').read_bytes())
    out['README.txt'] = (False, (ROOT / 'release/README.txt').read_text().replace('VERSION', version).encode()); out['NOTICES.txt'] = (False, notices(rust.pop()).encode())
    script = (ROOT / 'release/build.sh').read_text()
    trace = {'product': 'Codi', 'version': version, 'channel': 'Development', 'platforms': [f'linux {a}' for a in here],
        'source': {'repository': 'https://github.com/GoreeCloud/codi', 'revision': git('rev-parse', 'HEAD'), 'tree': git('rev-parse', 'HEAD^{tree}'), 'time': git('show', '-s', '--format=%cI', 'HEAD')},
        'build': {'command': 'release/build.sh', 'environment': one(r'^IMAGE=(\S+)', script, 'the build environment'), 'network': False, 'tools': tools,
            'settings': dict(re.findall(r'^([\w-]+) = "?([^"\n]+)"?$', (ROOT / 'Cargo.toml').read_text().split('[profile.release]')[1], re.M))},
        'tests': 'The signature of this package names the run that built it. That run signs nothing unless all of its tests have passed: see .github/workflows/ci.yml',
        'packages': [], 'code_from_others': foreign(), 'files': [{'name': n, 'size': len(b), 'sha256': sha(b)} for n, (_, b) in sorted(out.items())]}
    if trial: trace['trial'] = 'made for tests, not for use' + (', from files that are not committed' if dirty else '')
    out['TRACE.json'] = (False, (json.dumps(trace, indent=2) + '\n').encode())
    return version, out

def pack(version, out, when):
    """A tar file that says nothing about who made it, where and when. Its times are the one of the revision."""
    out = {**out, 'SHA256SUMS': (False, ''.join(f'{sha(b)}  {n}\n' for n, (_, b) in sorted(out.items())).encode())}; top = f'codi-{version}-linux'; raw = io.BytesIO()
    with tarfile.open(fileobj=raw, mode='w', format=tarfile.USTAR_FORMAT) as t:
        for n in sorted({top} | {f'{top}/{n}' for n in out} | {f'{top}/{n}'.rsplit('/', 1)[0] for n in out}):
            i = tarfile.TarInfo(n); i.mtime = when; program, b = out.get(n[len(top) + 1:], (True, None)); i.mode = 0o755 if program else 0o644
            if b is None: i.type = tarfile.DIRTYPE; t.addfile(i)
            else: i.size = len(b); t.addfile(i, io.BytesIO(b))
    # The program gzip, because what Python's own makes depends on how that Python was built.
    return top + '.tar.gz', subprocess.run(['gzip', '-9n'], input=raw.getvalue(), capture_output=True, check=True).stdout

if __name__ == '__main__':
    trial = '--trial' in sys.argv; a = [x for x in sys.argv[1:] if x != '--trial']
    if len(a) != 2: raise SystemExit(__doc__)
    version, out = files(Path(a[0]), trial); name, data = pack(version, out, int(git('show', '-s', '--format=%ct', 'HEAD')))
    to = Path(a[1]); to.mkdir(parents=True, exist_ok=True); (to / name).write_bytes(data); print(f'{sha(data)}  {name}')
