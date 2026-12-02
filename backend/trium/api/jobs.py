"""Background jobs the user started (read-only; workers move them forward)."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Annotated, Any

from fastapi import APIRouter, HTTPException, Query, status
from pydantic import BaseModel
from sqlalchemy import select

from trium.api.deps import CurrentUser, Db
from trium.db.models import Job, JobStatus

router = APIRouter(tags=["jobs"])


class JobOut(BaseModel):
    id: uuid.UUID
    kind: str
    status: str
    progress: float
    stage: str | None
    error_message: str | None
    result: dict[str, Any] | None
    project_id: uuid.UUID | None
    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None


def job_out(job: Job) -> JobOut:
    return JobOut(
        id=job.id,
        kind=job.kind,
        status=job.status.value,
        progress=job.progress,
        stage=job.stage,
        error_message=job.error_message,
        result=job.result,
        project_id=job.project_id,
        created_at=job.created_at,
        started_at=job.started_at,
        finished_at=job.finished_at,
    )


@router.get("/jobs", response_model=list[JobOut])
def list_jobs(
    user: CurrentUser,
    db: Db,
    active: Annotated[bool, Query(description="Only queued or running jobs")] = False,
    limit: Annotated[int, Query(ge=1, le=100)] = 30,
) -> list[JobOut]:
    query = select(Job).where(Job.owner_id == user.id)
    if active:
        query = query.where(Job.status.in_([JobStatus.QUEUED, JobStatus.RUNNING]))
    rows = db.scalars(query.order_by(Job.created_at.desc(), Job.id).limit(limit))
    return [job_out(j) for j in rows]


@router.get("/jobs/{job_id}", response_model=JobOut)
def get_job(job_id: uuid.UUID, user: CurrentUser, db: Db) -> JobOut:
    job = db.get(Job, job_id)
    if job is None or job.owner_id != user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Tarefa não encontrada.")
    return job_out(job)
