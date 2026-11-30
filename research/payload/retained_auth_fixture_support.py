# SPDX-License-Identifier: BSD-3-Clause
"""Read only the fixed, independently sealed public PAV corpus; never sign.

The expected manifest digest comes separately from trusted test setup. No path
override, private-field/key read, generation, verification process or cleanup API
exists here. Stable reads assume trusted coordinator quiescence, not protection
against a hostile same-user writer. Missing public evidence is a failed setup.
"""
import base64
from dataclasses import dataclass
import hashlib
import json
import os
from pathlib import Path
import re
import stat

ROOT = Path(__file__).resolve().parents[2]
PUBLIC_ROOT = ROOT / '.tools' / 'auth-public'
SEAL_ENV = 'BOOTWEAVE_AUTH_CORPUS_SEAL_SHA256'
MESSAGES = {
    'small': ('small.tar', 2048, '9936b0aa079dcb7c3901473819eb8163550bb5d5f0a8dd27515ebf0d0d4d6832'),
    'traversal': ('traversal.tar', 1536, '9f2a069901ebc6f50fe2b2cc39965291f24014d4eb241f322d35866488bf3c7c'),
    'boundary': ('boundary.tar', 1048576, 'd958e46eabb17fb1e545a828b73cda71617dfdbfbed266d80a5d67e7868e4608'),
}
SIGNATURES = {
    'selected-small': ('selected', 'small'),
    'other-small': ('other', 'small'),
    'selected-traversal': ('selected', 'traversal'),
    'selected-boundary': ('selected', 'boundary'),
}


def _fail(message):
    raise RuntimeError('Sealed public authentication corpus: ' + message)


def _pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            _fail('duplicate manifest field')
        result[key] = value
    return result


def _not_number(_):
    _fail('non-integer manifest number')


def _digest(value):
    return type(value) is str and re.fullmatch('[0-9a-f]{64}', value) is not None


def _identity(item):
    return (item.st_dev, item.st_ino, item.st_mode, item.st_uid, item.st_gid,
            item.st_nlink, item.st_size, item.st_mtime_ns, item.st_ctime_ns)


def _directory(path):
    item = path.lstat()
    if (not stat.S_ISDIR(item.st_mode) or item.st_uid != os.getuid()
            or stat.S_IMODE(item.st_mode) != 0o700 or item.st_nlink == 0):
        _fail('public directory identity or permissions')
    return _identity(item)


def _read(path, cap):
    before = path.lstat()
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC)
    try:
        opened = os.fstat(fd)
        if (not stat.S_ISREG(opened.st_mode) or opened.st_uid != os.getuid()
                or stat.S_IMODE(opened.st_mode) != 0o600 or opened.st_nlink != 1
                or not 0 < opened.st_size <= cap or _identity(before) != _identity(opened)):
            _fail('public file identity or bounds')
        parts, count = [], 0
        while count <= cap:
            part = os.read(fd, min(65536, cap + 1 - count))
            if not part:
                break
            parts.append(part)
            count += len(part)
        data = b''.join(parts)
        if (count != opened.st_size or count > cap
                or _identity(opened) != _identity(os.fstat(fd))
                or _identity(opened) != _identity(path.lstat())):
            _fail('unstable public read')
        return data
    finally:
        os.close(fd)  # One attempt; any error fails setup, never retries.


def _record(data, size):
    lines = data.split(b'\n')
    if (len(lines) != 3 or lines[2] or not lines[0].startswith(b'untrusted comment: ')
            or not 19 < len(lines[0]) < 1024 or b'\0' in lines[0]):
        _fail('invalid public signer/signature record')
    try:
        raw = base64.b64decode(lines[1], validate=True)
    except ValueError:
        _fail('invalid public record encoding')
    if len(raw) != size or raw[:2] != b'Ed' or base64.b64encode(raw) != lines[1]:
        _fail('invalid public record representation')
    return raw


@dataclass(frozen=True)
class PublicCorpus:
    manifest_sha256: str
    messages: tuple
    public_keys: tuple
    signatures: tuple

    def message(self, name):
        return dict(self.messages)[name]

    def public_key(self, name):
        return dict(self.public_keys)[name]

    def signature_for(self, data, signer='selected'):
        for name, expected in self.messages:
            if type(data) is bytes and data == expected:
                key = signer + '-' + name
                if key in dict(self.signatures):
                    return dict(self.signatures)[key]
        _fail('no sealed signature for those exact bytes/signer')


