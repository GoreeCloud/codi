# Messages of the compiler

Every message has a number that stays the same. `codi explain C301` shows what stands here for that number, without a network, and `codi explain` lists them all.

```
error C201: there is no variable named `cuont`
  --> shop.codi:3:11
   3 |     print(cuont)
     |           ^
     = help: did you mean `count`?
```

- The compiler shows all mistakes of a program at once. The same mistake in several lines is shown once, with a list of the lines.
- What only follows from another mistake is left out. So after a repair, a few more may appear.
- `codi check shop.codi --json` gives the same for editors and other programs: `number`, `message`, `help`, `file`, `line`, `column` and `text` for each one, in the lists `errors` and `warnings`. Lines and columns count from 1, and columns count characters.
- A number is never used again for something else.

## Layout: how code is written down

### C101 A bracket is missing or too many

<!--
this `*` does not match an open bracket
this line ends while `*` is still open
the file ended while `*` was still open
a new declaration starts here, but `*` from line * is still open
-->

Every `(`, `[` and `{` needs its partner. The help names the bracket that is still open and its line. The mistake is often there, and not where the compiler noticed it.

Refused:

```codi
fn main() uses io {
    let names = ["Ada", "Grace"
}
```

Works:

```codi
fn main() uses io {
    let names = ["Ada", "Grace"]
    print(names.len)
}
```

### C102 Something else belongs here

<!--
expected `*` *, found *
-->

The message says which sign was expected and what stands there instead. In a condition, `==` compares, and `=` only gives a value to a variable.

Refused:

```codi
fn main() uses io {
    let age = 5
    if age = 5 { print("five") }
}
```

Works:

```codi
fn main() uses io {
    let age = 5
    if age == 5 { print("five") }
}
```

### C103 A value is missing

<!--
expected a value, found *
expected a number after `-`
-->

After an operator, `=`, `(` or `return` comes a value: a number, text, a name or a call. If the message points at the start of a line, look at the end of the line before it.

Refused:

```codi
fn main() uses io {
    let total = 5 +
    let more = 1
}
```

Works:

```codi
fn main() uses io {
    let total = 5 + 3
    print(total)
}
```

### C104 A name is missing

<!--
expected a*name, found *
-->

A name starts with a letter and continues with letters, digits and `_`.

Refused:

```codi
fn main() uses io {
    let 5 = 3
}
```

Works:

```codi
fn main() uses io {
    let five = 3
    print(five)
}
```

### C105 Two things stand in one line

<!--
expected a new line, found *
expected a new line after this *, found *
-->

Each statement has a line of its own. Several in one line are separated by `;`. Between the fields of a struct, the variants of an enum and the arms of a `match`, a comma will do as well.

Refused:

```codi
fn main() uses io {
    let a = 1 let b = 2
}
```

Works:

```codi
fn main() uses io {
    let a = 1
    let b = 2
    print(a + b)
}
```

### C106 This can't stand outside a function

<!--
expected a declaration, found *
-->

Outside functions, a line starts with `use`, `pub`, `export`, `fn`, `struct`, `enum`, `interface`, `const` or `test`. Everything that does something belongs in a function. The program starts at `main`.

Refused:

```codi
print("hello")

fn main() uses io {}
```

Works:

```codi
fn main() uses io {
    print("hello")
}
```

### C107 A reserved word can't be a name

<!--
`*` is a reserved word, so it can't be *
-->

Words such as `if`, `match` or `use` have a meaning of their own.

Refused:

```codi
fn main() uses io {
    let match = 1
}
```

Works:

```codi
fn main() uses io {
    let found = 1
    print(found)
}
```

### C108 Small or capital first letter

<!--
* must start with a small letter
`*` must start with a capital letter
-->

Types and variants start with a capital letter. Variables, functions, fields and modules start with a small one. So everybody can tell them apart, also the compiler.

Refused:

```codi
fn main() uses io {
    let Name = "Ada"
}
```

Works:

```codi
fn main() uses io {
    let name = "Ada"
    print(name)
}
```

### C109 A name has letters outside A-Z

<!--
`*` contains letters outside A-Z
-->

Names use A-Z, a-z, 0-9 and `_`. Text and comments may contain every language.

Refused:

```codi
fn main() uses io {
    let größe = 5
}
```

Works:

```codi
fn main() uses io {
    let size = 5
    print("Größe: {size}")
}
```

### C110 A text does not end

<!--
this text never closes; add a `"`
`{` inside text never closes
-->

Text starts and ends with `"` in the same line. Inside, `{` starts a value and `}` ends it. For a brace itself, write `\{`. For a new line, write `\n`.

Refused:

