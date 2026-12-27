#!/bin/sh
# Tries a finished package on other systems, in containers without a network: tests/systems.sh PACKAGE
# They have no C compiler, so this is about the package and the compiler itself: both have to work with what each system brings.
set -eu
pack=$(realpath "$1"); v=$(basename "$pack" | sed 's/^codi-\(.*\)-linux\.tar\.gz$/\1/'); here=$(cd "$(dirname "$0")/.." && pwd); bad=0
try='
set -eu
fail() { echo "FAIL  $1"; exit 1; }
export HOME=/tmp/home; mkdir "$HOME"; cd "$HOME"; PATH="$HOME/.local/bin:$PATH"
tar -xzf /package.tar.gz; ./codi-*/install > said; grep -q "^installed Codi '"$v"' " said || fail "install"
grep -q "needs a C compiler" said || fail "it says that a C compiler is missing"; rm -r codi-*
[ "$(codi --version)" = "codi '"$v"' stage-0" ] || fail "version"
codi self status > said && grep -q "all files in order" said || fail "status"
codi self update /package.tar.gz > said && grep -q "installed already" said || fail "update"
codi check /codi/examples/tour.codi && codi check /codi/examples/goreemark/main.codi && codi explain C301 > /dev/null || fail "check"
codi emit-c /codi/examples/tour.codi | grep -q "int main" || fail "emit-c"
if codi build /codi/examples/tour.codi 2> said; then fail "building without a C compiler"; fi; grep -q "C compiler\|can.t start" said || { cat said; fail "a reason why nothing is built"; }
codi self remove > /dev/null; [ ! -e .local/bin/codi ] && [ ! -e .local/share/codi ] || fail "remove"
'
while read -r image what; do
    if docker run --rm --network none --user 12345:12345 --cap-drop ALL --security-opt no-new-privileges -v "$pack:/package.tar.gz:ro" -v "$here:/codi:ro" "$image" sh -c "$try"; then echo "ok    $what"; else echo "FAIL  $what"; bad=1; fi
done <<L
debian:12-slim Debian 12, the oldest one that still gets repairs
debian:13-slim Debian 13
ubuntu:22.04 Ubuntu 22.04
fedora:43 Fedora 43
alpine:3.24 Alpine 3.24, with another C library and other tools
L
exit $bad
