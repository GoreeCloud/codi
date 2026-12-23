# Interfaces

An interface lists what a type has to be able to do. A type promises to keep to it, and generic code can then ask for any type that does.

```codi
interface Shape {
    fn area(self) -> Float
    fn grow(var self, by: Float)
}

struct Square: Shape { side: Float }
fn Square.area(s: Square) -> Float = s.side * s.side
fn Square.grow(var s: Square, by: Float) { s.side += by }

fn total[T: Shape](shapes: List[T]) -> Float = shapes.fold(0.0, fn(sum, s) = sum + s.area())

fn main() uses io {
    var squares = [Square { side: 2.0 }, Square { side: 3.0 }]
    squares[0].grow(1.0)
    print(total(squares))
}
```

This prints `18.0`.

## Rules

- `self` is the value itself. `Self` is its type, as in `fn nearer(self, other: Self) -> Bool`.
- The promise is written on the type: `struct Square: Shape` or `enum Level: Shape + Named`. If a function is missing or does not match, the message shows the line to write.
- Having the right functions is not enough. A type has to say that it keeps to an interface, so nothing fits by accident.
- `pub interface` shares it with other files, which write `shapes.Shape`. Promising a function lets other files call it, even without `pub`.
- Each use with a real type becomes its own function, so calling through an interface costs nothing extra while the program runs.

## Permissions are part of the promise

```codi
interface Source {
    fn load(self, name: Text) -> Text! uses fs.read
}

struct Folder: Source { path: Text }
fn Folder.load(f: Folder, name: Text) -> Text! uses fs.read = read_file(f.path + name)

fn size[S: Source](s: S, name: Text) -> Int! uses fs.read = (try s.load(name)).len
```

A type may need less than its interface allows, but never more. Here a type that also wrote files would not compile.

## Two promises the compiler uses

| Promise | Function to add | What it gives |
| --- | --- | --- |
| `Show` | `fn Version.show(v: Version) -> Text` | `"{version}"`, `print(version)` and `text(version)` |
| `Order` | `fn Version.before(v: Version, other: Version) -> Bool` | `<`, `<=`, `>`, `>=` and `sorted()` |

`before` says whether the first value belongs in front of the second. `Equal` and `Key` can't be promised, because the compiler works them out from what a type holds.

## Limits

- A list holds one type. For a mix of shapes, use an enum, or a struct that holds [functions](FUNCTIONS-AS-VALUES.md).
- Built-in types such as `Int` can't promise anything.
- Interfaces can't have type parameters or ready-made bodies, and can't build on each other. Ask for several with `T: Shape + Named`.