```codi
fn main() uses io {
    print("hello)
}
```

Works:

```codi
fn main() uses io {
    print("hello")
}
```

### C111 An unknown sign after a backslash

<!--
unknown escape; use \n*
`\u` needs the number of a character*
-->

After `\` in a text, only `n`, `t`, `r`, `0`, `"`, `\`, `{`, `}` and `u` have a meaning. `\u{e9}` is the character with that number in Unicode, in one to six digits from 0 to f.

Refused:

```codi
fn main() uses io {
    print("C:\work")
}
```

Works:

```codi
fn main() uses io {
    print("C:\\work")
}
```

### C112 A number can't be read or does not fit

<!--
this number is not valid or is too large for Int
this decimal number is not valid
this number is too large for Int
-->

`Int` holds whole numbers from -9223372036854775808 to 9223372036854775807.

Refused:

```codi
fn main() uses io {
    print(99999999999999999999)
}
```

Works:

```codi
fn main() uses io {
    print(9223372036854775807)
}
```

### C113 A character has no meaning here

<!--
unexpected character `*`
-->

This character only makes sense inside a text or a comment.

Refused:

```codi
fn main() uses io {
    let price = 5€
}
```

Works:

```codi
fn main() uses io {
    let price = "5 €"
    print(price)
}
```

### C114 A value inside a text is not complete

<!--
unexpected * inside `{ }`
-->

Between `{` and `}` in a text stands one value.

Refused:

```codi
fn main() uses io {
    let name = "Ada"
    print("{name name}")
}
```

Works:

```codi
fn main() uses io {
    let name = "Ada"
    print("{name} {name}")
}
```

### C115 Too deep or too long

<!--
this code is nested too deeply (over 200 levels)
this type is nested too deeply
over 500 calls, fields and indexes follow one another here
-->

There is an end to how much fits into one another, so that the compiler always gives an answer. Keep a part of it in a variable, or move it into a function.

### C116 Comparisons can't be chained

<!--
comparisons can't be chained
-->

Each comparison gives `true` or `false`, so a second one would compare that with a number. Join two comparisons with `and`.

Refused:

```codi
fn main() uses io {
    let age = 30
    if 18 <= age < 65 { print("yes") }
}
```

Works:

```codi
fn main() uses io {
    let age = 30
    if 18 <= age and age < 65 { print("yes") }
}
```

### C117 This is not a pattern

<!--
this is not a pattern
a pattern can't contain `*`
-->

A pattern in a `match` is a variant such as `Circle(r)`, a plain number, a text, `true`, `false`, or `_` for everything else. For ranges and conditions, use `if`.

Refused:

```codi
fn main() uses io {
    let age = 30
    match age {
        > 18 => print("adult")
        _ => print("child")
    }
}
```

Works:

```codi
fn main() uses io {
    let age = 30
    if age > 18 { print("adult") } else { print("child") }
}
```

### C118 The name of a test

<!--
write a name in quotes after `test`
a test name can't contain `*`
-->

A test has a name in quotes that says what it shows. It is plain text, without values in `{ }`.

Refused:

```codi
test adding {
    expect 1 + 1 == 2
}
```

Works:

```codi
test "adding works" {
    expect 1 + 1 == 2
}
```

### C119 A function without a name is written differently

<!--
a function inside another one has no name of its own
`uses` does not belong here
a function without a name can't change its caller's values
-->

A function inside another one has no name and no `uses`, because it shares the permissions of the function around it. Keep it in a variable, or move it out.

Refused:

```codi
fn main() uses io {
    fn double(x: Int) -> Int { return x * 2 }
    print("done")
}
```

Works:

```codi
fn main() uses io {
    let double = fn(x: Int) -> Int { return x * 2 }
    print(double(4))
}
```

### C120 `export` and `pub` together

<!--
`export` already includes `pub`
-->

An exported function can be called from other languages, and from other modules too. So `pub` adds nothing.

Refused:

```codi
pub export fn double(x: Int) -> Int = x * 2
```

Works:

```codi
export fn double(x: Int) -> Int = x * 2
```

### C121 Names in [ ]

<!--
name at least one type, as in [T]
`*` is listed twice
-->

Between `[` and `]` after a name stand the types that are left open, each one once.

Refused:

```codi
fn first[](items: List[Int]) -> Int = items[0]
```

Works:

```codi
fn first[T](items: List[T]) -> T = items[0]
```

### C122 A hidden character

<!--
there is a hidden character here, U+*
-->

Some characters can't be seen, but move the cursor or turn the direction of writing. With them, code could look harmless and do something else, so no file may hold one. They often come along when text is copied from a web page or a chat. Delete the character. If a text needs it, write its number.

