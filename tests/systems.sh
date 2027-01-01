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
    if docker run --rm --network none --user "$(id -u):$(id -g)" --cap-drop ALL --security-opt no-new-privileges -v "$pack:/package.tar.gz:ro" -v "$here:/codi:ro" "$image" sh -c "$try"; then echo "ok    $what"; else echo "FAIL  $what"; bad=1; fi
done <<L
debian:12-slim@sha256:8fc23199a66929a35c183c2592c022cd5a99f07fd512fc0e1b9cee4b7329fe2c Debian 12, the oldest one that still gets repairs
debian:13-slim@sha256:faa19aad47c2bab02ff384beff2e98af8a452d6a089015a639b502e123d48979 Debian 13
ubuntu:22.04@sha256:f8094bc50f643efc04935a4bc01e4050c7e117cfaefc6653c8215aa876f7762f Ubuntu 22.04
fedora:43@sha256:f01112b9a1f1d0504ad962d9adfa401425033f8ab067e0a821904ebdde5b8ca5 Fedora 43
alpine:3.24@sha256:f59abe656b692d901e184be3445e084786602108599d2a51d229c0f5a48c71bf Alpine 3.24, with another C library and other tools
L
exit $bad
