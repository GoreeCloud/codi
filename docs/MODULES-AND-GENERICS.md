# Modules and generics

## Modules

One file is one module. `use shapes.circle` opens `shapes/circle.codi`, starting from the folder of the main file, and calls it `circle`.

```codi
// shapes/circle.codi
pub struct Circle { pub r: Float }
pub fn area(c: Circle) -> Float = c.r * c.r * PI
const PI = 3.14159
```

```codi
// main.codi
use shapes.circle

fn main() uses io {
    let c = circle.Circle { r: 2.0 }
    print("{circle.area(c)} or {c.area()}")
}
```

- **Private by default.** Only names marked `pub` can be used from another file. That includes each field of a struct, so a type can protect its own rules.
- **Always named.** Things from another module carry its name, so a reader can see where they come from.
- **No loops.** Two modules can't use each other. The error shows the whole path.
- **Permissions still count.** A function that needs `uses fs.read` needs it from every module, and `codi permissions` names the file.

## Generics

```codi
struct Pair[A, B] { left: A, right: B }

fn biggest[T: Order](l: List[T]) -> T? {
    if l.len == 0 { return Option.None }
    var best = l[0]
    for x in l { if x > best { best = x } }
    return Option.Some(best)
}
```

`T` stands for any type. A word after the colon says what that type must support:

| Word | Allows | Types |
| --- | --- | --- |
| `Equal` | `==` and `!=` | Everything except Secret and functions, and anything holding one |
| `Order` | `<` and the rest, plus `Equal` | Int, Float, Text, and types that promise it |
| `Key` | Use in `Map` and `Set`, plus `Equal` | Int, Bool, Text, and lists, structs and enums made of them |
| `Show` | `"{x}"` | Int, Float, Bool, Text, and types that promise it |

You can add your own with [interfaces](INTERFACES.md).

A generic function is checked where it is written, so a mistake is reported there and not in the code that calls it. Each set of real types becomes its own function, so there is no cost while running.

## Missing values

`Text?` is short for `Option[Text]`. A value that may be missing can't be used as if it were there.

```codi
let age = ages.get("Ada").otherwise(0)
let sure = try ages.get("Ada").or_fail("Ada has no age")
```

## Changing the caller's value

A function can only change a value it was given with `var`, and the caller has to write `var` too:

```codi
fn bump(var n: Int) { n += 1 }

var count = 1
bump(var count)
```

A function that belongs to a type is called on the value, as in `ages.set("Ada", 36)`.

## Always available

- **Map:** `new`, `set`, `get`, `has`, `take`, `remove`, `keys`, `values`, `entries`, `len`. Keeps the order in which keys were added.
- **Set:** `new`, `of`, `add`, `has`, `remove`, `items`, `len`.
- **Option:** `is_some`, `otherwise`, `or_fail`.
- **List:** `first`, `last`, `sorted`, `reversed`, `contains`, `index_of`.

Map hashing uses a random key for each run, so outside data can't be chosen to slow a map down.

## Measured on 2026-12-22

Two-core 2.3 GHz Xeon, best of five runs, in seconds. The map program counts 3 million numbers and 1 million words. The sort program sorts 1 million numbers three times.

| Language | Maps | Sorting |
| --- | --- | --- |
| Codi | 0.33 | 0.38 |
| Rust | 0.22 | 0.07 |
| Go | 0.26 | Not measured |
| Node.js | 0.40 | Not measured |
| Python | 1.30 | Not measured |