Refused:

```codi
fn main() uses io {
    print("abc‮def")
}
```

Works:

```codi
fn main() uses io {
    print("abc\u{202e}def")
}
```

## Names: what is meant

### C201 There is no such name

<!--
there is no variable named `*`
there is no function named `*`
there is no type named `*`
there is no module named `*` here
there is no interface named `*`
-->

Nothing with this name can be seen from here. If there is a similar one, the help names it. A variable ends with the block that it was made in. A function or type of another file needs `use` and the name of its module in front.

Refused:

```codi
fn main() uses io {
    let count = 3
    print(cuont)
}
```

Works:

```codi
fn main() uses io {
    let count = 3
    print(count)
}
```

### C202 There is no such field, method or variant

<!--
* has no field `*`
* has no method `*`
* has no variant `*`
`*` has no function named `*`
-->

The type is known, but it has nothing by this name. The help lists what it has, or names something similar.

Refused:

```codi
struct Point { x: Int, y: Int }

fn main() uses io {
    let p = Point { x: 1, y: 2 }
    print(p.z)
}
```

Works:

```codi
struct Point { x: Int, y: Int }

fn main() uses io {
    let p = Point { x: 1, y: 2 }
    print(p.y)
}
```

### C203 The name is taken

<!--
`*` already exists here
the function `*` already exists
the type `*` already exists
the constant `*` already exists
the interface `*` already exists
`*` is already the name of an interface
`*` has two * named `*`
-->

Two things in the same place can't share a name. To change a variable, declare it with `var` and leave out `let` the second time.

Refused:

```codi
fn main() uses io {
    let count = 1
    let count = 2
}
```

Works:

```codi
fn main() uses io {
    var count = 1
    count = 2
    print(count)
}
```

### C204 The name is built in

<!--
`*` is a built-in function; choose another name
`*` is a built-in type; choose another name
`*` is built in; choose another name
-->

Built-in functions and types can't be replaced, so that everybody can rely on what they do.

Refused:

```codi
fn print(text: Text) {}
```

Works:

```codi
fn print_twice(text: Text) uses io {
    print(text)
    print(text)
}
```

### C205 This is private

<!--
`*` is private to `*`
`*` is private to the module of *
the field `*` of * is private to its module
`*` has private fields, so it can't be made here
-->

What a module does not share with `pub` can't be used from outside. Use what it shares, or add `pub` there if it is yours.

Refused:

```codi
use std.time

fn main() {
    let n = time.digits("42")
}
```

Works:

```codi
pub fn shared() -> Int = 5
```

### C206 This is not a value

<!--
`*` is an interface, not a value
`*` is a module, not a value
`*` is built in, so it can't be used as a value
-->

The name exists, but it does not stand for something that can be kept in a variable or handed over.

Refused:

```codi
fn main() uses io {
    print([1, 2].map(text).join(", "))
}
```

Works:

```codi
fn main() uses io {
    print([1, 2].map(fn(x) = text(x)).join(", "))
}
```

### C207 The module does not have that

<!--
the module `*` has no shared constant or function named `*`
the module `*` has no shared function named `*`
-->

The module was found. It has nothing by this name, or does not share it with `pub`.

Refused:

```codi
use std.time

fn main() uses clock, io {
    print(time.tomorrow())
}
```

Works:

```codi
use std.time

fn main() uses clock, io {
    print(time.now().text())
}
```

### C208 A type's own functions live in its file

<!--
`*` is not a type in this file
-->

`fn Point.length(...)` belongs into the file that declares `Point`. Elsewhere, write a plain function. It can be called in the same way, as in `p.length()`.

Refused:

```codi
fn Text.shout(t: Text) -> Text = t + "!"
```

Works:

```codi
fn shout(t: Text) -> Text = t + "!"

fn main() uses io {
    print("hello".shout())
}
```

### C209 The program has no beginning

<!--
this program has no `main` function
`main` takes no parameters, and returns nothing, `Int`, `!` or `Int!`
-->

A program starts at `fn main()`. It takes nothing, and may give back an exit code, an error or both. `args()` gives what was written after the name of the program.

Refused:

```codi
fn main(name: Text) uses io {
    print(name)
}
```

Works:

```codi
fn main() uses io, env {
    for name in args() { print(name) }
}
```

## Types: what fits together

### C301 The type is not the one that is needed

<!--
expected *, found *
-->

The place asks for one type, and the value has another. Codi never turns one into another silently. Use `to_float(...)`, `to_int(...)`, `text(...)` or `.parse_int()` where that is meant.

Refused:

```codi
fn main() uses io {
    let age: Int = "30"
}
```

