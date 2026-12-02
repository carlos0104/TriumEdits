"""Media library: upload, organise, preview and safely delete files."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, File, Form, HTTPException, Query, Request, UploadFile, status
from fastapi.responses import FileResponse
from loguru import logger
from pydantic import BaseModel, Field
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from trium.api.deps import CurrentUser, Db
from trium.db.models import (
    Blob,
    Job,
    MediaAsset,
    MediaFolder,
    MediaKind,
    MediaStatus,
    Project,
    ProjectAsset,
    Tag,
    User,
    media_asset_tags,
)
from trium.jobs import service
from trium.media.library import import_stream
from trium.settings import get_settings
from trium.storage import get_blob_store
from trium.storage.local import UploadTooLarge

router = APIRouter(tags=["media"])

# Only these types are rendered inline by the browser. Anything else (HTML, SVG,
# scripts…) is served as a download so an uploaded file can never run on our origin.
_INLINE_PREFIXES = ("video/", "audio/", "image/")
_NEVER_INLINE = {"image/svg+xml"}
_IMMUTABLE_CACHE = "private, max-age=31536000, immutable"


class AssetOut(BaseModel):
    id: uuid.UUID
    title: str
    kind: str
    source: str
    status: str
    original_filename: str | None
    mime_type: str
    size_bytes: int
    duration_seconds: float | None
    width: int | None
    height: int | None
    fps: float | None
    has_audio: bool | None
    folder_id: uuid.UUID | None
    tags: list[str]
    error_message: str | None
    content_url: str
    thumbnail_url: str | None
    created_at: datetime
    updated_at: datetime


class AssetPage(BaseModel):
    items: list[AssetOut]
    total: int


class UploadOut(BaseModel):
    asset: AssetOut
    job_id: uuid.UUID | None
    duplicate: bool


class AssetPatch(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=255)
    folder_id: uuid.UUID | None = None
    tags: list[Annotated[str, Field(min_length=1, max_length=64)]] | None = Field(default=None, max_length=50)


class FolderIn(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    parent_id: uuid.UUID | None = None


class FolderPatch(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=255)
    parent_id: uuid.UUID | None = None


class FolderOut(BaseModel):
    id: uuid.UUID
    name: str
    parent_id: uuid.UUID | None
    asset_count: int


class TagOut(BaseModel):
    name: str
    asset_count: int


def asset_out(asset: MediaAsset) -> AssetOut:
    base = f"/api/v2/media/{asset.id}"
    return AssetOut(
        id=asset.id,
        title=asset.title,
        kind=asset.kind.value,
        source=asset.source.value,
        status=asset.status.value,
        original_filename=asset.original_filename,
        mime_type=asset.blob.mime_type,
        size_bytes=asset.blob.size_bytes,
        duration_seconds=float(asset.duration_seconds) if asset.duration_seconds is not None else None,
        width=asset.width,
        height=asset.height,
        fps=asset.fps,
        has_audio=asset.has_audio,
        folder_id=asset.folder_id,
        tags=sorted(t.name for t in asset.tags),
        error_message="Arquivo de mídia inválido ou não suportado." if asset.status == MediaStatus.FAILED else None,
        content_url=f"{base}/content",
        thumbnail_url=f"{base}/thumbnail" if asset.thumbnail_sha256 else None,
        created_at=asset.created_at,
        updated_at=asset.updated_at,
    )


def _live_assets(user: User):
    return (
        select(MediaAsset)
        .where(MediaAsset.owner_id == user.id, MediaAsset.deleted_at.is_(None))
        .options(selectinload(MediaAsset.blob), selectinload(MediaAsset.tags))
    )


def get_owned_asset(db: Session, user: User, asset_id: uuid.UUID) -> MediaAsset:
    asset = db.scalar(_live_assets(user).where(MediaAsset.id == asset_id))
    if asset is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Arquivo não encontrado.")
    return asset


def _owned_folder(db: Session, user: User, folder_id: uuid.UUID) -> MediaFolder:
    folder = db.get(MediaFolder, folder_id)
    if folder is None or folder.owner_id != user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Pasta não encontrada.")
    return folder


def _enqueue_or_fail(db: Session, job: Job, asset: MediaAsset) -> None:
    """Queue the job; if the queue is down, record it so the user can retry."""
    try:
        service.enqueue(db, job)
    except Exception as exc:  # broker unreachable, etc.
        logger.error(f"could not enqueue job {job.id}: {type(exc).__name__}")
        db.rollback()
        service.mark_failed(db, job.id, "Fila de processamento indisponível. Tente reprocessar.")
        asset.status = MediaStatus.FAILED
        db.commit()


@router.post("/media", response_model=UploadOut, status_code=201, summary="Upload a file to the library")
def upload_media(
    request: Request,
    user: CurrentUser,
    db: Db,
    file: Annotated[UploadFile, File()],
    folder_id: Annotated[uuid.UUID | None, Form()] = None,
) -> UploadOut:
    limit = get_settings().max_upload_bytes
    declared = request.headers.get("content-length")
    if declared and declared.isdigit() and int(declared) > limit + 1024 * 1024:
        raise HTTPException(status.HTTP_413_CONTENT_TOO_LARGE, "Arquivo maior que o limite permitido.")
    if folder_id is not None:
        _owned_folder(db, user, folder_id)
    try:
        asset, job = import_stream(
            db,
            get_blob_store(),
            owner_id=user.id,
            stream=file.file,
            original_filename=file.filename or "arquivo",
            folder_id=folder_id,
            max_bytes=limit,
        )
        db.commit()
    except UploadTooLarge:
        db.rollback()
        raise HTTPException(status.HTTP_413_CONTENT_TOO_LARGE, "Arquivo maior que o limite permitido.") from None
    except IntegrityError:
        # Two simultaneous uploads of the same file: the other request won.
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "Este arquivo já está sendo enviado.") from None
    if job is not None:
        _enqueue_or_fail(db, job, asset)
    db.expire_all()  # the worker may already have updated the row
    asset = get_owned_asset(db, user, asset.id)
    return UploadOut(asset=asset_out(asset), job_id=job.id if job else None, duplicate=job is None)


@router.get("/media", response_model=AssetPage, summary="List and search the library")
def list_media(
    user: CurrentUser,
    db: Db,
    kind: MediaKind | None = None,
    folder_id: uuid.UUID | None = None,
    root: Annotated[bool, Query(description="Only files outside any folder")] = False,
    tag: str | None = None,
    q: Annotated[str | None, Query(max_length=200)] = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> AssetPage:
    query = _live_assets(user)
    if kind is not None:
        query = query.where(MediaAsset.kind == kind)
    if folder_id is not None:
        query = query.where(MediaAsset.folder_id == folder_id)
    elif root:
        query = query.where(MediaAsset.folder_id.is_(None))
    if tag:
        query = query.where(
            MediaAsset.id.in_(
                select(media_asset_tags.c.asset_id)
                .join(Tag, Tag.id == media_asset_tags.c.tag_id)
                .where(Tag.owner_id == user.id, Tag.name == tag.strip().lower())
            )
        )
    if q and q.strip():
        pattern = "%" + q.strip().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
        query = query.where(
            or_(MediaAsset.title.ilike(pattern, escape="\\"), MediaAsset.original_filename.ilike(pattern, escape="\\"))
        )
    total = db.scalar(select(func.count()).select_from(query.order_by(None).subquery()))
    rows = db.scalars(query.order_by(MediaAsset.created_at.desc(), MediaAsset.id).limit(limit).offset(offset))
    return AssetPage(items=[asset_out(a) for a in rows], total=total or 0)


@router.get("/media/{asset_id}", response_model=AssetOut)
def get_media(asset_id: uuid.UUID, user: CurrentUser, db: Db) -> AssetOut:
    return asset_out(get_owned_asset(db, user, asset_id))


def _set_tags(db: Session, user: User, asset: MediaAsset, names: list[str]) -> None:
    wanted = sorted({n.strip().lower() for n in names if n.strip()})
    existing = {t.name: t for t in db.scalars(select(Tag).where(Tag.owner_id == user.id, Tag.name.in_(wanted)))}
    for name in wanted:
        if name not in existing:
            existing[name] = Tag(owner_id=user.id, name=name)
            db.add(existing[name])
    asset.tags = [existing[n] for n in wanted]


@router.patch("/media/{asset_id}", response_model=AssetOut, summary="Rename, move or tag a file")
def update_media(asset_id: uuid.UUID, body: AssetPatch, user: CurrentUser, db: Db) -> AssetOut:
    asset = get_owned_asset(db, user, asset_id)
    if body.title is not None:
        asset.title = body.title.strip() or asset.title
    if "folder_id" in body.model_fields_set:
        if body.folder_id is not None:
            _owned_folder(db, user, body.folder_id)
        asset.folder_id = body.folder_id
    if body.tags is not None:
        _set_tags(db, user, asset, body.tags)
    db.commit()
    return asset_out(get_owned_asset(db, user, asset_id))


@router.post("/media/{asset_id}/reprocess", response_model=UploadOut, summary="Probe a failed file again")
def reprocess_media(asset_id: uuid.UUID, user: CurrentUser, db: Db) -> UploadOut:
    asset = get_owned_asset(db, user, asset_id)
    if asset.status != MediaStatus.FAILED:
        raise HTTPException(status.HTTP_409_CONFLICT, "Só é possível reprocessar arquivos com falha.")
    asset.status = MediaStatus.PROCESSING
    job = Job(owner_id=user.id, kind="media.probe", payload={"asset_id": str(asset.id)})
    db.add(job)
    db.commit()
    _enqueue_or_fail(db, job, asset)
    db.expire_all()
    return UploadOut(asset=asset_out(get_owned_asset(db, user, asset_id)), job_id=job.id, duplicate=False)


@router.delete("/media/{asset_id}", status_code=204, summary="Remove a file that no project uses")
def delete_media(asset_id: uuid.UUID, user: CurrentUser, db: Db) -> None:
    asset = get_owned_asset(db, user, asset_id)
    using = db.scalars(
        select(Project.title)
        .join(ProjectAsset, ProjectAsset.project_id == Project.id)
        .where(ProjectAsset.asset_id == asset.id, Project.deleted_at.is_(None))
        .order_by(Project.title)
    ).all()
    if using:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            {"message": "Este arquivo está em uso e não pode ser removido.", "projects": using},
        )
    # Soft delete: the bytes stay in the store, so nothing is lost by mistake.
    asset.deleted_at = datetime.now(UTC)
    db.commit()


def _file_response(path, mime: str, filename: str | None, *, download: bool = False) -> FileResponse:
    safe_type = mime.startswith(_INLINE_PREFIXES) and mime not in _NEVER_INLINE
    inline = safe_type and not download
    response = FileResponse(
        path,
        media_type=mime if safe_type else "application/octet-stream",
        filename=filename,
        content_disposition_type="inline" if inline else "attachment",
    )
    response.headers["x-content-type-options"] = "nosniff"
    response.headers["content-security-policy"] = "sandbox; default-src 'none'"
    response.headers["cache-control"] = _IMMUTABLE_CACHE
    return response


@router.get("/media/{asset_id}/content", summary="Original file (supports Range for video seeking)")
def media_content(asset_id: uuid.UUID, user: CurrentUser, db: Db, download: bool = False) -> FileResponse:
    asset = get_owned_asset(db, user, asset_id)
    try:
        path = get_blob_store().local_path(asset.blob.storage_key)
    except FileNotFoundError:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Arquivo indisponível no armazenamento.") from None
    return _file_response(path, asset.blob.mime_type, asset.original_filename, download=download)


@router.get("/media/{asset_id}/thumbnail", summary="JPEG preview")
def media_thumbnail(asset_id: uuid.UUID, user: CurrentUser, db: Db) -> FileResponse:
    asset = get_owned_asset(db, user, asset_id)
    if asset.thumbnail_sha256 is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Sem miniatura.")
    thumb = db.get(Blob, asset.thumbnail_sha256)
    try:
        path = get_blob_store().local_path(thumb.storage_key)
    except FileNotFoundError:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Sem miniatura.") from None
    return _file_response(path, "image/jpeg", None)


# --- folders -----------------------------------------------------------------


def _folders_out(db: Session, user: User) -> list[FolderOut]:
    counts = dict(
        db.execute(
            select(MediaAsset.folder_id, func.count())
            .where(MediaAsset.owner_id == user.id, MediaAsset.deleted_at.is_(None), MediaAsset.folder_id.is_not(None))
            .group_by(MediaAsset.folder_id)
        ).all()
    )
    folders = db.scalars(select(MediaFolder).where(MediaFolder.owner_id == user.id).order_by(MediaFolder.name))
    return [FolderOut(id=f.id, name=f.name, parent_id=f.parent_id, asset_count=counts.get(f.id, 0)) for f in folders]


@router.get("/media-folders", response_model=list[FolderOut])
def list_folders(user: CurrentUser, db: Db) -> list[FolderOut]:
    return _folders_out(db, user)


def _commit_folder(db: Session) -> None:
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "Já existe uma pasta com esse nome aqui.") from None


@router.post("/media-folders", response_model=FolderOut, status_code=201)
def create_folder(body: FolderIn, user: CurrentUser, db: Db) -> FolderOut:
    if body.parent_id is not None:
        _owned_folder(db, user, body.parent_id)
    folder = MediaFolder(owner_id=user.id, parent_id=body.parent_id, name=body.name.strip())
    db.add(folder)
    _commit_folder(db)
    return FolderOut(id=folder.id, name=folder.name, parent_id=folder.parent_id, asset_count=0)


@router.patch("/media-folders/{folder_id}", response_model=FolderOut)
def update_folder(folder_id: uuid.UUID, body: FolderPatch, user: CurrentUser, db: Db) -> FolderOut:
    folder = _owned_folder(db, user, folder_id)
    if body.name is not None:
        folder.name = body.name.strip()
    if "parent_id" in body.model_fields_set:
        parent_id = body.parent_id
        # Walk up from the new parent: reaching this folder would create a cycle.
        cursor = parent_id
        while cursor is not None:
            if cursor == folder.id:
                raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Uma pasta não pode ficar dentro dela mesma.")
            cursor = _owned_folder(db, user, cursor).parent_id
        folder.parent_id = parent_id
    _commit_folder(db)
    return next(f for f in _folders_out(db, user) if f.id == folder.id)


@router.delete("/media-folders/{folder_id}", status_code=204, summary="Delete an empty-of-subfolders folder")
def delete_folder(folder_id: uuid.UUID, user: CurrentUser, db: Db) -> None:
    folder = _owned_folder(db, user, folder_id)
    if db.scalar(select(func.count()).where(MediaFolder.parent_id == folder.id)):
        raise HTTPException(status.HTTP_409_CONFLICT, "Remova ou mova as subpastas antes.")
    # Files inside go back to the library root (FK ON DELETE SET NULL); none are deleted.
    db.delete(folder)
    db.commit()


@router.get("/media-tags", response_model=list[TagOut])
def list_tags(user: CurrentUser, db: Db) -> list[TagOut]:
    rows = db.execute(
        select(Tag.name, func.count(MediaAsset.id))
        .outerjoin(media_asset_tags, media_asset_tags.c.tag_id == Tag.id)
        .outerjoin(MediaAsset, (MediaAsset.id == media_asset_tags.c.asset_id) & MediaAsset.deleted_at.is_(None))
        .where(Tag.owner_id == user.id)
        .group_by(Tag.name)
        .order_by(Tag.name)
    ).all()
    return [TagOut(name=name, asset_count=count) for name, count in rows]