def load_public_corpus(expected_seal_sha256):
    """No subprocess or private read: later tests must still verify genuinely."""
    if not _digest(expected_seal_sha256):
        _fail('missing separately supplied trusted seal SHA256')
    for ancestor in reversed((PUBLIC_ROOT.parent, *PUBLIC_ROOT.parent.parents)):
        if not stat.S_ISDIR(ancestor.lstat().st_mode):
            _fail('symlink or non-directory ancestor')
    directory_ids = {PUBLIC_ROOT.parent: _directory(PUBLIC_ROOT.parent),
                     PUBLIC_ROOT: _directory(PUBLIC_ROOT)}
    raw = _read(PUBLIC_ROOT / 'corpus.json', 16384)
    if hashlib.sha256(raw).hexdigest() != expected_seal_sha256:
        _fail('manifest digest mismatch')
    value = json.loads(raw, object_pairs_hook=_pairs, parse_float=_not_number, parse_constant=_not_number)
    if (type(value) is not dict or set(value) != {'schema', 'messages', 'public_keys', 'signatures'}
            or value['schema'] != 'bootweave-public-auth-corpus-v1'):
        _fail('closed public-only manifest schema')
    groups = (('messages', set(MESSAGES)), ('public_keys', {'selected', 'other'}),
              ('signatures', set(SIGNATURES)))
    contents, names = {}, {'corpus.json'}
    for group, required in groups:
        if type(value[group]) is not dict or set(value[group]) != required:
            _fail('missing or extra public role')
        for name in sorted(required):
            row = value[group][name]
            fields = {'path', 'bytes', 'sha256'} | ({'signer', 'message'} if group == 'signatures' else set())
            if (type(row) is not dict or set(row) != fields or type(row['bytes']) is not int
                    or not _digest(row['sha256'])):
                _fail('invalid public row fields')
            if group == 'messages':
                path, size, digest = MESSAGES[name]
                if (row['path'], row['bytes'], row['sha256']) != (path, size, digest):
                    _fail('message differs from fixed independent recipe')
            else:
                path = name + '.pub' if group == 'public_keys' else name + '/data.sig'
                if row['path'] != path or not 0 < row['bytes'] <= 2048:
                    _fail('public record path or length')
                if group == 'signatures' and (row['signer'], row['message']) != SIGNATURES[name]:
                    _fail('signature signer/message mapping')
                if group == 'signatures':
                    directory_ids[PUBLIC_ROOT / name] = _directory(PUBLIC_ROOT / name)
            if path in names:
                _fail('duplicate public path')
            names.add(path)
            data = _read(PUBLIC_ROOT / path, row['bytes'])
            if len(data) != row['bytes'] or hashlib.sha256(data).hexdigest() != row['sha256']:
                _fail('public member length/hash mismatch')
            contents[(group, name)] = data
    directories = set(SIGNATURES)
    seen = set()
    for entry in PUBLIC_ROOT.iterdir():
        if entry.name in directories:
            _directory(entry)
            children = list(entry.iterdir())
            if len(children) != 1 or children[0].name != 'data.sig':
                _fail('unexpected signature directory member')
            seen.add(entry.name + '/data.sig')
        elif entry.name in names and '/' not in entry.name:
            if not stat.S_ISREG(entry.lstat().st_mode):
                _fail('nonregular public member')
            seen.add(entry.name)
        else:
            _fail('unexpected public member')
    if seen != names:
        _fail('incomplete public tree')
    if any(_directory(path) != identity for path, identity in directory_ids.items()):
        _fail('unstable public directory')
    keys = {name: _record(contents[('public_keys', name)], 42) for name in ('selected', 'other')}
    if keys['selected'] == keys['other'] or keys['selected'][2:10] == keys['other'][2:10]:
        _fail('selected and other signer identities must differ')
    for name, (signer, _) in SIGNATURES.items():
        signature = _record(contents[('signatures', name)], 74)
        if signature[2:10] != keys[signer][2:10]:
            _fail('signature identity differs from declared public signer')
    return PublicCorpus(expected_seal_sha256,
        tuple((name, contents[('messages', name)]) for name in MESSAGES),
        tuple((name, contents[('public_keys', name)]) for name in ('selected', 'other')),
        tuple((name, contents[('signatures', name)]) for name in SIGNATURES))
