"""Keep hashes of structured values distinct from digests of file bytes."""

import hashlib
import json
import subprocess

_CHUNK = 1024 * 1024


def need(ok, msg):
    """Raise ValueError unless ``ok``; the message names the failed check."""
    if not ok:
        raise ValueError(msg)


def file_digest(path):
    """SHA-256 hex of a file's bytes, read in chunks."""
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        while True:
            chunk = handle.read(_CHUNK)
            if not chunk:
                break
            digest.update(chunk)
    return digest.hexdigest()


def json_digest(value):
    """SHA-256 hex of a value's canonical JSON form (sorted keys)."""
    text = json.dumps(value, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(text.encode()).hexdigest()


def run(*args, timeout=300):
    """Run a command, return its stdout, raise on a non-zero exit."""
    done = subprocess.run(args, check=True, capture_output=True, timeout=timeout)
    return done.stdout
