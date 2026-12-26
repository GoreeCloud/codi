#!/usr/bin/env python3
"""Asks whether the code from others in third_party/ has a repair. Usage: tests/watch.py [--tell] [--self-test]

.github/workflows/watch.yml runs it once a week. With `--tell` it opens an issue in the repository, one for each thing to know. If a
page can't be read, or no longer looks as it did, it fails, because silence would look like good news."""
import hashlib, json, os, re, sys, urllib.request
from html import unescape
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

def number(v): return tuple(int(x) for x in v.split('.'))
def ours(readme):
    """The versions that third_party/README.md names, which run.sh compares with the files."""
    s = re.search(r'sqlite-amalgamation-\d+\.zip\), version (\d+\.\d+\.\d+)', readme); a = re.search(r'phc-winner-argon2\), release `(\d{8})`', readme)
    if not s or not a: raise SystemExit('third_party/README.md no longer says which versions are here')
    return s[1], a[1]
def newest_sqlite(page):
    """The download page has a part that is meant for programs."""
    m = re.search(r'^PRODUCT,(\d+\.\d+\.\d+),\d{4}/sqlite-amalgamation-\d+\.zip,\d+,([0-9a-f]{64})\s*$', page, re.M)
    if not m: raise SystemExit("SQLite's download page no longer says what is newest in the way that this program knows")
    return m[1], m[2]
def holes(page, have):
    """The vulnerabilities that were repaired only after the version `have`."""
    out = []; rows = 0
    for row in re.split(r'<tr\b', page)[1:]:
        text = ' '.join(unescape(re.sub(r'<[^>]*>', ' ', '<tr' + row.split('</tr')[0])).split()); cve = re.match(r'(CVE-\d{4}-\d+)', text)
        if not cve: continue
        rows += 1; fix = re.match(r'(\d+\.\d+(?:\.\d+)?)\b', text[cve.end():].strip())
        if fix and number(fix[1]) > number(have): out.append((cve[1], fix[1]))
    if rows < 20: raise SystemExit(f"SQLite's list of vulnerabilities no longer looks as it did: {rows} rows")
    return out
def news(readme, download, cves, argon, sha):
    """What there is to tell, as titles and texts."""
    sqlite, argon2 = ours(readme); new, sum_ = newest_sqlite(download); bad = holes(cves, sqlite); out = []
    if bad:
        out.append((f'SQLite {sqlite} has a vulnerability that is repaired in {max((f for _, f in bad), key=number)}', 'Repaired since the copy in `third_party/sqlite`:\n\n' + '\n'.join(f'- {c}, in {f}' for c, f in bad) + '\n\nSee https://sqlite.org/cves.html. Only Android libraries have the copy in them. Each of them has to be built again after the update.'))
    if number(new) > number(sqlite):
        out.append((f'SQLite {new} is out, and Codi has {sqlite}', f'See https://sqlite.org/changes.html for what it repairs. The SHA3-256 of the zip is `{sum_}`. `third_party/README.md` says how to update.'))
    if argon != argon2: out.append((f'Argon2 {argon} is out, and Codi has {argon2}', 'See https://github.com/P-H-C/phc-winner-argon2/releases. `third_party/README.md` says how to update.'))
    if sha != hashlib.sha256((ROOT / 'third_party/hacl/Hacl_Hash_SHA2.c').read_bytes()).hexdigest():
        out.append((f'Python has another version of its SHA-2 code: {sha[:12]}', 'The copy in `third_party/hacl` comes from there. See https://github.com/python/cpython/commits/main/Modules/_hacl/Hacl_Hash_SHA2.c for the reason, and `third_party/README.md` for how to update.'))
    return out

def fetch(url, data=None):
    head = {'User-Agent': 'codi-watch'}
    if url.startswith('https://api.github.com/') and os.environ.get('GITHUB_TOKEN'): head['Authorization'] = 'Bearer ' + os.environ['GITHUB_TOKEN']
    with urllib.request.urlopen(urllib.request.Request(url, data and json.dumps(data).encode(), head), timeout=60) as r: return r.read(20_000_000)
