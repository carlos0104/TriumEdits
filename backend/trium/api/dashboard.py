"""Dashboard: one request with what the home screen shows. All numbers are real counts."""

from __future__ import annotations

from fastapi import APIRouter
from pydantic import BaseModel
from sqlalchemy import func, select

from trium.api.deps import CurrentUser, Db
from trium.api.jobs import JobOut, job_out
from trium.api.media import AssetOut, asset_out, _live_assets
from trium.api.projects import ProjectSummary, list_projects
from trium.db.models import Blob, Job, JobStatus, MediaAsset, Project

router = APIRouter(tags=["dashboard"])


class Totals(BaseModel):
    projects: int
    media: int
    storage_bytes: int


class DashboardOut(BaseModel):
    totals: Totals
    recent_projects: list[ProjectSummary]
    recent_media: list[AssetOut]
    active_jobs: list[JobOut]


@router.get("/dashboard", response_model=DashboardOut)
def dashboard(user: CurrentUser, db: Db) -> DashboardOut:
    projects = db.scalar(
        select(func.count()).where(Project.owner_id == user.id, Project.deleted_at.is_(None))
    )
    media = db.scalar(
        select(func.count()).where(MediaAsset.owner_id == user.id, MediaAsset.deleted_at.is_(None))
    )
    # Each distinct file counts once, as it is stored once.
    live_blobs = (
        select(MediaAsset.blob_sha256)
        .where(MediaAsset.owner_id == user.id, MediaAsset.deleted_at.is_(None))
        .distinct()
        .subquery()
    )
    storage = db.scalar(
        select(func.coalesce(func.sum(Blob.size_bytes), 0)).where(Blob.sha256.in_(select(live_blobs)))
    )
    recent_media = db.scalars(_live_assets(user).order_by(MediaAsset.created_at.desc()).limit(8))
    active = db.scalars(
        select(Job)
        .where(Job.owner_id == user.id, Job.status.in_([JobStatus.QUEUED, JobStatus.RUNNING]))
        .order_by(Job.created_at.desc())
        .limit(10)
    )
    return DashboardOut(
        totals=Totals(projects=projects or 0, media=media or 0, storage_bytes=int(storage or 0)),
        recent_projects=list_projects(user=user, db=db, q=None, limit=6, offset=0).items,
        recent_media=[asset_out(a) for a in recent_media],
        active_jobs=[job_out(j) for j in active],
    )
