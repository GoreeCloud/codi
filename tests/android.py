#!/usr/bin/env python3
"""Runs the Kotlin library test on Android, in an emulator or on a phone that adb can reach. Usage: tests/android.py

Needs the Android SDK and NDK, a Kotlin compiler, and exactly one device (or ANDROID_SERIAL). Nothing is installed: the
files go to a folder of their own in /data/local/tmp, which is removed afterwards."""
import os, re, shutil, struct, subprocess, sys, tempfile
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent)); from kotlin_here import kotlin_compiler, runtime; from goreemark import cases, write; import net, postgres, safety, tasks
ROOT = Path(__file__).resolve().parent.parent; CODI = ROOT / 'target/release/codi'; done = bad = 0
def ok(good, what, more=''):
    global done, bad
    done += 1; bad += not good; print(f"{'ok   ' if good else 'FAIL '} {what}" + ('' if good else f'\n{str(more)[:4000]}'), flush=True); return good
def run(*a, **k): return subprocess.run([str(x) for x in a], cwd=ROOT, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=600, **k)
sdk = Path(os.environ.get('ANDROID_HOME') or os.environ.get('ANDROID_SDK_ROOT') or Path.home() / 'Android/Sdk')
number = lambda p: [int(x) for x in re.findall(r'\d+', p.name)]; tools = max((p for p in (sdk / 'build-tools').iterdir() if '-' not in p.name), key=number)
adb = shutil.which('adb') or sdk / 'platform-tools/adb'; sh = lambda c: run(adb, 'shell', c)
kotlinc = kotlin_compiler() or sys.exit('no Kotlin compiler here')

