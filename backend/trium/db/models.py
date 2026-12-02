"""Database schema of the platform. See docs/DATABASE.md for the rationale."""

from __future__ import annotations

import enum
import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Column,
    DateTime,
    Enum,
    Float,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Table,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from trium.db.base import Base, Timestamps, UUIDPrimaryKey


def _enum(cls: type[enum.Enum], name: str) -> Enum:
    # Store the lowercase value, not the Python member name.
    return Enum(cls, name=name, values_callable=lambda e: [m.value for m in e])


class UserRole(str, enum.Enum):
    ADMIN = "admin"
    MEMBER = "member"


class MediaKind(str, enum.Enum):
    VIDEO = "video"
    IMAGE = "image"
    AUDIO = "audio"
    FONT = "font"
    OTHER = "other"


class MediaSource(str, enum.Enum):
    UPLOAD = "upload"
    GENERATED = "generated"
    STOCK = "stock"
    NARRATION = "narration"
    EXPORT = "export"


class MediaStatus(str, enum.Enum):
    PROCESSING = "processing"
    READY = "ready"
    FAILED = "failed"


class ProjectKind(str, enum.Enum):
    VIDEO = "video"
    DESIGN = "design"


class JobStatus(str, enum.Enum):
    QUEUED = "queued"
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    CANCELLED = "cancelled"

    @property
    def is_terminal(self) -> bool:
        return self in {JobStatus.SUCCEEDED, JobStatus.FAILED, JobStatus.CANCELLED}


class User(UUIDPrimaryKey, Timestamps, Base):
    __tablename__ = "users"

    email: Mapped[str] = mapped_column(String(320), nullable=False)
    display_name: Mapped[str] = mapped_column(String(120), nullable=False)
    # Filled by the authentication phase; never stores a plain password.
    password_hash: Mapped[str | None] = mapped_column(String(255))
    role: Mapped[UserRole] = mapped_column(
        _enum(UserRole, "user_role"), nullable=False, default=UserRole.MEMBER
    )
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    __table_args__ = (
        # Case-insensitive uniqueness for e-mail addresses.
        Index("uq_users_email_lower", func.lower(text("email")), unique=True),
    )


class UserSession(UUIDPrimaryKey, Base):
    """Login session. Only the SHA-256 of the cookie token is stored."""

    __tablename__ = "user_sessions"

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    token_hash: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    last_seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    user_agent: Mapped[str | None] = mapped_column(String(255))

    user: Mapped["User"] = relationship()


class Blob(Base):
    """Bytes stored once, addressed by SHA-256. Never modified after write."""

    __tablename__ = "blobs"

    sha256: Mapped[str] = mapped_column(String(64), primary_key=True)
    size_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False)
    mime_type: Mapped[str] = mapped_column(String(255), nullable=False)
    storage_key: Mapped[str] = mapped_column(String(512), nullable=False, unique=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    __table_args__ = (
        CheckConstraint("char_length(sha256) = 64", name="sha256_length"),
        CheckConstraint("size_bytes >= 0", name="size_non_negative"),
    )


class MediaFolder(UUIDPrimaryKey, Timestamps, Base):
    __tablename__ = "media_folders"

    owner_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    parent_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("media_folders.id", ondelete="CASCADE")
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False)

    __table_args__ = (
        # NULLS NOT DISTINCT: two root folders with the same name also collide.
        UniqueConstraint(
            "owner_id", "parent_id", "name", postgresql_nulls_not_distinct=True
        ),
    )


media_asset_tags = Table(
    "media_asset_tags",
    Base.metadata,
    Column(
        "asset_id",
        UUID(as_uuid=True),
        ForeignKey("media_assets.id", ondelete="CASCADE"),
        primary_key=True,
    ),
    Column(
        "tag_id",
        UUID(as_uuid=True),
        ForeignKey("tags.id", ondelete="CASCADE"),
        primary_key=True,
    ),
)


class Tag(UUIDPrimaryKey, Base):
    __tablename__ = "tags"

    owner_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    name: Mapped[str] = mapped_column(String(64), nullable=False)

    __table_args__ = (UniqueConstraint("owner_id", "name"),)


