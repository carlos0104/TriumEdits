import base64
import io

import pytest
from PIL import Image

from test.trium.conftest import requires_db
from trium import images


def _png(w=64, h=64):
    out = io.BytesIO()
    Image.new("RGB", (w, h), (34, 100, 252)).save(out, "JPEG")
    return out.getvalue()


class FakeResponse:
    def __init__(self, status, body):
        self.status_code, self._body = status, body

    def json(self):
        return self._body


class FakeSession:
    def __init__(self, response):
        self.response, self.calls = response, []

    def post(self, url, **kw):
        self.calls.append((url, kw))
        return self.response


def test_generate_calls_cloudflare_and_crops_to_format(monkeypatch):
    monkeypatch.setenv("CLOUDFLARE_ACCOUNT_ID", "conta")
    monkeypatch.setenv("CLOUDFLARE_API_TOKEN", "token")
    session = FakeSession(FakeResponse(200, {"success": True, "result": {"image": base64.b64encode(_png(100, 100)).decode()}}))
    data = images.generate("um café aconchegante", "9:16", session=session)
    url, kw = session.calls[0]
    assert url.endswith("/accounts/conta/ai/run/@cf/black-forest-labs/flux-1-schnell")
    assert kw["headers"]["Authorization"] == "Bearer token" and kw["json"]["steps"] == 4
    w, h = Image.open(io.BytesIO(data)).size
    assert abs(w / h - 9 / 16) < 0.03


@pytest.mark.parametrize(("status", "body", "text"), [
    (429, {}, "Limite grátis"),
    (401, {}, "recusou a chave"),
    (400, {"errors": [{"message": "daily free allocation limit exceeded"}]}, "Limite grátis"),
    (500, {"errors": [{"message": "boom"}]}, "boom"),
])
def test_generate_explains_failures(monkeypatch, status, body, text):
    monkeypatch.setenv("CLOUDFLARE_ACCOUNT_ID", "conta")
    monkeypatch.setenv("CLOUDFLARE_API_TOKEN", "token")
    with pytest.raises(images.ImageError, match=text):
        images.generate("x", session=FakeSession(FakeResponse(status, body)))


def test_status_without_keys(monkeypatch):
    monkeypatch.delenv("CLOUDFLARE_ACCOUNT_ID", raising=False)
    monkeypatch.delenv("CLOUDFLARE_API_TOKEN", raising=False)
    configured, reason = images.status()
    assert not configured and "Cloudflare" in reason


@requires_db
def test_generated_image_lands_in_library(member, api, monkeypatch):
    monkeypatch.delenv("CLOUDFLARE_ACCOUNT_ID", raising=False)
    assert api.post("/api/v2/images/generate", json={"prompt": "um café"}).status_code == 409
    monkeypatch.setenv("CLOUDFLARE_ACCOUNT_ID", "conta")
    monkeypatch.setenv("CLOUDFLARE_API_TOKEN", "token")
    monkeypatch.setattr(images, "generate", lambda prompt, aspect="1:1", **kw: images._fit(_png(80, 80), aspect))
    response = api.post("/api/v2/images/generate", json={"prompt": "Um café aconchegante!", "aspect_ratio": "1:1"})
    assert response.status_code == 201, response.text
    asset = response.json()["asset"]
    assert asset["kind"] == "image" and asset["title"].startswith("IA - Um café aconchegante")
    assert api.get("/api/v2/images/status").json()["configured"] is True
