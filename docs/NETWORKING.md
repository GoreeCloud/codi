# Connections

`std.net` calls other computers, and lets them call you. It carries bytes and text over TCP, and [packets](#packets) over UDP. Calls to other computers are encrypted with TLS, unless you ask for a plain one. For web pages and web services, there is [`std.http`](HTTP.md) on top of it.

## Calling

```codi
use std.net
use std.tasks

fn main() -> ! uses io, net.connect, clock {
    let answer = try tasks.within(5000, fn() = net.connect(net.to("example.com", 443), fn(c) -> Text! {
        try c.send("HEAD / HTTP/1.1\r\nHost: example.com\r\nConnection: close\r\n\r\n")
        return (try c.read_line(1000)).otherwise("nothing")
    }))
    print(answer)
}
```

The connection exists while the function that got it runs. When that ends, the connection is closed, whether it went well, failed, was cancelled or crashed. A connection that is kept for later finds itself closed.

`net.to(host, port)` is encrypted. The connection only comes about if the other side proves that it is `host`: its certificate has to be for that name or address, valid today, and signed by somebody that the system trusts.

For a server of your own, with a certificate that no public authority signed, hand over what to trust instead. It can be your own authority or the certificate of the server itself:

```
net.connect(net.to("files.home", 8443).trusting(try read_file("home-authority.pem")), work)
```

`net.plain(host, port)` is **not encrypted**. Everybody on the way can read and change what is sent. Use it for programs on the same computer, or inside a network that you trust.

There is no way to encrypt without checking the certificate, because that would only look safe.

### Names that somebody else typed

A name can lead anywhere, also to `127.0.0.1` or to a computer behind your router. If the people who use your program may type a name, they could use it to reach what only your server can reach. So say that you want none of that:

```
net.connect(net.to(host, 993).outside_only(), work)
```

The addresses are checked after the name was looked up, and just those are called, so a name that changes its mind in between gains nothing. Refused are this computer, private and shared networks, addresses without a fixed meaning such as `169.254.169.254`, groups, examples, and tunnels such as 6to4. `net.is_outside(address)` gives the same answer for one written address.

**It can't know your own addresses on the internet.** If computers in your network have public IPv6 addresses, protect them with a firewall as well.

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

- `net.on(7070)` lets in **only programs on the same computer**, 16 at once, for at most 30 seconds each. To change that, change its fields: `var how = net.on(7070)`, then `how.address = "0.0.0.0"` to let in everybody who can reach the computer. That needs a certificate. `at_once` can be up to 250, and `limit` is in thousandths of a second.
- What goes wrong in one connection ends only that connection. That includes a mistake such as a division by zero. The memory it held is given back, and the third argument is told about it.
- When the program is asked to stop, with Ctrl+C or by the system, it takes no new calls and finishes the ones it has. Then `serve` returns. Asked a second time, it stops at once.
- `net.stopping()` says whether that has happened, for work that would go on by itself. A connection that only waits for the other side's next question should use `c.next()`, or it holds up the end.

### With a certificate

```codi
use std.net

fn main() -> ! uses io, net.listen, clock, fs.read {
    var how = net.on(8443).with_certificate(try read_file("server.pem"), secret(try read_file("server.key")))
    how.address = "0.0.0.0"
    try net.serve(how, fn(c) = c.send("hello\n"), fn(why) { print("trouble: {why}") })
}
```

The first file holds the certificate of the server, followed by those between it and the authority. The second one holds its key, without a password. Both are read when the server starts. To show renewed ones without starting again, see below.

### Several certificates, and new ones while it runs

```codi
use std.net
use std.tasks

fn how() -> net.Server! uses fs.read = net.on(8443)
    .with_certificate_for(["photos.example.org"], try read_file("photos.pem"), secret(try read_file("photos.key")))
    .with_certificate_for(["example.org", "*.example.org"], try read_file("rest.pem"), secret(try read_file("rest.key")))

fn main() -> ! uses io, net.listen, clock, fs.read {
    try net.listen(try how(), fn(l) -> ! {
        let both = try tasks.both(fn() -> Bool! {
            try l.serve(fn(c) = c.send("hello\n"), fn(why) { print("trouble: {why}") })
            return true
            }, fn() -> Bool! {
                while not net.stopping() {
                    try tasks.sleep(1000)
                    if try renewed() { l.exchange(try how()) catch why { print("the old certificates stay: {why}") } }
                }
                return true
        })
    })
}
fn renewed() -> Bool! = false
```

- A caller says which name it wants before anything is encrypted, and gets the certificate for that name. The name itself comes first, and then one with a star. `*.example.org` stands for exactly one more part.
- `with_certificate` is for everybody else. **Without it, whoever asks for another name, or for none, is turned away,** and does not hear which names there are.
- A certificate that does not hold the names it is given for is refused, because browsers would refuse it. So are two certificates for one name.
- `l.exchange(server)` shows the certificates of `server` from the next call on, all at once. Whoever is connected stays so. If anything is wrong with one of them, it fails, and the listener goes on with those it has.
- On Android, a server can show only one certificate. It can exchange that one.

Without a certificate, a server on any address but this computer's own refuses to start. If something else takes care of the encryption, or the network is safe, set `how.plain = true`.

## What a connection can do

| Call | What it does |
| --- | --- |
| `c.send(data)` | Sends everything, or fails |
| `c.read()` | Gives what has come in, as soon as there is something. Empty at the end |
| `c.read_some(most)` | The same, but at most this many bytes. The rest stays for the next one who reads |
| `c.next()` | Waits for the other side to go on. False if the program was asked to stop first |
| `c.read_line(most)` | The next line, or `None` at the end. Fails if the line is longer than `most` bytes, or stops in the middle |
| `c.read_strict_line(most)` | The same, but a line has to end with `\r\n`, as the rules of the web ask |
| `c.read_exactly(count)` | Exactly that many bytes |
| `c.read_all(most)` | Everything until the end, if that is at most `most` bytes |
| `c.finish()` | Says that nothing more will be sent. Reading goes on |
| `c.address()` | The address of the other side |
| `c.asked()` | For a server: the name that the caller asked for when the encryption began. Empty if there was none, `"?"` if it was no name. Always empty on Android |

With encryption, the end of what the other side sends is part of what is protected. If the connection is cut before that, reading fails, instead of giving half of it as if it were all.

Whatever comes from outside can be large, so every call that collects data asks for a limit.

`net.listen(how, work)` is there for more control. It gives a listener with `accept(work)`, `serve(answer, trouble)`, `serve_long(answer, trouble)` and `port`. `serve_long` is for connections that stay for long: the limit then only holds for agreeing on the encryption, and your function sets its own with `tasks.within`. With port 0 the system picks a free one.

## Packets

Packets (UDP) are short messages that arrive whole or not at all. They suit questions with short answers, as in DNS. They can get lost, come twice or in another order, so a program that asks has to ask again after a while.

```codi
use std.net
use std.tasks

fn main() -> ! uses io, net.connect, clock {
    let to = net.plain("127.0.0.1", 7071)
    print(try tasks.within(2000, fn() = net.packets(to, fn(p) -> Text! {
        try p.send("hello")
        return p.receive(512)
    })))
}
```

The one that answers:

```codi
use std.net

fn main() -> ! uses io, net.listen, clock {
    try net.serve_packets(net.on(7071), 512, fn(p) = Option.Some("you said {p.data}"), fn(why) { print("trouble: {why}") })
}
```

| Call | What it does |
| --- | --- |
| `net.packets(target, work)` | Hands `work` a place for packets to one other side. The system picks its port |
| `p.send(data)` | Sends one packet of at most 65507 bytes. That says nothing about whether it arrives |
| `p.receive(most)` | Waits for the next packet from the other side |
| `net.listen_packets(how, work)` | Hands `work` a listener, with `port`, `receive(most)`, `answer(packet, data)` and `serve(most, answer, trouble)` |
| `net.serve_packets(how, most, answer, trouble)` | Answers packets until the program is asked to stop. If `answer` gives `None`, nothing is sent |

A packet has `data`, and the `address` and `port` of its sender.

- **Nothing is encrypted**, so a target has to be made with `net.plain`, and a listener for other computers needs `how.plain = true`.
- **Strangers are not heard.** A place made with `net.packets` only gets packets from the address and port that it sends to. Somebody on the way can still make up both, so check what the answer says as well.
- **A sender can be made up.** An answer that is much larger than its question can be used to flood somebody else. Keep answers short, or ask the sender to prove itself first.
- **A listener can only answer.** It can't send to anybody who did not send first. The answer comes from the same address of the computer that was asked.
- **Never half a packet.** One that is longer than `most` is dropped and is an error. In `serve`, `trouble` is told.
- `at_once` and `limit` of a server count for packets as they do for connections. `outside_only()` works too.

## Devices nearby

A program often does not know the address of a lamp, a printer or a plug. `net.nearby` asks everybody in the networks that the computer is part of, and collects the answers.

```codi
use std.net

fn main() -> ! uses io, net.connect {
    for p in try net.nearby(20002).ask("who is there?") { print("{p.address} says {p.data}") }
}
```

| Call | What it does |
| --- | --- |
| `net.nearby(port)` | Describes whom to ask. `wait` is how long answers are collected (2000 ms), `most` how many bytes one can have (2048), and `at_most` how many there can be (256) |
| `n.through(names)` | Only asks in these networks, by the names that the system gives them, such as `wlan0` |
| `n.ask(question)` | Asks, and gives a list of [packets](#packets). A question can have 1400 bytes |

- **Everybody can answer, and nobody proves who they are.** Take an answer as a hint. Whoever controls a device has to sign in to it, or check it in another way.
- **Everybody can hear the question.** Don't put anything into it that is not for the whole network. On a laptop that can be the network of a café, so name the networks if that matters.
- **It stays nearby.** No router passes the question on, and answers from outside of the networks that were asked are dropped.
- **It asks three times,** because packets get lost. Every different answer is given once.
- **No device can push out the others.** After eight different answers, one address is not heard any more. An answer that is too long is dropped, and the rest still counts.
- It takes the whole `wait`, unless there are `at_most` answers before. `tasks.within` ends it earlier, and then there are no answers.
- Only IPv4 has an address for everybody. Devices that only have IPv6 are not found. Some networks for guests keep devices apart, and then nobody hears the question.

## Programs on the same computer

Two programs on one computer can find each other by a file, a so-called Unix socket. Nothing goes over a network, so nothing has to be encrypted. And Linux says for sure which user is on the other side, so no password is needed.

```codi
use std.net

fn main() -> ! uses io, local.listen, clock {
    try net.serve_local(net.local("/run/helper/ask.sock").with_users([1000]), fn(c) -> ! {
        match try c.read_line(1000) {
            Some(name) => try c.send("Hello {name}, you are user {c.user().otherwise(-1)}\n")
            None => {}
        }
    }, fn(why) { print("trouble: {why}") })
}
```

```codi
use std.net

fn main() -> ! uses io, local.connect {
    let said = try net.connect_local(net.local("/run/helper/ask.sock"), fn(c) -> Text! {
        try c.send("Ada\n")
        try c.finish()
        return try c.read_all(1000)
    })
    print(said)
}
```

| What | What it does |
| --- | --- |
| `net.local(path)` | Where, and with whom. `.with_users(numbers)` lets in programs of these users too. `at_once` and `limit` are the same as for a server |
| `net.connect_local(where, work)` | Calls the program that serves there |
| `net.serve_local(where, answer, trouble)` | Answers every call until the program is asked to stop |
| `net.listen_local(where, work)` | Hands `work` a listener, with `accept(work)` and `serve(answer, trouble)` |
| `c.user()` | The number of the user on the other side. `None` for a connection over the network |

- **Who is let in:** programs of the same user and of the administrator (root), and those that you name. This holds on **both** sides. A caller also makes sure that the one who answers is no impostor, before it sends anything.
- **A user is a number**, as in `id -u`. The number 65534 can't be named, because it stands for everybody whom the system can't tell apart, such as users of another container.
- **The file** can only be opened by its owner, or by everybody if you name other users. Who of them gets in is decided after that.
- **The folder** has to be there, and no other user may be able to change it. In a folder such as `/tmp`, somebody else can take the place first. Then your program fails to start, but nobody is fooled. A folder of your own is better, such as the one that systemd makes with `RuntimeDirectory=`.
- **After a crash** the file stays, and the next start removes it. A program that is still serving is never pushed aside, and a file of another kind is never touched. Next to the file stays an empty one that ends in `.lock`. Leave it there.
- `net` does **not** include `local`. So a helper that may change something important can answer programs on this computer, without any access to the network.

## Permissions

- `net.connect` allows calling other computers, and `net.listen` allows being called. `net` means both.
- `local.connect` allows calling programs on this computer through a file, and `local.listen` allows being called that way. `local` means both. A service can also be reached on `127.0.0.1`, and that belongs to `net`.
- `send` and `read` need no permission, because nobody can get a connection without one. A function that you hand a connection to can use that connection, and its signature shows that it takes one.

## Time

Waits end when a task is cancelled, or when a limit from `tasks.within` has passed. See [Several tasks at once](TASKS.md). Without a limit, a call to a computer that is switched off can take minutes. To limit only that part, and not what you do with the connection, set `limit` of the target: `var to = net.to(host, 993)`, then `to.limit = 20000`.

## What the encryption is

Codi doesn't write its own cryptography. It uses the OpenSSL 3 that the system has, and opens it when the first encrypted connection is made. So a security update of the system reaches every Codi program, without building it again.

- TLS 1.3 and 1.2, and nothing older. Only ciphers that keep old conversations closed if a key gets lost later (AES-GCM and ChaCha20 with ECDHE).
- Nothing is kept from one connection for the next, so visits can't be linked that way.
- It is tested against Go's implementation, which shares no code with OpenSSL.

### On Android

Apps can't reach an OpenSSL there, so Codi uses the encryption that belongs to Android, which the phone's updates keep safe. Only Java and Kotlin can reach that, so build the library with `--kotlin`. Your code stays the same, and the Kotlin file does the rest.

- The app needs the permission `android.permission.INTERNET`, also without encryption.
- The rules and the certificates that are refused are the same. Codi checks the name, the purpose and the strength of a certificate once more, after Android has.
- TLS 1.3 comes with Android 10. Older ones use 1.2.
- The key of a server has to start with `BEGIN PRIVATE KEY` (PKCS #8).
- When the other side says that it is done, Android ends both directions, so a later `send` fails. If you call `finish` first, you can still read the answer.
- Android 7 can't read after `finish`, and it can't say goodbye. A strict other side, such as Codi, then reports that something may be missing. Android 16 does both.
- Calls into one library take turns, so a call that waits for the network makes the others wait. Keep it off the thread that draws the screen.

## Limits

- On Android, encryption has been tested in programs that run on the device, not yet inside an installed app. A library built without `--kotlin` can't encrypt there, and says so.
- It is not checked whether an authority has withdrawn a certificate. Most programs outside browsers don't do that either.
- A server can't ask callers for a certificate, and a caller can't show one.
- On a system without OpenSSL 3, encrypted connections fail with a message.
- Packets are not encrypted, and there is no QUIC. Packets to a group (multicast) are not supported, so `net.nearby` finds nobody who only listens to one.
- Packets and `net.nearby` have not been tested on Android yet, and neither have connections through a file. On the web and outside of Linux those fail with a message.
- `std.http` can't use a connection through a file yet. Names of users can't be looked up, only numbers count.
- Looking up a name, such as `example.com`, can't be cut short. The system gives up by itself after a while. Written addresses don't have this problem.
- `net.connect` allows calling any computer. It can't be limited to one yet. A program can limit itself with `outside_only`.
- One task at a time can read from a connection, and one can send. They can do that at the same time as each other.
- In a [library](LIBRARIES.md), other calls wait while one waits for a connection. `serve` doesn't listen for the stop signal there.
- A web page can't open connections of this kind. There they fail with a message.
