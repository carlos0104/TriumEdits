from datetime import UTC, datetime

import pytest
from sqlalchemy.exc import IntegrityError

from trium.db.models import (
    Blob,
    Job,
    MediaAsset,
    MediaFolder,
    MediaKind,
    MediaSource,
    Project,
    ProjectKind,
    ProjectRevision,
    User,
)
from trium.project_format import new_document

SHA = "a" * 64


def _blob(db):
    db.add(Blob(sha256=SHA, size_bytes=10, mime_type="video/mp4", storage_key=f"blobs/aa/aa/{SHA}"))
    db.flush()


def _asset(user, **kw):
    return MediaAsset(
        owner_id=user.id, blob_sha256=SHA, kind=MediaKind.VIDEO, source=MediaSource.UPLOAD, title="x", **kw
    )


def test_email_is_unique_ignoring_case(db, user):
    db.add(User(email="equipe@triumedits.dev", display_name="Outra"))
    with pytest.raises(IntegrityError):
        db.commit()


def test_same_file_once_per_user_until_deleted(db, user):
    _blob(db)
    first = _asset(user)
    db.add(first)
    db.commit()

    db.add(_asset(user))
    with pytest.raises(IntegrityError):
        db.commit()
    db.rollback()

    first.deleted_at = datetime.now(UTC)
    db.add(_asset(user))
    db.commit()  # allowed: the earlier one is in the trash


def test_root_folders_cannot_share_a_name(db, user):
    db.add_all([MediaFolder(owner_id=user.id, name="Campanha"), MediaFolder(owner_id=user.id, name="Campanha")])
    with pytest.raises(IntegrityError):
        db.commit()


def test_job_progress_must_be_between_0_and_1(db, user):
    db.add(Job(owner_id=user.id, kind="media.probe", progress=1.5))
    with pytest.raises(IntegrityError):
        db.commit()


def test_project_revisions_are_numbered_per_project(db, user):
    project = Project(owner_id=user.id, kind=ProjectKind.VIDEO, title="Reels do evento")
    db.add(project)
    db.flush()
    doc = new_document("9:16").model_dump(mode="json")
    revision = ProjectRevision(project_id=project.id, number=1, schema_version=1, document=doc)
    db.add(revision)
    db.flush()
    project.current_revision_id = revision.id
    db.commit()

    db.refresh(project)
    assert project.current_revision_id == revision.id
    assert db.get(ProjectRevision, revision.id).document["canvas"]["aspect_ratio"] == "9:16"

    db.add(ProjectRevision(project_id=project.id, number=1, schema_version=1, document=doc))
    with pytest.raises(IntegrityError):
        db.commit()
