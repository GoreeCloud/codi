# The Codi language

This page says what Codi code means: how it is written down, what is allowed, what is refused, and what a program does while it runs. If the compiler and this page disagree, one of them has a fault. Please report it.

It belongs to the compiler in the same repository and changes together with it. For a first look, start with the [README](../README.md).

## How to read it

- Every rule has a number that stays the same. A number is never used again for something else.
- **Works** shows a program and exactly what it prints. **Refused** shows one that does not compile, with the number of the [message](MESSAGES.md). **Stops** shows one that compiles and ends with that reason while it runs. **Fails** shows one that ends with an error. **Warned** shows one that compiles with a remark.
- An example without `fn main` stands inside `fn main() uses io { ... }`.
- A line such as `// shapes.codi` starts another file. The last file is the one that is run.
- [The grammar](#the-grammar) at the end says exactly how code is written down.

All of this is tested at every change. `tests/reference.py` runs every example, natively and on the web. `tests/grammar.py` reads thousands of programs with nothing but the grammar on this page, and compares the answer with the compiler.

## What you can rely on

- Codi is not finished, and a rule may still change. A change stands in the [changelog](CHANGELOGS.md) with the number of the rule. Once Codi is a [Candidate](ROADMAP.md#what-a-candidate-needs), what compiles with it also compiles with Stable.
- What this page does not describe is not a promise, even if it works today.
- Not here: the [standard modules](IMPLEMENTED%20FEATURES.md) such as `std.http`, [packages](PACKAGES.md), and [how other languages call Codi](LIBRARIES.md).

## 1. How code is written down

### 101 Comments

`//` starts a comment. It goes on to the end of the line. Inside a text, `//` is part of the text. There is no other kind of comment.

Works:

```codi
print("a // b") // This is a comment, in any language: Grüße
```

Prints:

```text
a // b
```

Refused, `C103`:

```codi
/* not a comment */
```

### 102 Names

A name is made of the letters A to Z and a to z, digits and `_`, and does not start with a digit. Capital and small letters are different. Types, variants, interfaces and type parameters start with a capital letter. Variables, functions, parameters, fields and modules start with a small letter or `_`. Constants may start with either.

Works:

```codi
const LIMIT = 3

struct Point { x_1: Int }

fn main() uses io {
    let point = Point { x_1: 5 }
    print(point.x_1 + LIMIT)
}
```

Prints:

```text
8
```

Refused, `C108`:

```codi
let Age = 5
```

Refused, `C104`:

```codi
let = 5
```

Refused, `C109`:

```codi
let größe = 5
```

### 103 Reserved words

These words can't be names: `and`, `break`, `catch`, `const`, `continue`, `else`, `enum`, `expect`, `fail`, `false`, `fn`, `for`, `if`, `in`, `let`, `match`, `not`, `or`, `pub`, `return`, `struct`, `test`, `true`, `try`, `use`, `uses`, `var` and `while`.

`export`, `interface` and `self` have a meaning only where the grammar asks for them. Elsewhere they are ordinary names.

Works:

```codi
let self = 1
let export = 2
print(self + export)
```

Prints:

```text
3
```

Refused, `C107`:

```codi
let match = 5
```

### 104 Lines

The end of a line ends a statement. `;` does the same, so several can stand in one line. A line goes on in the next one

- inside `( )` and `[ ]`,
- after a sign that asks for more, such as `,`, `=`, `+` or `{`, and after `and`, `or` and `not`,
- if the next line starts with a dot.

A line does not go on after `)`, `]`, `}`, `!` or `?`. How far lines are moved in has no meaning.

Works:

```codi
let total = 1 +
    2
let name = " Ada "
    .trim()
let list = [
    1
    , 2
]
let a = 5; let b = 6
print("{total} {name} {list.len} {a + b}")
```

Prints:

```text
3 Ada 2 11
```

Refused, `C103`:

```codi
let total = 1
    + 2
```

Refused, `C105`:

```codi
let a = 5 let b = 6
```

### 105 Brackets

Every `(`, `[` and `{` is closed by its partner, in the right order.

Works:

```codi
print([(1 + 2) * 3][0])
```

Prints:

```text
9
```

Refused, `C101`:

```codi
print((1 + 2]
```

### 106 Whole numbers

A whole number is written with digits. `0x` starts a number in base 16 and `0b` one in base 2. `_` may stand between digits and has no meaning. The largest is 9223372036854775807. A minus in front is an [operator](#501-which-operator-comes-first), so the smallest number has to be worked out.

Works:

```codi
print("{1_000} {0xff} {0b1010} {007}")
print(-9223372036854775807 - 1)
```

Prints:

```text
1000 255 10 7
-9223372036854775808
```

Refused, `C112`:

```codi
print(9223372036854775808)
```

### 107 Decimal numbers

A decimal number has digits on both sides of its point, or an exponent with a small `e`, or both. It is rounded to the nearest number that a [Float](#301-the-basic-types) can hold.

Works:

```codi
print("{1.5} {2e3} {25e-1} {1_000.5}")
```

Prints:

```text
1.5 2000.0 2.5 1000.5
```

Refused, `C202`:

```codi
print(1.e3)
```

Refused, `C112`:

```codi
print(1e999)
```

### 108 Text

A text stands between two `"` in one line. These signs have a meaning after a backslash:

| Written | Stands for |
| --- | --- |
| `\n` | A new line |
| `\t` | A tab |
| `\r` | A carriage return |
| `\0` | A byte with the value 0 |
| `\"`, `\\`, `\{`, `\}` | The sign itself |
| `\u{e9}` | The character with this number in Unicode, in one to six digits from 0 to f |

A `}` alone needs no backslash.

Works:

```codi
print("Grüße\t\"Ada\"\\ \{x\} }")
print("a\0b".len)
print("caf\u{e9} \u{1F600}")
```

Prints:

```text
Grüße	"Ada"\ {x} }
3
café 😀
```

Refused, `C110`:

```codi
print("hello)
```

Refused, `C111`:

```codi
print("C:\path")
```

### 109 Values in text

`{ }` in a text holds one value, which is [turned into text](#510-turning-values-into-text). It can be any expression that fits in the line, also one with texts of its own.

Works:

```codi
let names = ["Ada", "Bo"]
print("{names.len} names: {names.join(" and ")}, {"in{"side"}"}")
```

Prints:

```text
2 names: Ada and Bo, inside
```

Refused, `C114`:

```codi
print("{1 2}")
```

Refused, `C103`:

```codi
print("{}")
```

### 110 Signs

These signs have a meaning: `( ) [ ] { } , : ; . .. = == != < <= > >= + - * / % & | ^ << >> += -= *= /= -> => ! ?`. All others can only stand in texts and comments. Spaces and tabs only keep things apart.

Works:

```codi
print( 1+2 *3 )
```

Prints:

```text
7
```

Refused, `C113`:

```codi
let price = 5 $
```

### 111 How deep code can go

Brackets, blocks, operators in front of a value and types fit into each other up to 200 levels deep. Up to 500 calls, fields and positions follow one another. That is so on every computer, and keeps the compiler from running out of room.

Works:

```codi
print(((((((((1 + 1)))))))))
```

Prints:

```text
2
```

Refused, `C115`: see [not_too_deep.codi](../tests/fail/not_too_deep.codi) and [calls_in_a_row.codi](../tests/fail/calls_in_a_row.codi).

### 112 Hidden characters

Some characters can't be seen, but change how the text around them looks: they move the cursor, or turn the direction of writing. With them, code could look harmless and do something else. So they are refused everywhere in a file, also in texts and comments. These are the characters below U+0020 except tab and the end of a line, U+007F to U+009F, U+2028 to U+202E and U+2066 to U+2069. A text can hold them as `\u{202e}`. Languages that are written from right to left don't need them.

Works:

```codi
// שלום
print("\u{1b}[1mbold\u{1b}[0m".len)
```

Prints:

```text
12
```

Refused, `C122`: see [hidden_direction.codi](../tests/fail/hidden_direction.codi) and [hidden_in_comment.codi](../tests/fail/hidden_in_comment.codi).

## 2. What a file holds

### 201 Declarations

A file is a list of declarations: `use`, `fn`, `struct`, `enum`, `interface`, `const` and `test`. Each ends with its line. Their order has no meaning: a function can use what is declared further down.

Works:

```codi
fn main() uses io { print(double(LIMIT)) }

fn double(n: Int) -> Int = n * 2

const LIMIT = 21
```

Prints:

```text
42
```

Refused, `C106`:

```codi
let total = 5

fn main() {}
```

### 202 Every name once

A file declares every type, interface, function and constant once. The fields of a struct and the variants of an enum differ in their names as well. Functions, constants and variables are looked up separately from each other: `a` is a variable or constant, and `a()` a function, unless `a` is a variable that holds one. A type and an interface can't share a name.

Works:

```codi
const size = 5

fn size() -> Int = 6

fn main() uses io { print("{size} {size()}") }
```

Prints:

```text
5 6
```

Refused, `C203`:

```codi
fn twice(n: Int) -> Int = n * 2

fn twice(t: Text) -> Text = t + t

fn main() {}
```

### 203 Built-in names

The names of the built-in functions can't be declared again: `print`, `print_error`, `clock_ms`, `read_file`, `write_file`, `sqrt`, `to_float`, `to_int`, `text`, `secret`, `expose`, `wrap_add` and `wrap_mul`. The same goes for the names of the built-in types `Int`, `Float`, `Bool`, `Text`, `List`, `Secret`, `Nothing` and `Self`. Variables may have such a name.

What else is [always there](#what-is-always-there), such as `Map`, can be declared anew. In that file, the new one counts.

Works:

```codi
struct Map { width: Int }

fn main() uses io {
    let text = Map { width: 5 }
    print(text.width)
}
```

Prints:

```text
5
```

Refused, `C204`:

```codi
fn print(t: Text) {}

fn main() {}
```

### 204 Functions

A function has a name, parameters with their types, and after `->` the type of its result. Its body is a [block](#512-blocks-as-values), or `=` and one expression, whose value is the result. Without `->` it gives nothing back.

A name such as `Point.sum` makes it one of the [functions of a type](#517-calling-a-function-on-a-value).

Works:

```codi
fn add(a: Int, b: Int) -> Int = a + b

fn greet(name: Text) uses io {
    print("Hello {name}")
}

fn main() uses io {
    greet("Ada")
    print(add(2, 3))
}
```

Prints:

```text
Hello Ada
5
```

Refused, `C102`:

```codi
fn add(a, b) = a + b

fn main() {}
```

### 205 Calls

A call gives a value for every parameter, in their order, each with exactly the type that is asked for.

Works:

```codi
fn half(n: Float) -> Float = n / 2.0

fn main() uses io { print(half(3.0)) }
```

Prints:

```text
1.5
```

Refused, `C306`:

```codi
fn half(n: Float) -> Float = n / 2.0

fn main() uses io { print(half()) }
```

Refused, `C301`:

```codi
fn half(n: Float) -> Float = n / 2.0

fn main() uses io { print(half(3)) }
```

### 206 The start of a program

A program starts at `main` in the main file. `main` takes no parameters. It gives back nothing, an `Int`, `!` or `Int!`. The `Int` is the exit code, of which the system gets the lowest 8 bits. Without one, the exit code is 0. If `main` fails, the program writes the error and ends with 1. A file without `main` can be checked and tested, but not run.

Works, and ends with 7:

```codi
fn main() -> Int uses io {
    print("ends with 7")
    return 7
}
```

Prints:

```text
ends with 7
```

Fails, `codi: error: no more paper`:

```codi
fn main() -> ! {
    fail "no more paper"
}
```

Refused, `C209`:

```codi
fn main(name: Text) {}
```

### 207 Constants

A constant is a plain number, a text without values, `true` or `false`. A number may have a minus in front. Its type is that of the value.

Works:

```codi
const LOWEST = -5
const GREETING = "Hello\n"

fn main() uses io { print("{GREETING}{LOWEST}") }
```

Prints:

```text
Hello
-5
```

Refused, `C314`:

```codi
const DAY = 24 * 60

fn main() {}
```

### 208 Files built into the program

`embed("page.html")` as the whole value of a constant is the text of that file, which the compiler reads. The path starts at the folder of the file it is written in, and does not lead out of it.

Works:

```codi
// page.html
<p>Hello</p>
// main.codi
const PAGE = embed("page.html")

fn main() uses io { print(PAGE.trim()) }
```

Prints:

```text
<p>Hello</p>
```

Refused, `C803`:

```codi
const PAGE = embed("../page.html")

fn main() {}
```

### 209 Tests

`test` has a name in quotes and a block. `codi test` runs the tests of the file that it is given, in their order. In a program they do nothing. A test fails with its first `expect` that is false, or like a [function that can fail](#601-functions-that-can-fail).

`expect` also works in any other function that can fail.

Tested, with `codi test`:

```codi
test "numbers" {
    expect 1 + 1 == 2
}

test "wrong" {
    let n = 5
    expect n == 6
}

fn main() {}
```

Prints:

```text
ok    numbers
FAIL  wrong
        line 7: expected n == 6
2 test(s) run
```

Refused, `C502`:

```codi
fn check(n: Int) {
    expect n > 0
}

fn main() {}
```

Refused, `C118`:

```codi
test numbers {}

fn main() {}
```

### 210 Functions for other languages

`export fn` in the main file lets [other languages](LIBRARIES.md) call a function. Inside Codi it is an ordinary one. In other files, `export` is the same as `pub`. Its parameters and result are Int, Float, Bool, Text, or structs and enums of the main file.

Works:

```codi
export fn add(a: Int, b: Int) -> Int = a + b

fn main() uses io { print(add(1, 2)) }
```

Prints:

```text
3
```

Refused, `C901`:

```codi
export fn total(l: List[Int]) -> Int = l.fold(0, fn(a, b) = a + b)

fn main() {}
```

Refused, `C120`:

```codi
pub export fn one() -> Int = 1

fn main() {}
```

## 3. Types

### 301 The basic types

| Type | Holds |
| --- | --- |
| `Int` | A whole number from -9223372036854775808 to 9223372036854775807 |
| `Float` | A decimal number with 64 bits, as IEEE 754 describes it: about 16 digits, and also infinity and "not a number" |
| `Bool` | `true` or `false` |
| `Text` | A row of bytes, usually UTF-8. It can hold any bytes |

Every value has one type, which is known while compiling.

Works:

```codi
let count: Int = 3
let price: Float = 2.5
let open: Bool = true
let name: Text = "Ada"
print("{count} {price} {open} {name}")
```

Prints:

```text
3 2.5 true Ada
```

Refused, `C301`:

```codi
let count: Int = "3"
```

### 302 Nothing is converted by itself

A value never turns into one of another type unless the code says so. For that there are [`to_float` and `to_int`](#518-whole-and-decimal-numbers-into-each-other), and [`text`](#510-turning-values-into-text).

Works:

```codi
print(to_float(3) * 1.5)
```

Prints:

```text
4.5
```

Refused, `C302`:

```codi
print(3 * 1.5)
```

### 303 Lists

`List[Int]` is a row of values of one type. `[1, 2, 3]` lists them, and `[0; 5]` is the same value five times. Positions start at 0. A list with a size below 0 [stops](#606-what-stops-a-program) the program.

Works:

```codi
let names = ["Ada", "Bo"]
let rows = [[0; 3]; 2]
print("{names.len} {rows.len} {rows[1].len}")
```

Prints:

```text
2 2 3
```

Refused, `C301`:

```codi
let mixed = [1, "two"]
```

Stops, `invalid list size`:

```codi
let size = -1
print([0; size].len)
```

### 304 Structs

A struct has fields with a name and a type. A value is made with its name and all its fields, in any order. Between the fields of a value stands a comma.

A name without small letters, such as `IO`, can't be followed by empty braces, because `if a > IO { }` would have two meanings. So a struct without fields needs a small letter in its name.

Works:

```codi
struct Point { x: Int, y: Int }

struct Empty {}

fn main() uses io {
    let p = Point { y: 2, x: 1 }
    print("{p.x} {p.y} {Empty {} == Empty {}}")
}
```

Prints:

```text
1 2 true
```

Refused, `C307`:

```codi
struct Point { x: Int, y: Int }

fn main() uses io { print(Point { x: 1 }.x) }
```

Refused, `C105`:

```codi
struct Point { x: Int y: Int }

fn main() {}
```

### 305 Enums

An enum is one of several variants, and has at least one. A variant can hold values. It is always written with the name of its enum.

Works:

```codi
enum Shape { Dot, Circle(Float), Box(Float, Float) }

fn main() uses io {
    let shape = Shape.Box(2.0, 3.0)
    print(match shape { Dot => 0.0, Circle(r) => r * r * 3.14, Box(a, b) => a * b })
}
```

Prints:

```text
6.0
```

Refused, `C306`:

```codi
enum Shape { Dot, Circle(Float) }

fn main() uses io { print(Shape.Circle == Shape.Dot) }
```

Refused, `C308`:

```codi
enum Shape { Dot, Circle(Float) }

fn main() uses io { print(Circle(1.0) == Shape.Dot) }
```

Refused, `C315`:

```codi
enum Shape {}

fn main() {}
```

### 306 Types inside themselves

A variant can hold values of its own enum, and a struct can hold a list or an `Option` of itself. A struct that holds itself directly, or by way of other structs, would never end.

Works:

```codi
enum Tree { Leaf, Node(Tree, Int, Tree) }

fn sum(t: Tree) -> Int = match t { Leaf => 0, Node(a, n, b) => sum(a) + n + sum(b) }

fn main() uses io {
    let small = Tree.Node(Tree.Leaf, 2, Tree.Leaf)
    print(sum(Tree.Node(small, 3, small)))
}
```

Prints:

```text
7
```

Refused, `C312`:

```codi
struct Person { name: Text, boss: Person }

fn main() {}
```

### 307 Values that may be missing

`Text?` is short for `Option[Text]`, an enum with the variants `Some` and `None` that is always there. There is no other way for a value to be missing. A value that may be missing is not a value of its type.

Works:

```codi
fn first_word(t: Text) -> Text? = t.split(" ").first()

fn main() uses io {
    print(first_word("hello there").otherwise("nothing"))
    let none: Int? = Option.None
    print(match none { Some(n) => n, None => -1 })
}
```

Prints:

```text
hello
-1
```

Refused, `C301`:

```codi
let ages = [36, 41]
let first: Int = ages.first()
```

### 308 Types of functions

`fn(Int, Text) -> Bool` is the type of a [function as a value](#703-functions-without-a-name). A result that can fail is part of the type. Functions can't be compared or turned into text.

Works:

```codi
let steps: List[fn(Int) -> Int] = [fn(n) = n + 1, fn(n) = n * 10]
print(steps[1](steps[0](1)))
```

Prints:

```text
20
```

Refused, `C302`:

```codi
let a = fn() = 1
print(a == a)
```

### 309 No value

A function without `->` gives nothing back. `-> Nothing` says the same. `Nothing` is not the type of any value, so it only stands right after `->`.

Works:

```codi
fn greet() -> Nothing uses io { print("hello") }

fn main() uses io { greet() }
```

Prints:

```text
hello
```

Refused, `C310`:

```codi
let nothing = print("hello")
```

Refused, `C310`:

```codi
let list: List[Nothing] = []
```

### 310 Types that nobody writes

The type of a variable is that of its value. Where a type is asked for, it also says what `[]`, `Option.None` or `Map.new()` mean. If nothing says it, it has to be written down.

Works:

```codi
var names: List[Text] = []
names.push("Ada")
names = []
let ages: Map[Text, Int] = Map.new()
print("{names.len} {ages.len} {["a"] == []}")
```

Prints:

```text
0 0 false
```

Refused, `C305`:

```codi
let names = []
```

### 311 A copy is a value of its own

Every value stands for itself. After `let b = a`, a change to `a` never reaches `b`. The same goes for values that are handed to a function, stored in a field or a list, or given back. There are no references. How this is done without copying each time is told in [Memory](MEMORY.md).

There is nothing to refuse here.

Works:

```codi
struct Team { names: List[Text] }

fn main() uses io {
    var names = ["Ada"]
    let team = Team { names: names }
    names.push("Bo")
    var other = team
    other.names[0] = "Cy"
    print("{names.len} {team.names.len} {team.names[0]} {other.names[0]}")
}
```

Prints:

```text
2 1 Ada Cy
```

## 4. Statements

### 401 Variables

`let` names a value for good. `var` makes a variable that can change. Both need a value at once, so there is no variable without one.

Works:

```codi
let fixed = 5
var count = 1
count = count + fixed
print(count)
```

Prints:

```text
6
```

Refused, `C401`:

```codi
let fixed = 5
fixed = 6
```

Refused, `C102`:

```codi
var count: Int
```

### 402 Where a name counts

A variable counts from its declaration to the end of its block. In one block a name can be declared once. A block inside may use the name for something else, which does not touch the one outside. The parameters of a function count in its whole body, and can be covered there as well.

Works:

```codi
fn next(n: Int) -> Int {
    let n = n + 1
    return n
}

fn main() uses io {
    let a = 1
    {
        let a = 2
        print(a)
    }
    print("{a} {next(5)}")
}
```

Prints:

```text
2
1 6
```

Refused, `C203`:

```codi
let a = 1
let a = 2
```

Refused, `C201`:

```codi
if true {
    let a = 1
}
print(a)
```

### 403 A name for what is not needed

`_` takes a value that nobody needs. It can be used any number of times and never read.

Works:

```codi
fn second(_: Int, _: Int, n: Int) -> Int = n

fn main() uses io {
    let _ = second(1, 2, 3)
    let _ = 5
    for _ in 0..2 { print("again") }
}
```

Prints:

```text
again
again
```

Refused, `C201`:

```codi
let _ = 5
print(_)
```

### 404 Changing a value

`=` gives a new value to a variable, a field of it or a position in its list, as deep as needed. `+=`, `-=`, `*=` and `/=` work with the value that is there. The new value has the same type. What stands on the right is worked out first, and then the place.

Works:

```codi
struct Board { cells: List[List[Int]], moves: Int }

fn main() uses io {
    var board = Board { cells: [[0; 2]; 2], moves: 0 }
    board.cells[1][0] = 7
    board.cells[1][0] *= 2
    board.moves += 1
    var name = "Ada"
    name += "!"
    print("{board.cells[1][0]} {board.cells[0][0]} {board.moves} {name}")
}
```

Prints:

```text
14 0 1 Ada!
```

Refused, `C301`:

```codi
var count = 1
count = "two"
```

Refused, `C401`:

```codi
1 + 2 = 3
```

### 405 Adding to a list and taking from it

`push` adds a value at the end of a list that can change. `pop` takes the last one away and gives it back. An empty list has none, which [stops](#606-what-stops-a-program) the program.

Works:

```codi
var list = [1, 2]
list.push(3)
let last = list.pop()
print("{last} {list.len}")
```

Prints:

```text
3 2
```

Refused, `C401`:

```codi
let list = [1, 2]
list.push(3)
```

Stops, `index outside the list`:

```codi
var list: List[Int] = []
print(list.pop())
```

### 406 `while`

`while` runs its block as long as its condition is true, and looks before each round. If that never changes, the program never gets past it, whether the loop does something that can be seen or not.

Works:

```codi
var n = 100
while n > 10 { n /= 2 }
print(n)
```

Prints:

```text
6
```

Refused, `C301`:

```codi
var n = 3
while n { n -= 1 }
```

### 407 `for` over numbers

`for i in a..b` goes through the whole numbers from `a` up to `b`, without `b` itself. Both ends are worked out once, before the first round. If `a` is not below `b`, there is no round. `i` can't be changed. A range is not a value, and only stands here.

Works:

```codi
var end = 3
for i in 1..end {
    end = 10
    print(i)
}
for i in 5..2 { print("never {i}") }
```

Prints:

```text
1
2
```

Refused, `C401`:

```codi
for i in 0..3 { i = 5 }
```

Refused, `C408`:

```codi
for i in 5 { print(i) }
```

### 408 `for` over a list

`for x in list` goes through the values from the first to the last. While it reads a variable, that variable can't change.

Works:

```codi
var total = 0
for n in [1, 2, 3] { total += n }
print(total)
```

Prints:

```text
6
```

Refused, `C403`:

```codi
var list = [1, 2, 3]
for n in list { list.push(n) }
```

### 409 `break` and `continue`

`break` leaves the innermost loop. `continue` goes on with its next round. A [function without a name](#703-functions-without-a-name) is not part of the loop it stands in.

Works:

```codi
for i in 0..10 {
    if i == 1 { continue }
    if i == 3 { break }
    print(i)
}
```

Prints:

```text
0
2
```

Refused, `C409`:

```codi
if true { break }
```

### 410 `return`

`return` ends the function and gives back its value. In a function that gives nothing back, it stands alone. In one that can fail, the value may also be the result of another function that can fail in the same way.

Works:

```codi
fn grade(n: Int) -> Text {
    if n > 50 { return "good" }
    return "try again"
}

fn number(t: Text) -> Int! {
    return t.parse_int()
}

fn main() uses io {
    print(grade(60))
    print(number("x") catch -1)
}
```

Prints:

```text
good
-1
```

Refused, `C301`:

```codi
fn grade(n: Int) -> Text {
    return n
}

fn main() {}
```

### 411 Every way ends with a value

If a function gives something back, no way through it may reach the end without a `return` or `fail`. The compiler looks at `if`, `match` and `while true` without a `break`. It does not work out whether a condition can be false.

Works:

```codi
fn sign(n: Int) -> Int {
    if n < 0 { return -1 } else if n == 0 { return 0 } else { return 1 }
}

fn first_square(above: Int) -> Int {
    var n = 0
    while true {
        if n * n > above { return n * n }
        n += 1
    }
}

fn main() uses io { print("{sign(-5)} {first_square(50)}") }
```

Prints:

```text
-1 64
```

Refused, `C407`:

```codi
fn sign(n: Int) -> Int {
    if n < 0 { return -1 }
}

fn main() {}
```

### 412 Values that nobody uses

A line that only works out a value and drops it is refused. The result of a call may be dropped, except for an [error](#602-errors-have-to-be-handled).

Works:

```codi
fn shout(t: Text) -> Int uses io {
    print(t + "!")
    return t.len
}

fn main() uses io { shout("hello") }
```

Prints:

```text
hello!
```

Refused, `C311`:

```codi
let n = 5
n + 1
```

### 413 Lines that can never run

Nothing may follow a `return`, `fail`, `break` or `continue` in its block, a loop without an end, or an `if` or `match` that leaves on every way.

Works:

```codi
fn half(n: Int) -> Int! {
    if n % 2 == 1 { fail "{n} is odd" }
    return n / 2
}

fn main() uses io { print(half(4) catch 0) }
```

Prints:

```text
2
```

Refused, `C406`:

```codi
fn half(n: Int) -> Int {
    return n / 2
    let done = true
}

fn main() {}
```

## 5. Expressions

### 501 Which operator comes first

From the strongest to the weakest. Operators in one row are worked out from left to right.

| Operators | Meaning |
| --- | --- |
| `a.b` `a(b)` `a[b]` | Fields, calls and positions |
| `-a` `try a` | In front of a value |
| `*` `/` `%` | |
| `+` `-` | |
| `<<` `>>` | Moving bits |
| `&` | |
| `\|` `^` | |
| `==` `!=` `<` `<=` `>` `>=` | Only one of them, without brackets |
| `not a` | |
| `and` | |
| `or` | |
| `a catch b` | [Errors](#604-catch-with-a-value) |

Works:

```codi
print(1 + 2 * 3 - 4 / 2 % 3 << 1)
print("{6 & 3 | 8} {1 | 2 == 3} {not true == false} {-[2, 3].len}")
```

Prints:

```text
10
10 true true -2
```

Refused, `C116`:

```codi
let n = 5
print(1 < n < 10)
```

### 502 Whole numbers

`+`, `-`, `*`, `/` and `%` take two Int and give one. `/` drops the fraction, toward zero, and `%` is what is left over, with the sign of the left side: `a == a / b * b + a % b`. A result that does not fit, and a division by zero, [stop](#606-what-stops-a-program) the program. `wrap_add` and `wrap_mul` go on from the other end instead.

Works:

```codi
print("{7 / 2} {-7 / 2} {7 % 3} {-7 % 3} {7 % -3}")
print(wrap_add(9223372036854775807, 1))
```

Prints:

```text
3 -3 1 -1 1
-9223372036854775808
```

Stops, `integer overflow`:

```codi
let big = 9223372036854775807
print(big + 1)
```

Stops, `division by zero`:

```codi
let zero = 0
print(5 % zero)
```

Refused, `C302`:

```codi
print(5 + true)
```

### 503 Decimal numbers

`+`, `-`, `*` and `/` take two Float and give one. Each step is rounded on its own to the nearest Float, so every device gives the same number. Nothing stops the program: a result that is too large becomes infinity, and one without a meaning becomes "not a number".

Works:

```codi
print("{0.1 + 0.2} {1.0 / 0.0} {-1.0 / 0.0} {0.0 / 0.0}")
```

Prints:

```text
0.30000000000000004 Infinity -Infinity NaN
```

Refused, `C302`:

```codi
print(5.5 % 2.0)
```

### 504 Bits

`&`, `|` and `^` combine the 64 bits of two Int. `<<` and `>>` move them by 0 to 63 places. Bits that leave on one side are lost, and `>>` keeps the sign. Any other number of places stops the program.

Works:

```codi
print("{6 & 3} {6 | 3} {6 ^ 3} {1 << 10} {-8 >> 1} {1 << 63}")
```

Prints:

```text
2 7 5 1024 -4 -9223372036854775808
```

Stops, `shift amount outside 0..63`:

```codi
let places = 64
print(1 << places)
```

Refused, `C302`:

```codi
print(true & false)
```

### 505 Equal or not

`==` and `!=` compare two values of the same type. Lists are equal if they have the same values in the same order. Structs are equal if all fields are, and enums if they are the same variant with equal values. "Not a number" is not equal to anything, not even to itself.

A [Secret](#907-secrets), a function and whatever holds one of them can't be compared.

Works:

```codi
struct Point { x: Int, y: Int }

fn main() uses io {
    let p = Point { x: 1, y: 2 }
    let none = 0.0 / 0.0
    print("{p == Point { x: 1, y: 2 }} {[1, 2] == [2, 1]} {"a" != "b"} {none == none}")
}
```

Prints:

```text
true false true false
```

Refused, `C303`:

```codi
struct Job { name: Text, work: fn() -> Int }

fn main() uses io {
    let job = Job { name: "a", work: fn() = 1 }
    print(job == job)
}
```

### 506 Smaller and larger

`<`, `<=`, `>` and `>=` work for Int, Float and Text, and for types that [promise `Order`](#808-show-and-order). Texts are compared byte by byte, and a text comes before a longer one that starts with it. "Not a number" is neither smaller nor larger than anything.

Works:

```codi
print("{1 < 2} {"Zoe" < "ada"} {"ab" < "abc"} {0.0 / 0.0 < 1.0}")
```

Prints:

```text
true true true false
```

Refused, `C303`:

```codi
struct Point { x: Int }

fn main() uses io { print(Point { x: 1 } < Point { x: 2 }) }
```

### 507 `and`, `or` and `not`

They take and give Bool. `and` looks at its right side only if the left one is true, and `or` only if the left one is false.

Works:

```codi
fn say(t: Text, answer: Bool) -> Bool uses io {
    print(t)
    return answer
}

fn main() uses io {
    print(say("a", false) and say("b", true))
    print(say("c", true) or say("d", true))
}
```

Prints:

```text
a
false
c
true
```

Refused, `C301`:

```codi
print(1 and true)
```

### 508 Joining texts

`+` joins two texts. For everything else there is `{ }` [in a text](#109-values-in-text).

Works:

```codi
print("Ada" + " " + "Lovelace")
```

Prints:

```text
Ada Lovelace
```

Refused, `C302`:

```codi
print("Age: " + 36)
```

### 509 `if`

`if` runs one of its blocks. The braces are always needed. With `else`, it can also be a value: that of the last line of the block that ran. Then all blocks give the same type, except those that leave with `return`, `fail`, `break` or `continue`.

Works:

```codi
fn size(n: Int) -> Text {
    let word = if n < 10 { "small" } else if n < 100 { "large" } else { return "too large" }
    return "a {word} number"
}

fn main() uses io {
    print(size(5))
    print(size(500))
}
```

Prints:

```text
a small number
too large
```

Refused, `C404`:

```codi
let word = if true { "yes" } else { 0 }
```

Refused, `C404`:

```codi
let word = if true { "yes" }
```

Refused, `C301`:

```codi
if 1 { print("yes") }
```

### 510 Turning values into text

`{ }` in a text, `text(x)`, `print(x)` and `print_error(x)` turn Int, Float, Bool and types that [promise `Show`](#808-show-and-order) into text. A Float gets the fewest digits that give back exactly the same number, and always a point or an exponent.

Works:

```codi
print("{-5} {true} {5.0} {0.1} {1e21} {0.0000001}")
print(text(12) + "!")
```

Prints:

```text
-5 true 5.0 0.1 1e+21 1e-7
12!
```

Refused, `C304`:

```codi
print([1, 2])
```

### 511 `match`

`match` looks at an Int, Bool, Text or enum. It runs the first arm whose [pattern](#513-patterns) fits. The arms have to cover every value. An arm ends with its line or with a comma. As a value, `match` follows the same rules as `if`.

Works:

```codi
fn name(n: Int) -> Text = match n {
    0 => "none"
    1 => "one"
    _ => "many"
}

fn main() uses io {
    print("{name(1)} {name(5)}")
    match true { true => print("yes"), false => print("no") }
}
```

Prints:

```text
one many
yes
```

Refused, `C405`:

```codi
enum Light { Red, Green }

fn main() uses io {
    match Light.Red { Red => print("stop") }
}
```

Refused, `C408`:

```codi
match 1.5 { _ => print("a number") }
```

### 512 Blocks as values

A block is a list of statements in `{ }`. Where a value is expected, a block gives that of its last line.

Works:

```codi
let area = {
    let side = 4
    side * side
}
print(area)
```

Prints:

```text
16
```

Refused, `C310`:

```codi
let area = { let side = 4 }
```

### 513 Patterns

| Pattern | Fits |
| --- | --- |
| `5`, `-5`, `"text"`, `true` | This value |
| `Red` | This variant, if it holds nothing |
| `Circle(r)`, `Box(_, b)` | This variant. The names stand for its values, and `_` for one that is not needed |
| `_` | Everything |

A pattern has no name of its enum in front, no patterns inside, and is never a variable that exists. No pattern may stand twice, and none after `_`.

Works:

```codi
enum Shape { Dot, Circle(Int), Box(Int, Int) }

fn width(s: Shape) -> Int = match s { Dot => 0, Circle(r) => r * 2, Box(w, _) => w }

fn main() uses io { print("{width(Shape.Circle(4))} {width(Shape.Box(3, 9))}") }
```

Prints:

```text
8 3
```

Refused, `C406`:

```codi
match 5 { 1 => print("a"), 1 => print("b"), _ => print("c") }
```

Refused, `C117`:

```codi
let limit = 5
match 5 { limit => print("a"), _ => print("b") }
```

Refused, `C306`:

```codi
enum Shape { Dot, Circle(Int) }

fn main() uses io {
    match Shape.Dot { Circle => print("round"), Dot => print("dot") }
}
```

### 514 Positions in a list

`list[i]` is the value at position `i`. A position below 0 or not below the length stops the program. A text can't be read this way: use `t.slice(from, to)` or `t.byte(i)`.

Works:

```codi
let names = ["Ada", "Bo"]
print(names[names.len - 1])
```

Prints:

```text
Bo
```

Stops, `index outside the list`:

```codi
let names = ["Ada", "Bo"]
print(names[2])
```

Refused, `C309`:

```codi
print("Ada"[0])
```

### 515 Fields and `len`

`value.name` is a field of a struct. `.len` is the number of values in a list, or of bytes in a text. If a type has a function `len` with no other parameter, `.len` calls it, as with `Map` and `Set`.

Works:

```codi
struct Queue { waiting: List[Text] }

fn Queue.len(q: Queue) -> Int = q.waiting.len

fn main() uses io {
    let q = Queue { waiting: ["Ada", "Bo"] }
    print("{q.waiting.len} {q.len} {"Grüße".len}")
}
```

Prints:

```text
2 2 7
```

Refused, `C202`:

```codi
let names = ["Ada"]
print(names.size)
```

### 516 From left to right

The parts of an expression are worked out from left to right: both sides of an operator, the values of a call, a list or a struct, each as written. In a call, the values come first, and then the places that it [changes](#701-changing-what-the-caller-has).

There is nothing to refuse here.

Works:

```codi
struct Pair { a: Int, b: Int }

fn say(n: Int) -> Int uses io {
    print(n)
    return n
}

fn main() uses io {
    let p = Pair { b: say(1), a: say(2) }
    print(say(3) - say(4) * p.a)
}
```

Prints:

```text
1
2
3
4
-5
```

### 517 Calling a function on a value

`x.f(y)` means `f(x, y)` for the first of these that exists:

1. what is built in: `push`, `pop` and `join` of a list, and `slice`, `byte`, `trim`, `find`, `split`, `parse_int` and `parse_float` of a text,
2. a function `f` of the type itself, as in `fn Point.f(p: Point)`,
3. a field `f` that holds a function; this one gets only `y`,
4. a function `f` in this file whose first parameter takes `x`,
5. a shared function `f` in the file that declares the type.

`Point.f(x, y)` also works.

Works:

```codi
struct Point { x: Int, y: Int }

fn Point.sum(p: Point) -> Int = p.x + p.y

fn double(n: Int) -> Int = n * 2

fn main() uses io {
    let p = Point { x: 1, y: 2 }
    print("{p.sum()} {Point.sum(p)} {p.sum().double()}")
}
```

Prints:

```text
3 3 6
```

Refused, `C202`:

```codi
let n = 5
print(n.double())
```

### 518 Whole and decimal numbers into each other

`to_float(n)` gives the nearest Float. `to_int(x)` drops the fraction, toward zero. If the result does not fit in an Int, or is "not a number", the program stops.

Works:

```codi
print("{to_float(7) / 2.0} {to_int(3.99)} {to_int(-3.99)}")
print(to_int(-9223372036854775808.0))
```

Prints:

```text
3.5 3 -3
-9223372036854775808
```

Stops, `Float does not fit in Int`:

```codi
let huge = 1e30
print(to_int(huge))
```

Refused, `C301`:

```codi
print(to_int("5"))
```

## 6. Errors

### 601 Functions that can fail

A `!` after the result says that a function can fail: `-> Int!`, or `-> !` if it gives nothing back. `fail` ends it with an error, which is a text.

Works:

```codi
fn half(n: Int) -> Int! {
    if n % 2 == 1 { fail "{n} is odd" }
    return n / 2
}

fn main() uses io {
    print(half(7) catch why {
        print(why)
        0
    })
}
```

Prints:

```text
7 is odd
0
```

Refused, `C502`:

```codi
fn half(n: Int) -> Int {
    if n % 2 == 1 { fail "odd" }
    return n / 2
}

fn main() {}
```

### 602 Errors have to be handled

What can fail is not a value yet. `try` or `catch` makes it one. Nothing else can be done with it, and it can't be left out.

Works:

```codi
print("12".parse_int() catch 0)
```

Prints:

```text
12
```

Refused, `C501`:

```codi
let n = "12".parse_int()
```

Refused, `C501`:

```codi
fn save() -> ! { fail "no room" }

fn main() { save() }
```

### 603 `try`

`try` gives the value, or ends the function with the same error. So the function has to be one that can fail. `try` takes the value right behind it, with its fields and calls: `try a.b() + 1` is `(try a.b()) + 1`.

Works:

```codi
fn sum(a: Text, b: Text) -> Int! = try a.parse_int() + try b.parse_int()

fn main() uses io {
    print(sum("1", "2") catch -1)
    print(sum("1", "x") catch -1)
}
```

Prints:

```text
3
-1
```

Refused, `C502`:

```codi
fn sum(a: Text, b: Text) -> Int = try a.parse_int() + try b.parse_int()

fn main() {}
```

Refused, `C503`:

```codi
fn one() -> Int! = try 1

fn main() {}
```

### 604 `catch` with a value

`a catch b` is the value of `a`, or `b` if `a` failed. `b` is worked out only then. It has the type of the value, and can't fail itself. `catch` is the weakest operator, so everything on its left belongs to `a`.

Works:

```codi
print("x".parse_int() catch 1 + 1)
print(("5".parse_int() catch 0) + 1)
```

Prints:

```text
2
6
```

Refused, `C503`:

```codi
print(5 catch 0)
```

Refused, `C301`:

```codi
print("5".parse_int() catch "none")
```

### 605 `catch` with a block

`catch name { ... }` runs the block if there is an error, and `name` is its text. The name can be left out. The block ends with a value, or leaves with `return`, `fail`, `break` or `continue`. After something that gives nothing back, the block is an ordinary one, and nothing uses the value of its last line.

Works:

```codi
fn read(t: Text) -> Text {
    let n = t.parse_int() catch why { return "wrong: {why}" }
    return "right: {n}"
}

fn check(n: Int) -> ! {
    if n > 5 { fail "too large" }
}

fn main() uses io {
    print(read("5"))
    print(read("five"))
    check(7) catch { print("caught") }
}
```

Prints:

```text
right: 5
wrong: 'five' is not a whole number
caught
```

Refused, `C504`:

```codi
let n = "x".parse_int() catch why { print(why) }
```

Refused, `C311`:

```codi
fn save() -> ! { fail "no room" }

fn main() { save() catch { 1 + 1 } }
```

### 606 What stops a program

A mistake in the program itself ends it at once: a whole number that does not fit, a division by zero, a position outside a list. It writes the reason with the file and line, and ends with exit code 101. `catch` does not see it, because the program is wrong, and not what it was given. Only [`tasks.alone`](TASKS.md) and [callers in other languages](LIBRARIES.md#when-something-goes-wrong) get it as an error.

What was printed before stays. A function that calls itself without end is stopped by the system.

Works:

```codi
fn share(total: Int, people: Int) -> Int! {
    if people == 0 { fail "nobody is here" }
    return total / people
}

fn main() uses io { print(share(10, 0) catch 0) }
```

Prints:

```text
0
```

Stops, `division by zero`:

```codi
fn share(total: Int, people: Int) -> Int! = total / people

fn main() uses io { print(share(10, 0) catch 0) }
```

## 7. Functions that change things, and functions as values

### 701 Changing what the caller has

A function can change a value of its caller only if both say `var`: the parameter, and the call. When [called on a value](#517-calling-a-function-on-a-value), the value needs no `var`. It has to be a variable that can change, or a field or position in one. A change is there at once, also if the function fails later.

Works:

```codi
struct Counter { n: Int }

fn Counter.up(var c: Counter, by: Int) { c.n += by }

fn clear(var list: List[Int]) { list = [] }

fn main() uses io {
    var c = Counter { n: 1 }
    c.up(4)
    var lists = [[1, 2], [3]]
    clear(var lists[0])
    print("{c.n} {lists[0].len} {lists[1].len}")
}
```

Prints:

```text
5 0 1
```

Refused, `C402`:

```codi
fn clear(var list: List[Int]) { list = [] }

fn main() {
    var list = [1]
    clear(list)
}
```

Refused, `C401`:

```codi
fn clear(var list: List[Int]) { list = [] }

fn main() {
    let list = [1]
    clear(var list)
}
```

### 702 One variable, one change at a time

A call can't change the same variable through two parameters, not even two different positions in it. The other values of the call are what they were before the change.

Works:

```codi
fn set(var n: Int, to: Int) { n = to }

fn main() uses io {
    var a = 1
    set(var a, a + 1)
    print(a)
}
```

Prints:

```text
2
```

Refused, `C403`:

```codi
fn swap(var a: Int, var b: Int) {
    let old = a
    a = b
    b = old
}

fn main() {
    var list = [1, 2]
    swap(var list[0], var list[1])
}
```

### 703 Functions without a name

`fn(a: Int) = a + 1` is a function as a value. After `=` stands one expression, whose value is the result. With a block, `fn(a: Int) -> Int { ... }`, the result is written down unless there is none. A `return` without a value fits only if there is none. Any expression that is a function can be called with `( )`.

It has no name of its own, so it can't call itself. It takes no `var` parameters and has no type parameters.

Works:

```codi
let next = fn(n: Int) = n + 1
let double = fn(n: Int) -> Int {
    return n * 2
}
print("{next(1)} {double(4)} {(fn() = 7)()}")
```

Prints:

```text
2 8 7
```

Refused, `C119`:

```codi
fn helper(n: Int) -> Int = n + 1
```

Refused, `C407`:

```codi
let double = fn(n: Int) { return n * 2 }
```

### 704 What a place asks for

Where a function is asked for, its parameters need no types, and a body in braces no result. If a function that can fail is asked for, the short form with `=` may use `try`, or never fail at all. Any other function has to have exactly the type that is asked for.

Works:

```codi
fn each(list: List[Text], work: fn(Text) -> Int!) -> Int! {
    var total = 0
    for t in list { total += try work(t) }
    return total
}

fn main() uses io {
    print(each(["1", "2"], fn(t) = try t.parse_int() * 10) catch -1)
    print(each(["a", "bc"], fn(t) = t.len) catch -1)
}
```

Prints:

```text
30
3
```

Refused, `C305`:

```codi
let next = fn(n) = n + 1
```

Refused, `C306`:

```codi
print([1, 2].map(fn(a, b) = a + b).len)
```

### 705 It keeps copies

A function without a name copies the variables around it that it uses, when it is made. A later change outside does not reach it, and it can't change them itself.

Works:

```codi
var n = 1
let show = fn() = "{n}"
n = 2
print("{show()} {n}")
```

Prints:

```text
1 2
```

Refused, `C401`:

```codi
var n = 1
let up = fn() { n += 1 }
```

### 706 Named functions as values

The name of a function without `( )` is that function as a value. That does not work for built-in functions, and for functions that change a value of their caller. A function with [type parameters](#801-functions-for-any-type) needs a place that says its types.

Works:

```codi
fn double(n: Int) -> Int = n * 2

fn same[T](x: T) -> T = x

fn main() uses io {
    let work: fn(Int) -> Int = same
    print([1, 2].map(double).map(work).fold(0, fn(a, b) = a + b))
}
```

Prints:

```text
6
```

Refused, `C206`:

```codi
let show = print
```

Refused, `C305`:

```codi
fn same[T](x: T) -> T = x

fn main() { let work = same }
```

## 8. Code for many types

### 801 Functions for any type

`fn first[T](l: List[T]) -> T?` works for every type `T`. What `T` is follows from the values and from the place that takes the result. It is never written at the call. About a value of type `T`, the function knows nothing, except what [it asks for](#802-asking-for-more).

It is checked where it is written, also if nobody calls it. Then every set of types that is used becomes a function of its own.

Works:

```codi
fn twice[T](x: T) -> List[T] = [x, x]

fn main() uses io { print("{twice("a").join("")} {twice(5)[1]}") }
```

Prints:

```text
aa 5
```

Refused, `C701`:

```codi
fn larger[T](a: T, b: T) -> T = if a > b { a } else { b }

fn main() {}
```

Refused, `C305`:

```codi
fn nothing[T]() -> List[T] = []

fn main() uses io { print(nothing().len) }
```

### 802 Asking for more

After a colon stands what a type has to be able to do. `+` asks for several things.

| Word | Gives | Fits |
| --- | --- | --- |
| `Equal` | `==` and `!=` | All types except Secret, functions, and what holds one |
| `Order` | `<`, `<=`, `>`, `>=`, and `Equal` | Int, Float, Text, and types that promise it |
| `Key` | Use in `Map` and `Set`, and `Equal` | Int, Bool, Text, and lists, structs and enums of these |
| `Show` | `"{x}"`, `text(x)` and `print(x)` | Int, Float, Bool, Text, and types that promise it |
| An [interface](#806-interfaces) | Its functions | Types that promise it |

Works:

```codi
fn largest[T: Order + Show](l: List[T]) -> Text {
    var best = l[0]
    for x in l { if x > best { best = x } }
    return "{best}"
}

fn main() uses io { print("{largest([3, 9, 4])} {largest(["b", "a"])}") }
```

Prints:

```text
9 b
```

Refused, `C702`:

```codi
let ages: Map[Float, Text] = Map.new()
```

Refused, `C704`:

```codi
fn show[T: Text](x: T) {}

fn main() {}
```

### 803 Types with types in them

Structs and enums can have type parameters as well. As a type, all of them are written down. When a value is made, they follow from what is in it.

Works:

```codi
struct Pair[A, B] { left: A, right: B }

fn Pair.turn[A, B](p: Pair[A, B]) -> Pair[B, A] = Pair { left: p.right, right: p.left }

fn main() uses io {
    let p: Pair[Text, Int] = Pair { left: 5, right: "five" }.turn()
    print("{p.left} {p.right}")
}
```

Prints:

```text
five 5
```

Refused, `C313`:

```codi
struct Box[T] { value: T }

fn open(b: Box) {}

fn main() {}
```

Refused, `C121`:

```codi
struct Box[T, T] { value: T }

fn main() {}
```

### 804 Types that grow without end

A type may hold itself only with the same types in `[ ]`. A function may not call itself with ever bigger types. Both would need endless code.

Works:

```codi
enum Chain[T] { End, Link(T, Chain[T]) }

fn count[T](c: Chain[T]) -> Int = match c { End => 0, Link(_, rest) => 1 + count(rest) }

fn main() uses io { print(count(Chain.Link("a", Chain.Link("b", Chain.End)))) }
```

Prints:

```text
2
```

Refused, `C312`:

```codi
enum Chain[T] { End, Link(T, Chain[List[T]]) }

fn main() uses io {
    let c: Chain[Int] = Chain.End
    print(c == Chain.End)
}
```

### 805 Nothing in place of a type

Where a function asks for `fn() -> T!`, one that gives nothing back fits too. Then there is no `T`, so the function may only drop it or give it back as `T!`. In all other places a type parameter stands for a value.

Works:

```codi
fn tries[T](work: fn() -> T!) -> Bool {
    let _ = work() catch { return false }
    return true
}

fn main() uses io {
    print(tries(fn() -> ! { fail "no" }))
    print(tries(fn() = 5))
}
```

Prints:

```text
false
true
```

Refused, `C707`:

```codi
fn keep[T](work: fn() -> T!) -> List[T]! = [try work()]

fn main() -> ! uses io { print((try keep(fn() = print("a"))).len) }
```

### 806 Interfaces

An interface lists what a type has to be able to do. The first parameter of each function is `self`, the value itself. `Self` is its type. An interface has at least one function. It has no bodies and no type parameters, and does not build on another one.

An interface is not a type. It is used after a colon, to [ask for](#802-asking-for-more) it or to [promise](#807-promises) it.

Works:

```codi
interface Shape {
    fn area(self) -> Int
    fn grow(var self, by: Int)
    fn larger(self, other: Self) -> Bool
}

struct Square: Shape { side: Int }

fn Square.area(s: Square) -> Int = s.side * s.side

fn Square.grow(var s: Square, by: Int) { s.side += by }

fn Square.larger(s: Square, other: Square) -> Bool = s.side > other.side

fn after[T: Shape](shape: T) -> Int {
    var s = shape
    s.grow(1)
    return if s.larger(shape) { s.area() } else { 0 }
}

fn main() uses io { print(after(Square { side: 2 })) }
```

Prints:

```text
9
```

Refused, `C705`:

```codi
interface Shape { fn area() -> Int }

fn main() {}
```

Refused, `C704`:

```codi
interface Shape { fn area(self) -> Int }

fn total(shapes: List[Shape]) -> Int = 0

fn main() {}
```

### 807 Promises

A struct or enum promises an interface after its name. Its file then has all functions of the interface, with the same types, the same `var`, and no [permission](#904-permissions) that the interface does not list. Having the functions without the promise is not enough. Such a function can be called from other files, even without `pub`.

Works:

```codi
interface Named { fn name(self) -> Text }

enum Pet: Named { Cat, Dog }

fn Pet.name(p: Pet) -> Text = match p { Cat => "cat", Dog => "dog" }

fn hello[T: Named](x: T) -> Text = "Hello {x.name()}"

fn main() uses io { print(hello(Pet.Dog)) }
```

Prints:

```text
Hello dog
```

Refused, `C703`:

```codi
interface Named { fn name(self) -> Text }

struct Cat: Named { age: Int }

fn main() {}
```

Refused, `C703`:

```codi
interface Named { fn name(self) -> Text }

struct Cat: Named { age: Int }

fn Cat.name(c: Cat) -> Text uses io {
    print("asked")
    return "cat"
}

fn main() {}
```

Refused, `C702`:

```codi
interface Named { fn name(self) -> Text }

struct Cat { age: Int }

fn Cat.name(c: Cat) -> Text = "cat"

fn hello[T: Named](x: T) -> Text = x.name()

fn main() uses io { print(hello(Cat { age: 3 })) }
```

### 808 `Show` and `Order`

Two promises are used by the language itself.

- `Show` needs `show(self) -> Text`, and lets values turn into text.
- `Order` needs `before(self, other: Self) -> Bool`, which says whether a value belongs in front of another. `a < b` is `a.before(b)`, `a > b` is `b.before(a)`, `a <= b` is `not b.before(a)` and `a >= b` is `not a.before(b)`. Everything in the type has to be `Equal`.

`Equal` and `Key` can't be promised. They follow from what a type holds.

Works:

```codi
struct Version: Show + Order { major: Int, minor: Int }

fn Version.show(v: Version) -> Text = "{v.major}.{v.minor}"

fn Version.before(a: Version, b: Version) -> Bool =
    if a.major == b.major { a.minor < b.minor } else { a.major < b.major }

fn main() uses io {
    let old = Version { major: 1, minor: 9 }
    let new = Version { major: 1, minor: 10 }
    print("{old} {old < new} {old >= new} {[new, old].sorted()[0]}")
}
```

Prints:

```text
1.9 true false 1.9
```

Refused, `C703`:

```codi
struct Version: Show { major: Int }

fn main() {}
```

Refused, `C704`:

```codi
struct Version: Equal { major: Int }

fn main() {}
```

### 809 Two interfaces with the same function

If a type parameter asks for two interfaces that both have a function of this name, it can't be called, because it is not clear which is meant.

Works:

```codi
interface Named { fn name(self) -> Text }

interface Aged { fn age(self) -> Int }

struct Cat: Named + Aged { years: Int }

fn Cat.name(c: Cat) -> Text = "cat"

fn Cat.age(c: Cat) -> Int = c.years

fn about[T: Named + Aged](x: T) -> Text = "{x.name()}, {x.age()}"

fn main() uses io { print(about(Cat { years: 3 })) }
```

Prints:

```text
cat, 3
```

Refused, `C706`:

```codi
interface Named { fn name(self) -> Text }

interface Labelled { fn name(self) -> Text }

fn about[T: Named + Labelled](x: T) -> Text = x.name()

fn main() {}
```

## 9. Files, permissions and secrets

### 901 Several files

A file is a module. `use shapes.circle` opens `shapes/circle.codi`, and calls it `circle`. The path starts at the folder of the main file, or of the [package](PACKAGES.md). `use std.json` opens a standard module. What comes from another module is always written with its name.

Works:

```codi
// shapes/circle.codi
pub const PI = 3.0

pub fn area(r: Float) -> Float = r * r * PI
// main.codi
use shapes.circle

fn main() uses io { print("{circle.area(2.0)} {circle.PI}") }
```

Prints:

```text
12.0 3.0
```

Refused, `C801`:

```codi
use shapes.square

fn main() {}
```

Refused, `C201`:

```codi
// circle.codi
pub fn area(r: Float) -> Float = r * r * 3.0
// main.codi
use circle

fn main() uses io { print(area(2.0)) }
```

### 902 Private unless shared

Other files can use only what is marked `pub`: types, functions, constants, interfaces, and each field of a struct. A struct with a private field can only be made in its own file. The variants of an enum are as open as the enum. Everything can be used in its own file.

Works:

```codi
// account.codi
pub struct Account { pub owner: Text, balance: Int }

pub fn open(owner: Text) -> Account = Account { owner: owner, balance: 0 }

pub fn Account.pay(var a: Account, n: Int) -> Int {
    a.balance += n
    return a.balance
}
// main.codi
use account

fn main() uses io {
    var a = account.open("Ada")
    print("{a.owner} {a.pay(5)}")
}
```

Prints:

```text
Ada 5
```

Refused, `C205`:

```codi
// account.codi
pub struct Account { pub owner: Text, balance: Int }

pub fn open(owner: Text) -> Account = Account { owner: owner, balance: 0 }
// main.codi
use account

fn main() uses io { print(account.open("Ada").balance) }
```

Refused, `C205`:

```codi
// account.codi
pub struct Account { pub owner: Text, balance: Int }
// main.codi
use account

fn main() uses io { print(account.Account { owner: "Ada" }.owner) }
```

### 903 No circles

Two files can't use each other, not even by way of others. A file is used once.

Works:

```codi
// first.codi
pub fn one() -> Int = 1
// second.codi
use first

pub fn two() -> Int = first.one() * 2
// main.codi
use first
use second

fn main() uses io { print(first.one() + second.two()) }
```

Prints:

```text
3
```

Refused, `C802`:

```codi
// first.codi
use second

pub fn one() -> Int = 1
// second.codi
use first

pub fn two() -> Int = 2
// main.codi
use first

fn main() {}
```

### 904 Permissions

What reaches outside the program needs a permission. A function lists its permissions after `uses`. It needs every permission of every function that it calls or [names](#706-named-functions-as-values), so `main` lists all that the program can do.

| Permission | Lets a function |
| --- | --- |
| `io` | Print, and read what is typed |
| `fs.read`, `fs.write` | Read files, and write them |
| `net.connect`, `net.listen` | Call other computers, and be called |
| `local.connect`, `local.listen` | Call other programs on this computer through a file, and be called. `net` does not include it |
| `clock` | Read the time, and wait |
| `env` | Read its arguments and environment |
| `random` | Use random numbers |
| `secrets` | Open a [Secret](#907-secrets) |
| `process` | Kept for later: starting other programs |
| `system.network` | Change the network settings of this computer. `net` does not include it |

`fs` means both of its parts, and so do `net` and `local`.

Works:

```codi
fn copy(from: Text, to: Text) -> ! uses fs = write_file(to, try read_file(from))

fn main() uses io, fs.read, fs.write {
    copy("/no/such/file", "/no/such/folder/file") catch { print("nothing to copy") }
}
```

Prints:

```text
nothing to copy
```

Refused, `C601`:

```codi
fn load(name: Text) -> Text = read_file(name) catch "nothing"

fn main() {}
```

Refused, `C602`:

```codi
fn load() uses files {}

fn main() {}
```

Warned, `C951`:

```codi
fn main() uses io, fs { print("hello") }
```

### 905 Permissions of functions as values

Whoever makes or names a function needs its permissions, because after that it can be called from anywhere. Whoever calls it needs none. A function without a name shares the permissions of the one it is written in.

Works:

```codi
fn run(work: fn() -> !) -> ! = work()

fn main() -> ! uses io { try run(fn() = print("done")) }
```

Prints:

```text
done
```

Refused, `C601`:

```codi
fn shout() uses io { print("hello") }

fn get() -> fn() = shout

fn main() {}
```

### 906 A type's own functions

`fn Point.sum(...)` can only stand in the file that declares `Point`. So nobody can add to a type from outside. An ordinary function does the same, and can be [called on a value](#517-calling-a-function-on-a-value) as well.

Works:

```codi
// point.codi
pub struct Point { pub x: Int, pub y: Int }

pub fn Point.sum(p: Point) -> Int = p.x + p.y
// main.codi
use point

fn twice(p: point.Point) -> Int = p.sum() * 2

fn main() uses io { print(point.Point { x: 1, y: 2 }.twice()) }
```

Prints:

```text
6
```

Refused, `C208`:

```codi
fn Text.shout(t: Text) -> Text = t + "!"

fn main() {}
```

### 907 Secrets

`secret(x)` closes a value in a `Secret`. It can be stored and handed on, but not printed, turned into text, compared or read. `expose` opens it, which needs the permission `secrets`. So a function that does not say `uses secrets` can't let one out.

Works:

```codi
struct Login { name: Text, password: Secret[Text] }

fn long_enough(l: Login) -> Bool uses secrets = expose(l.password).len >= 12

fn main() uses io, secrets {
    let login = Login { name: "ada", password: secret("correct horse") }
    print("{login.name} {long_enough(login)}")
}
```

Prints:

```text
ada true
```

Refused, `C603`:

```codi
let password = secret("correct horse")
print("The password is {password}")
```

Refused, `C601`:

```codi
let password = secret("correct horse")
print(expose(password))
```

### 908 Questions to a database

Where a `Query` of [`std.sql`](SQLITE.md) is asked for, a text in quotes becomes one. The values in `{ }` stay apart from it, so they can't turn into commands. A text that was put together elsewhere does not fit.

Works:

```codi
use std.sql

fn find(name: Text) -> sql.Query = "SELECT * FROM people WHERE name = {name}"

fn main() uses io {
    let q = find("Ada'; DROP TABLE people; --")
    print("{q.text()} with {q.given().len} value")
}
```

Prints:

```text
SELECT * FROM people WHERE name = ? with 1 value
```

Refused, `C604`:

```codi
use std.sql

fn find(name: Text) -> sql.Query = "SELECT * FROM people WHERE name = '{name}'"

fn main() {}
```

### 909 What tasks can share

Values that several [tasks](TASKS.md) share can't hold a function, because it may keep copies that belong to one task. What `look` gives back can't hold one either.

Works:

```codi
use std.tasks

fn main() -> ! uses io {
    try tasks.share(0, fn(total) -> ! {
        try tasks.each([1, 2, 3], fn(n) -> ! { let _ = try total.change(fn(old) = old + n) })
        print(try total.get())
    })
}
```

Prints:

```text
6
```

Refused, `C708`: see [tasks_shared_function.codi](../tests/fail/tasks_shared_function.codi).

## What is always there

These functions need no `use`. Their rules are the same as for any other function, and the list is compared with the compiler at every change. The functions of the system and of texts and lists that the compiler brings itself are written here as if they were declared in Codi.

### Input and output

```built-in
fn print[T: Show](x: T) uses io
fn print_error[T: Show](x: T) uses io
fn read_line() -> Option[Text] uses io
fn read_input() -> Text! uses io
fn read_file(path: Text) -> Text! uses fs.read
fn write_file(path: Text, text: Text) -> ! uses fs.write
fn args() -> List[Text] uses env
fn env_var(name: Text) -> Option[Text] uses env
fn clock_ms() -> Int uses clock
```

`print` and `print_error` write one line, to the output and to the error output. `read_line` gives the next line of what is typed, without its end, or `None` after the last. `read_input` gives all that is left. `args` are the words after the name of the program. `clock_ms` counts thousandths of a second and only goes forward, so it is good for measuring.

Works:

```codi
fn main() uses io, fs.read {
    print(read_line().otherwise("no line"))
    print(read_file("/no/such/file") catch "no file")
}
```

Prints:

```text
no line
no file
```

### Numbers and secrets

```built-in
fn sqrt(x: Float) -> Float
fn to_float(n: Int) -> Float
fn to_int(x: Float) -> Int
fn text[T: Show](x: T) -> Text
fn wrap_add(a: Int, b: Int) -> Int
fn wrap_mul(a: Int, b: Int) -> Int
fn secret[T](x: T) -> Secret[T]
fn expose[T](x: Secret[T]) -> T uses secrets
```

`sqrt` of a number below zero is "not a number". `wrap_add` and `wrap_mul` keep the lowest 64 bits of a result that does not fit.

Works:

```codi
print("{sqrt(2.25)} {sqrt(-1.0)} {wrap_mul(4611686018427387904, 3)}")
```

Prints:

```text
1.5 NaN -4611686018427387904
```

### Text

```built-in
fn Text.len(t: Text) -> Int
fn Text.byte(t: Text, at: Int) -> Int
fn Text.slice(t: Text, from: Int, to: Int) -> Text
fn Text.find(t: Text, part: Text) -> Int
fn Text.contains(t: Text, part: Text) -> Bool
fn Text.starts_with(t: Text, start: Text) -> Bool
fn Text.ends_with(t: Text, end: Text) -> Bool
fn Text.trim(t: Text) -> Text
fn Text.split(t: Text, by: Text) -> List[Text]
fn Text.chars(t: Text) -> List[Text]
fn Text.parse_int(t: Text) -> Int!
fn Text.parse_float(t: Text) -> Float!
fn Text.from_bytes(bytes: List[Int]) -> Text!
```

Positions count bytes and start at 0. `slice` gives the bytes from `from` up to `to`, without `to` itself. `find` gives the first position of a part, or -1. `trim` takes spaces, tabs, line ends and all other bytes up to 32 away on both sides. `chars` gives the characters; a byte that is not valid UTF-8 counts as one. What `parse_int` and `parse_float` accept is in [Text and numbers](TEXT-AND-NUMBERS.md#numbers).

`byte` and `slice` stop the program if a position is outside the text or `from` is above `to`, and `split` if the text to split by is empty.

Works:

```codi
let t = " Grüße, Ada "
print("{t.trim().slice(0, 4)} {t.find("Ada")} {t.find("Bo")} {t.byte(1)} {t.trim().chars().len}")
print("a,b,".split(",").join("|"))
print("{t.contains("Ada")} {t.starts_with("G")} {t.ends_with(" ")}")
print("{"-12".parse_int() catch 0} {"1e2".parse_float() catch 0.0} {Text.from_bytes([72, 105]) catch "?"}")
```

Prints:

```text
Grü 10 -1 71 10
a|b|
true false true
-12 100.0 Hi
```

Stops, `text slice out of range`:

```codi
print("Ada".slice(2, 1))
```

Stops, `cannot split on empty text`:

```codi
print("Ada".split("").len)
```

### Lists

```built-in
fn List.len[T](l: List[T]) -> Int
fn List.push[T](var l: List[T], value: T)
fn List.pop[T](var l: List[T]) -> T
fn List.join(l: List[Text], by: Text) -> Text
fn List.first[T](l: List[T]) -> Option[T]
fn List.last[T](l: List[T]) -> Option[T]
fn List.index_of[T: Equal](l: List[T], value: T) -> Option[Int]
fn List.contains[T: Equal](l: List[T], value: T) -> Bool
fn List.reversed[T](l: List[T]) -> List[T]
fn List.sorted[T: Order](l: List[T]) -> List[T]
fn List.sorted_by[T](l: List[T], before: fn(T, T) -> Bool) -> List[T]
fn List.map[T, U](l: List[T], change: fn(T) -> U) -> List[U]
fn List.filter[T](l: List[T], keep: fn(T) -> Bool) -> List[T]
fn List.find[T](l: List[T], fits: fn(T) -> Bool) -> Option[T]
fn List.any[T](l: List[T], fits: fn(T) -> Bool) -> Bool
fn List.all[T](l: List[T], fits: fn(T) -> Bool) -> Bool
fn List.fold[T, U](l: List[T], start: U, step: fn(U, T) -> U) -> U
```

Only `push` and `pop` change the list. The others give a new value. `sorted` and `sorted_by` keep the order of equal values. `find` and `any` stop looking at the first value that fits, and `all` at the first that does not.

Works:

```codi
let l = [3, 1, 2]
print("{l.first().otherwise(0)} {l.last().otherwise(0)} {l.index_of(2).otherwise(-1)} {l.contains(5)}")
print(l.sorted().map(fn(n) = "{n}").join(" ") + " " + l.reversed().map(fn(n) = "{n}").join(" "))
print(l.sorted_by(fn(a, b) = a > b).filter(fn(n) = n > 1).map(fn(n) = "{n}").join(" "))
print("{l.find(fn(n) = n < 3).otherwise(0)} {l.any(fn(n) = n > 3)} {l.all(fn(n) = n > 0)} {l.fold(0, fn(a, b) = a + b)}")
```

Prints:

```text
3 2 2 false
1 2 3 2 1 3
3 2
1 false true 6
```

### Values that may be missing

```built-in
enum Option[T] { Some(T), None }
fn Option.is_some[T](o: Option[T]) -> Bool
fn Option.otherwise[T](o: Option[T], fallback: T) -> T
fn Option.or_fail[T](o: Option[T], why: Text) -> T!
fn Option.map[T, U](o: Option[T], change: fn(T) -> U) -> Option[U]
```

Works:

```codi
let some: Int? = Option.Some(5)
let none: Int? = Option.None
print("{some.is_some()} {none.otherwise(7)} {some.map(fn(n) = n + 1).otherwise(0)}")
print(none.or_fail("nothing here") catch why {
    print(why)
    0
})
```

Prints:

```text
true 7 6
nothing here
0
```

### Maps and sets

```built-in
struct Entry[K, V] { pub key: K, pub value: V }
struct Map[K: Key, V]
fn Map.new[K: Key, V]() -> Map[K, V]
fn Map.len[K: Key, V](m: Map[K, V]) -> Int
fn Map.has[K: Key, V](m: Map[K, V], key: K) -> Bool
fn Map.get[K: Key, V](m: Map[K, V], key: K) -> Option[V]
fn Map.set[K: Key, V](var m: Map[K, V], key: K, value: V)
fn Map.take[K: Key, V](var m: Map[K, V], key: K) -> Option[V]
fn Map.remove[K: Key, V](var m: Map[K, V], key: K) -> Bool
fn Map.keys[K: Key, V](m: Map[K, V]) -> List[K]
fn Map.values[K: Key, V](m: Map[K, V]) -> List[V]
fn Map.entries[K: Key, V](m: Map[K, V]) -> List[Entry[K, V]]
struct Set[T: Key]
fn Set.new[T: Key]() -> Set[T]
fn Set.of[T: Key](values: List[T]) -> Set[T]
fn Set.len[T: Key](s: Set[T]) -> Int
fn Set.has[T: Key](s: Set[T], value: T) -> Bool
fn Set.add[T: Key](var s: Set[T], value: T) -> Bool
fn Set.remove[T: Key](var s: Set[T], value: T) -> Bool
fn Set.items[T: Key](s: Set[T]) -> List[T]
```

A `Map` holds one value for each key, and a `Set` each value once. Both keep the order in which keys were added. A key that gets a new value keeps its place. `take` removes a key and gives back its value. `remove` says whether there was something to remove, and `add` whether the value is new.

Works:

```codi
var ages: Map[Text, Int] = Map.new()
ages.set("Bo", 9)
ages.set("Ada", 36)
ages.set("Bo", 10)
print("{ages.len} {ages.has("Ada")} {ages.get("Bo").otherwise(0)} {ages.keys().join(" ")}")
for e in ages.entries() { print("{e.key}: {e.value}") }
print("{ages.take("Bo").otherwise(0)} {ages.remove("Bo")} {ages.values().len}")
var seen = Set.of([3, 1, 3])
print("{seen.len} {seen.has(1)} {seen.add(1)} {seen.add(2)} {seen.remove(3)} {seen.items()[0]}")
let empty: Set[Int] = Set.new()
print(empty.len)
```

Prints:

```text
2 true 10 Bo Ada
Bo: 10
Ada: 36
10 false 1
2 true false true true 1
0
```

## The grammar

This is exactly how code is written down. A program that does not follow it is refused with a message from `C101` to `C121`, or with `C308`, `C310`, `C315` or `C705`.

- `'fn'` is this word or sign. `x*` is any number of times, `x+` at least once, `x?` once or not at all.
- `a / b` is `a`, or `b` if `a` does not fit. The first one that fits counts.
- `&x` and `!x` only look: `x` has to follow here, or must not.
- `Number`, `Decimal` and `Quoted` are as in rules [106](#106-whole-numbers) to [108](#108-text). `Plain` is a text without `{ }`.
- `word` is a name that is not [reserved](#103-reserved-words). `Capital` is one that starts with a capital letter, `small` any other, and `Mixed` a `Capital` with at least one small letter.
- `Newline` is the end of a line where [rule 104](#104-lines) lets the line end. The end of a file ends its last line. `End` is what follows.
- What stands in the `{ }` of a text is an `Inside`.

```grammar
Program     = Gap* (Declaration Newline Gap*)* End
Declaration = Use / Function / Test / Struct / Enum / Interface / Constant
Gap         = Newline / ';'

Use         = 'use' small ('.' small)*
Function    = ('export' / 'pub')? 'fn' Named Open? '(' Params? ')' Result? Needs? ('=' Expr / Block)
Named       = Capital '.' small / small
Params      = Param (',' Param)* ','?
Param       = 'var'? small ':' Type
Result      = '->' ('!' / 'Nothing' !'?' '!'? / Type '!'?)
Needs       = 'uses' Permission (',' Permission)*
Permission  = word ('.' word)*
Test        = 'test' Plain Needs? Block
Struct      = 'pub'? 'struct' Capital Open? Promises? '{' Gap* (Field Apart)* '}'
Field       = 'pub'? small ':' Type
Enum        = 'pub'? 'enum' Capital Open? Promises? '{' Gap* (Variant Apart)+ '}'
Variant     = Capital ('(' Types? ')')?
Apart       = ',' Gap* / Gap+ / &'}'
Interface   = 'pub'? 'interface' Capital '{' Gap* (Asked (Gap+ / &'}'))+ '}'
Asked       = 'fn' small '(' 'var'? 'self' (',' Param)* ','? ')' Result? Needs?
Constant    = 'pub'? 'const' word '=' Expr

Open        = '[' Parameter (',' Parameter)* ','? ']'
Parameter   = Capital (':' Promise ('+' Promise)*)?
Promises    = ':' Promise ('+' Promise)*
Promise     = small '.' Capital / Capital
Types       = Type (',' Type)* ','?
Type        = 'fn' '(' Types? ')' Result? / Base '?'*
Base        = ('List' / 'Secret') '[' Type ']' / 'Int' / 'Float' / 'Bool' / 'Text'
            / (small '.' Capital / !('Nothing' / 'List' / 'Secret') Capital) ('[' Types? ']')?

Block       = '{' Gap* (Statement (Gap+ / &'}'))* '}'
Statement   = ('let' / 'var') small (':' Type)? '=' Expr
            / 'return' Expr? / 'fail' Expr / 'expect' Expr / 'break' / 'continue'
            / 'while' Expr Block / 'for' small 'in' Expr ('..' Expr)? Block
            / Expr (('=' / '+=' / '-=' / '*=' / '/=') Expr)?

Expr        = Either ('catch' Handler)*
Handler     = Block / small Block / !(small '{') Either
Either      = Both ('or' Both)*
Both        = Compared ('and' Compared)*
Compared    = 'not' Compared
            / Joined (Sign Joined)? !Sign
Sign        = '==' / '!=' / '<' / '<=' / '>' / '>='
Joined      = Masked (('|' / '^') Masked)*
Masked      = Shifted ('&' Shifted)*
Shifted     = Sum (('<<' / '>>') Sum)*
Sum         = Product (('+' / '-') Product)*
Product     = Single (('*' / '/' / '%') Single)*
Single      = '-' Single / 'try' Single / Start Step*
Step        = '[' Expr ']' / Values / '.' word Values?
Values      = '(' (Value (',' Value)* ','?)? ')'
Value       = 'var' Single / Expr
Start       = Number / Decimal / Quoted / 'true' / 'false' / '(' Expr ')'
            / Block / List / If / Match / Short / Made / small / Capital !'('
List        = '[' (Expr ';' Expr / (Expr (',' Expr)* ','?)?) ']'
Made        = (word '.')? (Mixed &('{' '}') / Capital &('{' word ':'))
              '{' Gap* (Given (',' Gap* Given)* ','?)? Gap* '}'
Given       = small ':' Expr
If          = 'if' Expr Block (Gap* 'else' (If / Block))?
Match       = 'match' Expr '{' Gap* (Arm (',' Gap* / Newline Gap* / &'}'))* '}'
Arm         = Pattern '=>' (Block / Statement)
Pattern     = '-'? Number / Plain / 'true' / 'false' / '_' / Capital ('(' (small (',' small)* ','?)? ')')?
Short       = 'fn' '(' (Lone (',' Lone)* ','?)? ')' Result? ('=' Expr / Block)
Lone        = small (':' Type)?

Inside      = Expr Gap* End
```