Works:

```codi
fn main() uses io {
    let age: Int = "30".parse_int() catch 0
    print(age)
}
```

### C302 The operator does not work with these values

<!--
`*` can't combine * and *
`*` can't mix Int and Float
`*` does not work on *
`-` does not work on *
-->

Both sides of an operator have the same type. To put a number into a text, write it in `{ }`. To calculate with whole and decimal numbers together, turn one of them into the other kind first.

Refused:

```codi
fn main() uses io {
    let price = 2.5
    print(price * 3)
}
```

Works:

```codi
fn main() uses io {
    let price = 2.5
    print(price * to_float(3))
}
```

### C303 These values can't be compared

<!--
* values have no order
* values can't be compared, because something inside them can't be
-->

Two values of an own type can be compared with `==` if everything inside them can. For `<` and `>`, the type has to say what comes first: it promises `Order` and has a function `before`.

Refused:

```codi
struct Person { name: Text, age: Int }

fn main() uses io {
    print(Person { name: "Ada", age: 36 } < Person { name: "Bo", age: 5 })
}
```

Works:

```codi
struct Person: Order { name: Text, age: Int }

fn Person.before(self: Person, other: Person) -> Bool = self.age < other.age

fn main() uses io {
    print(Person { name: "Ada", age: 36 } < Person { name: "Bo", age: 5 })
}
```

### C304 This can't be turned into text

<!--
* can't be turned into text
* can't be turned into text yet
-->

Numbers, texts, `true` and `false` can be printed. An own type has to say how it looks: it promises `Show` and has a function `show`.

Refused:

```codi
struct Point { x: Int, y: Int }

fn main() uses io {
    print(Point { x: 1, y: 2 })
}
```

Works:

```codi
struct Point: Show { x: Int, y: Int }

fn Point.show(self: Point) -> Text = "{self.x}, {self.y}"

fn main() uses io {
    print(Point { x: 1, y: 2 })
}
```

### C305 The type can't be found out

<!--
the type of this empty list is unknown
can't tell what `*` is in `*` here
can't tell what type `*` has here
can't tell which types `*` should work with here
-->

Most types follow from the values. Here nothing says which one is meant, so write it down.

Refused:

```codi
fn main() uses io {
    var names = []
    print(names.len)
}
```

Works:

```codi
fn main() uses io {
    var names: List[Text] = []
    print(names.len)
}
```

### C306 The number of values is wrong

<!--
`*` takes * value(s), but got *
`*` takes * value(s)
`*` holds * value(s), but got *
`*` holds * value(s), but this pattern names *
this function should take * value(s), but it takes *
-->

A call gives a function exactly as many values as it asks for. A pattern names every value of a variant; `_` stands for one that is not needed.

Refused:

```codi
fn add(a: Int, b: Int) -> Int = a + b

fn main() uses io {
    print(add(1))
}
```

Works:

```codi
fn add(a: Int, b: Int) -> Int = a + b

fn main() uses io {
    print(add(1, 2))
}
```

### C307 A struct is not complete

<!--
`*` still needs: *
`*` is set twice
-->

A struct is made with all its fields, each one once. So no field can be forgotten when a new one is added later.

Refused:

```codi
struct Point { x: Int, y: Int }

fn main() uses io {
    let p = Point { x: 1 }
}
```

Works:

```codi
struct Point { x: Int, y: Int }

fn main() uses io {
    let p = Point { x: 1, y: 0 }
    print(p.x)
}
```

### C308 This is made or called in another way

<!--
`*` is an enum, so it is made from a variant
`*` is not a function
* is not a function, so it can't be called
-->

A struct is made with `Point { x: 1 }`, and a value of an enum with one of its variants, as in `Shape.Circle(1.0)`. Only functions can be called.

Refused:

```codi
enum Shape { Circle(Float), Square(Float) }

fn main() uses io {
    let s = Circle(1.0)
}
```

Works:

```codi
enum Shape { Circle(Float), Square(Float) }

fn main() uses io {
    let s = Shape.Circle(1.0)
    match s {
        Circle(r) => print(r)
        Square(a) => print(a)
    }
}
```

### C309 This can't be read with [ ]

<!--
Text can't be read with [ ]
* can't be read with [ ]
-->

`[ ]` reads one element of a list. A text is read with `.slice(start, end)` or `.byte(i)`, because a letter can take up several bytes. A `Map` has `.get(key)`.

Refused:

```codi
fn main() uses io {
    let word = "hello"
    print(word[0])
}
```

Works:

```codi
fn main() uses io {
    let word = "hello"
    print(word.slice(0, 1))
}
```

### C310 This gives no value