with tempfile.TemporaryDirectory() as t:
    t = Path(t); r = run(CODI, 'build', 'tests/library/notes.codi', '--library', '--target', 'android', '--kotlin', 'com.example.my_notes', '--check-memory', '-o', t / 'o'); ok(r.returncode == 0, 'builds for Android', r) or sys.exit(1)
    # What the files are, whether or not a device of that kind is here.
    ndk = next(p for p in ([Path(os.environ[n]) for n in ('ANDROID_NDK_HOME', 'ANDROID_NDK_ROOT', 'ANDROID_NDK') if os.environ.get(n)] or sorted((sdk / 'ndk').iterdir(), key=number, reverse=True))); llvm = next((ndk / 'toolchains/llvm/prebuilt').iterdir()) / 'bin'
    for abi, machine in (('arm64-v8a', 183), ('x86_64', 62)):
        so = t / 'o/jniLibs' / abi / 'libnotes.so'; b = so.read_bytes(); at, = struct.unpack_from('<Q', b, 32); size, n = struct.unpack_from('<HH', b, 54); heads = [struct.unpack_from('<IIQQQQQQ', b, at + i * size) for i in range(n)]
        ok(struct.unpack_from('<H', b, 18)[0] == machine and all(h[7] >= 16384 for h in heads if h[0] == 1), f'{abi}: the right processor, and laid out for pages of 16 KB', heads)
        names = [l.split()[-1] for l in run(llvm / 'llvm-nm', '-D', '--defined-only', so).stdout.split('\n') if l]; ok(names and all(x.startswith(('notes_', 'Java_com_example_my_1notes_NotesNative_')) for x in names), f'{abi}: only its own names are visible', names)
        needs = set(re.findall(r'NEEDED.*?(lib\S+\.so)', run(llvm / 'llvm-readelf', '-d', so).stdout)); ok(needs <= {'libc.so', 'libm.so', 'liblog.so', 'libdl.so'}, f'{abi}: needs only libraries that every Android has', needs)

    if run(adb, 'get-state').stdout.strip() != 'device': sys.exit('no single Android device to run on; set ANDROID_SERIAL if there are several')
    prop = lambda n: sh(f'getprop {n}').stdout.strip(); abi, api = prop('ro.product.cpu.abi'), int(prop('ro.build.version.sdk'))
    print(f"      Android {prop('ro.build.version.release')} (API {api}), {abi}, pages of {sh('getconf PAGE_SIZE').stdout.strip() or 'unknown size'}, {'emulator' if prop('ro.kernel.qemu') == '1' or prop('ro.boot.qemu') == '1' else 'device'}")
    libs = t / 'o/jniLibs' / abi; cpu = {'arm64-v8a': 'aarch64', 'x86_64': 'x86_64'}[abi]
    r = run(llvm / 'clang', f'--target={cpu}-linux-android24', '-shared', '-fPIC', 'tests/library/probe.c', '-L', libs, '-lnotes', '-Wl,-z,max-page-size=16384', '-o', libs / 'libprobe.so'); ok(r.returncode == 0, 'the probe links', r)
    r = run(*kotlinc, '-include-runtime' if len(kotlinc) == 1 else '-no-reflect', '-jvm-target', '1.8', '-d', t / 'use.jar', t / 'o/Notes.kt', 'tests/library/Use.kt'); ok(r.returncode == 0, 'the Kotlin program compiles', r)
    r = run(tools / 'd8', '--release', '--min-api', '24', '--output', t / 'dex.jar', t / 'use.jar', *runtime(kotlinc)); ok(r.returncode == 0, 'and becomes Android code', r)
    far = f'/data/local/tmp/codi-{os.getpid()}'
    try:
        sh(f'mkdir -p {far}'); [run(adb, 'push', p, far + '/') for p in (libs / 'libnotes.so', libs / 'libprobe.so', t / 'dex.jar')]; mark = sh('date +"%m-%d %H:%M:%S.000"').stdout.strip()
        r = sh(f'cd {far} && CLASSPATH={far}/dex.jar LD_LIBRARY_PATH={far} app_process -Xcheck:jni -Djava.library.path={far} {far} UseKt {far} </dev/null 2>&1; echo "exit $?"')
        line = next((l for l in r.stdout.split('\n') if 'checks in' in l), 'no answer'); ok(re.search(r'^\d+ checks in Kotlin, 0 failed\r?$', r.stdout, re.M) and 'exit 0' in r.stdout, f'on Android: {line}', r.stdout + r.stderr + run(adb, 'logcat', '-d', '-t', '150').stdout[-6000:])
        log = run(adb, 'logcat', '-d', '-v', 'raw', '-t', mark, 'notes:I', '*:S').stdout.split('\n'); log = [l for l in log if l and not l.startswith('---------')]
        ok(log[0] == 'one' and ''.join(log[1:-1]) == 'two ' + 'grün🙂' * 600 and log[-1] == 'problem' and len(log) == 4, 'what it prints is in the log, and a long line is cut between characters', [l[:80] for l in log])
        # The GoreeMark parser, from the same source as on the web and on Linux.
        r = run(CODI, 'build', 'examples/goreemark/goreemark.codi', '--library', '--target', 'android', '--kotlin', 'com.example.gmd', '-o', t / 'g'); ok(r.returncode == 0, 'builds the GoreeMark parser', r); text = [(d.decode(), w) for d, w, is_text in cases() if is_text]; write(t / 'files', text)
        r = run(*kotlinc, '-include-runtime' if len(kotlinc) == 1 else '-no-reflect', '-jvm-target', '1.8', '-d', t / 'g.jar', t / 'g/Goreemark.kt', 'tests/goreemark/Render.kt'); ok(r.returncode == 0, 'its Kotlin program compiles', r)
        r = run(tools / 'd8', '--release', '--min-api', '24', '--output', t / 'gdex.jar', t / 'g.jar', *runtime(kotlinc)); ok(r.returncode == 0, 'and becomes Android code', r); [run(adb, 'push', p, far + '/') for p in (t / 'g/jniLibs' / abi / 'libgoreemark.so', t / 'gdex.jar', t / 'files')]
        r = sh(f'cd {far} && CLASSPATH={far}/gdex.jar LD_LIBRARY_PATH={far} app_process -Xcheck:jni -Djava.library.path={far} {far} RenderKt {far}/files </dev/null 2>&1; echo "exit $?"')
        ok(f'{len(text)} documents in Kotlin, 0 different, and 0 from four threads' in r.stdout and 'exit 0' in r.stdout, f'on Android: {len(text)} GoreeMark documents become the same pages as on the web and Linux', r.stdout[-4000:] + r.stderr)
        # Several tasks at once: the same random plans as on Linux.
        r = run(CODI, 'build', 'tests/tasks/plans.codi', '--library', '--target', 'android', '-o', t / 'p'); ok(r.returncode == 0, 'builds the library that runs tasks', r); plans, want = tasks.make(600, api); (t / 'plans.txt').write_text('\n'.join(plans) + '\n')
        r = run(llvm / 'clang', f'--target={cpu}-linux-android24', '-I', t / 'p', 'tests/tasks/use.c', '-L', t / 'p/jniLibs' / abi, '-lplans', '-Wl,-z,max-page-size=16384', '-o', t / 'plans'); ok(r.returncode == 0, 'the C program that uses it links', r); [run(adb, 'push', p, far + '/') for p in (t / 'p/jniLibs' / abi / 'libplans.so', t / 'plans', t / 'plans.txt')]
        # Android 7 gives this warning about every program that clang links, so it is the one thing that may be said besides the answers.
        for how in ('', ' together'):
            r = sh(f'cd {far} && chmod 755 plans && LD_LIBRARY_PATH={far} ./plans{how} < plans.txt 2> plans.err; echo "exit $?"; cat plans.err'); got, _, said = r.stdout.replace('\r', '').partition('\nexit 0\n'); got = got.splitlines(); said = [l for l in said.splitlines() if not re.fullmatch(r'WARNING: linker: \S*/plans: unsupported flags DT_FLAGS_1=0x8000001', l)]; wrong = [x for x in zip(plans, want, got) if tasks.short(x[2]) != x[1]]
            ok(not wrong and len(got) == len(plans) and not said, f"on Android: {len(plans)} random plans of tasks give what one after another gives{', from four threads' if how else ''}", '\n'.join([*map(str, wrong[:2]), *said]) + r.stdout[-1500:] + r.stderr)
        # Connections, with both sides on the device itself.
        r = run(CODI, 'build', 'tests/net/home.codi', '--library', '--target', 'android', '-o', t / 'n'); ok(r.returncode == 0, 'builds the library that uses connections', r)
        r = run(llvm / 'clang', f'--target={cpu}-linux-android24', '-I', t / 'n', 'tests/net/use.c', '-L', t / 'n/jniLibs' / abi, '-lhome', '-Wl,-z,max-page-size=16384', '-o', t / 'home'); ok(r.returncode == 0, 'the C program that uses it links', r); [run(adb, 'push', p, far + '/') for p in (t / 'n/jniLibs' / abi / 'libhome.so', t / 'home')]
        r = sh(f'cd {far} && chmod 755 home && LD_LIBRARY_PATH={far} ./home 2> home.err; echo "exit $?"'); ok(r.stdout.replace('\r', '') == 'all is well\nexit 0\n', 'on Android: connections and web pages work, end in time, and are all closed', r.stdout + sh(f'cat {far}/home.err').stdout)
        # Encryption: the device asks and answers, and Go, OpenSSL and PostgreSQL are its opponents on this computer.
        if not shutil.which('go'): print('skip  encryption: its opponent needs Go'); bad += bool(os.environ.get('CI'))
        else:
            q = t / 'q'; q.mkdir(); t.chmod(0o755); peer = q / 'peer'; r = subprocess.run(['go', 'build', '-o', str(peer), '.'], cwd=ROOT / 'tests/net/peer', capture_output=True, text=True, env={**os.environ, 'GOFLAGS': '-mod=mod', 'GOTOOLCHAIN': 'local'}); ok(r.returncode == 0, 'the opponent builds', r.stderr); certs = safety.certificates(q, peer)
            r = run(CODI, 'build', 'tests/net/safe.codi', '--library', '--target', 'android', '--kotlin', 'com.example.safe', '--check-memory', '-o', t / 's'); ok(r.returncode == 0, 'builds the library that encrypts', r)
            needs = set(re.findall(r'NEEDED.*?(lib\S+\.so)', run(llvm / 'llvm-readelf', '-d', t / 's/jniLibs' / abi / 'libsafe.so').stdout)); ok(needs <= {'libc.so', 'libm.so', 'liblog.so', 'libdl.so'}, 'it needs no other libraries than one without encryption', needs)
            r = run(*kotlinc, '-include-runtime' if len(kotlinc) == 1 else '-no-reflect', '-jvm-target', '1.8', '-d', t / 's.jar', t / 's/Safe.kt', 'tests/net/Safe.kt'); ok(r.returncode == 0, 'its Kotlin program compiles', r)
            r = run(tools / 'd8', '--release', '--min-api', '24', '--output', t / 'sdex.jar', t / 's.jar', *runtime(kotlinc)); ok(r.returncode == 0, 'and becomes Android code', r); [run(adb, 'push', p, far + '/') for p in (t / 's/jniLibs' / abi / 'libsafe.so', t / 'sdex.jar')]
            start = lambda *via: safety.Program([adb, 'shell', '-T', f'cd {far} && CLASSPATH={far}/sdex.jar LD_LIBRARY_PATH={far} exec app_process -Xcheck:jni -Djava.library.path={far}:/system/lib64 {far} SafeKt'])
            def bring(port): run(adb, 'reverse', f'tcp:{port}', f'tcp:{port}')
            reach = lambda port: int(run(adb, 'forward', 'tcp:0', f'tcp:{port}').stdout)
            bins = postgres.programs(); server = postgres.Postgres(bins, q / 'pg', certs) if bins else print('skip  PostgreSQL: not here'); safety.check.api = api
            try: went, places = safety.check(q, start, peer, certs, bring, (server.port, 'app', postgres.WORD) if server else None); safety.serving(start, peer, certs, reach); safety.large(start, certs)
            finally: [run(adb, x, '--remove-all') for x in ('reverse', 'forward')]; server and server.stop()
            ok(not net.bad, f"on Android: encrypted connections with {went} certificates, {places} changed bytes{' and PostgreSQL' if server else ''}, {net.done} checks", f'{net.bad} failed' + run(adb, 'logcat', '-d', '-t', '100').stdout[-5000:])
    finally: sh(f'rm -rf {far}')
print(f'{done} Android checks, {bad} failed'); sys.exit(bad > 0)
