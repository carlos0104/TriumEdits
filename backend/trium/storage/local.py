from __future__ import annotations

import hashlib
import os
import tempfile
from pathlib import Path
from typing import BinaryIO

from trium.storage.base import BlobStore, StoredBlob, key_for, sha256_from_key

_CHUNK = 1024 * 1024


class UploadTooLarge(ValueError):
    pass


class LocalBlobStore(BlobStore):
    """Content-addressed store on the local disk (or a mounted volume)."""

    def __init__(self, root: str | Path):
        self.root = Path(root).resolve()

    def _path(self, key: str) -> Path:
        sha256_from_key(key)  # validates layout; rejects traversal like "../"
        return self.root / key

    def put_stream(self, stream: BinaryIO, *, max_bytes: int | None = None) -> StoredBlob:
        tmp_dir = self.root / "tmp"
        tmp_dir.mkdir(parents=True, exist_ok=True)
        digest = hashlib.sha256()
        size = 0
        fd, tmp_name = tempfile.mkstemp(dir=tmp_dir, prefix="upload-")
        try:
            with os.fdopen(fd, "wb") as tmp:
                while chunk := stream.read(_CHUNK):
                    size += len(chunk)
                    if max_bytes is not None and size > max_bytes:
                        raise UploadTooLarge(f"file exceeds the {max_bytes} byte limit")
                    digest.update(chunk)
                    tmp.write(chunk)
                tmp.flush()
                os.fsync(tmp.fileno())
            sha256 = digest.hexdigest()
            key = key_for(sha256)
            final = self.root / key
            if final.exists():
                return StoredBlob(sha256=sha256, size_bytes=size, key=key, created=False)
            final.parent.mkdir(parents=True, exist_ok=True)
            os.chmod(tmp_name, 0o444)  # blobs are immutable
            os.replace(tmp_name, final)
            tmp_name = ""
            return StoredBlob(sha256=sha256, size_bytes=size, key=key, created=True)
        finally:
            if tmp_name and os.path.exists(tmp_name):
                os.unlink(tmp_name)

    def exists(self, key: str) -> bool:
        return self._path(key).is_file()

    def open(self, key: str) -> BinaryIO:
        return open(self._path(key), "rb")

    def local_path(self, key: str) -> Path:
        path = self._path(key)
        if not path.is_file():
            raise FileNotFoundError(key)
        return path
