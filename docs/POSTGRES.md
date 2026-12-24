# PostgreSQL

`std.postgres` works with a [PostgreSQL](https://www.postgresql.org) database, on the same computer or another one. Questions are written as [for a database in a file](SQLITE.md), and values can't become commands here either.

```codi
use std.postgres

fn main() -> ! uses io, net.connect, env {
    let password = secret(try env_var("NOTES_PASSWORD").or_fail("set NOTES_PASSWORD"))
    let server = postgres.at("db.home", "notes", "notes_app").with_password(password)
    try postgres.open(server, fn(db) -> ! {
        let steps = try db.upgrade(["create table notes (id bigint generated always as identity primary key, text text not null, done boolean not null default false)"])
        let text = "it's time for tea"
        let new = try (try db.first("insert into notes (text) values ({text}) returning id")).or_fail("no note")
        print("this is note {try new.int("id")}")

        for row in try db.rows("select id, text from notes where done = {false} order by id") { print("{try row.int("id")}: {try row.text("text")}") }
    })
}
```

The database is there while the function that got it runs. When that ends, all connections are closed, whether it went well, failed or crashed.

## Which database

| Setting | At first | What it means |
| --- | --- | --- |
| `postgres.at(host, database, user)` | | The connection is encrypted, and the server has to prove that it is `host` |
| `.with_password(secret)` | none | The password itself is never sent, not even in a scrambled form. Server and program prove to each other that they know it |
| `.trusting(certificates)` | the system's list | For a server with a certificate of your own, as [for connections](NETWORKING.md#calling) |
| `server.port` | 5432 | |
| `server.plain` | `false` | Without encryption, when it is `true`. Only for the same computer, or a network that you trust |
| `server.most` | 8 | How many connections there are at the same time |
| `server.wait` | 5000 | Thousandths of a second that a task waits for one of them |
| `server.limit` | 10000 | Thousandths of a second for making a connection |

A server that takes a password in an old way (`md5` or `password`) is refused, and so is one that lets the program in without asking for the password that it was given. That could be a trap.

To change a setting, keep the server in a variable first: `var server = postgres.at(...)`, then `server.port = 5433`.

## What a database can do

`run`, `rows`, `first`, `each`, `change`, `upgrade` and `waiting` work as [for a database in a file](SQLITE.md#what-a-database-can-do). These things are different:

- **Several tasks at the same time.** Each one gets a connection of its own, and uses it again later. In a web server, open the database once, around the server.
- **The number of a new row** comes from the question itself, as in the example above: `returning id`.
- **An error inside a change gives up the whole change**, also if your program deals with the error. PostgreSQL works that way. Where a row may be there already, use `on conflict do nothing`.
- **A change may be done more than once.** If somebody else changed the same things at the same time, it is undone and starts again from the beginning. That happens up to 20 times. So do nothing in it that can't be repeated, such as sending a message.
- **There is no `copy_to`.** PostgreSQL's own `pg_dump` makes copies.

```codi
use std.postgres

fn move(db: postgres.Database, from: Int, to: Int, amount: Int) -> ! {
    try db.change(fn(t) -> ! {
        let a = try t.run("update accounts set money = money - {amount} where id = {from}")
        let b = try t.run("update accounts set money = money + {amount} where id = {to}")
        if a.changed + b.changed != 2 { fail "there is no such account" }
    })
}

fn main() -> ! uses net.connect {
    var server = postgres.at("127.0.0.1", "bank", "bank_app").with_password(secret("only for trying this out"))
    server.plain = true
    try postgres.open(server, fn(db) = move(db, 1, 2, 30))
}
```

Changes behave as if they had happened one after another (`serializable`). If the line breaks at the very moment when a change is finished, nobody can know whether it was made. Then the error says so.

## Kinds of values

| In PostgreSQL | In Codi |
| --- | --- |
| `smallint`, `integer`, `bigint` | `Int` |
| `real`, `double precision` | `Float` |
| `boolean` | `Bool` |
| `bytea` | `sql.bytes(...)`, and `row.bytes(...)` |
| Everything else: `text`, `numeric`, `date`, `timestamptz`, `uuid`, `jsonb`, lists and so on | `Text`, as PostgreSQL writes it. Times are in UTC |

Text also goes the other way: `{day}` with the text `2026-12-24` fits into a column for dates. If PostgreSQL can't tell what is meant, say it: `{day}::date`. A sum of `bigint` is a `numeric` there, so write `sum(money)::bigint` to get an `Int`.

## Good to know

- `set` changes something for whoever uses the connection next, so only `set local` works, inside a change. `begin`, `commit`, `listen`, `copy` and `prepare` are refused too.
- When a task is cancelled or runs out of time, its connection is closed, and PostgreSQL stops the work within a tenth of a second.
- An error ends with PostgreSQL's own code, such as `(23505)` for something that is there already. Its details are left out, because they often repeat what is stored, and errors end up in logs.
- `db.upgrade` keeps its count in a table named `codi_upgrade`. If several programs start at once, one does the work and the others wait.

## Limits

- Only tried with PostgreSQL 16. Others from 15 on should work, but have not been tried.
- A row, and an answer from `rows`, are whole in memory. `each` gets 500 rows at a time.
- Passwords with unusual characters can fail, because Unicode has several ways to write some of them. Letters, digits, spaces, signs and common accents work.
- Not in a web page. On Android it can't sign in with a password yet, because apps can't reach an OpenSSL there.
- A program that sits between Codi and PostgreSQL, such as PgBouncer, has not been tried.
