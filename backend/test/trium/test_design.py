import pytest
from pydantic import ValidationError

from test.trium.conftest import requires_db, requires_ffmpeg
from test.trium.test_media_api import upload
from trium.design_format import DesignDocument, new_design


def test_new_design_from_preset_and_custom_size():
    story = new_design("story")
    assert (story.canvas.width, story.canvas.height, story.canvas.preset) == (1080, 1920, "story")
    assert story.aspect_label() == "9:16"
    custom = new_design(None, 1500, 500)
    assert custom.canvas.preset is None and custom.aspect_label() == "3:1"
    assert new_design(None, 1001, 997).aspect_label() == "1001×997"
    with pytest.raises(ValueError):
        new_design(None)


def test_design_document_rejects_bad_layers():
    base = new_design("post").model_dump(mode="json")
    text = {"id": "t", "type": "text", "text": "Oi", "x": 0, "y": 0, "width": 100, "height": 50}
    DesignDocument.model_validate({**base, "layers": [text]})
    with pytest.raises(ValidationError):  # duplicate ids
        DesignDocument.model_validate({**base, "layers": [text, text]})
    with pytest.raises(ValidationError):  # font that is not bundled
        DesignDocument.model_validate({**base, "layers": [{**text, "font_family": "Comic Sans MS"}]})
    with pytest.raises(ValidationError):
        DesignDocument.model_validate({**base, "layers": [{**text, "color": "red"}]})


@requires_db
@requires_ffmpeg
def test_design_project_lifecycle(member, api, sample_image):
    presets = api.get("/api/v2/design-presets").json()
    assert {p["id"] for p in presets} >= {"post", "story", "capa-youtube"}

    created = api.post("/api/v2/projects", json={"title": "Promoção", "kind": "design", "preset": "story"})
    assert created.status_code == 201, created.text
    project = created.json()
    assert project["kind"] == "design" and project["aspect_ratio"] == "9:16" and project["duration_seconds"] == 0
    doc = project["document"]
    assert doc["type"] == "design" and doc["layers"] == []

    asset = upload(api, sample_image).json()["asset"]
    doc["layers"] = [
        {"id": "img", "type": "image", "asset_id": asset["id"], "x": 0, "y": 0, "width": 1080, "height": 1920},
        {"id": "box", "type": "shape", "shape": "rect", "x": 90, "y": 1500, "width": 900, "height": 220, "radius": 24},
        {"id": "title", "type": "text", "text": "Promoção de verão", "font_family": "Bebas Neue", "x": 90, "y": 1520, "width": 900, "height": 180},
    ]
    url = f"/api/v2/projects/{project['id']}/document"
    saved = api.put(url, json={"base_revision": 1, "document": doc})
    assert saved.status_code == 200, saved.text

    # The image is now in use, so the library refuses to delete it.
    assert api.delete(f"/api/v2/media/{asset['id']}").status_code == 409

    # A video document is not accepted for a design and vice versa.
    video = api.post("/api/v2/projects", json={"title": "Vídeo"}).json()
    assert api.put(url, json={"base_revision": 2, "document": video["document"]}).status_code == 422
    assert api.put(f"/api/v2/projects/{video['id']}/document", json={"base_revision": 1, "document": doc}).status_code == 422

    # Designs are exported in the browser, not by the MP4 renderer.
    assert api.post(f"/api/v2/projects/{project['id']}/exports", json={"quality": "leve"}).status_code == 422
    assert api.get(f"/api/v2/projects/{project['id']}/captions.srt").status_code == 404

    listed = {p["id"]: p for p in api.get("/api/v2/projects").json()["items"]}
    assert listed[project["id"]]["kind"] == "design"


@requires_db
def test_design_needs_a_size(member, api):
    response = api.post("/api/v2/projects", json={"title": "x", "kind": "design", "preset": "nao-existe"})
    assert response.status_code == 422
    custom = api.post("/api/v2/projects", json={"title": "x", "kind": "design", "width": 1200, "height": 628})
    assert custom.status_code == 201 and custom.json()["document"]["canvas"]["width"] == 1200
