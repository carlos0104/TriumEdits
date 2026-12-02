"""Import files into the media library with de-duplication."""

from __future__ import annotations

import mimetypes
import uuid
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from trium.db.models import Blob, Job, MediaAsset, MediaKind, MediaSource, MediaStatus
from trium.storage.base import BlobStore

_KIND_BY_MIME_PREFIX = {
    "video": MediaKind.VIDEO,
    "image": MediaKind.IMAGE,
    "audio": MediaKind.AUDIO,
    "font": MediaKind.FONT,
}


def guess_kind(filename: str) -> tuple[MediaKind, str]:
    mime, _ = mimetypes.guess_type(filename)
    mime = mime or "application/octet-stream"
    return _KIND_BY_MIME_PREFIX.get(mime.split("/", 1)[0], MediaKind.OTHER), mime


def import_file(
    session: Session,
    store: BlobStore,
    *,
    owner_id: uuid.UUID,
    path: str | Path,
    original_filename: str,
    source: MediaSource = MediaSource.UPLOAD,
    folder_id: uuid.UUID | None = None,
    max_bytes: int | None = None,
) -> tuple[MediaAsset, Job | None]:
    """Store the file and create its asset plus a probe job.

    Returns the existing live asset (and no job) when the same user already has
    these exact bytes in the library. The caller commits and then enqueues the
    returned job with ``trium.jobs.service.enqueue``.
    """
    stored = store.put_file(path, max_bytes=max_bytes)
    kind, mime = guess_kind(original_filename)

    session.execute(
        insert(Blob)
        .values(sha256=stored.sha256, size_bytes=stored.size_bytes, mime_type=mime, storage_key=stored.key)
        .on_conflict_do_nothing(index_elements=[Blob.sha256])
    )

    existing = session.scalar(
        select(MediaAsset).where(
            MediaAsset.owner_id == owner_id,
            MediaAsset.blob_sha256 == stored.sha256,
            MediaAsset.deleted_at.is_(None),
        )
    )
    if existing is not None:
        return existing, None

    asset = MediaAsset(
        owner_id=owner_id,
        folder_id=folder_id,
        blob_sha256=stored.sha256,
        kind=kind,
        source=source,
        status=MediaStatus.PROCESSING,
        title=Path(original_filename).stem[:255] or "Sem título",
        original_filename=original_filename[:255],
    )
    session.add(asset)
    session.flush()
    job = Job(owner_id=owner_id, kind="media.probe", payload={"asset_id": str(asset.id)})
    session.add(job)
    session.flush()
    return asset, job
