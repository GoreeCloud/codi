# Databases in a file

`std.sqlite` keeps data in a database that is one file. For a database server, there is [`std.postgres`](POSTGRES.md). It uses [SQLite](https://sqlite.org), which most computers have already, and its language SQL.

```codi
use std.sqlite

fn main() -> ! uses io, fs {
    try sqlite.open("notes.db", fn(db) -> ! {
        let steps = try db.upgrade(["create table notes (id integer primary key, text text not null, done integer not null default 0) strict"])
        let text = "it's time for tea"
        let new = try db.run("insert into notes (text) values ({text})")
        print("this is note {new.last_id}")

        for row in try db.rows("select id, text from notes where done = {false} order by id") {
            print("{try row.int("id")}: {try row.text("text")}")
        }
    })
}
```

The database is there while the function that got it runs. When that ends, it is closed, whether it went well, failed or crashed. A new file can be read only by the person whose program made it.

## Values can't become commands

In many languages, a name such as `'); drop table notes; --` can take over a database. Here, a value in `{ }` goes to the database on its own, and is never read as part of the command. That needs no care, because the other way does not compile:

- Quotes around a value are refused, since it needs none.
- Text from a variable is refused as a whole command. It has to be written out in the program.
- A `Secret` is refused.

These fit: `Int`, `Float`, `Bool` (kept as 0 or 1), `Text`, an `Option` of these (`None` is kept as `null`), and `sql.bytes(data)` for anything that is not UTF-8 text. A type of your own fits if it has a function `to_sql` that gives a `sql.Value`.

A question that depends on what is asked for is put together from parts:

```codi
use std.sql
use std.sqlite

fn main() -> ! uses io {
    try sqlite.in_memory(fn(db) -> ! {
        let made = try db.run("create table people (name text, age integer) strict")
        let added = try db.run("insert into people values ({"Ada"}, {36}), ({"Alan"}, {41})")

        let from = 40
        var question = sql.query("select name from people where true")
        if from > 0 { question = question.add(" and age >= {from}") }
        for row in try db.rows(question.add(" order by name")) { print(try row.text("name")) }
    })
}
```

The name of a table or a column can't be a value. `sql.raw(text)` takes any text that your program made itself. Never use it with text from somebody else.

## What a database can do

| Call | What it does |
| --- | --- |
| `db.run(...)` | Something that gives no rows. Says how many were `changed`, and the `last_id` |
| `db.rows(...)` | All rows |
| `db.first(...)` | The first row, or `None` |
| `db.each(..., work)` | One row after another, for answers too large to keep |
| `db.change(work)` | All or nothing, see below |
| `db.upgrade([...])` | Brings the tables up to date, see below |
| `db.copy_to(path)` | A whole copy in a new file, also while it is in use. It never replaces a file |
| `db.waiting(ms)` | The same database, with another limit for waiting. At first it is 5000 |

A row gives its fields by name: `int`, `float`, `bool`, `text` and `bytes`. If a field may be empty, use `maybe_int` and so on, which give an `Option`. A field that holds something else is an error, not a guess.

`sqlite.read(path, work)` opens a file only to read it, and needs only `fs.read`. `sqlite.in_memory(work)` needs no permission, and is gone at the end.

## All or nothing

```codi
use std.sqlite

fn move(db: sqlite.Database, from: Int, to: Int, amount: Int) -> ! {
    try db.change(fn(t) -> ! {
        let a = try t.run("update accounts set money = money - {amount} where id = {from}")
        let b = try t.run("update accounts set money = money + {amount} where id = {to}")
        if a.changed + b.changed != 2 { fail "there is no such account" }
    })
}

fn main() -> ! uses io {
    try sqlite.in_memory(fn(db) -> ! {
        let steps = try db.upgrade(["create table accounts (id integer primary key, money integer not null check (money >= 0)) strict", "insert into accounts values (1, 100), (2, 0)"])
        try move(db, 1, 2, 30)
        move(db, 1, 5, 30) catch why { print("not done: {why}") }
        print("{(try db.rows("select * from accounts where money = 70")).len}")
    })
}
```

If the work fails, crashes, or runs out of time, nothing of it has happened. The same holds if the program is killed or the power fails. When `change` has ended well, it is on the disk.

Nobody else sees a change that is half done. One task at a time uses a database, and others wait for their turn, so keep changes short, and don't wait for other computers in the middle of one.

## Tables that grow with the program

`db.upgrade` takes a list of steps. Each one is done once in the life of a file, and the file remembers how many it has had. A new version of your program adds steps at the end, and never changes old ones. Either all missing steps happen or none. A file that has had more steps than the program knows is refused, so that an old version can't damage it.

Write `strict` after a table. Then its columns only take what they say.

## In a web server

Open the database once, around the server, and use it in every answer:

```
try sqlite.open("notes.db", fn(db) -> ! {
    try http.serve(http.on(8080), fn(r) = answer(db, r), trouble)
})
```

## How it is kept safe

- Everything that was answered is on the disk (`synchronous=EXTRA`), and what is deleted is written over (`secure_delete`).
- References between tables are checked (`foreign_keys`).
- A program can't switch these off, and can't reach other files with `ATTACH`, because its permissions would not show it.
- SQLite is the one of the system, version 3.37 or newer. A security update of the system reaches every Codi program, without building it again. [Android is different](#on-android).
- It keeps the classic journal instead of the faster "WAL" one. Most versions of SQLite before 3.51.3 have a [rare fault](https://sqlite.org/wal.html#walresetbug) there that can damage a file, and many systems still have such a version.

## On Android

Apps can't reach the phone's SQLite, except through Java, and on older phones it is too old. So a library for Android brings its own, version 3.55.0. Your code stays the same.

- The app gives the path, usually in `context.filesDir`, where no other app can read it.
- The library grows by about 1.5 MB for each kind of processor.
- **You have to update it.** Updates of the phone don't reach this SQLite. When Codi brings a newer one, build your app again.
- Never open the same file from two libraries, or also with Android's own database classes. Two copies of SQLite in one app don't see each other's locks, and [that can damage the file](https://sqlite.org/howtocorrupt.html#multiple_copies_of_sqlite_linked_into_the_same_application).
- It can search in texts (FTS5) and do mathematics. FTS3, FTS4 and R-tree are left out.
- The first build takes about a minute longer. Codi keeps the result in `~/.cache/codi`, which you can delete at any time.

## Limits

- Not on a web page. There it fails with a message.
- One task at a time uses a database, also to read. That is plenty for a family, and too little for a service with thousands at once.
- Every change waits for the disk. That took 26 thousandths of a second on a server with an ordinary disk, so about 40 changes a second. Many rows in one change take hardly longer than one.
- A row and an answer from `rows` are whole in memory. A single value can have up to 1 GB.
- The file is not encrypted. Everybody who can read it can read what is in it.
- A file on a network drive is not safe if several computers use it.
- If a program is killed while it makes a copy, an empty file and one that ends in `.part` can stay behind. Delete both.
- `db.upgrade` can't go back. Make a copy first with `db.copy_to`.
