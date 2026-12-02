"""Branded art: real logo on top of an AI background, every piece an editable layer."""

import io
import json

from PIL import Image, ImageDraw

from test.trium.conftest import requires_db
from test.trium.test_media_api import upload
from trium import brand_art, images


def _logo(path, background=(255, 255, 255)):
    image = Image.new("RGB", (400, 200), background)
    draw = ImageDraw.Draw(image)
    draw.rectangle((40, 40, 200, 160), fill=(34, 100, 252))
    draw.ellipse((230, 50, 360, 150), fill=(255, 140, 0))
    image.save(path, "PNG")
    return path


def test_palette_skips_the_plain_background(tmp_path):
    colours = brand_art.palette(Image.open(_logo(tmp_path / "l.png")))
    assert colours and all(c != "#FFFFFF" for c in colours)
    assert any(c.startswith("#2") for c in colours)  # the blue


def test_transparent_copy_removes_plain_background_only(tmp_path):
    data = _logo(tmp_path / "l.png").read_bytes()
    clean = Image.open(io.BytesIO(brand_art.transparent_copy(data)))
    assert clean.getpixel((0, 0))[3] == 0 and clean.getpixel((100, 100))[3] == 255
    assert brand_art.transparent_copy(brand_art.transparent_copy(data)) is None  # already transparent


class FakeLLM:
    def __init__(self):
        self.calls = []

    def complete_json(self, prompt, images=None, timeout=0):
        self.calls.append((prompt, len(images or [])))
        return json.dumps({"prompt": "modern blue and orange abstract waves, soft light", "text_color": "#ffffff",
                           "band_color": "#0B2A6F", "notes": "Usei o azul e o laranja da logo."})


def test_prompt_from_gemini_keeps_no_text_rule():
    llm = FakeLLM()
    plan = brand_art.write_prompt(wish="post de promoção", colours=["#2264FC"], aspect="1:1", logo=_png(), reference=None, llm=llm)
    assert "no text" in plan["prompt"] and plan["band_color"] == "#0B2A6F" and llm.calls[0][1] == 1


def _png():
    out = io.BytesIO()
    Image.new("RGB", (32, 32), (10, 20, 30)).save(out, "PNG")
    return out.getvalue()


@requires_db
def test_brand_art_makes_an_editable_design(member, api, monkeypatch, tmp_path):
    monkeypatch.setattr(images, "status", lambda: (True, ""))
    drawn = []

    def fake_generate(prompt, aspect="1:1", **_):
        drawn.append(prompt)
        out = io.BytesIO()
        Image.new("RGB", (1080, 1350), (20, 40, 90)).save(out, "PNG")
        return out.getvalue()

    monkeypatch.setattr(images, "generate", fake_generate)
    logo = upload(api, _logo(tmp_path / "minha-logo.png")).json()["asset"]
    job = api.post("/api/v2/images/brand-art", json={
        "prompt": "promoção de inverno da loja", "aspect_ratio": "4:5", "logo_asset_id": logo["id"],
        "headline": "Inverno com 20% off", "subtitle": "Só esta semana",
    })
    assert job.status_code == 202, job.text
    job = api.get(f"/api/v2/jobs/{job.json()['id']}").json()
    assert job["status"] == "succeeded", job
    assert "no text" in drawn[0]
    project = api.get(f"/api/v2/projects/{job['result']['project_id']}").json()
    assert project["kind"] == "design"
    layers = {layer["id"]: layer for layer in project["document"]["layers"]}
    assert set(layers) == {"fundo", "logo", "faixa", "titulo", "subtitulo"}
    assert layers["titulo"]["text"] == "Inverno com 20% off"
    assert layers["logo"]["asset_id"] != logo["id"]  # a transparent copy; the original is untouched
    assert abs(layers["logo"]["width"] / layers["logo"]["height"] - 2) < 0.02
    original = api.get(f"/api/v2/media/{logo['id']}").json()
    assert original["title"].startswith("minha-logo")
