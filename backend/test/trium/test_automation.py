import subprocess

import pytest

from test.trium.conftest import requires_db, requires_ffmpeg
from trium.automation import caption_clips, cover_scale
from trium.captions import group_words, to_srt, to_vtt
from trium.media.analysis import analyze, best_moments, keep_ranges, parse_silences

WORDS = [
    {"start": 0.0, "end": 0.4, "text": "Olá"},
    {"start": 0.45, "end": 0.8, "text": "pessoal,"},
    {"start": 0.85, "end": 1.2, "text": "hoje"},
    {"start": 1.25, "end": 1.6, "text": "tem"},
    {"start": 1.65, "end": 2.2, "text": "promoção!"},
    {"start": 3.5, "end": 3.9, "text": "Corre"},
    {"start": 3.95, "end": 4.3, "text": "lá."},
]


@pytest.fixture
def talk_video(tmp_path):
    """12 s: red then blue picture (cut at 6 s); tone, 3 s of silence, tone."""
    path = tmp_path / "fala.mp4"
    subprocess.run(
        ["ffmpeg", "-v", "error", "-y",
         "-f", "lavfi", "-i", "color=red:s=320x180:d=6", "-f", "lavfi", "-i", "color=blue:s=320x180:d=6",
         "-f", "lavfi", "-i", "sine=f=300:d=4", "-f", "lavfi", "-i", "anullsrc=r=44100:cl=mono:d=3",
         "-f", "lavfi", "-i", "sine=f=500:d=5",
         "-filter_complex", "[0][1]concat=n=2:v=1:a=0[v];[2][3][4]concat=n=3:v=0:a=1[a]",
         "-map", "[v]", "-map", "[a]", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", str(path)],
        check=True, timeout=60,
    )
    return path


def test_group_words_into_short_lines():
    cues = group_words(WORDS)
    assert [c.text for c in cues] == ["Olá pessoal, hoje tem", "promoção!", "Corre lá."]
    assert all(a.end <= b.start for a, b in zip(cues, cues[1:]))


def test_srt_and_vtt():
    cues = group_words(WORDS)
    srt = to_srt(cues)
    assert srt.startswith("1\n00:00:00,000 --> 00:00:01,600\nOlá pessoal, hoje tem\n")
    assert to_vtt(cues).startswith("WEBVTT\n\n00:00:00.000 --> 00:00:01.600\n")


def test_parse_silences_open_ended():
    log = "silence_start: 1.5\nsilence_end: 2.5 | silence_duration: 1\nsilence_start: 9.0\n"
    assert parse_silences(log, 10) == [(1.5, 2.5), (9.0, 10)]


def test_keep_ranges_pads_and_drops_tiny_bits():
    assert keep_ranges([[2, 5], [5.2, 5.4]], 0, 10) == [(0, 2.15), (4.85, 10)]


def test_best_moments_prefers_energy_and_does_not_overlap():
    analysis = {"window": 0.5, "energy": [0.1] * 10 + [0.9] * 10 + [0.1] * 10, "scenes": []}
    assert best_moments(analysis, 15, count=1, length=5) == [(5.0, 10.0)]
    two = best_moments(analysis, 15, count=2, length=5)
    assert len(two) == 2 and two[0][1] <= two[1][0]


def test_cover_scale_and_captions_timing():
    assert cover_scale(1920, 1080, 1080, 1920) == pytest.approx(3.1605, abs=1e-3)
    clips = caption_clips(WORDS, 3.0, 6.0)
    assert [(c["text"], c["start"]) for c in clips] == [("Corre lá.", 0.5)]


@requires_ffmpeg
def test_analysis_finds_silence_cut_and_energy(talk_video):
    result = analyze(talk_video, kind="video", duration=12, has_audio=True)
    assert len(result.silences) == 1
    start, end = result.silences[0]
    assert 3.8 < start < 4.3 and 6.7 < end < 7.3
    assert any(5.8 < s < 6.2 for s in result.scenes)
    quiet = result.energy[int(5 / 0.5)]
    loud = result.energy[int(2 / 0.5)]
    assert quiet < 0.1 < loud


def _upload(api, path):
    with open(path, "rb") as fh:
        return api.post("/api/v2/media", files={"file": (path.name, fh)}).json()["asset"]


@requires_db
@requires_ffmpeg
def test_analysis_api(member, api, talk_video):
    asset = _upload(api, talk_video)
    assert api.get(f"/api/v2/media/{asset['id']}/analysis").json()["status"] == "none"
    started = api.post(f"/api/v2/media/{asset['id']}/analysis").json()
    assert started["status"] == "ready" and len(started["analysis"]["silences"]) == 1


@requires_db
@requires_ffmpeg
def test_reels_with_captions(member, api, talk_video, monkeypatch):
    import trium.automation as automation

    monkeypatch.setattr(automation, "transcribe", lambda path, language=None: {"language": "pt", "model": "fake", "words": WORDS})
    asset = _upload(api, talk_video)
    job = api.post("/api/v2/reels", json={"asset_id": asset["id"], "count": 2, "seconds": 5, "captions": True}).json()
    assert job["status"] == "succeeded", job
    assert job["result"]["captions"] is True and len(job["result"]["project_ids"]) == 2
    project = api.get(f"/api/v2/projects/{job['result']['project_ids'][0]}").json()
    assert project["aspect_ratio"] == "9:16" and project["duration_seconds"] == 5
    clip = project["document"]["tracks"][0]["clips"][0]
    assert clip["transform"]["scale"] > 3  # 16:9 fills the vertical frame
    srt = api.get(f"/api/v2/projects/{project['id']}/captions.srt")
    if project["document"]["tracks"][3]["clips"]:
        assert srt.status_code == 200 and "-->" in srt.text
    # Projects created this way reference the video, so it can't be deleted by mistake.
    assert api.delete(f"/api/v2/media/{asset['id']}").status_code == 409


@requires_db
@requires_ffmpeg
def test_reels_without_model_still_creates_projects(member, api, talk_video, monkeypatch):
    import trium.automation as automation
    from trium.media.transcribe import TranscriptionUnavailable

    def unavailable(path, language=None):
        raise TranscriptionUnavailable("offline")

    monkeypatch.setattr(automation, "transcribe", unavailable)
    asset = _upload(api, talk_video)
    job = api.post("/api/v2/reels", json={"asset_id": asset["id"], "count": 1, "seconds": 6}).json()
    assert job["status"] == "succeeded"
    assert job["result"]["captions"] is False and "warning" in job["result"]


@requires_db
@requires_ffmpeg
def test_transcript_api_and_failure_message(member, api, talk_video, monkeypatch):
    import trium.automation as automation
    from trium.media.transcribe import TranscriptionUnavailable

    asset = _upload(api, talk_video)

    def unavailable(path, language=None):
        raise TranscriptionUnavailable("offline")

    monkeypatch.setattr(automation, "transcribe", unavailable)
    failed = api.post(f"/api/v2/media/{asset['id']}/transcript", json={}).json()
    assert failed["status"] == "failed" and "modelo" in failed["job"]["error_message"]

    monkeypatch.setattr(automation, "transcribe", lambda path, language=None: {"language": "pt", "model": "fake", "words": WORDS})
    ok = api.post(f"/api/v2/media/{asset['id']}/transcript", json={"language": "pt"}).json()
    assert ok["status"] == "ready" and ok["transcript"]["words"][0]["text"] == "Olá"


@requires_db
def test_captions_endpoint_needs_captions(member, api):
    project = api.post("/api/v2/projects", json={"title": "Sem legenda"}).json()
    assert api.get(f"/api/v2/projects/{project['id']}/captions.srt").status_code == 404
    doc = project["document"]
    doc["tracks"][3]["clips"] = [{"id": "c", "type": "text", "text": "Oi", "start": 1, "duration": 2}]
    api.put(f"/api/v2/projects/{project['id']}/document", json={"base_revision": 1, "document": doc})
    vtt = api.get(f"/api/v2/projects/{project['id']}/captions.vtt")
    assert vtt.status_code == 200 and "00:00:01.000 --> 00:00:03.000\nOi" in vtt.text
