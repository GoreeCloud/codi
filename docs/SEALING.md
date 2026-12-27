# Locking data

`std.sealing` locks data with a key before it is stored. Without the key, nobody can read it, or change it without being noticed. Use it for passwords and keys to other services, which a program has to be able to read again. For passwords of people who sign in to your program, use [`std.passwords`](PASSWORDS-AND-SIGNATURES.md#passwords) instead: nobody can read those again, not even you.

```codi
use std.sealing

fn main() -> ! uses io, random, secrets, fs.write {
    let key = sealing.new_key()
    try write_file("notes.key", expose(key.text()))

    let kept = try key.seal("tea at five", "note 12")
    print(try key.open(kept, "note 12"))
    print(key.open(kept, "note 13") catch why { why })
}
```

| Call | What it does |
| --- | --- |
| `sealing.new_key()` | Makes a key |
| `k.text()`, `sealing.key(text)` | Writes the key down as 43 letters, digits, `-` and `_`, and reads it again |
| `k.seal(data, about)` | Locks any bytes |
| `k.open(sealed, about)` | Opens them. Fails if they were changed, or if the key or `about` is another one |
| `k.seal_secret(data, about)`, `k.open_secret(sealed, about)` | The same for a `Secret`, which can't end up in a log on the way |
| `k.seal_key(other, about)`, `k.open_key(sealed, about)` | Locks a key with another key |

**`about` says what the data is.** It is neither hidden nor kept, and `open` needs the same words again. So somebody who can write to your database can't put Ada's password into Bob's row: it doesn't open there. Use something that never changes and is different for everything, such as `"account 12, password"`.

## A key for each person

```codi
use std.sealing

fn main() -> ! uses io, random, secrets {
    let main_key = sealing.new_key()
    let ada = sealing.new_key()
    let row = try main_key.seal_key(ada, "key of person 7")

    let password = try ada.seal_secret(secret("open sesame"), "mail account 3, password")

    let hers = try main_key.open_key(row, "key of person 7")
    print(expose(try hers.open_secret(password, "mail account 3, password")))
}
```

The main key stays outside the database, for example in a file that only your program can read. The database holds the key of each person, locked with the main key. This has two uses:

- To change the main key, only the keys of the people have to be locked again, and not all of their data.
- When a person leaves, deleting that one key makes everything of theirs unreadable, also in backups that hold no older copy of that key.

## Outdated methods that some devices ask for

Some devices at home only accept logins with SHA-1 and AES-128-CBC. `std.outdated` has both for them.

**Never choose them for anything new.** SHA-1 is broken: people can make two different texts with the same one. AES-128-CBC hides data, but does not notice changes. `std.hash` and `std.sealing` do the same without the holes.

```codi
use std.hash
use std.outdated
use std.random

fn main() -> ! uses io, random {
    let key = secret(hash.sha256_bytes("what both sides know").slice(0, 16))
    let start = try random.bytes(16)
    let locked = try outdated.aes128_cbc_lock(key, start, "turn on")
    print(try outdated.aes128_cbc_open(key, start, locked))
}
```

| Call | What it does |
| --- | --- |
| `outdated.sha1(data)` | SHA-1, as 20 bytes |
| `outdated.sha1_secret(data)` | The same for a `Secret`. The result is one too |
| `outdated.aes128_cbc_lock(key, start, data)` | Locks data with AES-128-CBC and PKCS #7 padding |
| `outdated.aes128_cbc_open(key, start, locked)` | Opens it |

- The key and `start` have 16 bytes each. `start` is not secret, but has to be another one each time with the same key.
- **Check a signature of the locked data before you open it.** Data that was changed, or another key, can give nonsense instead of an error.
- **Never tell the other side why something could not be opened,** or how long it took. With many tries, that gives away what was locked.

## What it is

- AES-256-GCM. Codi doesn't write its own cryptography, so this comes from the OpenSSL 3 that the system has, as for [connections](NETWORKING.md#what-the-encryption-is).
- Sealed data is 29 bytes longer: the byte `1` for the form, 12 random bytes, and 16 bytes that prove that nothing was changed. It is not text. For a place that only takes text, put it through `base64.encode`.
- The same data looks different each time.
- What was opened is handed to your program only after all of it was checked.
- It and `std.outdated` are tested with the difficult cases that Wycheproof collects, and against Go's implementation, which shares no code with OpenSSL.

## Limits

- **It shows how long the data is,** and which rows were changed.
- **It doesn't notice old data.** Somebody who can write to your database can put back an earlier value of the same thing.
- **It doesn't protect a running program.** Whoever controls the computer can read the key as well.
- A lost key can't be replaced. Everything that was sealed with it is gone.
- Seal no more than about four billion things with one key. After that, two of them could get the same random bytes, and that would give both away. A key for each person keeps you far away from that.
- All of it is in memory at once, at most 32 GB.
- It needs Linux with OpenSSL 3, and so does `std.outdated`. It doesn't work on Android yet, or on the web, and says so there.
- A `Secret` is not wiped from memory when it is no longer needed.
