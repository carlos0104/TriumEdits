"""Platform API (``/api/v2``). The MoneyPrinterTurbo API stays on ``/api/v1``."""

from __future__ import annotations

import shutil
import tempfile

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import text

from app.controllers.base import verify_token
from trium import __version__
from trium.providers import get_registry
from trium.settings import get_settings

router = APIRouter(prefix="/api/v2", tags=["platform"])


def _include_feature_routers() -> None:
    from trium.api import auth, automation, creator, dashboard, images, jobs, media, projects, voice

    for module in (auth, media, projects, jobs, dashboard, automation, voice, creator, images):
        router.include_router(module.router)


class ComponentHealth(BaseModel):
    ok: bool
    detail: str = ""


class HealthResponse(BaseModel):
    ok: bool
    version: str
    components: dict[str, ComponentHealth]


def _check_database() -> ComponentHealth:
    try:
        from trium.db.session import get_engine

        with get_engine().connect() as conn:
            revision = conn.execute(text("SELECT version_num FROM alembic_version")).scalar()
        return ComponentHealth(ok=True, detail=f"migração {revision}")
    except Exception as exc:  # report, never raise: this is a health probe
        return ComponentHealth(ok=False, detail=type(exc).__name__)


def _check_redis() -> ComponentHealth:
    try:
        import redis

        client = redis.Redis.from_url(get_settings().redis_url, socket_timeout=2)
        client.ping()
        return ComponentHealth(ok=True)
    except Exception as exc:
        return ComponentHealth(ok=False, detail=type(exc).__name__)


def _check_storage() -> ComponentHealth:
    root = get_settings().storage_root
    try:
        root.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=root, prefix=".health-"):
            pass
        return ComponentHealth(ok=True)
    except OSError as exc:
        return ComponentHealth(ok=False, detail=type(exc).__name__)


def _check_ffmpeg() -> ComponentHealth:
    missing = [tool for tool in ("ffmpeg", get_settings().ffprobe_path) if shutil.which(tool) is None]
    return ComponentHealth(ok=not missing, detail=", ".join(f"{m} ausente" for m in missing))


@router.get("/health", response_model=HealthResponse, summary="Platform health")
def health() -> HealthResponse:
    components = {
        "database": _check_database(),
        "redis": _check_redis(),
        "storage": _check_storage(),
        "ffmpeg": _check_ffmpeg(),
    }
    return HealthResponse(
        ok=all(c.ok for c in components.values()), version=__version__, components=components
    )


class ProviderOut(BaseModel):
    name: str
    display_name: str
    capabilities: list[str]
    runtime: str
    license: str
    requires_gpu: bool
    usage_terms: str
    configured: bool
    reason: str


@router.get(
    "/providers",
    response_model=list[ProviderOut],
    summary="AI providers and whether they are configured (no secrets)",
    dependencies=[Depends(verify_token)],
)
def list_providers() -> list[ProviderOut]:
    result = []
    for provider in get_registry().all():
        status = provider.status()
        info = provider.info
        result.append(
            ProviderOut(
                name=info.name,
                display_name=info.display_name,
                capabilities=sorted(c.value for c in info.capabilities),
                runtime=info.runtime.value,
                license=info.license,
                requires_gpu=info.requires_gpu,
                usage_terms=info.usage_terms,
                configured=status.configured,
                reason=status.reason,
            )
        )
    return result


_include_feature_routers()
