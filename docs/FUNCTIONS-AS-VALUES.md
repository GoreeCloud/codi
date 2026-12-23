# Functions as values

A function can be stored, passed to another function, and given back.

```codi
struct Person { name: Text, age: Int }

fn adder(n: Int) -> fn(Int) -> Int = fn(x) = x + n

fn main() uses io {
    let people = [Person { name: "Ada", age: 36 }, Person { name: "Bo", age: 9 }]
    let youngest_first = people.sorted_by(fn(a, b) = a.age < b.age)
    print(youngest_first.map(fn(p) = p.name).join(", "))
    let add_five = adder(5)
    print(add_five(1))
}
```

This prints `Bo, Ada` and then `6`.

## Writing one

- `fn(a, b) = a < b` gives the value of one expression. `fn(t: Text) -> Int! { ... }` has a body with several lines, and says what it returns.
- Where a function that may fail is asked for, the short form may use `try`: `tasks.map(names, fn(n) = "{n}: {try read_file(n)}")`. It may also be one that never fails.
- Leave parameter types out where the place already says them, as `sorted_by` does. Otherwise write them: `fn(x: Int) = x + 1`.
- A named function works too: `people.map(name)`. Built-in functions such as `print` have to be wrapped: `fn(t: Text) = print(t)`.
- The type is written `fn(Int, Int) -> Bool`. It can be used for parameters, results, fields, lists and maps.

## It keeps its own copy

A function without a name copies the outside values it uses, at the moment it is made. Later changes outside don't reach it, and it can't change them.

```codi
fn main() uses io {
    var n = 1
    let show = fn() = "{n}"
    n = 2
    print(show())
}
```

This prints `1`. Because of this rule, a function can never come to hold itself, so [memory](MEMORY.md) is still released without a garbage collector.

## Permissions

**Whoever makes or names a function needs its permissions.** Here `main` has to declare `fs.write`, although only `run` calls the function:

```codi
fn save(t: Text) -> ! uses fs.write = write_file("x", t)
fn run(f: fn(Text) -> !) -> ! = f("hello")

fn main() -> ! uses fs.write { try run(save) }
```

So nothing can be hidden from `main`: `codi permissions` lists what a function value may do, and the line that made it. The other side of this: a function that is handed another one can do whatever that one does, and its own signature does not say so.

## Ready to use

| On a list | Gives |
| --- | --- |
| `sorted_by(before)` | The list in any order you describe. Equal values keep their order |
| `map(change)` | Every value changed |
| `filter(keep)` | The values that fit |
| `find(fits)` | The first value that fits, or `Option.None` |
| `any(fits)`, `all(fits)` | Whether one value fits, or all of them |
| `fold(start, step)` | One result, built from the front |

`Option` has `map` as well.

## Limits

- The function given to `map` can't fail. Use a loop with `try` instead.
- A function without a name can't call itself, can't take `var` parameters and can't have type parameters.
- Functions can't be compared or turned into text.
