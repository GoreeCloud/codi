# GoreeMark in Codi

This is the parser and HTML writer of [GoreeMark](https://github.com/GoreeCloud/goreemark), written in Codi. One source runs on Linux, on the web and on Android. It is a test of Codi, not a replacement: GoreeMark itself still uses its Rust version.

```sh
codi build examples/goreemark/main.codi -o goreemark
./goreemark render note.gmd > note.html
```

For an app or a page, build it as a [library](../../docs/LIBRARIES.md):

```sh
codi build examples/goreemark/goreemark.codi --library --target web -o out
codi build examples/goreemark/goreemark.codi --library --target android --kotlin com.example.gmd -o out
```

```js
import { load } from './out/goreemark.mjs';
const goreemark = await load();
document.body.innerHTML = goreemark.Document.read('# Hello *you*').body();
```

`codi permissions examples/goreemark/goreemark.codi` shows that the parser can't use files, the network, the clock or anything else outside its own memory. The compiler checks that.

## What it covers

- CommonMark, with tables, strikethrough and task lists in GoreeMark documents.
- All fifteen GoreeMark components, including calculations and forms, with the same limits and the same error messages.
- The details at the top of a document.
- The commands `validate`, `inspect` and `render`.

Not covered: packages, encryption, signatures, editing, the `structure` and `source` commands, and pictures inside packages. A form shows its starting values, as in the Rust version's pages.

## Where it differs from the Rust version

In plain Markdown every difference that we found is a place where the Rust version's library departs from CommonMark, and the specification authors' own parser agrees with this one. The tests compare random documents without these:

- A tab before the end of a line does not count as a space for a line break, and is not kept at the end of a heading.
- A closing code fence may be followed by a tab.
- Any of `</script>`, `</pre>`, `</style>` and `</textarea>` ends a block that one of them began.
- Space at the start of a line is left out inside inline code.
- A carriage return on its own is an ordinary line end everywhere.

In extensions, which CommonMark does not define:

- `~a~~b~` is struck through. A row of `~` that finds no partner no longer hides a longer or shorter one.
- A table can't begin with a line that only continues a list item's or quote's text.

The limit of 100,000 parts for a document counts slightly differently, so a hostile document near that size may be refused by one and not by the other.

## Files

| File | Holds |
| --- | --- |
| `goreemark.codi` | What other languages can call |
| `main.codi` | The command line |
| `document.codi` | Reading a document and writing its page |
| `blocks.codi`, `inline.codi`, `scan.codi` | Markdown |
| `meta.codi`, `calc.codi`, `parts.codi` | GoreeMark's own parts |
| `html.codi` | Writing HTML |
| `unicode.codi` | Tables of characters |
| `batch.codi` | Many documents at once, for the tests |

`tests/goreemark.py` tests it.

## Sources

The parser was written for Codi from the [CommonMark specification](https://spec.commonmark.org/0.31.2/). The layout of the HTML, and the rules for tables, tasks and strikethrough, follow [pulldown-cmark](https://github.com/pulldown-cmark/pulldown-cmark) 0.13.6, so that the result is the same. Its license is in [`PULLDOWN-CMARK-LICENSE`](PULLDOWN-CMARK-LICENSE). The rules for components follow GoreeMark's Rust source, Apache-2.0, by the same owner.

`unicode.codi` is made from the Unicode Character Database, under the [Unicode License](https://www.unicode.org/license.txt), and the list of named characters in the [HTML standard](https://html.spec.whatwg.org/multipage/named-characters.html). `tests/goreemark/cases.json` holds GoreeMark's own example documents and text that was written or generated for the tests.
