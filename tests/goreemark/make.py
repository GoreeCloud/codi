"""Random documents for the GoreeMark tests: Markdown, components, and details at the top."""
import random
MARK = '<!-- goreemark:0.1 -->\n'
# Left out on purpose, because the Rust version departs from CommonMark there (see examples/goreemark/README.md): tabs, single
# tildes, carriage returns, `<![CDATA[`, script tags, and code spans over several lines.
WORDS = ['*', '**', '***', '_', '__', '~~', '`x`', '``a`b``', '[', ']', '(', ')', '![', '[a]', '\n\n[a]: /u\n\n', '](u)', '](<u v> "t")', '][a]', '][]', '<', '>', '<b>', '</b>', '<b a="c">', '<!-- x -->', '<?x?>', '<https://a.b>', '<a@b.c>', '&amp;', '&copy;', '&#65;', '&nope;', '\\*', '\\|', '|', '\n| a | b |\n|---|:-:|\n', '\na | b\n--- | ---\n', '---', '===', '- ', '* ', '+ ', '1. ', '2. ', '1) ', '> ', '# ', '## ', '\n```\n', '\n~~~\n', '\n``` x\n', '    ', '  ', ' ', '\n', '\n', '\n', '\n\n', 'a', 'b c', 'foo', 'é', '“', '”', 'ß', '😀', '.', '!', '"', "'", '- [ ] ', '- [x] ', '<div>\n', '</div>\n', '  \n', '1', '0']
PARTS = ['''```gmd:calc
let unit_cents = 2500
let q = 4
let total = unit_cents * q
show total
show if(total <= 12000, "Within", "Over")
show -7 / 2 + -7 % 2
show !(true && false) || 1 == 2
show "a\\"b" == "c"
show 9223372036854775807 - 1
```''', '''```gmd:form
title: Budget
input integer price | Unit cents | 0 | 100000 | 2500
input slider quantity | Quantity | 1 | 10 | 1 | 4
input checkbox discount | Discount | false
input choice plan | Plan | basic | basic | plus
input text note | Note | 80 | Example
let total = price * quantity
show if(discount, total - 500, total)
show note
```''', '```gmd:table\ntitle: A < b\nName | Size\nx | 1\ny & z | 2\n```', '```gmd:chart bar\ntitle: T\na | 0\nb | 12\n```', '```gmd:progress\nlabel: L\nvalue: 3\nmax: 4\n```', '```gmd:quiz\nquestion: Q?\nchoice: one\nchoice: two\nanswer: 2\nexplanation: because\n```',
    '```gmd:image\nresource: a-1.png\nalt: é\ncaption: c\n```', '```gmd:columns\ntitle: T\ncolumns: 2\npanel: A\ntext: one\ntext: two\npanel: B\ntext: three\n```', '```gmd:grid\ntitle: T\ncolumns: 3\npanel: A\ntext: one\npanel: B\ntext: two\n```', '```gmd:card\ntitle: T\ntext: one\n```', '```gmd:section\ntitle: T\ntext: one\ntext: two\n```', '```gmd:callout note\n<b> & x\n```', '```gmd:details\nhi\n```']
BITS = ['0', '1', '9', '-', '|', ' | ', ' ', '  ', '"', '\\', '(', ')', ',', 'true', 'false', 'if(', 'let ', 'show ', '=', ' = ', '==', '<=', '&&', '||', '!', '*', '/', '%', '+', 'a', 'é', '\u00a0', 'title: ', 'text: ', 'panel: ', 'answer: ', 'choice: ', 'value: ', 'max: ', 'columns: ', 'input ', 'integer ', 'slider ', 'gmd:', 'x: y', '\n', '9223372036854775807', '1000000001', 'con.png', '..', '--', '_', 'A']
KEYS = ['title', 'description', 'language', 'author', 'tags', 'id']
VALUES = ['T', 'a b', 'en', 'en-US', 'abcdefghi', 'é', 'x--y', 'a ', '\u2003a', '0b1c2d3e-4f50-4a7b-8c9d-0e1f2a3b4c5d', '0b1c2d3e-4f50-1a7b-8c9d-0e1f2a3b4c5d', 'x' * 1025, 'a: b', 'en-']

def markdown(r):
    words = r.sample(WORDS, r.randrange(3, 25)) if r.random() < .7 else WORDS
    return ''.join(r.choice(words) for _ in range(r.randrange(1, r.choice((4, 8, 16, 40))))) + '\n'
def damaged(r, t):
    for _ in range(r.choice((0, 1, 1, 1, 2, 3))):
        i, k, l = r.randrange(len(t) + 1), r.randrange(6), t.split('\n'); a, b = r.randrange(len(l)), r.randrange(len(l))
        if k == 0: t = t[:i] + t[i + r.randrange(1, 6):]
        elif k == 1: t = t[:i] + r.choice(BITS) + t[i:]
        elif k == 2: l.insert(a, l[a]); t = '\n'.join(l)
        elif k == 3 and len(l) > 1: l.pop(a); t = '\n'.join(l)
        elif k == 4: l[a], l[b] = l[b], l[a]; t = '\n'.join(l)
        else: t = t[:i] + r.choice(BITS) + t[i + 1:]
    return t
def formula(r, deep=0):
    k = r.randrange(9 if deep < 4 else 4)
    if k < 2: return str(r.choice((0, 1, 2, 7, -1, 9223372036854775807, 4611686018427387904, 3037000500)))
    if k == 2: return r.choice(('true', 'false', 'x', 'y'))
    if k == 3: return r.choice(('"a"', '"b"', '""'))
    if k == 4: return f'({formula(r, deep + 1)})'
    if k == 5: return r.choice('-!') + formula(r, deep + 1)
    if k == 6: return f'if({formula(r, deep + 1)}, {formula(r, deep + 1)}, {formula(r, deep + 1)})'
    return formula(r, deep + 1) + r.choice((' ', '')) + r.choice(('+', '-', '*', '/', '%', '==', '!=', '<', '<=', '>', '>=', '&&', '||')) + r.choice((' ', '')) + formula(r, deep + 1)
def details(r):
    end = r.choice(('\n', '\n', '\r\n')); head = r.choice(('<!-- goreemark:0.1 -->',) * 8 + ('<!-- goreemark:0.2 -->', ' <!-- goreemark:0.1 -->'))
    rows = ''.join(r.choice(KEYS) + r.choice((': ',) * 9 + (':',)) + r.choice(VALUES[:4] if r.random() < .7 else VALUES) + end for _ in range(r.randrange(5)))
    return head + end + '<!-- gmd:meta' + end + rows + r.choice(('-->',) * 8 + ('--',)) + end + r.choice(('', '# hi *x*' + end))
def one(r):
    k = r.randrange(5)
    if k == 0: return markdown(r)
    if k == 1: return MARK + markdown(r)
    if k == 2: return MARK + f'```gmd:calc\nlet x = {formula(r, 2)}\nlet y = {formula(r, 2)}\nshow {formula(r)}\nshow {formula(r)}\n```\n'
    if k == 3: return MARK + '\n\n'.join(damaged(r, r.choice(PARTS)) for _ in range(r.choice((1, 1, 2, 4)))) + '\n'
    return details(r)
def many(count, seed): r = random.Random(seed); return [one(r) for _ in range(count)]
