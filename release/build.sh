#!/bin/sh
# Builds the compiler for the processor of this computer, the same bytes every time: release/build.sh FOLDER
# It uses exactly this build environment, exactly this revision, and no network. Docker is all that it needs.
set -eu
IMAGE=rust:1.97.0-alpine3.24@sha256:ec9c91e77119ce498cd1e87d96d77e0f75b2cee21655a29bc2bf75a51a2b20a4
[ "${1:-}" != --image ] || { echo "$IMAGE"; exit; }
[ $# = 1 ] || { echo "usage: release/build.sh FOLDER" >&2; exit 2; }
mkdir -p "$1"; out=$(cd "$1" && pwd); cd "$(dirname "$0")/.."
[ -z "$(git status --porcelain)" ] || { echo "there are changes that are not committed, so nobody could build this again" >&2; exit 1; }
src=$(mktemp -d); trap 'rm -rf "$src"' EXIT
git archive HEAD | tar -x -C "$src"
# Paths, times and the user must not matter: the source is always at /codi, and it belongs to whoever runs this.
docker run --rm --network none --user "$(id -u):$(id -g)" --cap-drop ALL --security-opt no-new-privileges -e HOME=/tmp -e CARGO_HOME=/tmp/cargo -e CARGO_INCREMENTAL=0 \
  -v "$src:/codi" -w /codi "$IMAGE" cargo build --release --locked --offline >&2
mkdir -p "$out/$(uname -m)"; cp "$src/target/release/codi" "$out/$(uname -m)/codi"
if command -v readelf > /dev/null && readelf -d "$out/$(uname -m)/codi" | grep -q NEEDED; then echo "the compiler needs libraries of the system, so it would not start everywhere" >&2; exit 1; fi
(cd "$out" && sha256sum "$(uname -m)/codi")
