"""Blob storage contract.

Files are content-addressed: the key is derived from the SHA-256 of the bytes.
The same file uploaded twice is stored once, and a stored blob is never
modified, so user originals stay intact. An S3-compatible implementation can
replace the local one without changing callers.
"""

from __future__ import annotations

import abc
import re
from dataclasses import dataclass
from pathlib import Path
from typing import BinaryIO

_SHA256 = re.compile(r"^[0-9a-f]{64}$")


class InvalidStorageKey(ValueError):
    pass


@dataclass(frozen=True)
class StoredBlob:
    sha256: str
    size_bytes: int
    key: str
    created: bool  # False when identical bytes were already stored


def key_for(sha256: str) -> str:
    if not _SHA256.fullmatch(sha256):
        raise InvalidStorageKey("not a lowercase SHA-256 hex digest")
    return f"blobs/{sha256[:2]}/{sha256[2:4]}/{sha256}"


def sha256_from_key(key: str) -> str:
    parts = key.split("/")
    if len(parts) != 4 or parts[0] != "blobs":
        raise InvalidStorageKey("unexpected storage key layout")
    sha256 = parts[3]
    if key_for(sha256) != key:
        raise InvalidStorageKey("storage key does not match its digest")
    return sha256


class BlobStore(abc.ABC):
    @abc.abstractmethod
    def put_stream(self, stream: BinaryIO, *, max_bytes: int | None = None) -> StoredBlob:
        """Store bytes from a stream. Raises ValueError if max_bytes is exceeded."""

    def put_file(self, path: str | Path, *, max_bytes: int | None = None) -> StoredBlob:
        with open(path, "rb") as stream:
            return self.put_stream(stream, max_bytes=max_bytes)

    @abc.abstractmethod
    def exists(self, key: str) -> bool: ...

    @abc.abstractmethod
    def open(self, key: str) -> BinaryIO: ...

    @abc.abstractmethod
    def local_path(self, key: str) -> Path:
        """A filesystem path readable by FFmpeg (downloads first for remote stores)."""
