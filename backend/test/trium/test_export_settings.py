import json
import subprocess

import pytest

from test.trium.conftest import requires_db, requires_ffmpeg
from test.trium.test_media_api import upload
from trium.render.settings import PRESETS, ExportSettings, output_args, resolve


def _resolve(**kw):
    canvas = dict(canvas_width=1080, canvas_height=1920, canvas_fps=30, aspect_ratio="9:16")
    canvas.update({k: kw.pop(k) for k in list(kw) if k in canvas})
    return resolve(ExportSettings(**kw), **canvas)


def test_presets_cover_every_network():
    assert {"reels", "stories", "feed", "whatsapp", "youtube", "shorts", "tiktok"} <= set(PRESETS)


def test_resolve_presets_and_overrides():
    reels = _resolve(preset="reels")
    assert (reels.width, reels.height, reels.fps, reels.crf, reels.format) == (1080, 1920, 30, 21, "mp4")
    whatsapp = _resolve(preset="whatsapp")
    assert (whatsapp.width, whatsapp.height, whatsapp.crf, whatsapp.audio_bitrate_kbps) == (720, 1280, 26, 96)
    custom = _resolve(long_side=854, fps=24, video_bitrate_kbps=2500, audio=False)
    assert (custom.width, custom.height, custom.fps) == (480, 854, 24)
    assert custom.estimated_bytes(10) == 2500 * 1000 // 8 * 10
    assert "-an" in output_args(custom) and "-b:v" in output_args(custom)
    assert _resolve(long_side=3840).height == 1920  # never upscales
    webm = _resolve(format="webm", quality="alta")
    assert webm.mime == "video/webm" and "libvpx-vp9" in output_args(webm) and "libopus" in output_args(webm)
    assert webm.estimated_bytes(10) is None  # constant quality: size depends on the footage
    with pytest.raises(ValueError, match="9:16"):
        _resolve(preset="reels", canvas_width=1920, canvas_height=1080, aspect_ratio="16:9")
    with pytest.raises(ValueError):
        _resolve(preset="nao-existe")


@requires_db
@requires_ffmpeg
def test_export_with_preset_webm_and_preview(member, api, sample_video, tmp_path):
    video = upload(api, sample_video).json()["asset"]
    project = api.post("/api/v2/projects", json={"title": "Presets", "aspect_ratio": "9:16"}).json()
    doc = project["document"]
    doc["tracks"][0]["clips"] = [{"id": "v", "type": "video", "asset_id": video["id"], "start": 0, "duration": 1}]
    assert api.put(f"/api/v2/projects/{project['id']}/document", json={"base_revision": 1, "document": doc}).status_code == 200
    base = f"/api/v2/projects/{project['id']}"

    presets = {p["id"]: p for p in api.get("/api/v2/export-presets", params={"aspect_ratio": "9:16"}).json()}
    assert presets["reels"]["compatible"] is True and presets["youtube"]["compatible"] is False

    preview = api.post(f"{base}/exports/preview", json={"preset": "whatsapp"}).json()
    assert (preview["width"], preview["height"]) == (720, 1280) and "H.264" in preview["summary"]
    assert api.post(f"{base}/exports/preview", json={"preset": "youtube"}).status_code == 422
    fixed = api.post(f"{base}/exports/preview", json={"video_bitrate_kbps": 1000, "audio_bitrate_kbps": 96}).json()
    assert fixed["estimated_bytes"] == pytest.approx((1000 + 96) * 125 * 1, rel=0.01)

    created = api.post(f"{base}/exports", json={"format": "webm", "quality": "leve", "long_side": 640, "audio": False})
    assert created.status_code == 201, created.text
    export = created.json()
    assert export["job"]["status"] == "succeeded", export["job"]
    assert export["format"] == "webm" and "VP9" in export["summary"]
    out = export["asset"]
    assert out["mime_type"] == "video/webm" and out["original_filename"].endswith(".webm")
    assert (out["width"], out["height"]) == (360, 640)
    path = tmp_path / "out.webm"
    path.write_bytes(api.get(out["content_url"]).content)
    streams = json.loads(subprocess.run(["ffprobe", "-v", "error", "-show_streams", "-of", "json", str(path)], capture_output=True, check=True).stdout)["streams"]
    assert [s["codec_name"] for s in streams] == ["vp9"]  # no audio track, as asked
