import pytest
from backend.providers.local_recipe_provider import LocalReviewProvider
from backend.services.recipe_quality import refresh_review


def draft(text, lang="en", segments=None):
    return LocalReviewProvider().extract({"text": text, "language": lang, "segments": segments or []},
                                         [], {"dish": "", "description": ""})


@pytest.mark.parametrize("expression,expected", [
    ("10 to 15 minutes", "10–15 minutes"), ("10-15 minutes", "10–15 minutes"),
    ("1 to 2 hours", "1–2 hours"), ("30–40 seconds", "30–40 seconds"),
    ("1.5 to 2 hours", "1.5–2 hours"),
])
def test_range(expression, expected):
    r = draft(f"Cook for {expression}.")
    assert r.cooking_time == expected
    assert expression in r.instructions[0]
    assert not any("Verify cooking duration" in w for w in r.validation_notes)


@pytest.mark.parametrize("spoken,qty,unit", [
    ("half a cup", "1/2", "cup"), ("quarter teaspoon", "1/4", "teaspoon"),
    ("three-quarters of a cup", "3/4", "cup"), ("1/2 cup", "1/2", "cup"),
    ("1.5 cups", "1.5", "cups"), ("2 1/2 cups", "2 1/2", "cups"),
])
def test_quantity(spoken, qty, unit):
    r = draft(f"Add {spoken} of milk.")
    assert [(i.name,i.quantity,i.unit) for i in r.ingredients] == [("milk",qty,unit)]
    assert not any("Verify milk" in w for w in r.validation_notes)


@pytest.mark.parametrize("text,expected", [
    ("Add 1 cup of rice and 2 cups of water.", [("rice","1","cup"),("water","2","cups")]),
    ("Add half a cup of milk and quarter teaspoon of sugar.", [("milk","1/2","cup"),("sugar","1/4","teaspoon")]),
    ("Add salt and 1.5 cups of water.", [("salt",None,None),("water","1.5","cups")]),
    ("Add 2 1/2 cups of flour and salt.", [("flour","2 1/2","cups"),("salt",None,None)]),
    ("Add 1 cup rice, 2 cups water, and 3 spoons oil.", [("rice","1","cup"),("water","2","cups"),("oil","3","spoons")]),
])
def test_independent_measures(text, expected):
    assert [(i.name,i.quantity,i.unit) for i in draft(text).ingredients] == expected


@pytest.mark.parametrize("qty,warning", [("2","Repeated"),("1","Conflicting")])
def test_same_ingredient(qty, warning):
    r = draft(f"Add 2 spoons of pepper and {qty} spoons of pepper.")
    assert [i.quantity for i in r.ingredients] == ["2", qty]
    assert any(warning in w for w in r.validation_notes)


def test_mixed_ingredients():
    r = draft("ఒక కప్పు rice మరియు రెండు కప్పులు water వేయాలి.", "te")
    assert [(i.name, i.quantity) for i in r.ingredients] == [("rice","ఒక"), ("water","రెండు")]


@pytest.mark.parametrize("source,english", [
    ("నీళ్ళు మరిగించండి.", "Boil the water."),
    ("రెండు కప్పులు coconut milk వేయాలి.", "Add two cups of coconut milk."),
    ("మూడు విజిల్స్ వచ్చే వరకు ఉడికించాలి.", "Pressure cook for three whistles."),
])
def test_clear_translation(source, english):
    from backend.providers.text_translation import translate_telugu
    segment = {"start": 1, "end": 4, "text": source}
    output, warning = translate_telugu([segment])
    assert output[0]["text"] == english and not warning
    assert segment["text"] == source
    flagged, warning = translate_telugu([{**segment, "review": True}])
    assert warning and flagged[0]["uncertain"] and flagged[0]["text"] != english


@pytest.mark.parametrize("phrase", ["about half a cup", "one and a half cups", "1 to 2 cups"])
def test_uncertain_amount_retains_source(phrase):
    r = draft(f"Add {phrase} of milk.")
    if phrase == "1 to 2 cups":
        assert [(x.name, x.quantity, x.unit, x.quantity_status) for x in r.ingredients] == [
            ("milk", "1 to 2", "cups", "tentative")]
    else:
        assert not r.ingredients
    assert phrase in r.original_transcript and phrase in str(r.uncertainties)


def test_corrected_conflict_through_api(monkeypatch):
    from backend.main import app
    from backend.providers.local_transcriber import LocalTranscriber
    from fastapi.testclient import TestClient

    lines = ["Wash rice.", "Add 1 cup of rice.", "Add 2 cups of rice.", "Cook for 10 to 15 minutes."]
    segments = [dict(start=i, end=i+1, text=text) for i, text in enumerate(lines)]
    monkeypatch.setattr(LocalTranscriber, "transcribe", lambda *args: {
        "text": " ".join(lines), "language":"en", "segments":segments})
    with TestClient(app) as client:
        rid = client.post("/api/upload", files={"file":("x.wav",b"RIFF1234WAVE","audio/wav")}).json()["recording_id"]
        client.post("/api/process/" + rid, json={"mode":"local"})
        url = "/api/recipes/" + client.get("/api/status/" + rid).json()["recipe_id"]
        original = client.get(url).json()
        assert "Conflicting" in str(original["validation_notes"])
        data = {k:v for k,v in original.items() if k not in {"recording","id","saved","created_at"}}
        data["corrections"] = lines.copy()
        data["corrections"][2] = "Add 2 cups of water."
        data["instructions"][1] = "Add 2 cups of water"
        data["ingredients"][1].update(name="water", source="user")
        edited = client.put(url, json=data).json()
        assert edited["validation_notes"] == []
        assert edited["quality"] == "High confidence"
        assert all(i["confidence"] == "medium" for i in edited["ingredients"])
        assert edited["segments"] == segments and edited["original_transcript"] == " ".join(lines)
        assert client.post(url + "/save").json()["saved"]
        assert client.get(url + "/pdf").content.startswith(b"%PDF")
        data["ingredients"][1]["quantity"] = "8"
        edited = client.put(url, json=data).json()
        assert edited["quality"] == "Needs review"
        assert edited["ingredients"][1]["confidence"] == "low"


def test_correction_refresh():
    raw = "maybe cook for a while"
    r = draft(raw, segments=[dict(text=raw, start=0, end=3, review=True)])
    assert r.uncertainties
    changed = r.model_copy(deep=True)
    changed.corrections = ["Cook for 10 to 15 minutes."]
    changed.instructions = ["Cook for 10 to 15 minutes"]
    changed.cooking_time = "10–15 minutes"
    changed.uncertainties.append("Check serving size.")
    refresh_review(changed, r)
    assert changed.uncertainties == ["Check serving size."]
    assert changed.original_transcript == raw and changed.segments == r.segments
    assert changed.transcript_quality == "No obvious issues"
    assert not any("duration" in note or "Tentative" in note for note in changed.validation_notes)
    assert "No clear ingredients identified." in changed.validation_notes
