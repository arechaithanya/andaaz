"""Local Telugu reliability checks. No model downloads or AWS credentials."""
from unittest.mock import Mock

import pytest

from backend.agents.recipe import Workflow, Analysis, Draft
from backend.providers import local_transcriber as local, text_translation
from backend.providers.local_recipe_provider import LocalReviewProvider
from backend.providers.telugu import review_parts
from backend.services.pdf_service import recipe_pdf
from backend.services.recipe_quality import refresh_review
from backend.services.speech_quality import AI_REVIEW_NOTE, issue, translation_risk


def draft(segments):
    return LocalReviewProvider().extract(
        dict(language="te", segments=segments, text=" ".join(s["text"] for s in segments)),
        [], dict(dish="", description=""))


def segment(text, start=0, end=2, **extra):
    return dict(text=text, start=start, end=end, **extra)


def test_long_corrupt_passage_outweighs_two_short_passages():
    segments = [segment("నీళ్ళు మరిగించండి"), segment("బియ్యం కడిగి కలపండి", 2, 4),
                segment("అన్నం \ufffd", 4, 31)]
    recipe = draft(segments)
    assert recipe.quality == recipe.transcript_quality == "Poor transcription"
    assert "U+FFFD" in str(recipe.uncertainties)
    recipe.uncertainties.append(AI_REVIEW_NOTE)
    corrected = recipe.model_copy(deep=True)
    corrected.corrections = [s["text"] for s in segments[:2]] + ["నీళ్ళు మరిగించండి"]
    refresh_review(corrected, recipe)
    assert corrected.transcript_quality != "Poor transcription"
    assert AI_REVIEW_NOTE not in corrected.uncertainties
    assert "U+FFFD" not in str(corrected.uncertainties)
    assert corrected.segments == segments and "\ufffd" in corrected.original_transcript


def test_whisper_failure_pattern(monkeypatch):
    segments = [segment("ఇరోసిన్టలో మటం చోప్ చో్తనా.", .08, 2.12),
                segment("హాఫ కిలో మటం మట్ం చొప్", 2.12, 32.12),
                segment("అతే జే \ufffd", 32.12, 59.35, issue="Empty or repetitive speech")]
    model = Mock()
    monkeypatch.setattr(text_translation, "translate_text", model)
    translations, warning = text_translation.translate_telugu(segments)
    assert warning and all(t["uncertain"] for t in translations)
    assert [t["start"] for t in translations] == [.08, 2.12, 32.12]
    recipe = draft(segments)
    assert not recipe.ingredients and not recipe.instructions
    assert recipe.transcript_quality == "Poor transcription"
    job = Workflow(recipe, model)
    job.transcript()
    job.extract()
    model.assert_not_called()
    model.ask.assert_not_called()
    assert not job.lines


def test_non_recipe_intro_is_not_evidence(monkeypatch):
    intro = segment("ఈ రోజు మా ఇంట్లో అందరికీ స్వాగతం")
    translate = Mock(return_value="It is the Matam Chop Chhota in Irosinta.")
    monkeypatch.setattr(text_translation, "translate_text", translate)
    output, warning = text_translation.translate_telugu([intro])
    assert warning and output[0]["text"] == text_translation.UNCLEAR
    translate.assert_not_called()
    job = Workflow(draft([intro, segment("నీళ్ళు మరిగించండి", 2, 4)]), Mock())
    job.client.ask.return_value = Analysis(cooking=[1], unclear=[])
    job.transcript()
    assert list(job.lines) == [1]
    job.draft = Draft(ingredients=[0], timing=[0], preparation=[0], instructions=[0])
    job.validate()
    job.refine()
    assert not job.result.ingredients and not job.result.cooking_time
    assert intro["text"] not in job.result.instructions
    assert "Unsupported" in str(job.result.uncertainties)


