# Calling Codi from other languages

Codi code can be built as a library that C, and every language that can call C, can use.

`greet.codi`:

```codi
struct Guest { name: Text, visits: Int }

export fn Guest.new(name: Text) -> Guest! {
    if name.trim() == "" { fail "a guest needs a name" }
    return Guest { name: name.trim(), visits: 0 }
}
export fn Guest.welcome(var g: Guest) -> Text {
    g.visits += 1
    return "Hello {g.name}, visit {g.visits}"
}
```

```sh
codi build greet.codi --library -o out
```

This makes `libgreet.so`, `libgreet.a` and `greet.h` in the folder `out`.

## From C

```c
#include "greet.h"
#include <stdio.h>
#include <string.h>

int main(void) {
    codi_text name = { "Ada", 3, NULL }, text, error;
    greet_guest *guest;
    if (greet_guest_new(name, &guest, &error) != CODI_OK) {
        printf("%.*s\n", (int)error.len, error.data);
        greet_text_free(&error);
        return 1;
    }
    if (greet_guest_welcome(guest, &text, NULL) == CODI_OK) printf("%.*s\n", (int)text.len, text.data);
    greet_text_free(&text);
    greet_guest_free(guest);
}
```

```sh
gcc main.c -Iout out/libgreet.a -lm -pthread -o main
```

This prints `Hello Ada, visit 1`.

## What can be exported

- `export fn` lets other languages call a function in the main file. Everything else stays out of sight.
- Parameters and results can be Int, Float, Bool, Text, or your own structs and enums.
- Structs and enums stay inside Codi. The caller holds a pointer, uses it with exported functions, and releases it with the matching `_free`. That way their layout can change without breaking anyone.
- Lists, maps and `Option` can't cross. Keep them in a struct and export functions such as `size` and `line`.
- A Secret can't cross in either direction.

## When something goes wrong

Every function returns one of three codes. `error` says why, unless you pass NULL.

| Code | Meaning |
| --- | --- |
| `CODI_OK` | The result is there |
| `CODI_ERROR` | The function reported a failure with `fail` |
| `CODI_STOPPED` | The code ran into a mistake, such as an overflow or a bad list position. The reason names the file and line |

**A mistake in Codi code never ends your program.** After `CODI_STOPPED`, a value that was being changed may be half changed, and memory in use at that moment is not given back.

## Good to know

- Text is UTF-8 with a length, and has no zero byte at the end. Text you pass in is copied. Text you get back is yours to release.
- Every function can be called from any thread. Calls take turns, so they don't run side by side.
- `codi permissions greet.codi` lists what a library may do. The header shows what each function needs.
- Two Codi libraries can be used in one program.
- A library that hashes files contains SHA-256 from HACL*, and has to keep its MIT notice.

## Limits

- Tested on Linux x86-64 with C, C++ and Python. Android and the web come next, together with Kotlin and TypeScript.
- Very deep recursion still ends the whole program, because the system stops it.
- Using a pointer after releasing it, or releasing it twice, is a mistake that Codi can't catch.
- The C functions may still change until Codi 1.0. Build the library and the header together.
- Codi can't call C code yet.
