"""AI image generation into the library."""

from __future__ import annotations

import io
import re
import uuid
from typing import Literal

from fastapi import APIRouter, HTTPException, status
from loguru import logger
from pydantic import BaseModel, Field

from trium import images
from trium.api.deps import CurrentUser, Db
from trium.api.media import UploadOut, _enqueue_or_fail, asset_out, get_owned_asset
from trium.api.automation import _start
from trium.api.jobs import JobOut, job_out
from trium.db.models import MediaKind, MediaSource
from trium.media.library import import_stream
from trium.storage import get_blob_store

router = APIRouter(prefix="/images", tags=["images"])


class ImageStatus(BaseModel):
    configured: bool
    reason: str
    usage_terms: str


class GenerateIn(BaseModel):
    prompt: str = Field(min_length=3, max_length=2000)
    aspect_ratio: Literal["1:1", "9:16", "4:5", "16:9"] = "1:1"


class BrandArtIn(BaseModel):
    prompt: str = Field(min_length=3, max_length=2000)
    aspect_ratio: Literal["1:1", "9:16", "4:5", "16:9"] = "1:1"
    logo_asset_id: uuid.UUID | None = None
    reference_asset_id: uuid.UUID | None = None
    headline: str = Field(default="", max_length=120)
    subtitle: str = Field(default="", max_length=200)


@router.get("/status", response_model=ImageStatus)
def image_status(user: CurrentUser) -> ImageStatus:
    configured, reason = images.status()
    return ImageStatus(configured=configured, reason=reason, usage_terms=images.TERMS)


@router.post("/generate", response_model=UploadOut, status_code=201, summary="Draw an image with AI and save it in the library")
def generate(body: GenerateIn, user: CurrentUser, db: Db) -> UploadOut:
    configured, reason = images.status()
    if not configured:
        raise HTTPException(status.HTTP_409_CONFLICT, reason)
    try:
        data = images.generate(body.prompt, body.aspect_ratio)
    except images.ImageError as exc:
        logger.warning(f"image generation failed: {exc}")
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, str(exc)) from None
    name = re.sub(r"[^\w\s-]", "", body.prompt, flags=re.UNICODE).strip()[:60] or "imagem"
    asset, job = import_stream(
        db, get_blob_store(), owner_id=user.id, stream=io.BytesIO(data), original_filename=f"IA - {name}.png",
        source=MediaSource.GENERATED,
    )
    db.commit()
    if job is not None:
        _enqueue_or_fail(db, job, asset)
    db.expire_all()
    asset = get_owned_asset(db, user, asset.id)
    return UploadOut(asset=asset_out(asset), job_id=job.id if job else None, duplicate=job is None)


@router.post("/brand-art", response_model=JobOut, status_code=202, summary="Make an editable branded art with the real logo on top")
def brand_art(body: BrandArtIn, user: CurrentUser, db: Db) -> JobOut:
    configured, reason = images.status()
    if not configured:
        raise HTTPException(status.HTTP_409_CONFLICT, reason)
    for asset_id in (body.logo_asset_id, body.reference_asset_id):
        if asset_id is not None:
            asset = get_owned_asset(db, user, asset_id)
            if asset.kind != MediaKind.IMAGE:
                raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Escolha uma imagem (PNG ou JPG) para a logo e a referência.")
    return job_out(_start(db, user, "images.brand_art", body.model_dump(mode="json")))
