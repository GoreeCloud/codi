# Several tasks at once

`std.tasks` does several things at the same time, on as many processor cores as there are.

```codi
use std.tasks

fn count(path: Text) -> Int! uses fs.read = (try read_file(path)).split("\n").len

fn main() -> ! uses io, fs.read {
    let files = ["a.txt", "b.txt", "c.txt"]
    let lines = try tasks.map(files, count)
    for i in 0..files.len { print("{files[i]}: {lines[i]}") }
}
```

## The promise

**The answer is always the one that doing the tasks one after another would give.** The results are in the order of the list. If several tasks fail, the error is that of the first one in the list, not of the fastest. The same goes for a mistake that stops the program, such as a division by zero.

Three things make that possible:

- A task can't change a variable outside itself. The compiler refuses it. So two tasks can never write to the same value.
- A task that fails cancels only those after it in the list. Those before it go on, because one of them may fail as well.
- No task goes on after the call that started it. When `map` returns, everything it started has ended.

What tasks do to the outside world, or to a [value that they share](SERVICES.md#a-value-that-tasks-share), is not part of the promise. Lines that they print come in any order, but each line stays whole. If task 2 fails, task 5 may already have written its file.

## What there is

| Call | What it does |
| --- | --- |
| `tasks.map(list, work)` | Does the work for every value, and gives a list of results |
| `tasks.map_at_most(4, list, work)` | The same, with at most 4 at a time |
| `tasks.each(list, work)` | For work that gives nothing back |
| `tasks.both(first, second)` | Two different things. The result has `first` and `second` |
| `tasks.within(500, work)` | Gives up after 500 thousandths of a second, with an error |
| `tasks.sleep(100)` | Waits, and fails at once when the task is cancelled |
| `tasks.share(start, work)` | A value that tasks can read and change while they run. See [Building a service](SERVICES.md) |
| `tasks.alone(work)` | Gives a mistake that would stop the program as an error |
| `tasks.wanted()` | Says whether the result is still needed |
| `tasks.check()` | Fails if the result is no longer needed |

`map` and `each` run up to 16 tasks at a time. Tasks can start tasks of their own. All together there are never more than 256 threads, and it still works when the system gives fewer.

A task shares the permissions of the function it is written in. `within` and `sleep` need `clock`.

## Cancelling

Cancelling is a request, not a force. A task ends at its next `sleep`, `check`, or use of a file or a [connection](NETWORKING.md). A long calculation should look now and then:

```codi
for i in 0..rows.len {
    if i % 1000 == 0 { try tasks.check() }
    total += rows[i]
}
```

`within` works the same way: it can't end a calculation that never looks. If the work ends well but late, its result is still used.

`catch` also catches the error of a cancelled task. That does no harm, because nobody sees what it gives after that.

## Good to know

- On the web, tasks run one after another, with the same answer. `sleep` holds up the page.
- In a [library](LIBRARIES.md), one call can use several cores. Different calls still take turns.
- Programs that don't use `std.tasks` are exactly as fast as before. While tasks run, counting who uses a value costs a little more.
- After a mistake such as an overflow in a task, the memory that task held is not released. In a program that makes no difference, because it stops. A server goes on, and gives it back. A library keeps a little memory for each such call.
- `within`, `each` and other calls take work that gives nothing back, as `fn() -> ! { ... }`. `map` and `both` need a result; `return true` will do.
