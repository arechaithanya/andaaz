from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient

from backend.main import app
from backend.providers import local_transcriber as local, text_translation as english
from backend.providers.local_recipe_provider import LocalReviewProvider
from backend.services.recipe_quality import validate_recipe


def draft(text, language="en", observations=None):
    return LocalReviewProvider().extract(
        {"text": text, "segments": [], "language": language},
        observations or [], {"dish": "", "description": ""})


@pytest.mark.parametrize("selected", ["te", "auto"])
def test_telugu_source_and_text_translation(monkeypatch, selected):
    text = "రెండు కప్పులు బియ్యం వేయాలి"
    segment = SimpleNamespace(text=text, start=1.5, end=4.2)
    model = Mock()
    model.supported_languages = ["en", "te"]
    model.detect_language.return_value = ("te", .93, [])
    model.transcribe.return_value = ([segment], SimpleNamespace(language="te"))
    monkeypatch.setattr(local, "TELUGU_MODEL", "whisper")
    monkeypatch.setattr(local.LocalTranscriber, "_load_model", lambda self: model)
    monkeypatch.setattr(local, "audio_chunks", lambda path: [(300, [1])])
    translate = Mock(return_value="Add two cups of rice")
    monkeypatch.setattr(english, "translate_text", translate)
    t = local.LocalTranscriber().transcribe("unused", selected)
    assert model.detect_language.called == (selected == "auto")
    opts = model.transcribe.call_args.kwargs
    assert opts["language"] == "te" and opts["task"] == "transcribe"
    assert opts["vad_filter"] and not opts["condition_on_previous_text"]
    translate.assert_called_once_with(text)
    assert t["text"] == text and t["language"] == "te"
    assert t["english_transcript"] == "Add two cups of rice"
    assert t["segments"][0]["start"] == t["english_segments"][0]["start"] == 301.5
    assert t["segments"][0]["end"] == 304.2
    recipe = LocalReviewProvider().extract(t, [], {"dish": "", "description": ""})
    assert recipe.ingredients[0].name == "బియ్యం"
    assert recipe.ingredients[0].quantity == "రెండు"


def test_ctc_and_silent_input(monkeypatch):
    model = Mock()
    model.detect_language.return_value = ("te", .9, [])
    monkeypatch.setattr(local.LocalTranscriber, "_load_model", lambda self: model)
    monkeypatch.setattr(local, "audio_chunks", lambda path: [(0, [0])])
    monkeypatch.setattr(local, "TELUGU_MODEL", "indicconformer")
    monkeypatch.setattr(local, "load_ctc", lambda: object())
    monkeypatch.setattr(local, "speech_segments", lambda *args: [])
    with pytest.raises(RuntimeError, match="No speech"):
        local.LocalTranscriber().transcribe("test", "te")
    model.transcribe.assert_not_called()


def test_measurement_specificity_and_repeated_translation(monkeypatch):
    for wrong in ("one tablespoon rice", "one spoon rice rice rice"):
        monkeypatch.setattr(english, "translate_text", lambda _: wrong)
        lines, warning = english.translate_telugu([dict(start=0, end=1, text="వన్ స్పూన్ బియ్యం")])
        assert warning and lines[0]["uncertain"] and wrong not in lines[0]["text"]


def test_bad_telugu_is_never_translated(monkeypatch):
    translator = Mock()
    monkeypatch.setattr(english, "translate_text", translator)
    text = "PAKAM PAKAM PAKAM PIP"
    output, warning = english.translate_telugu([dict(start=0, end=3, text=text)])
    translator.assert_not_called()
    assert warning and output[0]["uncertain"]
    recipe = draft(text, "te")
    assert recipe.quality == "Poor transcription"
    assert not recipe.instructions and not recipe.ingredients


def test_translation_does_not_change_numbers(monkeypatch):
    monkeypatch.setattr(english, "translate_text", lambda _: "Add 3 cups of water")
    output, warning = english.translate_telugu([dict(start=0, end=1, text="2 కప్పులు నీరు")])
    assert warning and output[0]["text"].startswith(english.UNCLEAR) and "3 cups" not in output[0]["text"]


@pytest.mark.parametrize("second,reason", [(1,"Conflicting"),(2,"Repeated")])
def test_distinct_mentions(second, reason):
    r = draft(f"Add 2 spoons of pepper. Then add {second} spoons of pepper.")
    assert [i.quantity for i in r.ingredients] == ["2", str(second)]
    assert any(reason in note for note in r.validation_notes)
    assert r.quality == "Needs review"


def test_uncertainty_visual_separation_and_unsupported_steps():
    r = draft("Add salt. Maybe fry for a few minutes.", observations=["Visible butter"])
    assert [(i.name, i.quantity) for i in r.ingredients] == [("salt", None)]
    assert "Quantity not specified" in str(r.validation_notes)
    assert "Maybe fry" in str(r.uncertainties) and not r.frying
    r.instructions.append("Boil for 45 minutes")
    validate_recipe(r)
    assert "45 minutes" in str(r.validation_notes)


def test_supported_steps():
    r = draft("Recipe: Rice. Wash rice. Add 2 cups of rice. Cook for 10 minutes on low heat. Serve warm.")
    assert r.recipe_name == "Rice" and r.preparation_steps == ["Wash rice"]
    assert r.cooking_time == "10 minutes" and r.heat == ["low heat"]
    assert r.serving_suggestions == ["Serve warm"]
    assert r.quality == "High confidence"
    r = draft("Pressure cook for 3 whistles. Fry until brown.")
    assert r.pressure_cooking and r.frying and r.quality == "Needs review"


def test_telugu_cooking_fields_and_unverified_duration():
    r = draft("బియ్యం కడిగి కలపండి. మూడు విజిల్స్ వచ్చే వరకు ఉడికించాలి. తక్కువ మంట మీద వేయించాలి.", "te")
    assert r.pressure_cooking and r.frying and r.heat
    assert r.quality == "Needs review"


def test_preserve_original_on_edit(monkeypatch):
    monkeypatch.setattr(english, "translate_text", lambda text: "Add water")
    original = "అన్నం వేయాలి"
    monkeypatch.setattr(local.LocalTranscriber, "transcribe", lambda *a: {
        "text": original, "segments": [dict(text=original, start=1, end=3)], "language": "te"})
    with TestClient(app) as client:
        rid = client.post("/api/upload", files={"file": ("test.wav", b"RIFF1234WAVE", "audio/wav")}).json()["recording_id"]
        client.post("/api/process/" + rid, json={"mode":"local"})
        url = "/api/recipes/" + client.get("/api/status/" + rid).json()["recipe_id"]
        content = {k:v for k,v in client.get(url).json().items() if k not in {"recording","id","saved","created_at"}}
        content.update(segments=[], original_transcript="overwritten", corrections=["నీరు వేయాలి"],
                       preparation_steps=["Wash"], cooking_time="5 minutes")
        updated = client.put(url, json=content).json()
        assert updated["segments"][0]["start"] == 1 and updated["original_transcript"] == original
        assert updated["corrections"] == ["నీరు వేయాలి"]
        assert client.post(url + "/save").json()["saved"]
        assert client.get(url + "/pdf").content.startswith(b"%PDF")