class MediaAsset(UUIDPrimaryKey, Timestamps, Base):
    """A user's view of a blob: name, folder, tags and probed metadata."""

    __tablename__ = "media_assets"

    owner_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    folder_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("media_folders.id", ondelete="SET NULL")
    )
    blob_sha256: Mapped[str] = mapped_column(
        ForeignKey("blobs.sha256", ondelete="RESTRICT"), nullable=False
    )
    # Small JPEG preview generated by the probe job (videos and images).
    thumbnail_sha256: Mapped[str | None] = mapped_column(
        ForeignKey("blobs.sha256", ondelete="SET NULL")
    )
    kind: Mapped[MediaKind] = mapped_column(_enum(MediaKind, "media_kind"), nullable=False)
    source: Mapped[MediaSource] = mapped_column(
        _enum(MediaSource, "media_source"), nullable=False
    )
    status: Mapped[MediaStatus] = mapped_column(
        _enum(MediaStatus, "media_status"), nullable=False, default=MediaStatus.PROCESSING
    )
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    original_filename: Mapped[str | None] = mapped_column(String(255))
    duration_seconds: Mapped[Decimal | None] = mapped_column(Numeric(12, 3))
    width: Mapped[int | None] = mapped_column(Integer)
    height: Mapped[int | None] = mapped_column(Integer)
    fps: Mapped[float | None] = mapped_column(Float)
    has_audio: Mapped[bool | None] = mapped_column(Boolean)
    probe: Mapped[dict | None] = mapped_column(JSONB)
    # Silences, scene cuts and loudness (trium.media.analysis); filled on demand.
    analysis: Mapped[dict | None] = mapped_column(JSONB)
    # Word-level transcript {language, words: [{start, end, text}]}; filled on demand.
    transcript: Mapped[dict | None] = mapped_column(JSONB)
    error_message: Mapped[str | None] = mapped_column(Text)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    blob: Mapped[Blob] = relationship(foreign_keys=[blob_sha256])
    tags: Mapped[list[Tag]] = relationship(secondary=media_asset_tags)

    __table_args__ = (
        # One live asset per file per user: re-uploading the same bytes reuses it.
        Index(
            "uq_media_assets_owner_blob_live",
            "owner_id",
            "blob_sha256",
            unique=True,
            postgresql_where=text("deleted_at IS NULL"),
        ),
        Index("ix_media_assets_owner_kind", "owner_id", "kind"),
        Index("ix_media_assets_folder_id", "folder_id"),
        CheckConstraint("width IS NULL OR width > 0", name="width_positive"),
        CheckConstraint("height IS NULL OR height > 0", name="height_positive"),
    )


class Project(UUIDPrimaryKey, Timestamps, Base):
    __tablename__ = "projects"

    owner_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    kind: Mapped[ProjectKind] = mapped_column(
        _enum(ProjectKind, "project_kind"), nullable=False
    )
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    current_revision_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey(
            "project_revisions.id",
            ondelete="SET NULL",
            use_alter=True,
            name="fk_projects_current_revision_id_project_revisions",
        )
    )
    thumbnail_asset_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("media_assets.id", ondelete="SET NULL")
    )
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    __table_args__ = (Index("ix_projects_owner_updated", "owner_id", "updated_at"),)


class ProjectRevision(UUIDPrimaryKey, Base):
    """Immutable snapshot of a project document (trium.project_format)."""

    __tablename__ = "project_revisions"

    project_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("projects.id", ondelete="CASCADE"), nullable=False
    )
    number: Mapped[int] = mapped_column(Integer, nullable=False)
    schema_version: Mapped[int] = mapped_column(Integer, nullable=False)
    document: Mapped[dict] = mapped_column(JSONB, nullable=False)
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
    message: Mapped[str | None] = mapped_column(String(255))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    __table_args__ = (
        UniqueConstraint("project_id", "number"),
        CheckConstraint("number >= 1", name="number_positive"),
    )


class ProjectAsset(Base):
    """Which media a project uses, so the library can show usage and block unsafe deletes."""

    __tablename__ = "project_assets"

    project_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("projects.id", ondelete="CASCADE"), primary_key=True
    )
    asset_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("media_assets.id", ondelete="RESTRICT"), primary_key=True
    )

    __table_args__ = (Index("ix_project_assets_asset_id", "asset_id"),)