<!--
this does not produce a value
`Nothing` is only a result, so no value can have this type
-->

Something that only does its work, such as `print`, gives nothing back that could be kept or handed over. For the same reason `Nothing` can't be the type of a variable, a field or a list. It only stands after `->`.

Refused:

```codi
fn main() uses io {
    let x = print("hello")
}
```

Works:

```codi
fn main() uses io {
    print("hello")
}
```

### C311 A value is not used

<!--
this value is never used
-->

This line works out something and throws it away, which is hardly ever meant. Store it, give it back, or remove the line.

Refused:

```codi
fn main() uses io {
    let a = 5
    a + 1
}
```

Works:

```codi
fn main() uses io {
    let a = 5
    let b = a + 1
    print(b)
}
```

### C312 A type contains itself without end

<!--
`*` contains itself, so it would never end
`*` keeps growing and never ends
`*` keeps calling itself with bigger types
-->

A value has to end somewhere. Put the inner value into a `List`, or into an enum with a variant that holds nothing.

Refused:

```codi
struct Person { name: Text, mother: Person }
```

Works:

```codi
struct Person { name: Text, parents: List[Person] }
```

### C313 A type does not get what it needs in [ ]

<!--
`*` takes no types in [ ]
`*` needs * type(s), but got *
-->

A type such as `Map` is written with the types that it holds, as in `Map[Text, Int]`.

Refused:

```codi
fn count(ages: Map[Text]) -> Int = ages.len()
```

Works:

```codi
fn count(ages: Map[Text, Int]) -> Int = ages.len()
```

### C314 A constant is a plain value

<!--
a constant must be a plain number, text, true or false
a constant can't contain `*`
-->

A constant is known before the program runs, so nothing is worked out in it. Use a function for everything else.

Refused:

```codi
const DAY = 24 * 60
```

Works:

```codi
const DAY = 1440
```

### C315 An enum without variants

<!--
enum `*` has no variants
-->

A value of an enum is one of its variants. Without any, there could never be a value.

Refused:

```codi
enum Nothing_here {}
```

Works:

```codi
enum Answer { Yes, No }
```

## Changes, conditions and loops

### C401 This can't be changed

<!--
`*` can't be changed
`*` can't be changed here, because this function holds its own copy of it
* can't be changed by position
this can't be assigned to
-->

What is declared with `let` stays as it is. Use `var` for what changes. A parameter belongs to the caller, so it needs `var` too, and the caller has to agree. A function without a name works with copies of the variables around it.

Refused:

```codi
fn main() uses io {
    let count = 1
    count += 1
}
```

Works:

```codi
fn main() uses io {
    var count = 1
    count += 1
    print(count)
}
```

### C402 A change that nobody agreed to

<!--
`*` changes this value
`*` does not change this value
`var` does not belong here
`*` changes its caller's value, so it can't be used as a value itself
-->

A function can only change its caller's variable if both say so: the parameter is declared with `var`, and `var` stands in front of the value in the call.

Refused:

```codi
fn grow(var n: Int) { n += 1 }

fn main() uses io {
    var count = 1
    grow(count)
}
```

Works:

```codi
fn grow(var n: Int) { n += 1 }

fn main() uses io {
    var count = 1
    grow(var count)
    print(count)
}
```

### C403 A change that would get in its own way

<!--
`*` can't change while a loop is reading it
this position changes the list it points into
the same variable can't be changed through two parameters at once
-->

Whether such a change shows at once or later would be hard to tell, so it is refused. Collect the changes in another variable first.

Refused:

```codi
fn main() uses io {
    var names = ["Ada"]
    for n in names { names.push(n + "!") }
}
```

Works:

```codi
fn main() uses io {
    var names = ["Ada"]
    var more: List[Text] = []
    for n in names { more.push(n + "!") }
    for n in more { names.push(n) }
    print(names.len)
}
```

### C404 The branches do not fit together

<!--
the branches disagree: one gives *, another gives *
this `if` has no `else`, so it may not produce a value
-->

When an `if` or `match` gives a value, every branch gives one, and all of the same type.

Refused:

```codi
fn main() uses io {
    let age = 30
    let word = if age > 17 { "adult" } else { 0 }
}
```

Works:

```codi
fn main() uses io {
    let age = 30
    let word = if age > 17 { "adult" } else { "child" }
    print(word)
}
```

### C405 A case is missing

<!--
this `match` does not cover: *
-->

A `match` has an answer for every value. So when a variant is added to an enum later, the compiler shows every place that has to think about it.

Refused:

```codi
enum Light { Red, Yellow, Green }

fn go(l: Light) -> Bool = match l {
    Red => false
    Green => true
}
```

