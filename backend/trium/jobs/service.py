"""Job lifecycle: the database row is the source of truth the UI polls.

The API only creates a job and enqueues it; workers move it through
queued -> running -> succeeded | failed and report progress.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from sqlalchemy.orm import Session

from trium.db.models import Job, JobStatus

# Job kind -> Celery task name. New background features register here.
TASKS_BY_KIND: dict[str, str] = {
    "media.probe": "trium.media.probe",
    "render.export": "trium.render.export",
    "media.analyze": "trium.media.analyze",
    "media.transcribe": "trium.media.transcribe",
    "reels.create": "trium.reels.create",
    "voice.generate": "trium.voice.generate",
    "creator.build": "trium.creator.build",
    "creator.plan": "trium.creator.plan",
    "creator.remake": "trium.creator.remake",
    "images.brand_art": "trium.images.brand_art",
}


class UnknownJobKind(ValueError):
    pass


def enqueue(session: Session, job: Job) -> Job:
    """Send a committed job to the queue. Call after the job row is committed."""
    from trium.jobs.celery_app import celery_app

    task_name = TASKS_BY_KIND.get(job.kind)
    if task_name is None:
        raise UnknownJobKind(job.kind)
    async_result = celery_app.tasks[task_name].apply_async(args=[str(job.id)])
    job.celery_task_id = async_result.id
    session.commit()
    return job


def _now() -> datetime:
    return datetime.now(UTC)


def mark_running(session: Session, job_id: uuid.UUID, stage: str | None = None) -> Job:
    job = session.get(Job, job_id, with_for_update=True)
    if job is None:
        raise LookupError(f"job {job_id} not found")
    job.status = JobStatus.RUNNING
    job.stage = stage
    job.attempts += 1
    job.started_at = job.started_at or _now()
    job.error_message = None
    session.commit()
    return job


def report_progress(session: Session, job_id: uuid.UUID, progress: float, stage: str | None = None) -> None:
    job = session.get(Job, job_id)
    if job is None or job.status != JobStatus.RUNNING:
        return
    job.progress = min(1.0, max(0.0, float(progress)))
    if stage is not None:
        job.stage = stage
    session.commit()


def mark_succeeded(session: Session, job_id: uuid.UUID, result: dict | None = None) -> None:
    job = session.get(Job, job_id)
    job.status = JobStatus.SUCCEEDED
    job.progress = 1.0
    job.result = result or {}
    job.finished_at = _now()
    session.commit()


def mark_failed(session: Session, job_id: uuid.UUID, message: str) -> None:
    job = session.get(Job, job_id)
    if job is None:
        return
    job.status = JobStatus.FAILED
    # User-facing message only: never include credentials or stack traces.
    job.error_message = message[:2000]
    job.finished_at = _now()
    session.commit()
