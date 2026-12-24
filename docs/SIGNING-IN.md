# Signing in on a website

`std.sessions` remembers who is signed in on a website. `std.http` reads forms and cookies, and refuses what other websites try to do in somebody's name.

## A site with members

```codi
use std.http
use std.passwords
use std.sessions
use std.sqlite

fn site(db: sqlite.Database, s: sessions.Sessions) -> fn(http.Request) -> http.Response! uses clock, random = fn(r) -> http.Response! {
    if r.method == "POST" and r.path == "/in" {
        let name = r.form("name").otherwise("")
        if not try right(db, name, secret(r.form("password").otherwise(""))) { return http.plain("The name or the password is wrong.").with_status(403) }
        return s.start(r, name, http.redirect("/"))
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
        try http.serve(http.on(8080), site(db, s), fn(why) { print("trouble: {why}") })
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

If a sign-in service such as GoreeCloud Identity tells you who somebody is, check its [token](PASSWORDS-AND-SIGNATURES.md#tokens), and then call `start` in the same way.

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

- Nothing here limits how often somebody may guess a password. [Two are checked at a time](PASSWORDS-AND-SIGNATURES.md#passwords), which is about 20 in a second. Your program has to do the rest.
- There is no page for signing in, and no sign-in through another service yet, only the parts for it.
- A program on the same computer as the browser, or an extension in it, can read all cookies.