Works:

```codi
enum Light { Red, Yellow, Green }

fn go(l: Light) -> Bool = match l {
    Red => false
    Yellow => false
    Green => true
}
```

### C406 This can never run

<!--
this line can never run
this arm can never run, because `_` above it catches everything
`*` is already covered above
-->

Something above it always leaves first, or takes every value. So the line is a mistake, or it is not needed.

Refused:

```codi
fn main() uses io {
    return
    print("hello")
}
```

Works:

```codi
fn main() uses io {
    print("hello")
}
```

### C407 Not every way ends with a value

<!--
* can finish without returning a value of type *
`*` must return a value of type *
this function does not say what it returns
-->

A function that promises a value gives one back on every way through it.

Refused:

```codi
fn word(n: Int) -> Text {
    if n == 1 { return "one" }
}
```

Works:

```codi
fn word(n: Int) -> Text {
    if n == 1 { return "one" }
    return "many"
}
```

### C408 This can't be looped over or matched

<!--
can't loop over *
can't match on *
this pattern does not fit a value of type *
-->

`for` goes through a list or a range such as `0..10`. `match` works with enums, whole numbers, texts, `true` and `false`.

Refused:

```codi
fn main() uses io {
    for i in 10 { print(i) }
}
```

Works:

```codi
fn main() uses io {
    for i in 0..10 { print(i) }
}
```

### C409 This works only inside a loop

<!--
`*` only works inside a loop
-->

`break` leaves a loop, and `continue` goes on with its next round. A function without a name is not part of the loop around it.

Refused:

```codi
fn main() uses io {
    if true { break }
}
```

Works:

```codi
fn main() uses io {
    for i in 0..10 {
        if i == 3 { break }
        print(i)
    }
}
```

## Errors: what can fail

### C501 An error is not handled

<!--
this can fail, and the error is not handled
-->

The type of this call ends with `!`, so it gives a value or an error. Say what happens then: `try` hands the error to the caller, and `catch` gives another value.

Refused:

```codi
fn main() uses io {
    let age = "abc".parse_int()
}
```

Works:

```codi
fn main() uses io {
    let age = "abc".parse_int() catch 0
    print(age)
}
```

### C502 This function can't fail

<!--
`*` needs a function that can fail, but `*` can't
`*` needs a function that can fail, and this one does not say what it returns
-->

`try`, `fail` and `expect` leave a function with an error. So its result has to say that this may happen, with `!` after the type.

Refused:

```codi
fn age(t: Text) -> Int {
    return try t.parse_int()
}
```

Works:

```codi
fn age(t: Text) -> Int! {
    return try t.parse_int()
}
```

### C503 There is no error to handle

<!--
`try` is not needed here
`catch` is not needed here
-->

This can't fail, so `try` or `catch` has nothing to do. Remove it.

Refused:

```codi
fn main() uses io {
    let n = "abc".len catch 0
}
```

Works:

```codi
fn main() uses io {
    let n = "abc".len
    print(n)
}
```

### C504 A `catch` without a value

<!--
this `catch` must give a value of type *
-->

The block after `catch` takes the place of the value that is missing. It ends with another one, or leaves with `return`, `fail` or `break`.

Refused:

```codi
fn main() uses io {
    let age = "abc".parse_int() catch why { print(why) }
}
```

Works:

```codi
fn main() uses io {
    let age = "abc".parse_int() catch why {
        print(why)
        0
    }
    print(age)
}
```

## Permissions and secrets

### C601 A permission is missing

<!--
`*` needs permission to *, but `*` does not declare it
-->

A function says in its first line what it does outside the program, after `uses`. Whoever calls it needs the same permission. So the first line of `main` shows everything that the program may do.

Refused:

```codi
fn main() {
    print("hello")
}
```

Works:

```codi
fn main() uses io {
    print("hello")
}
```

### C602 There is no such permission

<!--
there is no permission named `*`
-->

The permissions are `io`, `fs.read`, `fs.write`, `clock`, `secrets`, `net.connect`, `net.listen`, `local.connect`, `local.listen`, `env`, `random`, `process` and `system.network`. `fs`, `net` and `local` stand for both of their parts.

Refused:

```codi
fn main() uses files {}
```

Works:

```codi
fn main() uses fs.read, io {
    print(read_file("notes.txt") catch "nothing")
}
```

### C603 A secret stays closed

<!--
a Secret can't be used in an expression
a Secret can't be turned into text
a Secret can't go into a database as it is
`expose` opens a Secret, but this is *
-->

A `Secret` keeps passwords and private data out of logs, texts and databases. `expose` opens it where it is really needed, and that takes the permission `secrets`.

