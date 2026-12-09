"""Verify the distributed files against the packaged SHA-256 inventory.

This is an integrity check, not signature verification or a security certification.
Local modifications require a fresh trusted distribution manifest.
"""
import hashlib
import json
import re
from pathlib import Path, PurePosixPath

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = 'artifacts/SHA256.json'


def verify(root=ROOT):
    root = Path(root).resolve()
    manifest = root / MANIFEST
    if manifest.is_symlink():
        raise ValueError('Manifest must not be a symbolic link')
    def unique_pairs(pairs):
        result = {}
        for name, digest in pairs:
            if name in result:
                raise ValueError('Duplicate manifest entry: ' + name)
            result[name] = digest
        return result
    records = json.loads(manifest.read_text(encoding='utf-8'), object_pairs_hook=unique_pairs)
    if not isinstance(records, dict) or not records:
        raise ValueError('Expected a nonempty manifest object')
    for name, digest in records.items():
        rel = PurePosixPath(name)
        if (rel.is_absolute() or rel.as_posix() != name or '..' in rel.parts or '\\' in name
                or ':' in name or name == MANIFEST or not isinstance(digest, str)
                or not re.fullmatch(r'[a-f0-9]{64}', digest)):
            raise ValueError('Invalid manifest entry: ' + name)
        path = root / name
        if any((root.joinpath(*rel.parts[:i])).is_symlink() for i in range(1,len(rel.parts)+1)):
            raise ValueError('Symbolic link in packaged path: ' + name)
        if not path.is_file() or not path.resolve().is_relative_to(root):
            raise ValueError('Missing or invalid packaged file: ' + name)
        with path.open('rb') as stream:
            if hashlib.file_digest(stream,'sha256').hexdigest() != digest:
                raise ValueError('Checksum mismatch: ' + name)
    return len(records)


def main():
    try:
        count = verify()
    except (OSError, ValueError) as error:
        print('FAIL:',error)
        return 1
    print(f'PASS: {count} packaged files match SHA-256 inventory. This is not a signed authenticity check.')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
