"""Private Review App state. Not in the production data sync pathspec."""
import hashlib
import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile

ROOT = Path('work/review-workspace')


def digest(value):
    data = json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False)
    return hashlib.sha256(data.encode()).hexdigest()


def read_json(path, default):
    try:
        return json.loads(path.read_text(encoding='utf-8-sig'))
    except FileNotFoundError:
        return default


def write_json(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = NamedTemporaryFile('w', dir=path.parent, encoding='utf-8', delete=False)
    try:
        with tmp:
            json.dump(obj, tmp, ensure_ascii=False, allow_nan=False, indent=2)
            tmp.write('\n')
        os.replace(tmp.name, path)
    finally:
        Path(tmp.name).unlink(missing_ok=True)
