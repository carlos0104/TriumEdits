import subprocess

import pytest

from test.trium.conftest import requires_ffmpeg
from trium.automation import caption_clips
from trium.project_format import ProjectDocument, TextClip, new_document
from trium.render.graph import _expand_animated, build_render
from trium.render.settings import ExportSettings
from trium.render.text import render_text

WORDS = [
    {"start": 1.0, "end": 1.3, "text": "Olá"},
    {"start": 1.4, "end": 1.9, "text": "pessoal,"},
    {"start": 2.0, "end": 2.2, "text": "hoje"},
    {"start": 2.3, "end": 2.6, "text": "tem"},
]


def _clip(**kw) -> TextClip:
    base = {"id": "c", "type": "text", "text": "Olá pessoal hoje tem", "start": 5, "duration": 2}
    return TextClip.model_validate({**base, **kw})


def test_word_spans_follow_transcript_and_cover_clip():
    spans = _clip(word_starts=[0, 0.4, 1.0, 1.3]).word_spans()
    assert [w for w, _, _ in spans] == ["Olá", "pessoal", "hoje", "tem"]
    assert spans[0][1] == 0 and spans[-1][2] == 2
    assert all(a[2] == b[1] for a, b in zip(spans, spans[1:], strict=False))  # contiguous
    assert spans[1][1] == 0.4


def test_word_spans_fall_back_when_text_was_edited():
    spans = _clip(text="Texto novo", word_starts=[0, 0.4, 1.0, 1.3]).word_spans()
    assert [w for w, _, _ in spans] == ["Texto", "novo"]
    assert spans[0][1] == 0 and spans[1][2] == 2
    assert spans[0][2] > spans[1][2] - spans[1][1]  # longer word gets more time


def test_caption_clips_carry_word_timing_and_reels_style():
    clips = caption_clips(WORDS, 0.5, 3.0)
    first = clips[0]
    assert first["style"]["animation"] == "karaoke" and first["style"]["outline"] is True
    assert first["start"] == 0.5 and first["word_starts"][:2] == [0.0, 0.4]
    assert TextClip.model_validate(first).word_spans()[1][1] == 0.4


def test_expand_karaoke_and_word_modes():
    karaoke = _expand_animated([_clip(style={"animation": "karaoke"})])
    assert [active for _, active in karaoke] == [0, 1, 2, 3]
    assert all(c.text == "Olá pessoal hoje tem" for c, _ in karaoke)
    assert karaoke[0][0].start == 5 and abs(sum(c.duration for c, _ in karaoke) - 2) < 1e-6
    word = _expand_animated([_clip(style={"animation": "word"})])
    assert [c.text for c, _ in word] == ["Olá", "pessoal", "hoje", "tem"]
    plain = _expand_animated([_clip()])
    assert len(plain) == 1 and plain[0][1] is None


def _yellow(image):
    px = image.convert("RGBA").load()
    return [(x, y) for x in range(0, image.width, 2) for y in range(0, image.height, 2)
            if px[x, y][3] > 200 and px[x, y][0] > 200 and px[x, y][1] > 170 and px[x, y][2] < 90]


def test_highlighted_word_is_drawn_in_highlight_colour(tmp_path):
    from PIL import Image

    clip = _clip(style={"animation": "karaoke", "outline": True, "font_size": 80})
    plain = Image.open(render_text(clip, 1080, tmp_path / "a.png"))
    first = Image.open(render_text(clip, 1080, tmp_path / "b.png", active=0))
    last = Image.open(render_text(clip, 1080, tmp_path / "c.png", active=3))
    assert not _yellow(plain)
    x_first = sum(x for x, _ in _yellow(first)) / len(_yellow(first))
    x_last = sum(x for x, _ in _yellow(last)) / len(_yellow(last))
    assert x_first < x_last  # the highlight moves left to right
    assert plain.size == first.size == last.size  # no jumping between words


def test_pop_adds_per_frame_scale(tmp_path):
    doc = new_document("9:16").model_dump(mode="json")
    doc["tracks"][3]["clips"] = [_clip(style={"animation": "word"}).model_dump(mode="json")]
    plan = build_render(ProjectDocument.model_validate(doc), {}, tmp_path / "o.mp4", text_dir=tmp_path)
    graph = plan.args[plan.args.index("-filter_complex") + 1]
    assert graph.count(":eval=frame") == 4 and len(plan.text_images) == 4


@requires_ffmpeg
@pytest.mark.parametrize("animation", ["karaoke", "word"])
def test_animated_captions_export(tmp_path, animation):
    from PIL import Image

    doc = new_document("9:16").model_dump(mode="json")
    doc["tracks"][3]["clips"] = [_clip(start=0, style={"animation": animation, "outline": True, "font_size": 90},
                                       word_starts=[0, 0.5, 1.0, 1.5]).model_dump(mode="json")]
    out = tmp_path / "o.mp4"
    plan = build_render(ProjectDocument.model_validate(doc), {}, out, text_dir=tmp_path,
                        settings=ExportSettings(long_side=640, audio=False))
    for clip, png, active in plan.text_images:
        render_text(clip, 1080, png, active)
    subprocess.run(plan.args, check=True, capture_output=True)
    xs = []
    for t in (0.3, 1.8):
        frame = tmp_path / f"f{t}.png"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", str(t), "-i", str(out), "-frames:v", "1", str(frame)], check=True)
        found = _yellow(Image.open(frame))
        assert found, f"no highlighted word at {t}s"
        xs.append(sum(x for x, _ in found) / len(found))
    if animation == "karaoke":
        assert xs[0] < xs[1]  # first word, then the last one
