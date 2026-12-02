from test.trium.conftest import login, make_user, requires_db

pytestmark = requires_db


def test_create_and_reopen_project(member, api):
    created = api.post("/api/v2/projects", json={"title": "Reels da loja", "aspect_ratio": "9:16"})
    assert created.status_code == 201
    body = created.json()
    assert body["revision"] == 1 and body["aspect_ratio"] == "9:16"
    assert body["document"]["canvas"]["width"] == 1080 and body["document"]["canvas"]["height"] == 1920
    reopened = api.get(f"/api/v2/projects/{body['id']}").json()
    assert reopened["document"] == body["document"]


def test_save_creates_revisions_and_detects_conflicts(member, api):
    project = api.post("/api/v2/projects", json={"title": "Teste", "aspect_ratio": "16:9"}).json()
    doc = project["document"]
    doc["tracks"][3]["clips"].append({"id": "t1", "type": "text", "text": "Olá", "start": 0, "duration": 2})
    url = f"/api/v2/projects/{project['id']}/document"
    saved = api.put(url, json={"base_revision": 1, "document": doc, "message": "Título"})
    assert saved.status_code == 200 and saved.json()["revision"] == 2

    stale = api.put(url, json={"base_revision": 1, "document": doc})
    assert stale.status_code == 409 and stale.json()["detail"]["revision"] == 2

    reopened = api.get(f"/api/v2/projects/{project['id']}").json()
    assert reopened["revision"] == 2 and reopened["duration_seconds"] == 2
    history = api.get(f"/api/v2/projects/{project['id']}/revisions").json()
    assert [r["number"] for r in history] == [2, 1]
    first = api.get(f"/api/v2/projects/{project['id']}/revisions/1").json()
    assert first["tracks"][3]["clips"] == []


def test_invalid_document_rejected(member, api):
    project = api.post("/api/v2/projects", json={"title": "x"}).json()
    doc = project["document"]
    doc["tracks"][3]["clips"] = [
        {"id": "a", "type": "text", "text": "1", "start": 0, "duration": 2},
        {"id": "b", "type": "text", "text": "2", "start": 1, "duration": 2},
    ]
    response = api.put(f"/api/v2/projects/{project['id']}/document", json={"base_revision": 1, "document": doc})
    assert response.status_code == 422


def test_cannot_reference_someone_elses_media(db, api, member):
    import uuid

    project = api.post("/api/v2/projects", json={"title": "x"}).json()
    doc = project["document"]
    doc["tracks"][0]["clips"].append(
        {"id": "c", "type": "video", "asset_id": str(uuid.uuid4()), "start": 0, "duration": 1}
    )
    response = api.put(f"/api/v2/projects/{project['id']}/document", json={"base_revision": 1, "document": doc})
    assert response.status_code == 422


def test_rename_delete_and_operation_log(db, member, api):
    from trium.db.models import OperationLog

    project = api.post("/api/v2/projects", json={"title": "Antigo"}).json()
    assert api.patch(f"/api/v2/projects/{project['id']}", json={"title": "Novo"}).json()["title"] == "Novo"
    assert api.get("/api/v2/projects", params={"q": "nov"}).json()["total"] == 1
    assert api.delete(f"/api/v2/projects/{project['id']}").status_code == 204
    assert api.get(f"/api/v2/projects/{project['id']}").status_code == 404
    assert api.get("/api/v2/projects").json()["total"] == 0
    ops = [o.operation for o in db.query(OperationLog).order_by(OperationLog.created_at)]
    assert ops == ["project.created", "project.renamed", "project.deleted"]


def test_projects_are_private(db, api, member):
    project = api.post("/api/v2/projects", json={"title": "Meu"}).json()
    make_user(db, "outra@triumedits.dev")
    login(api, "outra@triumedits.dev")
    assert api.get(f"/api/v2/projects/{project['id']}").status_code == 404
    assert api.get("/api/v2/projects").json()["total"] == 0


def test_dashboard_counts_are_real(member, api):
    empty = api.get("/api/v2/dashboard").json()
    assert empty["totals"] == {"projects": 0, "media": 0, "storage_bytes": 0}
    api.post("/api/v2/projects", json={"title": "Um"})
    data = api.get("/api/v2/dashboard").json()
    assert data["totals"]["projects"] == 1
    assert [p["title"] for p in data["recent_projects"]] == ["Um"]
    assert data["active_jobs"] == []
