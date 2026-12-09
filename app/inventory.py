"""Read publisher acquisition receipts without equating a download with validation."""
import hashlib
import json
import os
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DOWNLOADED = 'downloaded; not normalized or verified'


def raw_dir():
    return Path(os.environ.get('SCHOLYTICS_RAW_DIR', os.environ.get('GRAVITY_RAW_DIR', ROOT / 'data/row-data')))


def catalog():
    return json.loads((ROOT / 'data/sources.json').read_text(encoding='utf-8'))


def manifest(directory=None):
    folder = Path(directory) if directory is not None else raw_dir()
    path = folder / 'manifest.json'
    if not path.exists():
        return {}, None
    try:
        value = json.loads(path.read_text(encoding='utf-8'))
        if not isinstance(value, dict):
            raise ValueError('Expected an object')
        return value, None
    except (OSError, ValueError):
        return {}, 'Acquisition manifest is unreadable or invalid.'


def check_receipt(receipt, directory, *, verify_hash=False):
    if not isinstance(receipt, dict):
        return 'invalid acquisition receipt'
    name = receipt.get('file')
    digest = receipt.get('sha256')
    if (not isinstance(name, str) or not re.fullmatch(r'[A-Za-z0-9_][A-Za-z0-9_.-]*', name)
            or not isinstance(digest, str) or not re.fullmatch('[a-f0-9]{64}', digest)):
        return 'invalid acquisition receipt'
    path = directory / name
    if not path.is_file() or path.is_symlink():
        return 'downloaded file missing or unavailable'
    if verify_hash:
        try:
            with path.open('rb') as f:
                actual = hashlib.file_digest(f, 'sha256').hexdigest()
            if actual != digest:
                return 'downloaded file checksum mismatch'
        except OSError:
            return 'downloaded file unreadable'
    return None


def inventory(directory=None, *, verify_hash=False):
    directory = Path(directory) if directory is not None else raw_dir()
    state, error = manifest(directory)
    output = []
    for source in catalog():
        entry = state.get(source['id'], {})
        status = entry.get('status', 'not downloaded') if isinstance(entry, dict) else 'invalid acquisition receipt'
        if error:
            status = 'acquisition manifest invalid'
        elif not isinstance(status, str):
            status = 'invalid acquisition receipt'
        elif status == DOWNLOADED:
            files = entry.get('files')
            receipts = list(files.values()) if isinstance(files, dict) else [entry]
            if not receipts or (source.get('downloads') and (not isinstance(files, dict) or set(files) != set(source['downloads']))):
                status = 'incomplete acquisition receipt'
            else:
                for receipt in receipts:
                    problem = check_receipt(receipt, directory, verify_hash=verify_hash)
                    if problem:
                        status = problem
                        break
        elif status not in {'not downloaded', 'download failed', 'manual download required'}:
            status = 'invalid acquisition receipt'
        row=dict(source, status=status)
        if status==DOWNLOADED and isinstance(entry.get('last_refresh_failure'),dict):row['refresh_warning']='Latest refresh failed; a prior acquisition receipt is retained.'
        output.append(row)
    return output
