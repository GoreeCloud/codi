# Web pages and web services

`std.http` answers browsers and other programs, and asks web servers for things. It speaks HTTP/1.1, over the connections of [`std.net`](NETWORKING.md).

## Serving

```codi
use std.http

fn page(r: http.Request) -> http.Response! {
    if r.path != "/" { return http.not_found() }
    let name = r.param("name").otherwise("you")
    return http.html("<!doctype html><title>Hello</title><h1>Hello, {http.escape(name)}!</h1>")
}

fn main() -> ! uses io, net.listen, clock {
    print("open http://localhost:8080/?name=Ada in a browser")
    try http.serve(http.on(8080), page, fn(why) { print("trouble: {why}") })
}
```

A function gets each request and gives an answer.

| In a request | What it is |
| --- | --- |
| `r.method`, `r.path` | `"GET"`, `"/notes/My list"`. The path is decoded, and never holds a part `..` |
| `r.param("name")` | A value from the address, as in `?name=Ada` |
| `r.form("name")` | A value from a form on a web page. [Files and several values](SIGNING-IN.md#forms-with-files) work as well |
| `r.cookie("theme")` | A [cookie](SIGNING-IN.md#cookies-of-your-own) that the browser has kept |
| `r.header("accept")` | A header. Capital letters make no difference |
| `r.body`, `r.query`, `r.headers`, `r.from` | What was sent along, everything after the `?`, all headers, and the address of the caller |
| `r.asked` | The name that the caller asked for when the encryption began, which can differ from the `Host` header. See [`c.asked()`](NETWORKING.md) |

| An answer | What it is |
| --- | --- |
| `http.html(page)` | A web page. **Put text from somebody else through `http.escape` first**, or it can bring its own code |
| `http.plain(text)`, `http.json(value)` | Text, and a value of [`std.json`](../std/json.codi) |
| `http.not_found()`, `http.redirect("/new")` | Status 404, and "look there instead" |
| `http.reply(200, "image/png", data)` | Anything else |
| `.with_status(201)`, `.with_header("Cache-Control", "no-store")`, `.with_cookie(c)` | The same answer with something changed |

If the function fails, or makes a mistake such as a division by zero, the caller gets "500 Internal Server Error" and nothing more. The reason goes to the last argument of `serve`. The server goes on, and gives back all memory that the request held.

### Who can reach it

`http.on(8080)` lets in **only programs on the same computer**, and answers only to names such as `localhost`. That second part matters: without it, a web page from elsewhere could have its own name lead to your computer, and read what your server says.

For others, it takes a certificate, and best the names that the server goes by:

```codi
use std.http

fn main() -> ! uses io, net.listen, clock, fs.read {
    var how = http.on(8443)
    how.place = how.place.with_certificate(try read_file("server.pem"), secret(try read_file("server.key")))
    how.place.address = "0.0.0.0"
    how.names = ["notes.home"]
    try http.serve(how, fn(r) = http.plain("hello\n"), fn(why) { print("trouble: {why}") })
}
```

If another program takes care of the encryption and passes requests on, `names` is needed as well.

| Setting | At first | What it limits |
| --- | --- | --- |
| `how.place.at_once` | 64 | How many connections are served at the same time. Others wait. 250 at most |
| `how.place.limit` | 30000 | Thousandths of a second for one request, from its first line to the end of the answer |
| `how.idle` | 5000 | How long a connection may wait for its next request |
| `how.body` | 1000000 | Bytes that a request may bring along |

`serve` stops when the program is asked to, after the last answer. It doesn't wait for connections that rest between two requests. See [Connections](NETWORKING.md#serving).

### Changing things

A browser also sends requests that another web page asked for. So never change anything on a `GET`. Other requests from another website are refused with status 403, and your function never sees them. `how.guests` names the websites that may send some.

For keeping people signed in, see [Signing in on a website](SIGNING-IN.md).

## Asking

```codi
use std.http
use std.json

fn main() -> ! uses io, net.connect, clock {
    let page = try http.get("https://example.com/search?find=" + http.encode("tea & milk"))
    if page.status == 200 { print(page.body) } else { print("it said {page.status}") }

    var question = http.ask("POST", "https://example.com/notes").with_header("Accept", "application/json")
    question = question.with_body("application/json", json.write(json.Json.Text("buy tea"), 0))
    question.limit = 5000
    print("{(try question.send()).status}")
}
```

- `.for_host("photos.example.org")` tells the server that name instead of the one in the address, for a program that passes requests on. Whom to call, and whose certificate has to fit, still comes from the address.
- `.adding_nothing()` leaves out the `User-Agent`, `Accept` and `Accept-Encoding` that are sent otherwise, so that a program that passes requests on says nothing that its visitor did not say. If you pass on an `Accept-Encoding`, the answer can be packed. It is handed over as it came, together with its `Content-Encoding`.
- `https://` is encrypted, and checks who answers. `http://` is not encrypted. `.trusting(certificates)` works as it does [for connections](NETWORKING.md#calling).
- An answer such as 404 is an answer, not an error. Errors are for when there is no whole answer.
- All of it may take 30 seconds and give back 10 MB. `question.limit` and `question.most` change that.
- It does not follow to another address by itself. The status is then 301 to 308, and `r.header("location")` says where to. That way nothing is sent to a place you did not name.
- `.outside_only()` never asks this computer or one in a private network, whatever the name leads to. Use it for addresses that somebody else typed, and when you follow to another address. [More about that](NETWORKING.md#names-that-somebody-else-typed).
- `http.encode` makes any text fit into an address, and `http.decode` is the way back.

## Bit by bit

A large file, or news that never end, should not have to fit into memory. `http.serve_calls` hands over each request before its body has come, and the answer can go out piece by piece.

```codi
use std.http
use std.net
use std.tasks

fn news(x: http.Call) -> ! uses clock {
    if x.request.path == "/count" {
        let bytes = try x.pieces(fn(piece) -> ! { try tasks.check() })
        try x.answer(http.plain("{bytes} bytes came in\n"))
        return
    }
    try x.stream(http.reply(200, "text/event-stream", ""), Option.None, fn(out) -> ! {
        var i = 0
        while not net.stopping() {
            i += 1
            try out.send("data: {i}\n\n")
            try tasks.sleep(1000)
        }
    })
}

fn main() -> ! uses io, net.listen, clock {
    var how = http.on(8080)
    how.body = 5000000000
    try http.serve_calls(how, news, fn(why) { print("trouble: {why}") })
}
```

| On the way in | What it does |
| --- | --- |
| `x.request`, `x.size` | The request without its body, and how long the body will be, if the caller has said so |
| `x.pieces(fn(piece) …)` | Hands over the body as it comes in, and says how long it was. Once |
| `x.body(most)` | The whole body, if it is at most that long |

| On the way out | What it does |
| --- | --- |
| `x.answer(response)` | Sends an answer that is there as a whole |
| `x.stream(response, size, fn(out) …)` | Sends the status and the headers, and then what `out.send(piece)` gets. `size` is `Option.Some(bytes)` if you know it, and `Option.None` otherwise |

- `out.send` waits while the other side can't take more. So a slow reader makes the sender slow, and nothing piles up in memory.
- **A missing end is never hidden.** If the function fails halfway, the connection is cut without the end that was announced, so the caller sees that something is missing. A mistake before the first piece still gives "500 Internal Server Error".
- `how.place.limit` is the longest pause here: how long either side may take for the next piece. All together may take as long as it needs. Whoever sends drop by drop, less than 1000 bytes a second after the first pause, is let go with status 408.
- `how.body` is still the most that a request may bring along.
- An answer without an end of its own should look at `net.stopping()`, or the program can't stop while somebody listens.
- A body that ends too early is the caller's mistake: the function fails, and the caller gets status 400 if it still listens.
- What comes after a body that was not read is never taken for a new request. The connection ends there.

As the one that asks, `open` hands over the answer before its body has come, and `open_sending` also sends a body bit by bit. Together they pass everything on to another server without holding it:

```codi
use std.http

fn pass(x: http.Call) -> ! uses net.connect, clock {
    var q = http.ask(x.request.method, "http://127.0.0.1:9000" + x.request.path)
    q.most = 5000000000
    try q.open_sending(x.size, fn(out) -> ! { let sent = try x.pieces(fn(p) = out.send(p)) }, fn(r, body) -> ! {
        try x.stream(http.plain("").with_status(r.status), body.size, fn(out) -> ! { let got = try body.pieces(fn(p) = out.send(p)) })
    })
}

fn main() -> ! uses io, net.listen, net.connect, clock {
    try http.serve_calls(http.on(8080), pass, fn(why) { print("trouble: {why}") })
}
```

If the caller breaks off, the other server sees that the end is missing, and the other way round.

## Only one meaning

When two programs read the same request in different ways, somebody can hide a second request inside the first. So `std.http` refuses what could be read in two ways, closes the connection, and never hands it to your function. That covers two lengths, a length together with pieces, lines that end in the wrong way, spaces in the wrong place, two hosts, `..` or a hidden slash in a path, and more.

Text that you put into a header can't start a new line there. Such an answer fails.

It is tested with requests that are damaged at random. Go's web server gets the same ones, and whatever both accept, they have to understand in the same way.

## Limits

- `serve`, `get` and `send` hold a body as a whole text in memory. For more, see [Bit by bit](#bit-by-bit).
- A question sends its whole body before it reads the answer. So two sides that talk at the same time are not possible yet.
- HTTP/1.1 and 1.0 only. No HTTP/2, no WebSocket, and no compression.
- Each connection takes a thread, 250 at most. A service for thousands at once needs another program in front.
- When asking, each question makes a new connection.
- A path with `%2F` or `%5C` in it is refused, even if you would know what to do with it.
- Encryption has the [limits of `std.net`](NETWORKING.md#limits).
- A web page built with Codi can't use it. There the browser's own `fetch` does this.