Refused:

```codi
fn main() uses io {
    let word = secret("hunter2")
    print("the password is {word}")
}
```

Works:

```codi
fn main() uses io, secrets {
    let word = secret("hunter2")
    print(expose(word).len)
}
```

### C604 A question to a database is put together unsafely

<!--
a question to a database is written out here, in quotes, with values as `*`
this value stands inside quotes
this value stands in a comment
a database can't hold a value of type *
-->

Text from outside must never become a command. So the question is written out in quotes, and values in `{ }` are handed over on their own, without quotes around them.

Refused:

```codi
use std.sqlite

fn find(db: sqlite.Database, name: Text) -> Int! {
    return (try db.rows("select id from people where name = '{name}'")).len
}
```

Works:

```codi
use std.sqlite

fn find(db: sqlite.Database, name: Text) -> Int! {
    return (try db.rows("select id from people where name = {name}")).len
}
```

## Interfaces and types that are left open

### C701 The type could be anything

<!--
`*` could be anything, so it may not have `*`
`*` could be anything, so it may not turn into text
`*` may not work on `*`, which could be anything
`*` needs a type that can be *, but `*` could be anything
`*` needs a type that promises `*`, but `*` could be anything
-->

Where a type is left open, only what every type can do is allowed. Ask for more after the name: `Equal` for `==`, `Order` for `<`, `Key` for keys of a `Map`, `Show` for text, or an interface.

Refused:

```codi
fn largest[T](a: T, b: T) -> T = if a < b { b } else { a }
```

Works:

```codi
fn largest[T: Order](a: T, b: T) -> T = if a < b { b } else { a }
```

### C702 The type can't do what is asked for

<!--
`*` needs a type that can be *, but * can't be
`*` needs a type that promises `*`, but * does not
* can't be used as a key
-->

The function or type asks for something that this type does not support.

Refused:

```codi
struct Point { x: Float, y: Float }

fn main() uses io {
    let names: Map[Point, Text] = Map.new()
}
```

Works:

```codi
struct Point { x: Int, y: Int }

fn main() uses io {
    let names: Map[Point, Text] = Map.new()
    print(names.len)
}
```

### C703 A promise is not kept

<!--
`*` promises `*`, but has no function `*`
`*` does not match what `*` asks for
`*` uses `*`, but `*` does not allow that
`*` can't promise `Order`, because something inside it can't be compared with ==
-->

A type that names an interface has all the functions that it asks for, with the same types and no more permissions. The help shows the line to write.

Refused:

```codi
struct Point: Show { x: Int, y: Int }
```

Works:

```codi
struct Point: Show { x: Int, y: Int }

fn Point.show(self: Point) -> Text = "{self.x}, {self.y}"
```

### C704 This can't be asked for or promised

<!--
`*` is not something a type can be asked for
`*` can't be promised
`*` promises `*` twice
`*` is an interface, not a type
-->

After `:` stands an interface, or `Equal`, `Order`, `Key` or `Show`. The compiler works out `Equal` and `Key` on its own. An interface is no type: where any type that keeps to it is meant, leave the type open.

Refused:

```codi
interface Shape { fn area(self) -> Float }

fn show(s: Shape) -> Float = s.area()
```

Works:

```codi
interface Shape { fn area(self) -> Float }

fn show[T: Shape](s: T) -> Float = s.area()
```

### C705 An interface is written differently

<!--
an interface can't have type parameters yet
a function in an interface can't have type parameters
the interface `*` asks for nothing
the first parameter of `*` has to be `self`
an interface only says what a type has to be able to do
`*` asks for `*` twice
-->

An interface lists functions without a body. Each one has `self` as its first parameter, which stands for the value itself.

Refused:

```codi
interface Shape { fn area() -> Float }
```

Works:

```codi
interface Shape { fn area(self) -> Float }
```

### C706 A name with two meanings

<!--
both `*` and `*` ask for `*`, so it is not clear which is meant
-->

Two interfaces that the type keeps to have a function by this name. Give one of them another name.

Refused:

```codi
interface Shape { fn size(self) -> Int }

interface File { fn size(self) -> Int }

fn both[T: Shape + File](x: T) -> Int = x.size()
```

Works:

```codi
interface Shape { fn area(self) -> Int }

interface File { fn size(self) -> Int }

fn both[T: Shape + File](x: T) -> Int = x.size() + x.area()
```

### C707 A function that gives nothing back

<!--
`*` needs a function that gives a value back, and this one gives none
-->

The results are collected, so there has to be one for each element. For work without a result, use a loop, or `tasks.each`.

Refused:

