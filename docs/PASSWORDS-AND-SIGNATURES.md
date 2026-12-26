# Random values, passwords, signatures and tokens

These modules are for signing people in, and for telling who somebody is. None of the cryptography is Codi's own: it comes from the system, from OpenSSL and from Argon2.

## Values that nobody can guess

```codi
use std.random

fn main() -> ! uses io, random, secrets {
    let link = random.code()
    print("https://notes.home/invite/{expose(link)}")
    print("a die: {try random.int(1, 7)}")
    print(try random.pick(["red", "green", "blue"]))
}
```

`random.code()` is a secret with 256 random bits, as 43 letters, digits, `-` and `_`. Use it for links and keys to a service. For keeping somebody signed in on a website, there is [`std.sessions`](SIGNING-IN.md), and [`std.guesses`](SIGNING-IN.md#slowing-down-guesses) slows down whoever guesses passwords. `random.bytes(n)` gives bytes, `random.int(from, to)` a number up to but not including `to`, and `random.shuffled(list)` a list in another order.

It needs the permission `random`, so everybody sees which code does something else each time.

## Passwords

Keep a hash of a password, and never the password. Only a password that your program itself needs, to sign in somewhere else, is [locked with a key](SEALING.md) instead.

```codi
use std.passwords

fn main() -> ! uses io, random {
    let kept = try passwords.hash(secret("correct horse battery staple"))
    print("{try passwords.check(secret("correct horse battery staple"), kept)}")
    print("{try passwords.check(secret("password1"), kept)}")
}
```

- A guess takes 64 MB of memory and about a tenth of a second, so somebody who steals the hashes can't try many. The method is Argon2id.
- Only two passwords are checked at the same time in one program, and others wait. So a crowd at the door can't use up the memory.
- `passwords.check_nobody(password)` takes as long as a real check. Use it when there is no such person. Otherwise, a quick answer gives away who has an account.
- `passwords.outdated(hash)` says that a hash was made with less work than today's. Make a new one when that person signs in the next time.
- Hashes from other programs work if they start with `$argon2id$v=19$` and don't ask for more than 256 MB.

This does not limit how often somebody may guess. Your program has to do that.

## Signatures

Whoever has the private key can sign, and everybody with the public key can check it:

```codi
use std.signatures

fn main() -> ! uses io, random {
    let key = try signatures.new_key(signatures.Kind.Ed25519)
    let signature = try key.sign("pay 5 to Ada")
    print("{key.public().check("pay 5 to Ada", signature)}")
    print("{key.public().check("pay 500 to Ada", signature)}")
}
```

| Kind | What it is | When |
| --- | --- | --- |
| `Ed25519` | Ed25519 | Something new that is all yours |
| `Es256` | ECDSA with P-256 and SHA-256 | Passkeys, and most services |
| `Rs256` | RSA (PKCS #1 v1.5) with SHA-256, 2048 to 8192 bits | Services that know nothing else. New keys have 3072 bits |

`key.pem()` and `signatures.private_key(...)` write a private key down and read it again. It is a `Secret`, so it can't end up in a log. For public keys, there are `public().pem()` and `signatures.public_key(...)`. `signatures.es256(x, y)`, `rs256(n, e)` and `ed25519(key)` take the numbers of a key.

`check` says `false` for everything that is not exactly right. Use `check_der` for `Es256` signatures from passkeys and certificates, which are written in another way.

## Tokens

A sign-in service gives out signed tokens (JSON Web Tokens). Others can check them without asking it:

```codi
use std.json
use std.signatures
use std.time
use std.tokens

fn main() -> ! uses io, random, clock {
    let key = try signatures.new_key(signatures.Kind.Es256)
    let ends = json.Json.Number(time.now().ns / time.SECOND + 300)
    let claims = json.Json.Object([json.field("iss", json.Json.Text("https://id.example")), json.field("aud", json.Json.Text("notes")), json.field("sub", json.Json.Text("ada")), json.field("exp", ends)])
    let token = try tokens.make(claims, key, "key-1")

    let rules = tokens.from("https://id.example", "notes", tokens.no_keys().with("key-1", key.public()))
    print((try rules.check(token)).subject)
}
```

`tokens.read_keys(text)` reads the list of keys that a sign-in service publishes. Fetch it with `std.http`, and again now and then, because keys change. `tokens.list_keys(...)` writes such a list for your own keys. To sign people in to a website, [`std.openid`](SIGNING-IN.md#through-goreecloud-identity) does all of this.

A token is only accepted if

- it is signed with a key from the list, in the way that belongs to that key. What the token says about that is never trusted;
- it comes from the service that you named, and is meant for you;
- it says until when it is good, and that is not over. Clocks may differ by a minute.

A token stays good until it ends, also if its owner signs out in between. So let them be short, or ask the sign-in service.

## Limits

- Signatures and tokens need Linux with OpenSSL 3. They don't work on Android yet, or on the web, and say so there. Random values work everywhere, and passwords everywhere but on the web.
- No RSA-PSS, P-384 or encrypted tokens, and no shared secrets (`HS256`).
- Codi does not keep keys safe for you. Whoever can read the file with the private key can sign in your name.
- A `Secret` is kept out of texts and logs, but it is not wiped from memory when it is no longer needed.
