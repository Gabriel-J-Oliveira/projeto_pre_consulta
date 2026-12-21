"""Shared private file storage for E7 documents and inbound conversation media."""
import hashlib
import os
from pathlib import Path
import re


class PrivateMediaError(ValueError):
    pass


def blob_path(reference):
    root = os.environ.get("PILOT_DOCUMENT_ROOT")
    if not root or not Path(root).is_absolute():
        raise PrivateMediaError("private_store_unavailable")
    if not isinstance(reference, str) or not re.fullmatch(r"[a-f0-9]{32}", reference):
        raise PrivateMediaError("invalid_media_reference")
    return Path(root) / reference


def write_blob(reference, data):
    if type(data) is not bytes or not data:
        raise PrivateMediaError("invalid_media_bytes")
    target = blob_path(reference)
    try:
        with open(target, "xb", opener=lambda name, flags: os.open(name, flags, 0o600)) as stream:
            stream.write(data)
    except FileExistsError:
        raise PrivateMediaError("media_reference_conflict") from None
    except OSError:
        raise PrivateMediaError("private_store_unavailable") from None
    return target


def read_blob(reference, *, size_bytes, sha256):
    target = blob_path(reference)
    if target.is_symlink():
        raise PrivateMediaError("invalid_media_reference")
    try:
        with target.open("rb") as stream:
            data = stream.read(size_bytes + 1)
    except OSError:
        raise PrivateMediaError("private_store_unavailable") from None
    if (len(data) != size_bytes or hashlib.sha256(data).hexdigest() != sha256):
        raise PrivateMediaError("media_integrity_failure")
    return data


def remove_blob(reference):
    try:
        blob_path(reference).unlink(missing_ok=True)
    except (OSError, PrivateMediaError):
        pass
