from trium.storage.base import BlobStore, StoredBlob, InvalidStorageKey
from trium.storage.local import LocalBlobStore

__all__ = ["BlobStore", "StoredBlob", "InvalidStorageKey", "LocalBlobStore", "get_blob_store"]


def get_blob_store() -> BlobStore:
    from trium.settings import get_settings

    return LocalBlobStore(get_settings().storage_root)
