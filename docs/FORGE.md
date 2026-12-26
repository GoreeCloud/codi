# Codi Forge

Codi Forge gives the compiler random programs and checks that it copes with all of them. It runs on GitHub at every change, on x86-64 and on ARM, with other programs each time.

```
python3 tests/forge.py --seconds 600 --seed 42
```

It needs gcc, clang, wasm-ld and Node. The same seed makes the same programs again.

## What it tries

| Kind | What it is | What has to happen |
| --- | --- | --- |
| Edges | Every operation on numbers where it stops or nearly does, such as the largest number plus one, about 470 cases | The answer, or the stop with its line, is the same in every build and in the model |
| Shapes | 24 kinds of very long programs and 19 kinds of deep ones, such as a sum of 3,000 numbers, 2,000 `else if`, or 90 calls inside one another | It gives the right answer in every build. Far larger ones are accepted or refused with a message, within 10 seconds |
| Answers | Random programs with numbers, decimal numbers, conditions, loops, functions and lists, and with texts, maps and own types | The output is the one that a separate model in Python predicts, including where and why a program stops |
| Changes | The same programs with random damage | They are refused with a message, or every build does the same |

## The builds

Each program is built with gcc, with clang and for the web, all of them optimized, and with one more setting that changes each time, such as no optimization at all. One build runs under the address and undefined behavior sanitizers, without optimization, and counts whether all memory was released.

## When it finds something

It prints the seed, saves the program, and leaves out parts of it for as long as it still goes wrong. What is left is printed. The repair of a fault comes with a test that failed before it.

Only faults where the builds differ, or where the compiler itself fails, can be made small. If all builds agree with one another and not with the model, the whole program is saved.

## Next to it

More tests run with the same seed. `tests/broken.py` damages real files, changes single declarations in them, and gives the compiler short heaps of words in which nothing is where it belongs. `tests/messages.py` plants mistakes in random programs, and the compiler has to report exactly those. `tests/grammar.py` reads programs with nothing but the [grammar](REFERENCE.md#the-grammar), and compares the answer with the compiler. `tests/combine.py` puts every kind of expression in every place where one can stand, and builds what is accepted.

## What it does not show

- It is not a proof. It only says that these programs worked.
- It doesn't use the standard modules, files, connections or tasks. Those have tests of their own.
- A program that is too slow, uses too much memory or calls itself too deeply is left out of the comparison. The last line counts these.
