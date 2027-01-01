#!/usr/bin/env python3
"""Writes tests/secure/vectors.txt from a copy of https://github.com/C2SP/wycheproof. Usage: tests/secure/vectors.py FOLDER

Wycheproof collects signatures and sealed data that programs have got wrong before. It is under the Apache License 2.0, (c) the Wycheproof authors. Only the
form is changed: `K kind form key...` starts a group with one key, and `T number result message signature` is a test (v valid, i invalid,
a depends). `S number result key random about message sealed` is a test for sealing, and `C number result key start message locked` one for AES-128-CBC. Everything is in hexadecimal digits, and `-` is nothing."""
import json, subprocess, sys
from pathlib import Path
d = Path(sys.argv[1]); out = []
def put(*a): out.append(' '.join(str(x) or '-' for x in a))
for name, kind, form in (('ecdsa_secp256r1_sha256_p1363', 'es256', 'raw'), ('ecdsa_secp256r1_sha256', 'es256', 'der'), ('ed25519', 'ed25519', 'raw'), ('rsa_signature_2048_sha256', 'rs256', 'raw')):
    j = json.loads((d / f'testvectors_v1/{name}_test.json').read_text()); put('#', name, j['numberOfTests'])
    for g in j['testGroups']:
        k = g['publicKey']; put('K', kind, form, *([k['wx'][-64:].zfill(64), k['wy'][-64:].zfill(64)] if kind == 'es256' else [k['pk']] if kind == 'ed25519' else [k['modulus'], k['publicExponent']]))
        for t in g['tests']: put('T', t['tcId'], t['result'][0], t['msg'], t['sig'])
j = json.loads((d / 'testvectors_v1/aes_gcm_test.json').read_text()); put('#', 'aes_gcm, 256 bits', sum(len(g['tests']) for g in j['testGroups'] if (g['keySize'], g['ivSize']) == (256, 96)))
for g in j['testGroups']:
    if (g['keySize'], g['ivSize']) == (256, 96):
        for t in g['tests']: put('S', t['tcId'], t['result'][0], t['key'], t['iv'], t['aad'], t['msg'], t['ct'] + t['tag'])
j = json.loads((d / 'testvectors_v1/aes_cbc_pkcs5_test.json').read_text()); put('#', 'aes_cbc_pkcs5, 128 bits', sum(len(g['tests']) for g in j['testGroups'] if g['keySize'] == 128))
for g in j['testGroups']:
    if g['keySize'] == 128:
        for t in g['tests']: put('C', t['tcId'], t['result'][0], t['key'], t['iv'], t['msg'], t['ct'])
rev = subprocess.run(['git', '-C', d, 'rev-parse', 'HEAD'], capture_output=True, text=True).stdout.strip()
(Path(__file__).parent / 'vectors.txt').write_text(f'# From https://github.com/C2SP/wycheproof at {rev}, Apache License 2.0. Written by vectors.py.\n' + '\n'.join(out) + '\n')
