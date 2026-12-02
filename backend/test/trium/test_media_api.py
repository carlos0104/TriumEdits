
from test.trium.conftest import login, make_user, requires_db, requires_ffmpeg

pytestmark = [requires_db, requires_ffmpeg]


def upload(api, path, name=None, **data):
    with open(path, "rb") as fh:
        return api.post("/api/v2/media", files={"file": (name or path.name, fh)}, data=data)


def test_upload_video_probes_and_makes_thumbnail(member, api, sample_video):
    response = upload(api, sample_video)
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["duplicate"] is False and body["job_id"]
    asset = body["asset"]
    # Celery runs eagerly in tests, so the probe already finished.
    assert asset["status"] == "ready"
    assert asset["kind"] == "video" and (asset["width"], asset["height"]) == (320, 240)
    assert asset["thumbnail_url"]
    thumb = api.get(asset["thumbnail_url"])
    assert thumb.status_code == 200 and thumb.content[:2] == b"\xff\xd8"
    job = api.get(f"/api/v2/jobs/{body['job_id']}").json()
    assert job["status"] == "succeeded" and job["progress"] == 1.0


def test_content_supports_range_requests(member, api, sample_video):
    asset = upload(api, sample_video).json()["asset"]
    full = api.get(asset["content_url"])
    assert full.status_code == 200 and full.headers["content-type"] == "video/mp4"
    assert full.headers["accept-ranges"] == "bytes"
    part = api.get(asset["content_url"], headers={"range": "bytes=0-99"})
    assert part.status_code == 206 and part.content == full.content[:100]


def test_same_file_twice_is_deduplicated(member, api, sample_image):
    first = upload(api, sample_image).json()
    second = upload(api, sample_image, name="copia.png").json()
    assert second["duplicate"] is True and second["job_id"] is None
    assert second["asset"]["id"] == first["asset"]["id"]


def test_invalid_file_fails_without_leaking_details(member, api, tmp_path):
    bad = tmp_path / "falso.mp4"
    bad.write_bytes(b"isto nao e um video")
    asset = upload(api, bad).json()["asset"]
    assert asset["status"] == "failed"
    assert asset["error_message"] == "Arquivo de mídia inválido ou não suportado."
    assert str(tmp_path) not in str(asset)


def test_html_upload_is_never_served_inline(member, api, tmp_path):
    page = tmp_path / "ataque.html"
    page.write_text("<script>alert(1)</script>")
    asset = upload(api, page).json()["asset"]
    response = api.get(asset["content_url"])
    assert response.headers["content-type"] == "application/octet-stream"
    assert response.headers["content-disposition"].startswith("attachment")
    assert response.headers["x-content-type-options"] == "nosniff"


def test_upload_size_limit(member, api, tmp_path, monkeypatch):
    from trium.settings import get_settings

    monkeypatch.setenv("TRIUM_MAX_UPLOAD_MB", "1")
    get_settings.cache_clear()
    big = tmp_path / "grande.mp4"
    big.write_bytes(b"0" * (1024 * 1024 + 10))
    assert upload(api, big).status_code == 413
    assert api.get("/api/v2/media").json()["total"] == 0


def test_filename_path_is_stripped(member, api, sample_image):
    asset = upload(api, sample_image, name="../../etc/passwd.png").json()["asset"]
    assert asset["original_filename"] == "passwd.png"


def test_list_filters_search_and_tags(member, api, sample_video, sample_image, sample_audio):
    video = upload(api, sample_video).json()["asset"]
    upload(api, sample_image)
    audio = upload(api, sample_audio).json()["asset"]
    assert api.get("/api/v2/media").json()["total"] == 3
    kinds = [a["kind"] for a in api.get("/api/v2/media", params={"kind": "audio"}).json()["items"]]
    assert kinds == ["audio"]
    assert api.get("/api/v2/media", params={"q": "CLI"}).json()["items"][0]["id"] == video["id"]
    assert api.get("/api/v2/media", params={"q": "%"}).json()["total"] == 0  # wildcard is literal

    patched = api.patch(f"/api/v2/media/{audio['id']}", json={"title": "Narração", "tags": ["Voz", "voz", "intro"]})
    assert patched.json()["tags"] == ["intro", "voz"] and patched.json()["title"] == "Narração"
    tagged = api.get("/api/v2/media", params={"tag": "voz"}).json()["items"]
    assert [a["id"] for a in tagged] == [audio["id"]]
    assert {t["name"]: t["asset_count"] for t in api.get("/api/v2/media-tags").json()} == {"intro": 1, "voz": 1}


