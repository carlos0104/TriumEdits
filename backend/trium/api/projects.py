"""Projects: create, save (as immutable revisions), reopen and list history."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Annotated, Any, Literal

from fastapi import APIRouter, HTTPException, Query, status
from pydantic import BaseModel, Field, ValidationError
from sqlalchemy import delete, func, insert, select
from sqlalchemy.orm import Session

from trium.api.deps import CurrentUser, Db
from trium.db.models import (
    Export,
    Job,
    MediaAsset,
    MediaStatus,
    OperationLog,
    Project,
    ProjectAsset,
    ProjectKind,
    ProjectRevision,
    User,
)
from trium.api.jobs import JobOut, job_out
from trium.api.media import AssetOut, asset_out, get_owned_asset
from trium.jobs import service
from trium.design_format import PRESETS, DesignDocument, new_design
from trium.project_format import SCHEMA_VERSION, AspectRatio, ProjectDocument, new_document
from trium.render.graph import QUALITIES, SUPPORTED_TRANSITIONS
from trium.render.settings import PRESETS as EXPORT_PRESETS, ExportSettings, preset_compatible, resolve

router = APIRouter(tags=["projects"])


class ProjectCreate(BaseModel):
    title: str = Field(min_length=1, max_length=255)
    kind: Literal["video", "design"] = "video"
    aspect_ratio: AspectRatio = "9:16"
    fps: float = Field(default=30, gt=0, le=120)
    # Designs: a preset name from /design-presets, or width and height in pixels.
    preset: str | None = Field(default=None, max_length=40)
    width: int | None = Field(default=None, ge=16, le=8000)
    height: int | None = Field(default=None, ge=16, le=8000)


class DesignPreset(BaseModel):
    id: str
    label: str
    width: int
    height: int


class ProjectPatch(BaseModel):
    title: str = Field(min_length=1, max_length=255)


class ProjectSummary(BaseModel):
    id: uuid.UUID
    title: str
    kind: str
    aspect_ratio: str
    duration_seconds: float
    revision: int
    created_at: datetime
    updated_at: datetime


class ProjectPage(BaseModel):
    items: list[ProjectSummary]
    total: int


class ProjectOut(ProjectSummary):
    document: dict[str, Any]


class SaveIn(BaseModel):
    base_revision: int = Field(ge=1, description="Revision the client edited; stale saves get 409.")
    document: dict[str, Any]
    message: str | None = Field(default=None, max_length=255)


class SaveOut(BaseModel):
    revision: int
    updated_at: datetime


class RevisionOut(BaseModel):
    number: int
    message: str | None
    created_at: datetime


def _owned_project(db: Session, user: User, project_id: uuid.UUID, *, lock: bool = False) -> Project:
    query = select(Project).where(
        Project.id == project_id, Project.owner_id == user.id, Project.deleted_at.is_(None)
    )
    if lock:
        query = query.with_for_update()
    project = db.scalar(query)
    if project is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Projeto não encontrado.")
    return project


def parse_document(kind: ProjectKind, document: dict) -> ProjectDocument | DesignDocument:
    """Validate a stored or submitted document against its project kind."""
    model = DesignDocument if kind == ProjectKind.DESIGN else ProjectDocument
    return model.model_validate(document)


def _summary(project: Project, revision: ProjectRevision) -> dict:
    doc = parse_document(project.kind, revision.document)
    is_design = isinstance(doc, DesignDocument)
    return dict(
        id=project.id,
        title=project.title,
        kind=project.kind.value,
        aspect_ratio=doc.aspect_label() if is_design else doc.canvas.aspect_ratio,
        duration_seconds=0.0 if is_design else doc.duration,
        revision=revision.number,
        created_at=project.created_at,
        updated_at=project.updated_at,
    )


def _log(db: Session, user: User, project: Project, operation: str, revision_id=None, **details) -> None:
    db.add(
        OperationLog(
            user_id=user.id, project_id=project.id, revision_id=revision_id, operation=operation, details=details
        )
    )


def _sync_assets(db: Session, project: Project, asset_ids: set[uuid.UUID]) -> None:
    db.execute(delete(ProjectAsset).where(ProjectAsset.project_id == project.id))
    if asset_ids:
        db.execute(insert(ProjectAsset), [{"project_id": project.id, "asset_id": a} for a in sorted(asset_ids)])


@router.get("/projects", response_model=ProjectPage)
def list_projects(
    user: CurrentUser,
    db: Db,
    q: Annotated[str | None, Query(max_length=200)] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 30,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> ProjectPage:
    query = (
        select(Project, ProjectRevision)
        .join(ProjectRevision, ProjectRevision.id == Project.current_revision_id)
        .where(Project.owner_id == user.id, Project.deleted_at.is_(None))
    )
    if q and q.strip():
        pattern = "%" + q.strip().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
        query = query.where(Project.title.ilike(pattern, escape="\\"))
    total = db.scalar(select(func.count()).select_from(query.subquery()))
    rows = db.execute(query.order_by(Project.updated_at.desc(), Project.id).limit(limit).offset(offset)).all()
    return ProjectPage(items=[ProjectSummary(**_summary(p, r)) for p, r in rows], total=total or 0)


@router.get("/design-presets", response_model=list[DesignPreset])
def design_presets(user: CurrentUser) -> list[DesignPreset]:
    return [DesignPreset(id=k, label=label, width=w, height=h) for k, (label, w, h) in PRESETS.items()]


@router.post("/projects", response_model=ProjectOut, status_code=201, summary="Create a video or design project")
def create_project(body: ProjectCreate, user: CurrentUser, db: Db) -> ProjectOut:
    if body.kind == "design":
        if body.preset not in PRESETS and not (body.width and body.height):
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Escolha um formato ou informe largura e altura.")
        document = new_design(body.preset, body.width, body.height).model_dump(mode="json")
        kind = ProjectKind.DESIGN
    else:
        document = new_document(body.aspect_ratio, body.fps).model_dump(mode="json")
        kind = ProjectKind.VIDEO
    project = Project(owner_id=user.id, kind=kind, title=body.title.strip())
    db.add(project)
    db.flush()
    revision = ProjectRevision(
        project_id=project.id,
        number=1,
        schema_version=SCHEMA_VERSION,
        document=document,
        created_by=user.id,
        message="Projeto criado",
    )
    db.add(revision)
    db.flush()
    project.current_revision_id = revision.id
    _log(db, user, project, "project.created", revision.id, kind=kind.value, canvas=document["canvas"])
    db.commit()
    return ProjectOut(**_summary(project, revision), document=document)


@router.get("/projects/{project_id}", response_model=ProjectOut, summary="Reopen a project")
def get_project(project_id: uuid.UUID, user: CurrentUser, db: Db) -> ProjectOut:
    project = _owned_project(db, user, project_id)
    revision = db.get(ProjectRevision, project.current_revision_id)
    return ProjectOut(**_summary(project, revision), document=revision.document)


@router.put("/projects/{project_id}/document", response_model=SaveOut, summary="Save a new revision")
def save_document(project_id: uuid.UUID, body: SaveIn, user: CurrentUser, db: Db) -> SaveOut:
    project = _owned_project(db, user, project_id, lock=True)  # serialises concurrent saves
    try:
        document = parse_document(project.kind, body.document)
    except ValidationError as exc:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            {"message": "Documento do projeto inválido.", "errors": exc.errors(include_url=False, include_input=False, include_context=False)},
        ) from None
    current = db.get(ProjectRevision, project.current_revision_id)
    if body.base_revision != current.number:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            {"message": "O projeto foi alterado em outro lugar. Recarregue antes de salvar.", "revision": current.number},
        )
    asset_ids = document.asset_ids()
    if asset_ids:
        found = set(
            db.scalars(
                select(MediaAsset.id).where(
                    MediaAsset.id.in_(asset_ids), MediaAsset.owner_id == user.id, MediaAsset.deleted_at.is_(None)
                )
            )
        )
        if missing := asset_ids - found:
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_CONTENT,
                {"message": "O projeto usa arquivos que não estão na sua biblioteca.", "assets": sorted(map(str, missing))},
            )
    revision = ProjectRevision(
        project_id=project.id,
        number=current.number + 1,
        schema_version=SCHEMA_VERSION,
        document=document.model_dump(mode="json"),
        created_by=user.id,
        message=body.message,
    )
    db.add(revision)
    db.flush()
    project.current_revision_id = revision.id
    project.updated_at = datetime.now(UTC)
    _sync_assets(db, project, asset_ids)
    _log(db, user, project, "project.saved", revision.id, number=revision.number)
    db.commit()
    return SaveOut(revision=revision.number, updated_at=project.updated_at)


@router.patch("/projects/{project_id}", response_model=ProjectSummary)
def rename_project(project_id: uuid.UUID, body: ProjectPatch, user: CurrentUser, db: Db) -> ProjectSummary:
    project = _owned_project(db, user, project_id)
    old = project.title
    project.title = body.title.strip()
    _log(db, user, project, "project.renamed", old=old, new=project.title)
    db.commit()
    return ProjectSummary(**_summary(project, db.get(ProjectRevision, project.current_revision_id)))


@router.delete("/projects/{project_id}", status_code=204, summary="Move a project to the trash")
def delete_project(project_id: uuid.UUID, user: CurrentUser, db: Db) -> None:
    project = _owned_project(db, user, project_id)
    # Soft delete keeps every revision; the media it used becomes deletable.
    project.deleted_at = datetime.now(UTC)
    _log(db, user, project, "project.deleted")
    db.commit()


@router.get("/projects/{project_id}/revisions", response_model=list[RevisionOut])
def list_revisions(project_id: uuid.UUID, user: CurrentUser, db: Db) -> list[RevisionOut]:
    project = _owned_project(db, user, project_id)
    rows = db.scalars(
        select(ProjectRevision).where(ProjectRevision.project_id == project.id).order_by(ProjectRevision.number.desc())
    )
    return [RevisionOut(number=r.number, message=r.message, created_at=r.created_at) for r in rows]


@router.get("/projects/{project_id}/revisions/{number}", response_model=dict[str, Any])
def get_revision(project_id: uuid.UUID, number: int, user: CurrentUser, db: Db) -> dict[str, Any]:
    project = _owned_project(db, user, project_id)
    revision = db.scalar(
        select(ProjectRevision).where(ProjectRevision.project_id == project.id, ProjectRevision.number == number)
    )
    if revision is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Versão não encontrada.")
    return revision.document


# --- exports -------------------------------------------------------------------


class ExportIn(ExportSettings):
    pass


class ExportPreview(BaseModel):
    format: str
    width: int
    height: int
    fps: float
    video_codec: str
    audio_codec: str | None
    summary: str
    duration_seconds: float
    estimated_bytes: int | None


class PresetOut(BaseModel):
    id: str
    label: str
    aspect_ratios: list[str]
    tip: str
    compatible: bool | None = None


class ExportOut(BaseModel):
    id: uuid.UUID
    revision: int
    quality: str
    preset: str | None = None
    format: str = "mp4"
    summary: str | None = None
    created_at: datetime
    job: JobOut | None
    asset: AssetOut | None


class QualityOut(BaseModel):
    id: str
    label: str


@router.get("/export-qualities", response_model=list[QualityOut])
def export_qualities(user: CurrentUser) -> list[QualityOut]:
    return [QualityOut(id=k, label=v["label"]) for k, v in QUALITIES.items()]


@router.get("/export-presets", response_model=list[PresetOut])
def export_presets(user: CurrentUser, aspect_ratio: str | None = None) -> list[PresetOut]:
    return [
        PresetOut(id=p.id, label=p.label, aspect_ratios=list(p.aspect_ratios), tip=p.tip,
                  compatible=preset_compatible(p, aspect_ratio) if aspect_ratio else None)
        for p in EXPORT_PRESETS.values()
    ]


def _video_document(db: Session, user: User, project_id: uuid.UUID) -> tuple[Project, ProjectRevision, ProjectDocument]:
    project = _owned_project(db, user, project_id)
    if project.kind != ProjectKind.VIDEO:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Artes são exportadas em PNG ou JPG pelo editor de design.")
    revision = db.get(ProjectRevision, project.current_revision_id)
    return project, revision, ProjectDocument.model_validate(revision.document)


def _resolve(document: ProjectDocument, body: ExportSettings):
    try:
        return resolve(body, canvas_width=document.canvas.width, canvas_height=document.canvas.height,
                       canvas_fps=document.canvas.fps, aspect_ratio=document.canvas.aspect_ratio)
    except ValueError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from None


@router.post("/projects/{project_id}/exports/preview", response_model=ExportPreview, summary="Show the exact output settings before exporting")
def preview_export(project_id: uuid.UUID, body: ExportIn, user: CurrentUser, db: Db) -> ExportPreview:
    _, _, document = _video_document(db, user, project_id)
    r = _resolve(document, body)
    return ExportPreview(
        format=r.format, width=r.width, height=r.height, fps=r.fps, video_codec=r.video_codec,
        audio_codec=r.audio_codec if r.audio else None, summary=r.describe(),
        duration_seconds=document.duration, estimated_bytes=r.estimated_bytes(document.duration),
    )


def _export_out(db: Session, user: User, export: Export) -> ExportOut:
    job = db.get(Job, export.job_id) if export.job_id else None
    asset = None
    if export.output_asset_id:
        try:
            asset = asset_out(get_owned_asset(db, user, export.output_asset_id))
        except HTTPException:
            asset = None  # removed from the library later
    revision = db.get(ProjectRevision, export.revision_id)
    settings = export.settings or {}
    return ExportOut(
        id=export.id,
        revision=revision.number,
        quality=settings.get("quality") or (EXPORT_PRESETS[settings["preset"]].quality if settings.get("preset") in EXPORT_PRESETS else "padrao"),
        preset=settings.get("preset"),
        format=settings.get("format", "mp4"),
        summary=settings.get("summary"),
        created_at=export.created_at,
        job=job_out(job) if job else None,
        asset=asset,
    )


@router.post("/projects/{project_id}/exports", response_model=ExportOut, status_code=201, summary="Export the saved version to MP4")
def create_export(project_id: uuid.UUID, body: ExportIn, user: CurrentUser, db: Db) -> ExportOut:
    project, revision, document = _video_document(db, user, project_id)
    resolved = _resolve(document, body)
    if document.duration <= 0:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "O projeto está vazio: adicione mídia ou texto à linha do tempo.")
    for track in document.tracks:
        for transition in track.transitions:
            if transition.kind not in SUPPORTED_TRANSITIONS:
                raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, f"A transição “{transition.kind}” ainda não é suportada na exportação.")
    ids = document.asset_ids()
    if ids:
        assets = db.scalars(
            select(MediaAsset).where(MediaAsset.id.in_(ids), MediaAsset.owner_id == user.id, MediaAsset.deleted_at.is_(None))
        ).all()
        if len(assets) != len(ids):
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "O projeto usa arquivos que não estão mais na biblioteca.")
        if pending := [a.title for a in assets if a.status != MediaStatus.READY]:
            raise HTTPException(status.HTTP_409_CONFLICT, {"message": "Alguns arquivos ainda não estão prontos.", "assets": pending})
    settings = body.model_dump(exclude_none=True) | {"summary": resolved.describe()}
    export = Export(project_id=project.id, revision_id=revision.id, preset=body.preset or body.format, settings=settings)
    db.add(export)
    db.flush()
    job = Job(owner_id=user.id, project_id=project.id, kind="render.export", payload={"export_id": str(export.id)})
    db.add(job)
    db.flush()
    export.job_id = job.id
    _log(db, user, project, "project.exported", revision.id, quality=body.quality, preset=body.preset, format=body.format)
    db.commit()
    try:
        service.enqueue(db, job)
    except Exception:
        db.rollback()
        service.mark_failed(db, job.id, "Fila de processamento indisponível. Tente de novo em instantes.")
    db.expire_all()
    return _export_out(db, user, db.get(Export, export.id))


@router.get("/projects/{project_id}/exports", response_model=list[ExportOut])
def list_exports(project_id: uuid.UUID, user: CurrentUser, db: Db) -> list[ExportOut]:
    project = _owned_project(db, user, project_id)
    rows = db.scalars(select(Export).where(Export.project_id == project.id).order_by(Export.created_at.desc()).limit(20))
    return [_export_out(db, user, e) for e in rows]