```codi
use std.tasks

fn main() -> ! uses io {
    let done = try tasks.map([1, 2], fn(x) -> ! { print(x) })
}
```

Works:

```codi
use std.tasks

fn main() -> ! uses io {
    try tasks.each([1, 2], fn(x) -> ! { print(x) })
}
```

### C708 Tasks can't share this

<!--
tasks can't share *, because it holds a function
-->

A function may hold values that only one task may use at a time. Share plain values, and let each task use the function on its own. What `look` gives back follows the same rule.

## Modules and packages

### C801 There is no such module

<!--
there is no standard module `*`
can't open the module `*`: *
the package `*` has no module `*`
-->

`use kitchen.recipes` opens the file `kitchen/recipes.codi` next to the main file, or in the folder of the package. Standard modules start with `std.`.

Refused:

```codi
use std.weather

fn main() {}
```

Works:

```codi
use std.time

fn main() uses clock, io {
    print(time.now().text())
}
```

### C802 A module is used twice or leads back to itself

<!--
`*` leads back to itself: *
`*` is already in use here
`*` is both a package and a file or folder of `*`
the package `*` leads back to itself: *
-->

Two modules can't need each other. Move what both of them need into a third one. And no two modules in one file can have the same last name.

Refused:

```codi
use std.time
use std.time

fn main() {}
```

Works:

```codi
use std.time

fn main() uses clock, io {
    print(time.now().text())
}
```

### C803 A file can't be built in

<!--
`embed` can only be the whole value of a constant
`embed` takes the path of a file next to this one, or in a folder below
a package can't use `embed` yet
can't read *: *
* is too large to build in
* is not text
-->

`const PAGE = embed("page.html")` puts a file into the program. The path starts at the folder of the module and stays in there. The file holds text and has at most 16 MB.

Refused:

```codi
const PAGE = embed("../page.html")

fn main() {}
```

### C804 The file `codi.package` can't be used

<!--
expected `*` *
expected the name of a package
expected the name of a permission
expected * in quotes
expected a new line
`*` can't be the name of a package
* can't contain `{ }`
`*` is not a version
a package can't use itself this way; its own files are always there
the folder of `*` is missing
the package `*` needs *, which `*` has not allowed
-->

This file says what the package is called, which version it is, which packages it uses, and what each of them may do. A package gets only what you allow it here.

### C805 A package can't be read

<!--
can't * */*: *
*/* holds a file whose name is not valid text
*/* is a link
the package * has too many folders
* holds a Codi file with an unusual name: *
the package * is too large
can't open the folder *: *
* is not a package
can't open the package `*`: *
two different folders are both used as the package `*`: * and *
the package in * is called `*`, not `*`
there is no * here or in a folder above
can't read the package file *: *
* belongs to someone else, so it was not used
-->

Every file of a package has to be a plain file that can be read, because the lock file covers all of them. The help says what to do.

### C806 The packages are not the ones that were locked

<!--
line * of * makes no sense
can't read codi.lock: *
the packages of `*` are not locked yet
the package `*` is not in *
the package `*` is not what was locked*
* lists `*`, which is no longer used
-->

`codi.lock` says exactly which code of each package was agreed to. If a package has changed since, look at the change first, and then run `codi lock`.

## Libraries for other languages

### C901 This can't be exported

<!--
* is a Secret, which can't leave Codi or come in from outside
* has the type *, which other languages can't hold
`*` has type parameters, so it can't be exported
`*` can't be `var` in an exported function
this file exports nothing, so it can't be a library
-->

Other languages can hold whole and decimal numbers, `true` and `false`, texts, lists, and structs and enums made of these.

### C902 A name does not work in another language

<!--
`*` would be `*` in *, which every object already has
`*` would be `*` in C, which is already taken
* and what releases * would both be `*` in C
`*` and * would both be `*` in *
`*` is a name that every library already has
a library can't be called `*`
`*` can't be the name of a Kotlin package
the type * has a name that the Kotlin file needs for itself
-->

Names from Codi are used in C, JavaScript and Kotlin too, and some are taken there. Choose another name.

## Warnings: the program works, but

### C951 A function holds more permissions than it needs

<!--
`*` lists `*` twice
`*` asks for `*`, but `*` already includes it
`*` asks for `*` but never needs it
`*` asks for `*` but only needs `*`
-->

The fewer permissions a function has, the less can go wrong in it. The help says what to write instead.

Works:

```codi
fn main() uses io {
    print("hello")
}
```

## A fault in Codi itself

### C999 The compiler made a mistake

<!--
internal error: *
`rt_*` takes *
there is no `*` like this
`hash` takes 1 value
-->

This is a fault in Codi, and not in your program. Please report it, with the program if you can share it.
