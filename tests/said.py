"""Finds every message in the source of the compiler, for tests/messages.py."""
import re
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
TEXT = r'"((?:[^"\\]|\\.)*)"'
def said():
    """(file, line, message), with `*` where the program puts something in."""
    out = []
    for f in sorted((ROOT / 'src').glob('*.rs')):
        s = f.read_text(); at = lambda i: s.count('\n', 0, i) + 1
        # The message is the first text after the start of one of these, up to the next one or the end of the statement.
        for m in re.finditer(r'\b(?:err|hint|fail!|stop|self\.no_such|Trouble::Plain|at)(?:::<\(\)>)?\(|\bmsg: |\blet (?:m|msg|what) = |\blet \(msg, help\) = |return Err\(\(|\bErr\(format!\(|=> \(format!\(', s):
            rest = s[m.end():m.end() + 900]; t = re.match(r'(?:[^";{}]|\{(?:[^{}]|\{[^{}]*\})*\}(?=[^"]{0,80}"))*?(?:format!\()?' + TEXT, rest)
            if t: out.append((f.name, at(m.start()), t[1]))
        # And some that stand in other places.
        for r in (r'"(this value stands [^"]*)"', r'format!\("(`\{\}` (?:lists|asks for) [^"]*)"', r'format!\("(can\'t read \{LOCK\}[^"]*)"'): out += [(f.name, at(m.start()), m[1].replace('{LOCK}', 'codi.lock')) for m in re.finditer(r, s)]
        out += [(f.name, at(m.start()), f'expected {m[1]}, found {{}}') for m in re.finditer(r'ident\("([^"]+)"\)', s)] + [(f.name, 0, f'there is no {w} named `{{}}`') for w in ('variable', 'function', 'type') if f.name == 'gen.rs']
    return out
def plain(t):
    """A message as `*` and letters, from how it is written in Rust."""
    t = re.sub(r'\\(.)', lambda m: {'n': '\n', 't': '\t'}.get(m[1], m[1]), t).replace('{{', '\1').replace('}}', '\2'); t = re.sub(r'\{[^{}]*\}', '*', t); return t.replace('\1', '{').replace('\2', '}')
if __name__ == '__main__':
    for f, l, t in said(): print(f'{f}:{l}: {plain(t)}')