class Template(UUIDPrimaryKey, Timestamps, Base):
    __tablename__ = "templates"

    # NULL owner = template shipped with the platform.
    owner_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE")
    )
    kind: Mapped[ProjectKind] = mapped_column(
        _enum(ProjectKind, "project_kind"), nullable=False
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    schema_version: Mapped[int] = mapped_column(Integer, nullable=False)
    document: Mapped[dict] = mapped_column(JSONB, nullable=False)
    thumbnail_asset_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("media_assets.id", ondelete="SET NULL")
    )


class Job(UUIDPrimaryKey, Timestamps, Base):
    """A unit of background work (render, transcription, TTS, probe…)."""

    __tablename__ = "jobs"

    owner_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    project_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("projects.id", ondelete="SET NULL")
    )
    kind: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[JobStatus] = mapped_column(
        _enum(JobStatus, "job_status"), nullable=False, default=JobStatus.QUEUED
    )
    progress: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    stage: Mapped[str | None] = mapped_column(String(64))
    payload: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    result: Mapped[dict | None] = mapped_column(JSONB)
    error_message: Mapped[str | None] = mapped_column(Text)
    celery_task_id: Mapped[str | None] = mapped_column(String(155))
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    __table_args__ = (
        CheckConstraint("progress >= 0 AND progress <= 1", name="progress_range"),
        Index("ix_jobs_owner_status", "owner_id", "status"),
        Index("ix_jobs_project_id", "project_id"),
    )


class Export(UUIDPrimaryKey, Timestamps, Base):
    __tablename__ = "exports"

    project_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("projects.id", ondelete="CASCADE"), nullable=False
    )
    revision_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("project_revisions.id", ondelete="RESTRICT"), nullable=False
    )
    job_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("jobs.id", ondelete="SET NULL")
    )
    preset: Mapped[str] = mapped_column(String(64), nullable=False)
    settings: Mapped[dict] = mapped_column(JSONB, nullable=False)
    output_asset_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("media_assets.id", ondelete="SET NULL")
    )

    __table_args__ = (Index("ix_exports_project_id", "project_id"),)


class OperationLog(UUIDPrimaryKey, Base):
    """Operation history shown to the user (who did what to which project)."""

    __tablename__ = "operation_log"

    user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
    project_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("projects.id", ondelete="CASCADE")
    )
    revision_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("project_revisions.id", ondelete="SET NULL")
    )
    operation: Mapped[str] = mapped_column(String(64), nullable=False)
    details: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    __table_args__ = (Index("ix_operation_log_project_created", "project_id", "created_at"),)


class VoiceGeneration(UUIDPrimaryKey, Base):
    """History of the voice studio: what was narrated, with which provider."""

    __tablename__ = "voice_generations"

    owner_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    provider: Mapped[str] = mapped_column(String(64), nullable=False)
    voice: Mapped[str] = mapped_column(String(255), nullable=False)
    text: Mapped[str] = mapped_column(Text, nullable=False)
    settings: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    job_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("jobs.id", ondelete="SET NULL")
    )
    output_asset_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("media_assets.id", ondelete="SET NULL")
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    __table_args__ = (Index("ix_voice_generations_owner_created", "owner_id", "created_at"),)


class ProviderUsage(UUIDPrimaryKey, Base):
    """Consumption per provider (characters, seconds, images) for quotas and cost."""

    __tablename__ = "provider_usage"

    owner_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    provider: Mapped[str] = mapped_column(String(64), nullable=False)
    capability: Mapped[str] = mapped_column(String(32), nullable=False)
    units: Mapped[Decimal] = mapped_column(Numeric(14, 3), nullable=False)
    unit: Mapped[str] = mapped_column(String(32), nullable=False)
    job_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("jobs.id", ondelete="SET NULL")
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    __table_args__ = (
        CheckConstraint("units >= 0", name="units_non_negative"),
        Index("ix_provider_usage_owner_provider_created", "owner_id", "provider", "created_at"),
    )
