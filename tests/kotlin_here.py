"""Finds a Kotlin compiler: `kotlinc`, or the one inside Gradle."""
import os, re, shutil
from pathlib import Path
def kotlin_compiler():
    if shutil.which('kotlinc'): return ['kotlinc']
    g = shutil.which('gradle'); lib = Path(g).resolve().parent.parent / 'lib' if g else None
    if not lib or not list(lib.glob('kotlin-compiler-embeddable-*.jar')) or not shutil.which('java'): return None
    need = [str(p) for p in sorted(lib.glob('*.jar')) if re.match(r'(kotlin-(compiler|stdlib|script|reflect|daemon)|annotations-|trove4j|kotlinx-coroutines)', p.name)]
    return ['java', '-cp', os.pathsep.join(need), 'org.jetbrains.kotlin.cli.jvm.K2JVMCompiler', '-no-stdlib', '-cp', stdlib(lib)]
def stdlib(lib): return str(next(p for p in sorted(lib.glob('kotlin-stdlib-*.jar')) if re.fullmatch(r'kotlin-stdlib-[\d.]+\.jar', p.name)))
def runtime(compiler):
    """What a compiled program needs beside it. `kotlinc` packs that in."""
    return [compiler[-1]] if len(compiler) > 1 else []
