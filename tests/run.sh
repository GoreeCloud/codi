#!/bin/sh
# Runs the whole stage-0 suite: language tests, rejected programs, traps, and native/web parity.
cd "$(dirname "$0")/.." || exit 2
C=target/release/codi; T=$(mktemp -d); bad=0; n=0
ok() { n=$((n+1)); if [ "$1" = 0 ]; then echo "ok    $2"; else echo "FAIL  $2"; bad=$((bad+1)); fi; }
$C test tests/language.codi > "$T/o" 2>&1; ok $? "language tests"; grep FAIL -A1 "$T/o"
mem() { "$@" > "$T/o" 2>&1 && grep -q "memory: all released" "$T/o"; }
mem $C test tests/language.codi --check-memory; ok $? "language tests release all memory"
mem $C test tests/memory.codi --check-memory; ok $? "memory tests release all memory"; grep -E 'FAIL|LEAK' -A1 "$T/o"
mem $C test tests/generics.codi --check-memory; ok $? "generics, maps and sets work and release all memory"; grep -E 'FAIL|LEAK' -A1 "$T/o"
mem $C test tests/closures.codi --check-memory; ok $? "functions as values work and release all memory"; grep -E 'FAIL|LEAK' -A1 "$T/o"
mem $C test tests/interfaces/main.codi --check-memory; ok $? "interfaces work and release all memory"; grep -E 'FAIL|LEAK' -A1 "$T/o"
mem $C test tests/json.codi --check-memory; ok $? "JSON and characters"; grep FAIL -A1 "$T/o"
mem $C test tests/files.codi --check-memory; ok $? "files, folders and hashing"; grep FAIL -A1 "$T/o"
mem $C test tests/net/language.codi --check-memory; ok $? "connections work and release all memory"; grep -E 'FAIL|LEAK' -A1 "$T/o"
mem $C test tests/http/language.codi --check-memory; ok $? "web pages work and release all memory"; grep -E 'FAIL|LEAK' -A1 "$T/o"
mem $C test tests/sqlite/language.codi --check-memory; ok $? "databases work and release all memory"; grep -E 'FAIL|LEAK' -A1 "$T/o"
mem $C test tests/secure/language.codi --check-memory; ok $? "random values, passwords, signatures and tokens work and release all memory"; grep -E 'FAIL|LEAK' -A1 "$T/o"
mem $C test tests/local/language.codi --check-memory; ok $? "connections on the same computer work and release all memory"; grep -E 'FAIL|LEAK' -A1 "$T/o"
mem $C test tests/wireguard/language.codi --check-memory; ok $? "networks and keys of WireGuard are understood and release all memory"; grep -E 'FAIL|LEAK' -A1 "$T/o"
mem $C test tests/tasks/language.codi --check-memory; ok $? "several tasks at once work and release all memory"; grep -E 'FAIL|LEAK' -A1 "$T/o"
mem $C test tests/service/language.codi --check-memory; ok $? "shared values, time, files and built-in files work and release all memory"; grep -E 'FAIL|LEAK' -A1 "$T/o"
if command -v clang > /dev/null; then for m in tests/net/language.codi tests/http/language.codi tests/secure/language.codi tests/sqlite/language.codi tests/service/language.codi; do CODI_CC=clang $C test "$m" > "$T/o" 2>&1 || { echo "$m"; head -5 "$T/o"; }; done > "$T/p"; [ ! -s "$T/p" ]; ok $? "the standard library also works when clang compiles it"; cat "$T/p"; else echo "skip  clang: not here"; fi
printf 'use std.tasks\nfn main() -> ! uses io {\n    var l: List[Int] = []\n    for i in 0..4000 { l.push(i) }\n    try tasks.each(l, fn(x) -> ! { print("line {x}, all in one piece") })\n}\n' > "$T/lines.codi"; $C run "$T/lines.codi" > "$T/o"; [ "$(sort -u "$T/o" | grep -c '^line [0-9]*, all in one piece$')" = 4000 ]; ok $? "tasks print whole lines"
for m in std/*.codi; do m=$(basename "$m" .codi); [ "$m" = prelude ] && continue; printf 'use std.%s\nfn main() uses io { print("used") }\n' "$m" > "$T/m.codi"; $C run "$T/m.codi" 2>&1; done > "$T/o"; [ "$(sort -u "$T/o")" = used ]; ok $? "every standard module can be used without calling anything in it"; grep -v '^used$' "$T/o" | head -5
cp tests/format/messy.txt "$T/f.codi"; $C format "$T/f.codi" > /dev/null; cmp -s "$T/f.codi" tests/format/tidy.txt; ok $? "the formatter tidies messy code"
$C format --check examples/*.codi examples/*/*.codi std/*.codi tests/*.codi tests/modules/*.codi tests/modules/*/*.codi tests/interfaces/*.codi tests/interfaces/*/*.codi tests/tasks/*.codi tests/service/*.codi tests/net/*.codi tests/http/*.codi tests/sqlite/*.codi tests/postgres/*.codi tests/wireguard/*.codi tests/local/*.codi bench/*.codi > "$T/o"; ok $? "all code in this repository is formatted"; cat "$T/o"
printf 'fn main() -> Int uses io, env {\n    print(args().join("|") + read_line().otherwise("none"))\n    return 3\n}\n' > "$T/a.codi"; [ "$(echo typed | $C run "$T/a.codi" -- "a b" c; echo $?)" = "a b|ctyped
3" ]; ok $? "arguments, input and exit codes"
$C permissions examples/ucli-file/main.codi > "$T/o"; grep -q "^  fs.read " "$T/o" && grep -q "^It cannot use: .*fs.write" "$T/o"; ok $? "the UCLI file tool holds no permission to write files"
warn() { printf '%s\n' "$2" > "$T/w.codi"; $C check "$T/w.codi" 2>&1 | grep -qE "^warning C[0-9]{3}: " && $C check "$T/w.codi" 2>&1 | grep -qF ": $1"; ok $? "warns: $1"; }
warn '`main` asks for `fs` but only needs `fs.read`' 'fn main() -> ! uses io, fs { print(try read_file("x")) }'
warn '`main` asks for `fs.read`, but `fs` already includes it' 'fn main() -> ! uses fs.read, fs { try write_file("x", try read_file("y")) }'
warn '`main` lists `io` twice' 'fn main() uses io, io { print(1) }'
for f in std/*.codi examples/*.codi examples/ucli-file/main.codi tests/files.codi tests/modules/main.codi tests/interfaces/main.codi; do $C check $f 2>&1 | grep -A1 warning; done > "$T/o"; [ ! -s "$T/o" ]; ok $? "no code here asks for more than it needs"; cat "$T/o"
python3 tests/library.py > "$T/l" 2>&1; ok $? "$(tail -1 "$T/l")"; grep -A3 -E 'FAIL|skip' "$T/l"
python3 tests/tasks.py "${CODI_TASKS:-1000}" > "$T/k" 2>&1; ok $? "$(tail -1 "$T/k")"; grep -A6 -E 'FAIL|skip' "$T/k"
python3 tests/service.py "${CODI_SERVICE:-100}" > "$T/v" 2>&1; ok $? "$(tail -1 "$T/v")"; grep -A6 -E 'FAIL|Error' "$T/v"
python3 tests/net.py "${CODI_NET:-600}" > "$T/n" 2>&1; ok $? "$(tail -1 "$T/n")"; grep -A6 -E 'FAIL|skip' "$T/n"
python3 tests/nearby.py > "$T/n" 2>&1; ok $? "$(tail -1 "$T/n")"; grep -A6 -E 'FAIL|skip|Error' "$T/n"
python3 tests/tls.py "${CODI_NET:-1500}" > "$T/s" 2>&1; ok $? "$(tail -1 "$T/s")"; grep -A6 -E 'FAIL|skip' "$T/s"
python3 tests/certificates.py > "$T/h" 2>&1; ok $? "$(grep '^certificates' "$T/h" | tail -1)"; grep -A6 -E '^FAIL|^skip|Error' "$T/h"
python3 tests/secure.py > "$T/a" 2>&1; ok $? "$(tail -1 "$T/a")"; grep -A6 -E '^FAIL|^skip|Error' "$T/a"
python3 tests/security.py > "$T/a" 2>&1; ok $? "$(grep '^security' "$T/a")"; grep -A6 -E '^FAIL|^skip|Error' "$T/a"
python3 tests/watch.py --self-test > "$T/a" 2>&1; ok $? "$(tail -1 "$T/a")"
python3 tests/setup.py > "$T/a" 2>&1; ok $? "$(tail -1 "$T/a")"; grep -A6 -E '^FAIL|^skip|Error' "$T/a"
python3 tests/safety.py > "$T/a" 2>&1; ok $? "$(tail -1 "$T/a")"; grep -A6 -E '^FAIL|^skip|Error' "$T/a"
python3 tests/sessions.py "${CODI_NET:-1500}" > "$T/h" 2>&1; ok $? "$(grep '^signing in' "$T/h" | tail -1)"; grep -A6 -E '^FAIL|^skip|Error' "$T/h"
python3 tests/guesses.py > "$T/h" 2>&1; ok $? "$(grep '^guessing' "$T/h" | tail -1)"; grep -A6 -E '^FAIL|^skip|Error' "$T/h"
python3 tests/openid.py > "$T/h" 2>&1; ok $? "$(grep '^signing in' "$T/h" | tail -1)"; grep -A6 -E '^FAIL|^skip|Error' "$T/h"
python3 tests/web.py "${CODI_NET:-3000}" > "$T/h" 2>&1; ok $? "$(grep requests "$T/h" | tail -1)"; grep -A6 -E '^FAIL|^skip|Error' "$T/h"
python3 tests/streams.py "${CODI_STREAMS:-200}" 1 "${CODI_STREAM_MB:-512}" > "$T/h" 2>&1; ok $? "$(grep -a '^bodies' "$T/h" | tail -1)"; grep -a -A6 -E '^FAIL|^skip|Error' "$T/h"
[ "$(sha256sum < third_party/sqlite/sqlite3.c | cut -c1-64)" = "$(grep -o 'SHA-256 of the file is `[0-9a-f]*' third_party/README.md | tail -c 65)" ]; ok $? "SQLite is the unchanged file that third_party/README.md names"
CODI_SQLITE=own python3 tests/database.py "${CODI_DATABASE:-30}" > "$T/d" 2>&1; ok $? "$(grep '^databases next' "$T/d")"; grep -A6 -E '^FAIL|^skip|Error' "$T/d"
python3 tests/database.py "${CODI_DATABASE:-100}" > "$T/d" 2>&1; ok $? "$(grep '^databases next' "$T/d")"; grep -A6 -E '^FAIL|^skip|Error' "$T/d"
python3 tests/postgres.py "${CODI_DATABASE:-100}" > "$T/g" 2>&1; ok $? "$(grep '^PostgreSQL' "$T/g")"; grep -A6 -E '^FAIL|^skip|Error' "$T/g"
python3 tests/local.py "${CODI_LOCAL:-400}" > "$T/g" 2>&1; ok $? "$(grep '^on this computer: ' "$T/g")"; grep -A6 -E '^FAIL|^skip|Error' "$T/g"
python3 tests/wireguard.py "${CODI_WIREGUARD:-3000}" > "$T/g" 2>&1; ok $? "$(grep '^WireGuard: ' "$T/g")"; grep -A6 -E '^FAIL|^skip|Error' "$T/g"
python3 tests/goreemark.py > "$T/g" 2>&1; ok $? "$(tail -1 "$T/g")"; grep -A3 -E 'FAIL|skip  Kotlin' "$T/g"
python3 tests/packages.py "${CODI_BROKEN:-150}" "${CODI_SEED:-1}" > "$T/p" 2>&1; ok $? "$(tail -1 "$T/p")"; grep -A3 FAIL "$T/p"
python3 tests/broken.py "${CODI_BROKEN:-150}" "${CODI_SEED:-1}" > "$T/b" 2>&1; ok $? "$(tail -1 "$T/b")"; grep -A3 FAIL "$T/b"
python3 tests/reference.py > "$T/b" 2>&1; ok $? "$(tail -1 "$T/b")"; grep -A3 FAIL "$T/b"
python3 tests/grammar.py "${CODI_GRAMMAR:-3000}" "${CODI_SEED:-1}" > "$T/b" 2>&1; ok $? "$(tail -1 "$T/b")"; grep -A3 FAIL "$T/b"
python3 tests/combine.py "${CODI_COMBINE:-20}" "${CODI_SEED:-1}" > "$T/b" 2>&1; ok $? "$(tail -1 "$T/b")"; grep -A3 FAIL "$T/b"
$C build examples/ucli-file/main.codi -o "$T/ucli-file" > /dev/null; U=${UCLI_TOOLS:-../UCLI-tools}
if [ -d "$U/ucli" ]; then python3 tests/ucli.py "$U" "$T/ucli-file" "${CODI_UCLI:-12}" "${CODI_SEED:-1}" > "$T/u" 2>&1; ok $? "$(grep comparisons "$T/u")"; grep -A4 DIFFERENT "$T/u" | head -20; else echo "skip  comparison with Python UCLI (set UCLI_TOOLS to its folder)"; fi
mem $C run tests/modules/main.codi --check-memory && grep -v "^memory:" "$T/o" | cmp -s - tests/modules/expected.txt; ok $? "a program in three files"
mem $C run examples/tour.codi --check-memory; ok $? "tour releases all memory"
if echo 'int main(void){return 0;}' > "$T/a.c" && gcc -fsanitize=address,undefined "$T/a.c" -o "$T/a" 2>/dev/null; then
  CODI_CC=gcc CODI_CFLAGS="-fsanitize=address,undefined -fno-sanitize-recover=all -O1" $C test tests/memory.codi > "$T/o" 2>&1; ok $? "memory tests are clean under the address sanitizer"
  CODI_CC=gcc CODI_CFLAGS="-fsanitize=address,undefined -fno-sanitize-recover=all -O1" $C test tests/generics.codi > "$T/o" 2>&1; ok $? "generics are clean under the address sanitizer"
  CODI_CC=gcc CODI_CFLAGS="-fsanitize=address,undefined -fno-sanitize-recover=all -O1" $C test tests/closures.codi > "$T/o" 2>&1; ok $? "functions as values are clean under the address sanitizer"
  CODI_CC=gcc CODI_CFLAGS="-fsanitize=address,undefined -fno-sanitize-recover=all -O1" $C test tests/interfaces/main.codi > "$T/o" 2>&1; ok $? "interfaces are clean under the address sanitizer"
  CODI_CC=gcc CODI_CFLAGS="-fsanitize=address,undefined -fno-sanitize-recover=all -O1" python3 tests/wireguard.py 1000 > "$T/o" 2>&1; ok $? "network settings are clean under the address sanitizer"; grep -A6 -E '^FAIL|Error' "$T/o"
  CODI_CC=gcc CODI_CFLAGS="-fsanitize=address,undefined -fno-sanitize-recover=all -O1" python3 tests/local.py 100 > "$T/o" 2>&1; ok $? "connections on the same computer are clean under the address sanitizer"; grep -A6 -E '^FAIL|Error' "$T/o"
fi
python3 tests/floats.py "${CODI_FLOATS:-5000}" "${CODI_SEED:-1}" > "$T/n" 2>&1; ok $? "$(tail -1 "$T/n")"; grep FAIL "$T/n"
ROOT=$(pwd); (cd "$T" && python3 "$ROOT/tests/fuzz.py" "${CODI_FUZZ:-40}" "${CODI_SEED:-1}" > "$T/f" 2>&1); ok $? "$(tail -1 "$T/f")"; grep -A6 FAIL "$T/f"
if command -v clang > /dev/null && command -v node > /dev/null; then python3 tests/forge.py --seconds "${CODI_FORGE:-20}" --seed "${CODI_SEED:-1}" > "$T/f" 2>&1; ok $? "$(tail -1 "$T/f")"; grep -A50 FAIL "$T/f"; else echo "skip  Codi Forge, which needs clang and node"; fi
python3 tests/messages.py "${CODI_MESSAGES:-400}" "${CODI_SEED:-1}" > "$T/m" 2>&1; ok $? "$(tail -1 "$T/m")"; grep -A3 FAIL "$T/m"
for f in tests/fail/*.codi; do
  want=$(sed -n '1s/^\/\/ expect: //p' "$f"); out=$(timeout 10 $C check "$f" 2>&1); r=$?
  [ $r = 1 ] && printf '%s' "$out" | grep -qF -- "$want"; ok $? "rejects $(basename "$f" .codi)"
done
trap_() { printf '%s\n' "$2" > "$T/t.codi"; out=$($C run "$T/t.codi" 2>&1); r=$?; [ $r = 101 ] && printf '%s' "$out" | grep -qF "$1"; ok $? "stops on $1"; }
trap_ "integer overflow" 'fn main() uses io { var n = 9223372036854775807
 n += 1
 print(n) }'
trap_ "division by zero" 'fn main() uses io { let z = 0
 print(1 / z) }'
trap_ "index outside the list" 'fn main() uses io { let a = [1]
 print(a[3]) }'
{ printf 'fn main() uses io { print('; head -c 20000 /dev/zero | tr '\0' '('; printf 1; head -c 20000 /dev/zero | tr '\0' ')'; printf ') }\n'; } > "$T/d.codi"
$C check "$T/d.codi" 2>&1 | grep -q "nested too deeply"; ok $? "20,000 nested brackets give an error, not a crash"
for i in $(seq 1 20000); do printf '1 + '; done > "$T/l"; { printf 'fn main() uses io { print('; cat "$T/l"; printf '1) }\n'; } > "$T/l.codi"; [ "$($C check "$T/l.codi" 2>&1 | cut -c1-3)" = "ok:" ]; ok $? "a 20,001-term sum is accepted"
{ echo 'struct S0 { a: Int, b: Int }'; for i in $(seq 1 25); do echo "struct S$i { a: S$((i-1)), b: S$((i-1)) }"; done; printf 'enum E { A(S25), B }\nfn main() uses io { print(match E.B { A(s) => 1, B => 2 }) }\n'; } > "$T/s.codi"
timeout 10 $C check "$T/s.codi" > /dev/null 2>&1; ok $? "25 structs that each hold the last one twice are checked quickly"
# The first hash of a program has to match the later ones. Each case is a program of its own, because any earlier hash hides a mistake.
first() { printf 'struct P { x: Int, y: Text }\nfn main() uses io {\n%s\n}\n' "$2" > "$T/h.codi"
  for cc in gcc clang; do command -v $cc > /dev/null || continue; [ "$(CODI_CC=$cc $C run "$T/h.codi" 2>&1)" = "true true 2" ]; ok $? "the first $1 of a program is found again ($cc)"; done; }
first "Int key" 'var m: Map[Int, Text] = Map.new()
 m.set(1, "a")
 m.set(2, "b")
 print("{m.has(1)} {m.has(2)} {m.len}")'
first "Bool key" 'var m: Map[Bool, Int] = Map.new()
 m.set(true, 1)
 m.set(false, 2)
 print("{m.has(true)} {m.has(false)} {m.len}")'
first "Text key" 'var m: Map[Text, Int] = Map.new()
 m.set("a", 1)
 m.set("b", 2)
 print("{m.has("a")} {m.has("b")} {m.len}")'
first "struct key" 'var m: Map[P, Int] = Map.new()
 m.set(P { x: 1, y: "a" }, 1)
 m.set(P { x: 2, y: "a" }, 2)
 print("{m.has(P { x: 1, y: "a" })} {m.has(P { x: 2, y: "a" })} {m.len}")'
first "list key" 'var m: Map[List[Int], Int] = Map.new()
 m.set([1], 1)
 m.set([2], 2)
 print("{m.has([1])} {m.has([2])} {m.len}")'
first "value in a set" 'let s = Set.of([1, 2, 1])
 print("{s.has(1)} {s.has(2)} {s.len}")'
for f in hello tour; do
  $C run examples/$f.codi > "$T/n" 2>&1; $C build examples/$f.codi --target web -o "$T/$f.wasm" > /dev/null && node "$T/$f.mjs" > "$T/w" 2>&1
  cmp -s "$T/n" "$T/w"; ok $? "native and web agree: $f"
done
$C test tests/language.codi 2>&1 | grep -v 'test(s) run' > "$T/n"; $C build tests/language.codi --tests --target web -o "$T/lang.wasm" > /dev/null; node "$T/lang.mjs" > "$T/w" 2>&1
cmp -s "$T/n" "$T/w"; ok $? "native and web agree: language tests"
$C build tests/json.codi --tests --target web --check-memory -o "$T/json.wasm" > /dev/null; mem node "$T/json.mjs"; ok $? "web build reads and writes JSON"
$C build tests/generics.codi --tests --target web --check-memory -o "$T/gen.wasm" > /dev/null; mem node "$T/gen.mjs"; ok $? "web build runs generics, maps and sets"
$C build tests/closures.codi --tests --target web --check-memory -o "$T/clo.wasm" > /dev/null; mem node "$T/clo.mjs"; ok $? "web build runs functions as values"
$C build tests/interfaces/main.codi --tests --target web --check-memory -o "$T/int.wasm" > /dev/null; mem node "$T/int.mjs"; ok $? "web build runs interfaces"
printf 'use std.net\nfn main() uses io, net.connect { net.connect(net.plain("127.0.0.1", 1), fn(c) -> ! {}) catch why { print(why) } }\n' > "$T/noweb.codi"; $C build "$T/noweb.codi" --target web -o "$T/noweb.wasm" > /dev/null; [ "$(node "$T/noweb.mjs")" = "connections are not available on the web target" ]; ok $? "web build says that it has no connections"
$C build tests/tasks/language.codi --tests --target web --check-memory -o "$T/task.wasm" > /dev/null; mem node "$T/task.mjs"; ok $? "web build runs tasks, one after another"
$C build tests/memory.codi --tests --target web --check-memory -o "$T/mem.wasm" > /dev/null; mem node "$T/mem.mjs"; ok $? "web build releases all memory"
cat > "$T/m.codi" <<'X'
fn main() uses io {
    var s = 88172645463325252
    var h = 0
    for i in 0..200000 {
        s = wrap_add(wrap_mul(s, 6364136223846793005), 1442695040888963407)
        let k = (s >> 58) & 31
        let a = (s >> (33 + k % 30)) * (1 - 2 * (i & 1))
        let b = (s << 13) >> (64 - (62 - (30 - k % 30)) + 1 )
        h = wrap_add(wrap_mul(h, 31), a * (b % 3 + 1) / 3)
        h = h ^ (4611686018427387 * (i % 1999) - 1)
    }
    print(h)
}
X
$C run "$T/m.codi" > "$T/n" 2>&1; $C build "$T/m.codi" --target web -o "$T/m.wasm" >/dev/null; node "$T/m.mjs" > "$T/w" 2>&1
cmp -s "$T/n" "$T/w" && ! grep -q stopped "$T/n"; ok $? "native and web agree: 400,000 checked multiplications ($(cat "$T/n"))"
printf 'fn main() uses io { let a = 3037000500\n print(a * a) }' > "$T/o.codi"; $C build "$T/o.codi" --target web -o "$T/o.wasm" >/dev/null; node "$T/o.mjs" 2>&1 | grep -q "integer overflow"; ok $? "web stops on integer overflow"
rm -rf "$T"; echo "$n checks, $bad failed"; [ $bad = 0 ]