def test_folders(member, api, sample_image):
    clientes = api.post("/api/v2/media-folders", json={"name": "Clientes"}).json()
    assert api.post("/api/v2/media-folders", json={"name": "Clientes"}).status_code == 409
    sub = api.post("/api/v2/media-folders", json={"name": "Loja", "parent_id": clientes["id"]}).json()
    cycle = api.patch(f"/api/v2/media-folders/{clientes['id']}", json={"parent_id": sub["id"]})
    assert cycle.status_code == 422

    asset = upload(api, sample_image, folder_id=sub["id"]).json()["asset"]
    assert asset["folder_id"] == sub["id"]
    assert api.get("/api/v2/media", params={"folder_id": sub["id"]}).json()["total"] == 1
    assert api.get("/api/v2/media", params={"root": True}).json()["total"] == 0

    assert api.delete(f"/api/v2/media-folders/{clientes['id']}").status_code == 409  # has a subfolder
    assert api.delete(f"/api/v2/media-folders/{sub['id']}").status_code == 204
    # The file survives and goes back to the root.
    assert api.get(f"/api/v2/media/{asset['id']}").json()["folder_id"] is None


def test_delete_blocked_while_a_project_uses_the_file(member, api, sample_image):
    asset = upload(api, sample_image).json()["asset"]
    project = api.post("/api/v2/projects", json={"title": "Promo"}).json()
    doc = project["document"]
    doc["tracks"][0]["clips"].append(
        {"id": "c1", "type": "image", "asset_id": asset["id"], "start": 0, "duration": 3}
    )
    assert api.put(f"/api/v2/projects/{project['id']}/document", json={"base_revision": 1, "document": doc}).status_code == 200

    blocked = api.delete(f"/api/v2/media/{asset['id']}")
    assert blocked.status_code == 409
    assert blocked.json()["detail"]["projects"] == ["Promo"]

    assert api.delete(f"/api/v2/projects/{project['id']}").status_code == 204
    assert api.delete(f"/api/v2/media/{asset['id']}").status_code == 204
    assert api.get(f"/api/v2/media/{asset['id']}").status_code == 404


def test_soft_delete_keeps_original_bytes(member, api, sample_image, db):
    from trium.db.models import Blob, MediaAsset
    from trium.storage import get_blob_store

    asset = upload(api, sample_image).json()["asset"]
    api.delete(f"/api/v2/media/{asset['id']}")
    row = db.get(MediaAsset, __import__("uuid").UUID(asset["id"]))
    assert row.deleted_at is not None
    assert get_blob_store().exists(db.get(Blob, row.blob_sha256).storage_key)


def test_users_cannot_see_each_others_media(db, api, member, sample_image):
    asset = upload(api, sample_image).json()["asset"]
    make_user(db, "outra@triumedits.dev")
    login(api, "outra@triumedits.dev")
    assert api.get(f"/api/v2/media/{asset['id']}").status_code == 404
    assert api.get(asset["content_url"]).status_code == 404
    assert api.get("/api/v2/media").json()["total"] == 0
    # The same bytes uploaded by another user become their own asset.
    mine = upload(api, sample_image).json()
    assert mine["duplicate"] is False and mine["asset"]["id"] != asset["id"]


def test_queue_down_marks_failed_and_reprocess_recovers(member, api, sample_image, monkeypatch):
    from trium.jobs import service

    real_enqueue = service.enqueue

    def broken(*args, **kwargs):
        raise ConnectionError("redis down")

    monkeypatch.setattr(service, "enqueue", broken)
    asset = upload(api, sample_image).json()["asset"]
    assert asset["status"] == "failed"
    monkeypatch.setattr(service, "enqueue", real_enqueue)
    again = api.post(f"/api/v2/media/{asset['id']}/reprocess").json()
    assert again["asset"]["status"] == "ready"
    assert api.post(f"/api/v2/media/{asset['id']}/reprocess").status_code == 409


def test_download_param_forces_attachment(member, api, sample_video):
    asset = upload(api, sample_video).json()["asset"]
    response = api.get(asset["content_url"], params={"download": 1})
    assert response.headers["content-disposition"].startswith("attachment")
    assert response.headers["content-type"] == "video/mp4"
