# ucli-file

The read-only file commands of [UCLI Tools](https://github.com/GoreeCloud/UCLI-tools), written in Codi: `stat`, `hash`, `compare`, `find`, `usage`, `duplicates`, `manifest` and `verify-manifest`.

```sh
codi build examples/ucli-file/main.codi -o ucli-file
./ucli-file usage .
```

It is an example and a test of the language. It does not replace UCLI Tools, which has many more commands.

## How it was checked

`tests/ucli.py` builds random folder trees, patterns and broken manifests, and runs both versions on each. Output and exit codes have to match exactly. It compares against UCLI Tools at `1e3b4ee4805576f28a364af7d6ba63c772a29e9b`. On 2026-12-22, 6,157 comparisons gave no difference, with the address sanitizer on for half of them and the leak counter for the rest.

## Known differences

- **Wording of errors.** Both print `ucli: "..."` and exit with 1. The text inside differs.
- **Patterns that start with `-`.** Python's argument parser refuses them. This version accepts them.
- **A backwards range followed by `!`**, such as `[a-[!x]`. Python's `fnmatch` then treats the whole choice as "not". This version does not copy that.
- **Names that are not valid UTF-8** may sort differently when mixed with rare characters.

## Speed

Two-core 2.3 GHz Xeon, best of seven runs, in milliseconds. Most of Python's time is starting up.

| Command | Codi | Python |
| --- | --- | --- |
| `stat` on one folder | 0.8 | 89 |
| `manifest` of a small folder | 1.3 | 90 |
| `usage` of `/usr/share/doc` | 8.3 | 121 |
| `duplicates` in the UCLI Tools source | 1.3 | 89 |
