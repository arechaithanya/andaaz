from unittest.mock import Mock

import pytest

from backend.agents.recipe import Analysis, Draft, Workflow
from backend.providers.local_recipe_provider import LocalReviewProvider
from backend.services.hindi import LOW_AUDIO


def workflow(text, language="hi", **flags):
    transcript = dict(text=text, language=language,
                      segments=[dict(text=text, start=3, end=8, **flags)])
    baseline = LocalReviewProvider().extract(transcript, [], dict(dish="", description=""))
    client = Mock()
    client.ask.side_effect = [Analysis(cooking=[0], unclear=[]),
                              Draft(ingredients=[0], instructions=[0], preparation=[], timing=[])]
    return Workflow(baseline, client)


def test_tentative_hindi_audio_reaches_model_without_upgrading_quality():
    text = "अब इसमें दो कप पानी और एक चम्मच नमक डालें।"
    flow = workflow(text, issue=LOW_AUDIO)
    flow.transcript()
    assert list(flow.lines) == [0]
    flow.extract()
    flow.validate()
    flow.refine()
    recipe = flow.result
    assert recipe.transcript_quality == "Poor transcription"
    assert recipe.instructions == [text]
    assert any(LOW_AUDIO in note for note in recipe.uncertainties)
    assert [(i.name, i.quantity, i.unit) for i in recipe.ingredients] == [
        ("पानी", "दो", "कप"), ("नमक", "एक", "चम्मच")]
    assert all(i.evidence_ids == [0] and i.confidence == "low" and
               i.quantity_status == "tentative" for i in recipe.ingredients)


def test_local_hindi_ingredients_keep_separate_measurements():
    recipe = workflow("१ चम्मच लाल मिर्च पाउडर, हल्दी और 2 टमाटर डालें।", "hi-IN").recipe
    assert [(i.name, i.quantity, i.unit) for i in recipe.ingredients] == [
        ("लाल मिर्च पाउडर", "१", "चम्मच"), ("हल्दी", None, None), ("टमाटर", "2", None)]


@pytest.mark.parametrize("text", ["अब इसे अच्छी तरह मिलाएं।", "नमक मत डालें।",
                                  "अगर पानी चाहिए तो डालें।", "नमकीन बनाएं।"])
def test_model_cannot_turn_a_sentence_into_food(text):
    flow = workflow(text)
    flow.transcript()
    flow.extract()
    flow.validate()
    flow.refine()
    assert not flow.result.ingredients


@pytest.mark.parametrize("language,text,review", [
    ("en", "Add salt.", False), ("te", "నీళ్ళు మరిగించండి", False),
    ("hi", "नमक डालें", True), ("hi", "[inaudible] नमक डालें", False),
    ("hi", "नमक नमक नमक", False)])
def test_other_quality_guards_still_apply(language, text, review):
    flow = workflow(text, language, issue=LOW_AUDIO, review=review)
    flow.transcript()
    flow.client.ask.assert_not_called()
    assert not flow.recipe.ingredients
