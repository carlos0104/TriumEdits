import json
import subprocess
import uuid

import pytest

from test.trium.conftest import requires_db, requires_ffmpeg
from trium.project_format import ProjectDocument, TextClip, new_document
from trium.render.graph import MediaInput, RenderError, build_render, parse_progress


def _doc_with(clips_by_track: dict) -> ProjectDocument:
    doc = new_document("9:16").model_dump(mode="json")
    for track in doc["tracks"]:
        track["clips"] = clips_by_track.get(track["id"], [])
    return ProjectDocument.model_validate(doc)


def test_empty_project_is_rejected(tmp_path):
    with pytest.raises(RenderError):
        build_render(new_document(), {}, tmp_path / "o.mp4", text_dir=tmp_path)


def test_graph_layers_audio_and_fades(tmp_path):
    vid = uuid.uuid4()
    doc = _doc_with(
        {
            "video-1": [
                {"id": "a", "type": "video", "asset_id": str(vid), "start": 0, "duration": 2, "speed": 2},
                {"id": "b", "type": "video", "asset_id": str(vid), "start": 2, "duration": 1, "source_in": 0.5},
            ],
            "captions-1": [{"id": "t", "type": "text", "text": "Oi", "start": 0, "duration": 1}],
        }
    )
    raw = doc.model_dump(mode="json")
    raw["tracks"][0]["transitions"] = [{"kind": "fade", "after_clip_id": "a", "duration": 1}]
    doc = ProjectDocument.model_validate(raw)
    media = {vid: MediaInput(tmp_path / "v.mp4", "video", 1920, 1080, True, 10)}
    plan = build_render(doc, media, tmp_path / "o.mp4", text_dir=tmp_path)
    graph = plan.args[plan.args.index("-filter_complex") + 1]
    assert "setpts=(PTS-STARTPTS)/2" in graph and "atempo=2" in graph
    assert "fade=t=out:st=1.5:d=0.5:alpha=1" in graph and "fade=t=in:st=0:d=0.5:alpha=1" in graph
    assert "scale=1080:608" in graph  # 16:9 fitted into 1080 wide
    assert "amix=inputs=2" in graph
    assert [c.id for c, _, _ in plan.text_images] == ["t"]
    assert plan.duration == 3


def test_unsupported_transition_is_rejected(tmp_path):
    vid = uuid.uuid4()
    doc = _doc_with({"video-1": [{"id": "a", "type": "image", "asset_id": str(vid), "start": 0, "duration": 2}]})
    raw = doc.model_dump(mode="json")
    raw["tracks"][0]["transitions"] = [{"kind": "zoom", "after_clip_id": "a", "duration": 1}]
    with pytest.raises(RenderError):
        build_render(ProjectDocument.model_validate(raw), {vid: MediaInput(tmp_path / "i.png", "image", 10, 10, False, None)}, tmp_path / "o.mp4", text_dir=tmp_path)


def test_progress_parsing():
    assert parse_progress("out_time_us=1500000", 3) == 0.5
    assert parse_progress("frame=10", 3) is None


def test_text_png(tmp_path):
    from PIL import Image

    from trium.render.text import render_text

    clip = TextClip.model_validate(
        {"id": "t", "type": "text", "text": "Promoção de verão com um texto bem longo para quebrar", "start": 0, "duration": 1,
         "style": {"font_size": 80, "background": "#000000B3"}}
    )
    out = render_text(clip, 1080, tmp_path / "t.png")
    image = Image.open(out)
    assert image.mode == "RGBA" and image.width == 972
    assert image.height >= 2 * 96  # wrapped to at least two lines
    assert image.getpixel((486, 48))[3] > 0  # something drawn


def _frame_rgb(path, t, x, y):
    out = subprocess.run(
        ["ffmpeg", "-v", "error", "-ss", str(t), "-i", str(path), "-frames:v", "1", "-vf", f"format=rgb24,crop=2:2:{x}:{y}",
         "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
        capture_output=True, check=True,
    ).stdout
    return tuple(out[:3])


@requires_db
@requires_ffmpeg
def test_export_end_to_end(member, api, sample_video, sample_image, sample_audio, tmp_path):
    def up(path):
        with open(path, "rb") as fh:
            return api.post("/api/v2/media", files={"file": (path.name, fh)}).json()["asset"]

    video, image, audio = up(sample_video), up(sample_image), up(sample_audio)
    project = api.post("/api/v2/projects", json={"title": "Exportar", "aspect_ratio": "9:16"}).json()
    doc = project["document"]
    doc["canvas"]["background"] = "#102030"
    doc["tracks"][0]["clips"] = [
        {"id": "v", "type": "video", "asset_id": video["id"], "start": 0, "duration": 1},
        {"id": "i", "type": "image", "asset_id": image["id"], "start": 1, "duration": 1.5,
         "transform": {"x": 0.5, "y": 0.5, "scale": 0.5, "rotation": 10, "opacity": 1}},
    ]
    doc["tracks"][0]["transitions"] = [{"kind": "fade", "after_clip_id": "v", "duration": 0.4}]
    doc["tracks"][2]["clips"] = [{"id": "a", "type": "audio", "asset_id": audio["id"], "start": 0.5, "duration": 1.5, "volume": 0.8}]
    doc["tracks"][3]["clips"] = [{"id": "t", "type": "text", "text": "Olá", "start": 0, "duration": 2,
                                  "transform": {"x": 0.5, "y": 0.85, "scale": 1, "rotation": 0, "opacity": 1}}]
    assert api.put(f"/api/v2/projects/{project['id']}/document", json={"base_revision": 1, "document": doc}).status_code == 200

    created = api.post(f"/api/v2/projects/{project['id']}/exports", json={"quality": "leve"})
    assert created.status_code == 201, created.text
    export = created.json()
    assert export["job"]["status"] == "succeeded", export["job"]
    out = export["asset"]
    assert out["source"] == "export" and out["kind"] == "video"
    assert (out["width"], out["height"]) == (720, 1280)
    assert abs(out["duration_seconds"] - 2.5) < 0.1
    assert out["has_audio"] is True

    file = api.get(out["content_url"])
    path = tmp_path / "export.mp4"
    path.write_bytes(file.content)
    try:
        # Background colour shows around the scaled image; the image itself is purple.
        bg = _frame_rgb(path, 2.0, 10, 10)
        assert abs(bg[0] - 0x10) < 12 and abs(bg[2] - 0x30) < 12, bg
        purple = _frame_rgb(path, 2.0, 360, 640)
        assert purple[0] > 90 and purple[2] > 90 and purple[1] < 60, purple
        info = json.loads(subprocess.run(["ffprobe", "-v", "error", "-show_streams", "-of", "json", str(path)], capture_output=True, check=True).stdout)
        assert {s["codec_name"] for s in info["streams"]} == {"h264", "aac"}
    finally:
        path.unlink(missing_ok=True)

    listed = api.get(f"/api/v2/projects/{project['id']}/exports").json()
    assert listed[0]["asset"]["id"] == out["id"]


@requires_db
def test_export_rejects_empty_project(member, api):
    project = api.post("/api/v2/projects", json={"title": "Vazio"}).json()
    assert api.post(f"/api/v2/projects/{project['id']}/exports", json={}).status_code == 422
