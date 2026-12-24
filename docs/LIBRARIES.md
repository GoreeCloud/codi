# Calling Codi from other languages

Codi code can be built as a library, for C and every language that can call C, for web pages and Node, or for Android apps and other Kotlin programs.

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

## From JavaScript and TypeScript

```sh
codi build greet.codi --library --target web -o out
```

This makes `greet.wasm`, `greet.mjs` and `greet.d.mts`, for browsers and Node. There is nothing to install and no build step.

```ts
import { load, CodiError } from './out/greet.mjs';

const greet = await load();
const guest = greet.Guest.new('Ada');
console.log(guest.welcome());
guest.free();
try {
  greet.Guest.new(' ');
} catch (e) {
  if (e instanceof CodiError) console.log(e.message);
}
```

This prints `Hello Ada, visit 1` and `a guest needs a name`.

- `Int` becomes `bigint`, because an ordinary JavaScript number loses digits above 2^53. You can pass a number if it is whole and small enough. `Float`, `Bool` and `Text` become `number`, `boolean` and `string`.
- A function whose first parameter is its own type becomes a method. Names such as `add_line` become `addLine`.
- A failure is thrown as a `CodiError`. Its `stopped` is true if the code ran into a mistake. A value of the wrong kind is a `TypeError` or `RangeError`, and never reaches Codi.
- `free` gives the memory back at once. If you forget, it is given back some time after the last use. Using an object after `free` is an error with a clear message.
- `load` finds the `.wasm` file beside the `.mjs` file. You can also pass an address, bytes or a `Response`, and then options: `print` receives what Codi prints, and `input` is what it reads as typed input.
- A page with a content security policy needs `'wasm-unsafe-eval'` in `script-src`.

## From Kotlin and Android

```sh
codi build greet.codi --library --target android --kotlin com.example.greet -o out
```

This makes `Greet.kt`, `greet.h`, and `libgreet.so` for ARM phones and Intel emulators. It needs Google's NDK, which Android Studio's SDK Manager installs. Copy `Greet.kt` into your Kotlin sources and the folder `jniLibs` into `src/main`.

```kotlin
import com.example.greet.CodiException
import com.example.greet.Guest

fun main() {
    Guest.new("Ada").use { println(it.welcome()) }
    try {
        Guest.new(" ")
    } catch (e: CodiException) {
        println(e.message)
    }
}
```

This prints `Hello Ada, visit 1` and `a guest needs a name`.

- `Int`, `Float`, `Bool` and `Text` become `Long`, `Double`, `Boolean` and `String`. Your own types become classes.
- A function whose first parameter is its own type becomes a method. `Guest.new` belongs to the class. Other functions belong to an object named after the file, such as `Greet.hello()`.
- A failure is thrown as a `CodiException`. Its `stopped` is true if the code ran into a mistake.
- `close` gives the memory back at once, and `use` calls it for you. If you forget, it is given back some time later, when another object is made. Using an object after `close` is an `IllegalStateException`.
- Objects can be shared between threads. All calls into one library take turns, so keep long ones away from the thread that draws the screen.
- On Android, what Codi prints goes to the system log, with the library's name as its tag.
- `Greet.kt` and `libgreet.so` have to come from the same build. If they don't, the first call says so.
- Give each library a package of its own.
- Connections work on Android too, also encrypted. See [On Android](NETWORKING.md#on-android).
- Databases in a file work there too. See [On Android](SQLITE.md#on-android).
- Leave out `--target android` to make a library for Java on this computer. Java finds it with `-Djava.library.path=out`.

## What can be exported

- `export fn` lets other languages call a function in the main file. Everything else stays out of sight.
- Parameters and results can be Int, Float, Bool, Text, or your own structs and enums.
- Structs and enums stay inside Codi. The caller holds a pointer, uses it with exported functions, and releases it with the matching `_free`. That way their layout can change without breaking anyone.
- Lists, maps and `Option` can't cross. Keep them in a struct and export functions such as `size` and `line`.
- A Secret can't cross in either direction.

## When something goes wrong

In C, every function returns one of three codes. `error` says why, unless you pass NULL.

| Code | Meaning |
| --- | --- |
| `CODI_OK` | The result is there |
| `CODI_ERROR` | The function reported a failure with `fail` |
| `CODI_STOPPED` | The code ran into a mistake, such as an overflow or a bad list position. The reason names the file and line |

**A mistake in Codi code never ends your program.** After `CODI_STOPPED`, a value that was being changed may be half changed, and memory in use at that moment is not given back.

## Good to know

- Text is UTF-8 with a length, and has no zero byte at the end. Text you pass in is copied. Text you get back is yours to release.
- Every function can be called from any thread. Calls take turns, so they don't run side by side. One call can still use several cores, with [`std.tasks`](TASKS.md).
- `codi permissions greet.codi` lists what a library may do. The header shows what each function needs.
- Two Codi libraries can be used in one program.
- A library that hashes files contains SHA-256 from HACL*, and has to keep its MIT notice.

## Limits

- Tested on Linux with C, C++, Python and Kotlin, on the web with Node 22 and Chrome, on Android 7 and 16 in emulators, and on one real phone with Android 17. Firefox and Safari have not been tested yet.
- Android libraries are made for 64-bit processors only, and need Android 7.0 or later.
- Web libraries can't use files.
- Very deep recursion ends the whole program, because the system stops it. Threads on Android have less room than the main one. On the web it comes back as an error.
- In C, using a pointer after releasing it, or releasing it twice, is a mistake that Codi can't catch.
- What a library looks like from outside may still change until Codi 1.0. Always use files from the same build together.
- Codi can't call C code yet.
