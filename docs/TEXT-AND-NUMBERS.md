# Text and numbers

```codi
fn main() -> ! uses io {
    let price = try "19.90".parse_float()
    let count = try "3".parse_int()
    print("Total: {price * to_float(count)}")
    let mark = try Text.from_bytes([226, 130, 172])
    print("In {mark}, {mark.len} bytes, {mark.chars().len} character")
}
```

This prints:

```
Total: 59.699999999999996
In €, 3 bytes, 1 character
```

## Text

Text is a row of bytes, usually UTF-8. It can hold any bytes, so it is also used for binary files. Positions count bytes and start at 0.

| Write | Get |
| --- | --- |
| `t.len` | Its size in bytes |
| `t.byte(i)` | One byte, 0 to 255 |
| `t.slice(from, to)` | The part from one position up to another |
| `t.chars()` | A list of its characters |
| `t.find(part)` | The first position of a part, or -1 |
| `t.contains(part)`, `t.starts_with(part)`, `t.ends_with(part)` | True or false |
| `t.trim()` | The same text without spaces and line ends around it |
| `t.split(separator)`, `list.join(separator)` | A list of parts, and back |
| `t.parse_int()`, `t.parse_float()` | A number, or an error |
| `Text.from_bytes(list)` | Text made of these bytes, or an error if one is not 0 to 255 |

## Numbers

- `Int` is a whole number of 64 bits. A result that doesn't fit stops the program.
- `Float` has about 16 digits. `0.1 + 0.2` is `0.30000000000000004`, as in most languages. Keep money in whole cents.
- Every step of a calculation with `Float` is rounded on its own, so a computer, a phone and a browser give the same number.
- `to_float(n)` and `to_int(x)` change one into the other. `to_int` drops what is after the point.
- `parse_int` takes digits with an optional sign.
- `parse_float` takes digits with an optional sign, point and exponent, as in `-2.5`, `.5` or `1e-3`. Nothing else is a number: not `NaN`, `inf`, `0x10`, `1,5` or a space. A number that is too large is an error. One that is too close to zero becomes `0.0`.
- A `Float` in text gets the shortest digits that give back exactly the same number. Reading it again never changes it.
- The language of the computer makes no difference. A decimal point is always a point.

`std.json` follows the same rules. A `Float` that is infinite or not a number becomes `null`, because JSON has no word for it.
