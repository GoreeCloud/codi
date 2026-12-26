# Packages

A package is a folder of Codi code that other programs can use. It has a file named `codi.package`.

```text
notes/                      kit/
  codi.package                codi.package
  codi.lock                   kit.codi
  main.codi                   dates.codi
```

`notes/codi.package`:

```text
package notes "1.0.0"

use kit from "../kit" allow fs.read
```

`kit/codi.package` holds one line: `package kit "2.1.0"`.

In `notes`, `use kit` opens `kit/kit.codi`, and `use kit.dates` opens `kit/dates.codi`. Paths start at the package's own folder, also for files in folders below it.

## Lock the packages

```sh
codi lock
```

This writes `codi.lock`, with the version and a hash of every package, including the ones that packages use themselves. Keep it with your code. If a package changes in any way, the build stops until you look at the change and run `codi lock` again. `codi lock --check` only says whether the file is up to date.

The hash covers every `.codi` file and `codi.package`. Hidden files and other kinds of files don't count, because they can't change the program. You can check a hash without Codi, from inside the package's folder:

```sh
find . -name '.?*' -prune -o -type f \( -name '*.codi' -o -name codi.package \) -print | sed 's|^./||' | LC_ALL=C sort | xargs -d '\n' sha256sum | sha256sum
```

## Permissions need your agreement

A package gets only the permissions you list after `allow`. If a new version needs more, the build stops, even after `codi lock`:

```text
error C804: the package `kit` needs `fs.write`, which `notes` has not allowed
  --> codi.package:3:1
   3 | use kit from "../kit" allow fs.read
     | ^
     = help: it is needed by `kit.save` in kit/kit.codi, line 9. If that is right, write: use kit from "../kit" allow fs.read, fs.write
```

- What a package needs includes what its own packages need, so nothing can arrive through the back door.
- Only the files your program loads count, and a package's tests don't.
- `codi permissions main.codi` lists what each package needs.

This does not change what `main` has to declare. It is a second check, for the case where your program holds a permission already and a package quietly starts to use it.

## Good to know

- **No network.** Codi never downloads anything. Bring packages in with git, a copy or shared storage, and point to the folder.
- **Repeatable.** The same code and compiler give the same program, byte for byte, in any folder.
- **One name, one folder.** Two different folders can't both be `kit` in one program. Packages can't use each other in a circle.
- **Links are refused** inside a package, because the lock file would not cover what they point at.
- Names use small letters, digits and `_`. `std` is taken.
- A program without packages needs no `codi.package`.

## Limits

- A package is named by folder only. There is no list of packages to search, and no choosing between versions.
- The lock file notices changes. It can't say whether code was good when you locked it, so look first.
- Permissions are checked when code is compiled. They are not a sandbox.
