import uuid

import pytest
from pydantic import ValidationError

from trium.project_format import ProjectDocument, new_document


def _clip(clip_id, start, duration, asset_id=None):
    return {
        "id": clip_id,
        "type": "video",
        "asset_id": str(asset_id or uuid.uuid4()),
        "start": start,
        "duration": duration,
    }


def test_new_document_has_reels_canvas_and_default_tracks():
    doc = new_document("9:16")
    assert (doc.canvas.width, doc.canvas.height) == (1080, 1920)
    assert [t.kind for t in doc.tracks] == ["video", "overlay", "audio", "captions"]
    assert doc.duration == 0


def test_round_trips_through_json_and_lists_assets():
    asset = uuid.uuid4()
    doc = new_document("16:9").model_dump(mode="json")
    doc["tracks"][0]["clips"] = [_clip("c1", 0, 2, asset), _clip("c2", 2, 3, asset)]
    doc["tracks"][0]["transitions"] = [{"kind": "crossfade", "after_clip_id": "c1", "duration": 0.5}]
    doc["tracks"][3]["clips"] = [{"id": "t1", "type": "text", "text": "Olá", "start": 0, "duration": 1}]

    parsed = ProjectDocument.model_validate(doc)
    assert parsed.duration == 5
    assert parsed.asset_ids() == {asset}
    assert ProjectDocument.model_validate_json(parsed.model_dump_json()) == parsed


@pytest.mark.parametrize(
    "mutate",
    [
        lambda d: d["tracks"][0].update(clips=[_clip("c1", 0, 3), _clip("c2", 2, 3)]),  # overlap
        lambda d: d["tracks"][0].update(clips=[_clip("c1", 0, 1)], transitions=[{"kind": "fade", "after_clip_id": "zz", "duration": 1}]),
        lambda d: d["tracks"][1].update(id="video-1"),  # duplicate track id
        lambda d: d["tracks"][0].update(clips=[_clip("c1", 0, 0)]),  # zero duration
        lambda d: d.update(unexpected=True),  # unknown fields are rejected
    ],
)
def test_rejects_invalid_documents(mutate):
    doc = new_document().model_dump(mode="json")
    mutate(doc)
    with pytest.raises(ValidationError):
        ProjectDocument.model_validate(doc)
