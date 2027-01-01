# Installing Codi

There is one package for Linux, for 64-bit PCs and 64-bit ARM. It goes into your own folder and needs no administrator.

Published packages are on the [page of releases](https://github.com/GoreeCloud/codi/releases). If 0.0.35 is not there, it has not been published yet. Until then, build Codi from its source, as the [front page](../README.md#try-it) says. These are development versions: the language can still change.

```sh
tar -xzf codi-0.0.35-linux.tar.gz
codi-0.0.35-linux/install
```

To build programs, Codi needs a C compiler, such as `gcc`. Everything else is in the package.

## Update, go back, remove

| Command | What it does |
| --- | --- |
| `codi self update codi-0.0.36-linux.tar.gz` | installs a newer version from a package that you downloaded |
| `codi self back` | uses the version before again |
| `codi self use 0.0.35` | uses another one of the versions that are here |
| `codi self status` | shows which versions are here, and checks every file of them |
| `codi self remove` | takes Codi away, with all of its versions |

- **The version before stays.** Older ones are removed.
- **An update happens at once or not at all.** The new version is checked and tried out first. Only then does Codi change over, in one step. If the power goes in the middle, the version from before runs.
- **An older package is refused**, so that nobody goes back by mistake. `--older` allows it.
- **The same package repairs** an installation with damaged files.
- **Nothing of others is touched.** If there is another program called `codi`, the installation stops.
- Codi does not look for updates by itself, and never uses the network for this.

Everything is in `~/.local/bin/codi` and `~/.local/share/codi`. `install --to /usr/local` chooses another folder, for example for everybody on this computer. An installed Codi always changes the place where it is itself.

## Is it genuine?

The checksums in a package show that it arrived whole. They don't show who made it, because whoever changes a package can change its checksums too. GitHub signs every package that comes from the `main` branch, after all tests have passed:

```sh
gh attestation verify codi-0.0.35-linux.tar.gz --repo GoreeCloud/codi
```

Do that before you unpack it. [`gh`](https://cli.github.com) is GitHub's own program. It has to be version 2.49 or newer, and signed in to an account at GitHub. [Cosign](https://github.com/sigstore/cosign) needs no account, and takes the signature from the page of releases:

```sh
cosign verify-blob-attestation codi-0.0.35-linux.tar.gz --bundle codi-0.0.35-signature.json --type slsaprovenance1 \
  --certificate-oidc-issuer https://token.actions.githubusercontent.com \
  --certificate-identity https://github.com/GoreeCloud/codi/.github/workflows/ci.yml@refs/heads/main
```

`codi self update` shows the checksum of a package, but does not check the signature. There is no key that could be stolen: GitHub confirms with a certificate that lives for minutes which repository, which revision and which run made the file.

## What is in it

`TRACE.json` is the record of a package. An installed Codi keeps it in its folder. It names the exact revision of the source, the build environment with its checksum, the tools, the settings, the code from others with versions and licenses, and every file with its checksum. `NOTICES.txt` has the licenses.

## Build the same package again

Whoever builds the revision in `TRACE.json` in the same way gets the same bytes. You need Docker:

```sh
release/build.sh built          # once on each kind of processor
release/package.py built out
```

- The build environment is pinned by its checksum. The build has no network, and the source is always in the same place.
- Every change is built twice for each kind of processor, on different computers, with other folders, languages, time zones and rights. If one byte differs, the change can't come in. See [`ci.yml`](../.github/workflows/ci.yml).
- This is about the compiler. The programs that you build with it also depend on your C compiler.

## How a version is published

[`publish.yml`](../.github/workflows/publish.yml) is started by hand, with the number of a run on `main`. It builds nothing. It takes the package that this run tested and signed, checks the signature, the files and the record, and gives it out unchanged. A version number is used once: what is published under it never changes.

## Tests

[`tests/setup.py`](../tests/setup.py) installs, updates, goes back and removes. It tries damaged packages, packages with something in them that does not belong there, versions that don't run, and stops an update 40 times in the middle. [`tests/systems.sh`](../tests/systems.sh) tries the finished package on Debian, Ubuntu, Fedora and Alpine.
