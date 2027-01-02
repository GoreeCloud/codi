# Signing in on a website

`std.openid` signs people in through [GoreeCloud Identity](#through-goreecloud-identity), so your website never sees a password. `std.sessions` remembers who is signed in, and `std.guesses` slows down whoever guesses passwords. `std.http` reads forms and cookies, and refuses what other websites try to do in somebody's name.

## A site with members

```codi
use std.guesses
use std.http
use std.passwords
use std.sessions
use std.sqlite

fn site(db: sqlite.Database, s: sessions.Sessions, g: guesses.Guard) -> fn(http.Request) -> http.Response! uses clock, random = fn(r) -> http.Response! {
    if r.method == "POST" and r.path == "/in" {
        let name = r.form("name").otherwise("")
        let password = secret(r.form("password").otherwise(""))
        return match try g.check(r.from, name, fn() = right(db, name, password)) {
            Right => try s.start(r, name, http.redirect("/"))
            Wrong => http.plain("The name or the password is wrong.").with_status(403)
            Wait(seconds) => guesses.too_many(seconds)
        }
    }
    if r.method == "POST" and r.path == "/out" { return s.end(r, http.redirect("/")) }
    if r.path != "/" { return http.not_found() }
    return http.html(match try s.of(r) {
        Some(me) => "<p>Hello, {http.escape(me.who)}!</p><form method=post action=/out><button>Sign out</button></form>"
        None => "<form method=post action=/in><input name=name><input name=password type=password><button>Sign in</button></form>"
    })
}
fn right(db: sqlite.Database, name: Text, password: Secret[Text]) -> Bool! {
    let person = try db.first("select hash from people where name = {name}")
    // Without a person, this takes as long as with one, so nobody learns who has an account.
    return match person { Some(p) => try passwords.check(password, try p.text("hash")), None => try passwords.check_nobody(password) }
}

fn main() -> ! uses io, net.listen, clock, random, fs.read, fs.write {
    try sqlite.open("site.db", fn(db) -> ! {
        let made = try db.run("create table if not exists people (name text primary key, hash text not null) strict")
        let s = try sessions.in_sqlite(sessions.rules(), db)
        let g = try guesses.in_sqlite(guesses.rules(), db)
        try http.serve(http.on(8080), site(db, s, g), fn(why) { print("trouble: {why}") })
    })
}
```

| What | What it does |
| --- | --- |
| `s.start(r, who, answer)` | Signs somebody in, **after you have made sure who it is**. The browser gets a new cookie with `answer` |
| `s.of(r)` | Whose request this is: `.who`, `.since` and `.seen`. `None` is nobody |
| `s.end(r, answer)` | Signs out in this browser |
| `s.all(who)` | Everywhere that somebody is signed in, the last visit first, for a page such as "Your devices" |
| `s.end_one(who, id)` | Signs out one of them, by its `id`. Says `false` if it is not theirs |
| `s.end_all(who, but)` | Signs out all of them, except `but`. Use it when a password was changed or somebody is no longer welcome |

People who already have an account at GoreeCloud Identity should [sign in there](#through-goreecloud-identity). A website with passwords of its own is for those who host without Identity.

### Where sessions are kept

| | When |
| --- | --- |
| `sessions.in_sqlite(rules, db)` | One program with a file. Uses a table `codi_sessions` |
| `sessions.in_postgres(rules, db)` | Several programs that share a database. Uses the same table there |
| `sessions.in_memory(rules, work)` | For trying things out. Everybody has to sign in again when the program starts again. It copies the whole list at each visit, which takes 0.2 thousandths of a second with 1,000 sessions, and 3.5 with 20,000 |
| `sessions.with(rules, store)` | Any other place that can do the things in `sessions.Store` |

### How long they last

| Rule | At first | What it means |
| --- | --- | --- |
| `rules.idle` | 14 days | Without a visit for this long, the session is over. A visit counts to within a hundredth of this time, so that not every visit has to be written down |
| `rules.most` | 90 days | After this long it is over in any case |
| `rules.stays` | `true` | With `false`, the browser forgets it when it is closed |
| `rules.plain` | `false` | Without this, browsers only send the cookie over encrypted connections, and to this computer itself. Set it only for a server without encryption that nobody else can reach |

### What protects them

- The code in the cookie has 256 random bits. The server keeps only its SHA-256 hash, so a stolen database or backup lets nobody in.
- Signing in always gives a new code. One that somebody else has put into the browser before is worth nothing.
- Scripts in a page can't read the cookie. Its name starts with `__Host-`, so browsers don't take it from another server of the same domain.
- Answers that set a cookie say `Cache-Control: no-store`, so they are not kept for somebody else. **Say that yourself on pages with personal things**, if a program between you and the browser keeps pages.

## Slowing down guesses

`g.check(from, who, right)` asks your function `right` whether the password is right, unless there were too many wrong ones. It works in the same way for a PIN, a recovery code, or anything else that can be guessed.

| Rule | At first | What it means |
| --- | --- | --- |
| `rules.person` | 5 | So many wrong ones are free for one name, wherever they come from |
| `rules.address` | 20 | So many are free from one address, whatever the names. With the newer kind of address, all that share their first four groups count as one |
| `rules.wait` | 30 seconds | After that, each further one has to wait this long, and then twice as long each time |
| `rules.most` | 15 minutes | The longest wait |
| `rules.forget` | 1 day | Without a wrong one for this long, everything is forgotten |

With these rules, somebody who never stops gets about 105 tries a day for one person, and 120 from one address. Without them, it would be more than a million.

- While somebody has to wait, the password is not even looked at. So a right one is refused as well, and nobody learns that it was right. `guesses.too_many(seconds)` says how long, with status 429.
- The right password clears what was counted for that person. It does not clear the address, so an account of one's own is no help in guessing others.
- It counts for names that don't exist as well. If your program takes `Ada` and `ada` for the same person, give it one spelling.
- Trouble, such as a database that does not answer, counts for nobody.
- `guesses.in_sqlite`, `in_postgres` and `in_memory` work as for sessions. Names and addresses are only kept as hashes. That keeps them out of sight, but whoever has the database can find out which names were tried.
- `g.forgive(who)` clears one person, for example after you have given them a new password.

**Somebody who wants to annoy can keep a person from signing in** by guessing wrong all the time. Whoever is signed in stays so. That is the price of a limit that also holds when the guesses come from many places.

**Behind another program that passes requests on,** all requests come from the same address. Then give `check` the address that this program tells you in a header, if nobody else can reach your program. What looks like an address of the newer kind and is none counts as `?`, so all of those share one limit.

## Through GoreeCloud Identity

```codi
use std.http
use std.openid
use std.sessions
use std.signatures
use std.time

fn site(id: openid.Service, s: sessions.Sessions) -> fn(http.Request) -> http.Response! uses net.connect, clock, random = fn(r) -> http.Response! {
    if r.path == "/in" { return id.start(r, r.param("to").otherwise("/")) }
    if r.path == "/signed-in" {
        let welcome = fn(p: openid.Person) = s.start(r, p.id, http.redirect(p.to))
        return id.finish(r, welcome, fn(why) = http.html("<p>{why}</p><a href=/in>Try again</a>").with_status(400))
    }
    if r.path == "/out" and r.method == "POST" { return s.end(r, try id.leave("https://notes.home/")) }
    if r.path == "/ended" { return id.ended(r, fn(who) = s.end_all(who, Option.None)) }
    if r.path != "/" { return http.not_found() }
    return http.html(match try s.of(r) {
        Some(me) => "<p>You are {http.escape(me.who)}.</p><form method=post action=/out><button>Sign out</button></form>"
        None => "<a href=/in>Sign In with Identity</a>"
    })
}

fn main() -> ! uses io, net, clock, random, fs.read {
    let key = try signatures.private_key(secret(try read_file("identity.key")))
    let web = try openid.website("https://identity.home/realms/family", "notes-web", "https://notes.home/signed-in", key)
    var how = http.on(8443)
    how.place = how.place.with_certificate(try read_file("server.pem"), secret(try read_file("server.key")))
    how.names = ["notes.home"]
    var rules = sessions.rules()
    rules.most = 8 * time.HOUR
    rules.idle = 30 * time.MINUTE
    try openid.open(web, fn(id) = sessions.in_memory(rules, fn(s) = http.serve(how, site(id, s), fn(why) { print("trouble: {why}") })))
}
```

| What | What it does |
| --- | --- |
| `openid.website(issuer, name, back, key)` | Says which service it is, the name that it knows your website by, and the address that it leads back to |
| `id.start(r, to)` | Leads to the service. `to` is the page of your website to see after that. An address of somebody else becomes `/` |
| `id.finish(r, welcome, sorry)` | Answers at the address `back`. `welcome` gets the person, and `sorry` a reason in plain words. Offer to try again, but don't do it by itself |
| `id.leave(to)` | Leads to the service, to sign out there too |
| `id.ended(r, ended)` | Hears from the service that somebody's sign-in is over there, and says who |

**Tell people apart by `p.id` only.** Names and email addresses change, and can later belong to somebody else. `p.name` and `p.email` are there if you ask for them with `web.scopes = ["openid", "profile", "email"]`, and `p.email` only if the service has checked it. Whether that person may use your website is for you to decide.

### Registering a website

Make a key once, and keep it like a password. There is no other secret:

```codi
use std.openid
use std.signatures

fn main() -> ! uses io, random, fs.write, secrets {
    let key = try signatures.new_key(signatures.Kind.Es256)
    try write_file("identity.key", expose(key.pem()))
    print(try openid.public_keys(key))
}
```

Let nobody else read that file (`chmod 600 identity.key`). What it prints is public, and goes into the record of your website at Identity, together with these settings:

| Setting | Value |
| --- | --- |
| How it proves who it is | Signed JWT, ES256 |
| Ways to sign in | Only the standard flow, with PKCE S256 |
| Address to come back to | Exactly `back`, without `*` |
| Address after signing out | Exactly what you give to `leave` |
| Back-channel logout | The address where you call `ended` |

### What is checked

- An answer counts only in the browser that asked, and only once. So nobody can have you sign in to an account of theirs, and watch what you do there.
- A code that somebody catches on the way is worth nothing without the key of your website and a code word that never leaves it and that browser.
- The token has to be signed by the service, for your website, for this very question, and still be good. The key decides how it is checked, and not the token.
- All addresses of the service have to be below its own. It is only asked over encrypted connections, except on the same computer.
- What the service says about itself is kept for an hour. If it changes its keys, that is noticed within a minute.
- The tokens are not kept. If the service is away, nobody can sign in, and whoever is signed in stays so.

**Somebody whose account is blocked there** stays signed in here until their sign-in is ended at the service, or until your session is over. So keep sessions short, as above. With a sign-in that is still good there, coming back takes no typing.

## What other websites can't do

A web page can make the browser of its reader send a form to your site, and the reader's cookies could come along. Browsers say where such a request comes from. So `std.http` answers 403 to every request from another website, unless its method is `GET`, `HEAD` or `OPTIONS`, and your function never sees it. There is nothing to turn on, and no hidden value to put into your forms.

- **Never change anything on a `GET`.** Those are let through, because links from other pages have to work.
- `how.guests = ["https://home.example"]` lets the pages of another site send forms here. A name with something else in front, such as `https://blog.home.example`, is another site too.
- Programs that are not browsers say nothing about where they come from, and are let through. They have no cookies that could be misused.
- If another program passes requests on to you, it has to leave the `Host` header as it is. Otherwise some browsers are refused.
- Pages say `X-Frame-Options: SAMEORIGIN`, so another site can't show yours inside its own and lead people to click there. If a page has a header `Content-Security-Policy` or `X-Frame-Options` of its own, that one counts.

This is how Go's `http.CrossOriginProtection` works as well, and the tests compare the two.

## Cookies of your own

```codi
use std.http

fn page(r: http.Request) -> http.Response! {
    if r.method == "POST" {
        var c = http.cookie("theme", http.encode(r.form("theme").otherwise("light")))
        c.seconds = 365 * 86400
        return http.redirect("/").with_cookie(c)
    }
    return http.plain(try http.decode(r.cookie("theme").otherwise("light")))
}

fn main() -> ! uses io, net.listen, clock { try http.serve(http.on(8080), page, fn(why) { print("trouble: {why}") }) }
```

A cookie goes back only over an encrypted connection (`plain` changes that), is not shown to scripts (`scripts` changes that), and does not come along when another website sends a form. `without_cookie(c)` takes one away. Anybody can change a cookie in their own browser, so never believe what is in it.

If a browser sends two cookies with one name, `r.cookie` gives `None`, because one of them could come from somebody else.

## Forms with files

`<form method="post" enctype="multipart/form-data">` can send files. `r.form` reads its other fields as always.

```codi
use std.http

fn page(r: http.Request) -> http.Response! = match r.file("photo") {
    Some(f) => http.plain("{f.file.otherwise("")} has {f.data.len} bytes")
    None => http.html("<form method=post enctype=multipart/form-data><input type=file name=photo><button>Send</button></form>")
}

fn main() -> ! uses io, net.listen, clock {
    var how = http.on(8080)
    how.body = 20000000
    try http.serve(how, page, fn(why) { print("trouble: {why}") })
}
```

- `r.file(name)` is one file: `.file` is its name, `.kind` what the browser thinks it is, and `.data` what is in it. `r.parts()` gives all fields and files, and says what is wrong with a damaged form.
- The name comes without any folder, and is never `..`. It is still chosen by whoever sent it, so **don't store a file under it**, and don't believe `.kind`.
- `r.form_all("day")` gives all values with one name, for boxes of which several can be ticked.
- The whole form is in memory, and `how.body` limits it.

## Limits

- Guesses in memory are copied for each try. That takes about a thousandth of a second with thousands of names. It holds 10,000 names and addresses, and then forgets those with the fewest wrong ones.
- Signing in through a service is tested with GoreeCloud Identity and the engine that it is built from. It needs PKCE and signed proofs, so services that only know passwords for websites don't work.
- It does not ask the service again whether an account is still good, and does not use its tokens to call other services.
- A program on the same computer as the browser, or an extension in it, can read all cookies.
