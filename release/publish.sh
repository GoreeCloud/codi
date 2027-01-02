#!/bin/sh
# Puts the package of a run on `main` on the page of releases, for everybody: release/publish.sh RUN [--trial]
# It builds nothing. It takes the file that this run tested and signed, checks the signature first, and gives it out unchanged.
# `--trial` does all of the checks and publishes nothing. It needs GitHub's `gh`, signed in, and is started by publish.yml.
set -eu
REPO=GoreeCloud/codi; run=${1:-}; trial=${2:-}
no() { echo "nothing was published: $1" >&2; exit 1; }
case "$run" in "" | *[!0-9]*) no "the number of a run is needed" ;; esac
case "$trial" in "" | --trial) ;; *) no "what is $trial?" ;; esac
is=$(gh api "repos/$REPO/actions/runs/$run" --jq '[.event, .head_branch, .path, .status, .conclusion, .head_repository.full_name] | join(" ")')
[ "$is" = "push main .github/workflows/ci.yml completed success $REPO" ] || no "run $run is not a finished run of all tests on main, but: $is"
sha=$(gh api "repos/$REPO/actions/runs/$run" --jq .head_sha)
dir=$(mktemp -d); trap 'rm -rf "$dir"' EXIT; gh run download "$run" -R "$REPO" -n package -D "$dir/in"
[ "$(ls "$dir/in" | wc -l)" = 1 ] || no "run $run should have one package, and has: $(ls "$dir/in")"
file=$(ls "$dir/in"); version=$(echo "$file" | sed -n 's/^codi-\([0-9]*\.[0-9]*\.[0-9]*\)-linux\.tar\.gz$/\1/p'); [ -n "$version" ] || no "$file is not the name of a package"
# This is the check that everybody can do, and stricter: it has to be this revision, on main, and the tests that signed it.
gh attestation verify "$dir/in/$file" --repo "$REPO" --signer-workflow "$REPO/.github/workflows/ci.yml" --source-ref refs/heads/main --source-digest "$sha" > "$dir/said" 2>&1 || { cat "$dir/said" >&2; no "the signature is not right"; }
tar -xzf "$dir/in/$file" -C "$dir"; top=$dir/codi-$version-linux; (cd "$top" && sha256sum --quiet -c SHA256SUMS) || no "the files are not the ones of the list"
python3 - "$top/TRACE.json" "$version" "$sha" <<'P' || no "the record is of something else"
import json, sys
t = json.load(open(sys.argv[1])); sys.exit(not (t['version'] == sys.argv[2] and t['source']['revision'] == sys.argv[3] and 'trial' not in t and t['platforms'] == ['linux aarch64', 'linux x86_64']))
P
# A number is used once. What people have under that name never changes.
if gh api "repos/$REPO/git/ref/tags/v$version" > /dev/null 2>&1; then no "version $version is published already. A change needs a new number"; fi
sum=$(sha256sum "$dir/in/$file" | cut -d ' ' -f 1); mkdir "$dir/out"; cp "$dir/in/$file" "$dir/out/"; cp "$top/TRACE.json" "$dir/out/codi-$version-TRACE.json"
# The signature goes along as a file, so that it can be checked without an account at GitHub.
gh api "repos/$REPO/attestations/sha256:$sum" --jq '.attestations[0].bundle' > "$dir/out/codi-$version-signature.json"
gh attestation verify "$dir/in/$file" --repo "$REPO" --bundle "$dir/out/codi-$version-signature.json" --source-digest "$sha" > /dev/null 2>&1 || no "the signature is not right when it comes as a file"
(cd "$dir/out" && sha256sum -- * > "$dir/sums" && mv "$dir/sums" "codi-$version-SHA256SUMS")
cat > "$dir/notes" <<N
**This is a development version.** The language can still change, and Codi is not a Candidate yet.

For Linux on 64-bit PCs and 64-bit ARM. It needs no administrator:

\`\`\`sh
gh attestation verify $file --repo $REPO
tar -xzf $file
codi-$version-linux/install
\`\`\`

To build programs, Codi needs a C compiler, such as \`gcc\`. An installed Codi takes this version with \`codi self update $file\`, and \`codi self back\` goes back.

- [Installing Codi](https://github.com/$REPO/blob/$sha/docs/INSTALLING.md)
- [What is new](https://github.com/$REPO/blob/$sha/docs/CHANGELOGS.md)
- [What Codi guarantees, and what it does not](https://github.com/$REPO/blob/$sha/docs/SECURITY.md)
- Security problems: [report them in private](https://github.com/GoreeCloud/support/security/advisories/new)

Built from \`$sha\`, tested and signed by [run $run](https://github.com/$REPO/actions/runs/$run). SHA-256 of the package: \`$sum\`. The source code that GitHub adds below is not signed.
N
echo "version $version from $sha, $file $sum: everything is in order"
[ -z "$trial" ] || { cat "$dir/notes"; echo "this was a trial, and nothing was published"; exit; }
# First where only we can see it. Everybody gets it when all files are there, and are the right ones.
gh release create "v$version" -R "$REPO" --draft --prerelease --target "$sha" --title "Codi $version" --notes-file "$dir/notes" "$dir/out/"*
mkdir "$dir/back"; gh release download "v$version" -R "$REPO" -D "$dir/back"; diff -r "$dir/out" "$dir/back" || no "GitHub has other files than the ones that were sent. The draft of v$version is still there"
gh release edit "v$version" -R "$REPO" --draft=false --prerelease; at=$(gh api "repos/$REPO/git/ref/tags/v$version" --jq .object.sha); [ "$at" = "$sha" ] || { echo "v$version is published, but its tag names $at and not $sha" >&2; exit 1; }
echo "published: https://github.com/$REPO/releases/tag/v$version"