def tell(all_):
    """One issue for each title. One that was there before, open or closed, is not opened again."""
    at = f'https://api.github.com/repos/{os.environ["GITHUB_REPOSITORY"]}/issues'; known = set(); page = 1
    while some := json.loads(fetch(f'{at}?state=all&per_page=100&page={page}')): known |= {i['title'] for i in some}; page += 1
    for title, text in all_:
        if title not in known: print('opened', json.loads(fetch(at, {'title': title, 'body': text}))['html_url'])

def self_test():
    readme = (ROOT / 'third_party/README.md').read_text(); have, argon = ours(readme); sha = hashlib.sha256((ROOT / 'third_party/hacl/Hacl_Hash_SHA2.c').read_bytes()).hexdigest(); n = 0
    def down(v): return f'<!-- Download product data for scripts to read.\nPRODUCT,VERSION,RELATIVE-URL,SIZE-IN-BYTES,SHA3-HASH\nPRODUCT,{v},2026/sqlite-amalgamation-3999900.zip,2900000,{"ab" * 32}\nPRODUCT,{v},2026/sqlite-tools.zip,1,{"cd" * 32}\n-->'
    def cves(*fixes): return '<table><tr><th>CVE Number<th>Fix</tr>' + ''.join(f'<tr><td><a href="x">CVE-2026-{i}</a>\n<td>{f} (2026-10-09)<td>About 9.9.9 &amp; more</tr>\n' for i, f in enumerate(['3.8.9', 'Not a bug in SQLite.'] * 15 + list(fixes))) + '</table>'
    def check(good, what):
        nonlocal n; n += 1
        if not good: raise SystemExit(f'FAIL  {what}')
    def stops(f, what):
        try: f()
        except SystemExit: return check(True, what)
        check(False, what)
    a, b, c = number(have); next_ = f'{a}.{b}.{c + 1}'; later = f'{a}.{b + 10}.0'
    check(news(readme, down(have), cves(have), argon, sha) == [], 'nothing new'); check(news(readme, down('3.9.9'), cves(), argon, sha) == [], '3.9 is older than 3.55')
    check([t for t, _ in news(readme, down(next_), cves(), argon, sha)] == [f'SQLite {next_} is out, and Codi has {have}'], 'a newer version')
    got = news(readme, down(later), cves(have, next_, later), argon, sha); check(len(got) == 2 and got[0][0] == f'SQLite {have} has a vulnerability that is repaired in {later}' and got[0][1].count('- CVE-') == 2, 'two vulnerabilities')
    check(len(news(readme, down(have), cves(), '20991231', 'f' * 64)) == 2, 'other code')
    stops(lambda: newest_sqlite('<html>moved</html>'), 'a download page that looks different'); stops(lambda: holes('<tr><td>CVE-2026-1<td>3.1.0</tr>', have), 'a list that looks different'); stops(lambda: ours('nothing'), 'no versions here')
    print(f'the watch for repairs in code from others: {n} checks, 0 failed')

if __name__ == '__main__':
    if '--self-test' in sys.argv: self_test(); sys.exit()
    all_ = news((ROOT / 'third_party/README.md').read_text(), *(fetch(f'https://sqlite.org/{p}.html').decode() for p in ('download', 'cves')), json.loads(fetch('https://api.github.com/repos/P-H-C/phc-winner-argon2/releases/latest'))['tag_name'],
        hashlib.sha256(fetch('https://raw.githubusercontent.com/python/cpython/main/Modules/_hacl/Hacl_Hash_SHA2.c')).hexdigest())
    for title, text in all_: print(f'{title}\n{text}\n')
    if not all_: print('nothing new: ' + ', '.join(f'{n} {v}' for n, v in zip(('SQLite', 'Argon2'), ours((ROOT / 'third_party/README.md').read_text()))) + ' and HACL* are the newest')
    if '--tell' in sys.argv: tell(all_)