def test_untrusted_neural_translation_is_never_recipe_evidence(monkeypatch):
    source = segment("అన్నం వేయాలి")
    monkeypatch.setattr(text_translation, "translate_text", lambda text: "Add butter")
    rendered, warning = text_translation.translate_telugu([source])
    assert rendered[0]["uncertain"] and warning
    recipe = draft([source])
    recipe.english_segments = rendered
    job = Workflow(recipe, Mock())
    job.client.ask.return_value = Analysis(cooking=[0], unclear=[])
    job.transcript()
    assert "butter" not in str(job.passages()) and "butter" not in str(recipe.ingredients)


def test_preserve_conflicts_and_tentative_measures():
    recipe = draft([segment("ఒక కప్పు rice వేయాలి", review=True),
                    segment("రెండు కప్పులు rice వేయాలి", 2, 4, review=True)])
    assert [i.quantity for i in recipe.ingredients] == ["ఒక", "రెండు"]
    assert all(i.confidence == "low" for i in recipe.ingredients)
    assert "Conflicting" in str(recipe.validation_notes)


def test_review_boundary_uses_ctc_time_and_keeps_words():
    line = "ఈ రోజు మన ఇంట్లో ఒక కప్పు బియ్యం వేయాలి"
    group = [(i * 5, word, []) for i, word in enumerate(line.split())]
    item = segment(line, 300, 304, review=True, token_score=.52)
    parts = review_parts(item, group, 300, .1)
    assert " ".join(s["text"] for s in parts) == line
    assert parts[0]["end"] == parts[1]["start"] == 302
    assert all(s["review"] for s in parts)
    assert (parts[0]["start"], parts[-1]["end"]) == (300, 304)


def test_tentative_measure_survives_malformed_introduction():
    line = "ఈ రజు ఇంట్లో చేస్తుాయి హాఫ్ కిలో మటన్"
    group = [(i * 5, word, []) for i, word in enumerate(line.split())]
    original = segment(line, 0, 4, review=True, token_score=.46, issue=issue(line, "te"))
    parts = review_parts(original, group, 0, .1)
    assert len(parts) == 2 and parts[0]["issue"] and not parts[1].get("issue")
    recipe = draft(parts)
    assert recipe.original_transcript == line
    assert [(i.quantity, i.unit, i.confidence) for i in recipe.ingredients] == [("హాఫ్", "కిలో", "low")]
    assert recipe.quality == "Poor transcription"


def test_explicit_telugu_does_not_require_whisper_weights(monkeypatch):
    monkeypatch.setattr(local, "TELUGU_MODEL", "indicconformer")
    load = Mock(side_effect=RuntimeError("weights unavailable"))
    monkeypatch.setattr(local.LocalTranscriber, "_load_model", load)
    monkeypatch.setattr(local, "audio_chunks", lambda path: [(0, [0])])
    monkeypatch.setattr(local, "load_ctc", lambda: object())
    monkeypatch.setattr(local, "speech_segments", lambda *args: [segment("నీళ్ళు మరిగించండి")])
    assert local.LocalTranscriber().transcribe("unused", "te")["text"] == "నీళ్ళు మరిగించండి"
    load.assert_not_called()


def test_explicit_water_instruction_stays_verbatim():
    words = "నీళ్ళు మరిగించండి"
    clear = draft([segment(words)])
    assert clear.instructions == [words] and clear.cooking_time is None
    assert not draft([segment(words, review=True)]).instructions
    assert not draft([segment(words + "?")]).instructions


def test_replacement_characters_never_become_evidence():
    assert "U+FFFD" in issue("నీరు\ufffd", "te")
    assert translation_risk("నీరు", "Add \ufffd water")


def test_pdf_empty_sections_and_visible_damage():
    pymupdf = pytest.importorskip("pymupdf")
    recipe = draft([segment("నీరు \ufffd")])
    with pymupdf.open(stream=recipe_pdf(recipe.model_dump()), filetype="pdf") as pdf:
        rendered = " ".join(page.get_text() for page in pdf)
    assert "No verified ingredients available" in rendered
    assert "No verified cooking instructions available" in rendered
    assert "[unreadable]" in rendered and "\ufffd" in recipe.original_transcript
