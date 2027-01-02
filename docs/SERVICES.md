# Building a service

A service runs for a long time, does several things at once, and has to survive mistakes, restarts and power cuts. These parts of the standard modules are for that. They work in every other program too.

## A value that tasks share

Tasks can't change each other's variables. When they need to, for example because one task reads something every minute and others show it to visitors, `tasks.share` holds a value for all of them:

```codi
use std.http
use std.tasks

fn main() -> ! uses io, net.listen, clock {
    try tasks.share("nothing yet", fn(news) -> ! {
        let both = try tasks.both(fn() -> Bool! {
            for i in 0..3 {
                try tasks.sleep(1000)
                try news.set("news number {i}")
            }
            return true
            }, fn() -> Bool! {
                try http.serve(http.on(8080), fn(r) -> http.Response! = http.plain(try news.get()), fn(why) = print(why))
                return true
        })
    })
}
```

| Call | What it does |
| --- | --- |
| `tasks.share(start, work)` | Does the work with a shared value, and ends the value after that |
| `s.get()` | What it is now. It stays that way for whoever has read it |
| `s.look(fn(value) = ...)` | Does something with what it is now, without copying it. Only what comes back is copied |
| `s.set(value)` | Replaces it |
| `s.change(fn(old) = ...)` | Makes the next value from the one before, and gives it |

Use `change` whenever the new value depends on the old one. Nothing gets lost: if another task was faster, the function is done again with what is there then. So it should do nothing that can't be repeated, such as printing. There is no lock, so no task can hold up another one or get stuck.

In a program that goes on after a mistake, such as a server, `get` copies the whole value. For a list with a million entries that takes longer than most other work. With `look`, a task takes out only what it needs: `try names.look(fn(m) -> Option[Text]! = m.get(key))`.

A shared value can hold everything but functions. What a program reads depends on how far the other tasks are, so the [promise about tasks](TASKS.md#the-promise) does not cover it.

## Going on after a mistake

A mistake such as an overflow stops a program. `tasks.alone` keeps it to one piece of work, and gives it as an error:

```codi
use std.tasks

fn average(l: List[Int]) -> Int = l.fold(0, fn(sum, x) = sum + x) / l.len

fn main() uses io {
    let a = tasks.alone(fn() -> Int! = average([])) catch why {
        print("no average: {why}")
        return
    }
    print("{a}")
}
```

Memory, connections, locks and database changes that the work had in hand are given back. `std.http` does this for every request by itself. On the web target the program still stops.

## Files that survive a crash

| Call in `std.files` | What it does |
| --- | --- |
| `files.replace(path, data)` | Puts a whole new file in place of the old one, in one step. After a crash or a power cut, the old or the new one is there, never half of one |
| `files.read(path, limit)` | The data of a regular file and what kind of file it was, both from the same opened file. `read_target` follows links |
| `files.exists(path)`, `files.remove(path)`, `files.make_folder(path)` | `remove` and `make_folder` say whether there was something to do |
| `files.lock(path, work)` | Does the work while no other program holds the same lock. Fails at once if one does. A crash gives it back |

New files and folders can only be opened by the user that the program runs as. A crash in the middle of `replace` can leave a file whose name starts with `.new-`. Remove those when you start.

## Time and hashes

`time.now()` is a moment in nanoseconds since 1970. `time.parse("2026-12-24T03:53:08+01:00")` reads what most programs write, and `t.text()` writes it in UTC. Moments from 1677 to 2262 fit. `hash.sha256(text)` gives the SHA-256 of a text.

## Files built into the program

```codi
const PAGE = embed("page.html")
```

The compiler puts the file into the program, so one file is all that has to be copied to a server. The path starts at the folder of the module and can't lead out of it. It has to be text, and at most 16 MB. Packages can't do this yet.

## Limits

- `embed` holds text only, so no pictures except SVG.
- In a task that `tasks.alone` protects, and in answers of `std.http`, reading and changing a shared value copies all of it. That takes about a thousandth of a second for a megabyte.
- `hash.sha256`, and everything in `std.files`, does not work on the web target. The clock stands still there.
