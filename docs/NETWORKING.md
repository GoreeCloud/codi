# Connections

`std.net` calls other computers, and lets them call you. It carries plain bytes and text over TCP. **Nothing is encrypted yet**, so use it on one computer or inside a private network that you trust.

## Calling

```codi
use std.net
use std.tasks

fn main() -> ! uses io, net.connect, clock {
    let answer = try tasks.within(2000, fn() = net.connect("127.0.0.1", 7070, fn(c) -> Text! {
        try c.send("hello\n")
        return (try c.read_line(100)).otherwise("nothing")
    }))
    print(answer)
}
```

The connection exists while the function that got it runs. When that ends, the connection is closed, whether it went well, failed, was cancelled or crashed. A connection that is kept for later finds itself closed.

## Serving

```codi
use std.net

fn answer(c: net.Connection) -> ! {
    while true {
        match try c.read_line(100) {
            Some(line) => try c.send("you said {line}\n")
            None => return
        }
    }
}

fn main() -> ! uses io, net.listen, clock {
    try net.serve(net.on(7070), answer, fn(why) { print("trouble: {why}") })
    print("bye")
}
```

- `net.on(7070)` lets in **only programs on the same computer**, 16 at once, for at most 30 seconds each. To change that, change its fields: `var how = net.on(7070)`, then `how.address = "0.0.0.0"` to let in everybody who can reach the computer. `at_once` can be up to 250, and `limit` is in thousandths of a second.
- What goes wrong in one connection ends only that connection. That includes a mistake such as a division by zero. The third argument is told about it.
- When the program is asked to stop, with Ctrl+C or by the system, it takes no new calls and finishes the ones it has. Then `serve` returns. Asked a second time, it stops at once.

## What a connection can do

| Call | What it does |
| --- | --- |
| `c.send(data)` | Sends everything, or fails |
| `c.read()` | Gives what has come in, as soon as there is something. Empty at the end |
| `c.read_line(most)` | The next line, or `None` at the end. Fails if the line is longer than `most` bytes, or stops in the middle |
| `c.read_exactly(count)` | Exactly that many bytes |
| `c.read_all(most)` | Everything until the end, if that is at most `most` bytes |
| `c.finish()` | Says that nothing more will be sent. Reading goes on |
| `c.address()` | The address of the other side |

Whatever comes from outside can be large, so every call that collects data asks for a limit.

`net.listen(address, port, work)` is there for more control. It gives a listener with `accept(work)`, `serve(...)` and `port`. With port 0 the system picks a free one.

## Permissions

- `net.connect` allows calling other computers, and `net.listen` allows being called. `net` means both.
- `send` and `read` need no permission, because nobody can get a connection without one. A function that you hand a connection to can use that connection, and its signature shows that it takes one.

## Time

Waits end when a task is cancelled, or when a limit from `tasks.within` has passed. See [Several tasks at once](TASKS.md). Without a limit, a call to a computer that is switched off can take minutes.

## Limits

- No encryption, no UDP, and no HTTP yet.
- Looking up a name, such as `example.com`, can't be cut short. The system gives up by itself after a while. Written addresses don't have this problem.
- `net.connect` allows calling any computer. It can't be limited to one yet.
- One task at a time can read from a connection, and one can send. They can do that at the same time as each other.
- After a crash in one connection, the memory that it held is not released.
- In a [library](LIBRARIES.md), other calls wait while one waits for a connection. `serve` doesn't listen for the stop signal there.
- A web page can't open connections of this kind. There they fail with a message.
