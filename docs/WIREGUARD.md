# Private connections with WireGuard

`std.wireguard` sets up [WireGuard](https://www.wireguard.com) on Linux: an encrypted network interface between computers that know each other's public keys. Linux itself does all of the cryptography and moves the data. Codi tells it who may take part, and reads back what is so. No other program is started, and no library is needed.

```codi
use std.wireguard

fn main() -> ! uses io, random, system.network {
    try wireguard.create("home")
    try wireguard.set_key("home", wireguard.new_key(), 51820)
    try wireguard.add_address("home", "10.7.0.1/24")
    try wireguard.up("home")
    print("My public key: {(try wireguard.read("home")).key}")

    let laptop = wireguard.peer("AQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQE=", ["10.7.0.2/32"])
    let changed = try wireguard.keep_only("home", [laptop])
}
```

## Interfaces

| What | What it does |
| --- | --- |
| `wireguard.create(name)` | Makes an interface without key, address or peers. It is not up yet |
| `wireguard.add_address(name, "10.7.0.1/24")` | Gives this computer an address on it. The rest of that network is then reached through it |
| `wireguard.up(name)`, `wireguard.down(name)` | Starts and stops it |
| `wireguard.exists(name)` | Whether there is a WireGuard interface of this name |
| `wireguard.read(name)` | Everything about it: `.name`, `.key` (the public one), `.port` and `.peers` |
| `wireguard.remove(name)` | Removes it with everything in it |

A name has 1 to 15 letters, digits, `-`, `_` and `.`. `up`, `down`, `add_address` and `remove` refuse an interface that does not belong to WireGuard, so a wrong name can't cut this computer off from its network.

## Keys

`wireguard.new_key()` makes the private key of an interface. `wireguard.set_key(name, key, port)` sets it, together with the UDP port at which others find this computer. With port 0, the system chooses one.

A private key is a `Secret`, so it can't be printed or turned into text by mistake. `k.bytes()` gives its 32 bytes to keep them, best locked with [`std.sealing`](SEALING.md), and `wireguard.key(bytes)` takes them back.

Linux tells the private key to whoever may change the interface, and the keys that peers share too. Codi wipes them from the answer before any Codi code gets it. So `read` can't give them away.

## Peers

A peer is another computer. `wireguard.peer(key, addresses)` names its public key and the networks that belong to it. Nothing else is accepted from it, and what goes to these networks is sent to it. `.at("192.0.2.7:51820")` or `.at("[2001:db8::7]:51820")` says where to find it. Without that, the other computer has to call first. `keep_alive` is after how many seconds of silence it sends something, so that a router in between keeps the way open. 0 is never.

| What | What it does |
| --- | --- |
| `wireguard.keep_only(name, peers)` | Makes sure that there are exactly these peers with exactly these addresses, and says whether anything had to change |
| `wireguard.set_peer(name, peer)` | Adds a peer, or replaces its addresses. An address that another peer had moves to this one |
| `wireguard.remove_peer(name, key)` | Removes a peer. Nothing more is accepted from it, or sent to it |
| `wireguard.network(text)` | The usual spelling of a network, such as `fd00::/64` for `fd00:0:0:0::/64`. Fails if it is none |

`keep_only` is the one for a list that comes from somewhere else:

- Peers that are no longer wanted go first, so nobody has more than wanted in between.
- A peer that is right already is not touched, and its connection goes on.
- It refuses a list in which two peers want the same address, before it changes anything.
- At the end it reads the interface again and compares it with the list.

It does not compare `endpoint` and `keep_alive`, because a peer may move while it is connected. Use `set_peer` to change them. If it fails halfway, some peers may be missing. Call it again.

A peer that was read also says when both sides last agreed on keys (`handshake`, in seconds since 1970, or 0 for never), and how many bytes were `received` and `sent`.

A peer can have 1000 networks. A network has nothing after its length: `10.7.0.2/24` is refused, because it is more likely a mistake than meant.

## Permission

All of this needs the permission `system.network`. `net` does not include it, so a program that talks over the network can't change the settings of the network. `codi permissions` shows it.

Linux has a say as well. Only a program with the right `CAP_NET_ADMIN` may change these settings, or read them. Without it, every function fails with "this program is not allowed to change network settings" and nothing changes. Keep the part of your product that has this right small, and let the rest ask it.

## Limits

- Only Linux, and only with WireGuard in its kernel, which it has had since version 5.6. On the web every function fails with a message. On Android it has not been tried.
- No keys that two peers share in addition (`PresharedKey`). If another program has set one, it stays until the peer is removed.
- Only interfaces, their addresses and their peers. No other routes, no firewall and no names.
- `keep_only` and other programs that change the same interface at the same time get in each other's way. The comparison at the end notices it.

## How it is tested

`tests/wireguard.py` runs a Codi program in a network of its own, as Linux offers it, so the settings of the computer are never touched.

- What Codi sets is compared with what `ip` and `wg` say. Neither is part of Codi.
- Two interfaces that only Codi has set up send a message to each other and back. After a peer was removed, it gets nothing.
- Thousands of made-up answers of the system are read, and thousands of damaged ones do no harm, also under the address sanitizer.
- The memory of the running program is searched for private keys. There is one copy, the one that the program holds.
- Every example on this page is checked by the compiler.
