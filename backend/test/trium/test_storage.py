import hashlib
import io

import pytest

from trium.storage import InvalidStorageKey, LocalBlobStore
from trium.storage.local import UploadTooLarge


def test_same_bytes_are_stored_once(tmp_path):
    store = LocalBlobStore(tmp_path)
    first = store.put_stream(io.BytesIO(b"video bytes"))
    second = store.put_stream(io.BytesIO(b"video bytes"))

    assert first.created and not second.created
    assert first.key == second.key
    assert first.sha256 == hashlib.sha256(b"video bytes").hexdigest()
    assert store.open(first.key).read() == b"video bytes"
    assert list((tmp_path / "tmp").iterdir()) == []


def test_stored_blobs_are_read_only(tmp_path):
    store = LocalBlobStore(tmp_path)
    blob = store.put_stream(io.BytesIO(b"original"))
    assert store.local_path(blob.key).stat().st_mode & 0o222 == 0


def test_rejects_keys_outside_the_store(tmp_path):
    store = LocalBlobStore(tmp_path)
    for key in ("../etc/passwd", "blobs/aa/aa/" + "b" * 64, "blobs/../../x"):
        with pytest.raises(InvalidStorageKey):
            store.exists(key)


def test_enforces_size_limit_and_cleans_up(tmp_path):
    store = LocalBlobStore(tmp_path)
    with pytest.raises(UploadTooLarge):
        store.put_stream(io.BytesIO(b"x" * 100), max_bytes=10)
    assert list((tmp_path / "tmp").iterdir()) == []
    assert not (tmp_path / "blobs").exists()
