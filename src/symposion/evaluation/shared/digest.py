"""Stable fingerprints for saved JSON records and ordered judge requests."""

import hashlib
import json


def json_digest(data):
    """Preserve the UTF-8, sorted-key encoding of existing experiment artifacts."""
    raw = json.dumps(data, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode()
    return hashlib.sha256(raw).hexdigest()


def request_digest(requests):
    """Bind the exact sequence of prepared payloads, preserving JSON field order."""
    digest = hashlib.sha256()
    for key, payload in requests:
        digest.update(json.dumps([key, payload], ensure_ascii=False).encode())
    return digest.hexdigest()
