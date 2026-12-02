"""Celery application. Start a worker with:

    celery -A trium.jobs.celery_app worker --loglevel=INFO --queues=default,render
"""

from __future__ import annotations

from celery import Celery

from trium.settings import get_settings


def create_celery() -> Celery:
    settings = get_settings()
    app = Celery("trium", broker=settings.redis_url, backend=settings.redis_url)
    app.conf.update(
        task_serializer="json",
        accept_content=["json"],
        result_serializer="json",
        # Heavy tasks: one at a time per worker process, re-delivered if a worker dies.
        worker_prefetch_multiplier=1,
        task_acks_late=True,
        task_reject_on_worker_lost=True,
        task_track_started=True,
        result_expires=24 * 3600,
        task_default_queue="default",
        # CPU-heavy work goes to the render queue so uploads stay responsive.
        task_routes={
            "trium.render.*": {"queue": "render"},
            "trium.reels.*": {"queue": "render"},
            "trium.creator.*": {"queue": "render"},
            "trium.media.transcribe": {"queue": "render"},
        },
        task_always_eager=settings.celery_task_always_eager,
        task_eager_propagates=False,
        broker_connection_retry_on_startup=True,
    )
    app.autodiscover_tasks(["trium.jobs"], related_name="tasks", force=True)
    return app


celery_app = create_celery()
