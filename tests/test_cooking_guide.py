from unittest.mock import Mock

from backend.agents.recipe import Workflow, Vision
from backend.providers.local_recipe_provider import LocalReviewProvider
from backend.services.cooking_guide import guide, targets
from backend.services.video_service import sample_times


def test_transcribe_word_timing_preserves_before_milk_checkpoint():
    words = "गाजर को नरम होने तक भूनें। थोड़ा सा दूध डालें।".split()
    segments = [dict(text=w, start=i, end=i+.75) for i, w in enumerate(words)]
    recipe = LocalReviewProvider().extract(dict(segments=segments, language="hi-IN", text=" ".join(words)),
                                           [], dict(mode="aws", dish="Halwa", description=""))
    assert recipe.instructions == ["गाजर को नरम होने तक भूनें", "थोड़ा सा दूध डालें"]
    assert [i.name for i in recipe.ingredients] == ["गाजर", "दूध"]
    assert all(i.quantity is None for i in recipe.ingredients)
    assert recipe.ingredients[1].evidence_ids == [6]
    assert recipe.step_evidence[recipe.instructions[1]] == [6]
    flow = Workflow(recipe, Mock(), [(5.25, b"before"), (7.875, b"gesture")])
    flow.client.ask.return_value = Vision(observations=[
        dict(frame=0, visible="glossy"), dict(frame=1, visible="spoonful")])
    flow.visual()
    flow.refine()
    frames = [dict(seconds=t) for t in [0, 5.25, 7.875, 20]]
    moments = guide(flow.result, frames)
    assert moments[1]["source"] == 6
    assert moments[1]["quote"] == "थोड़ा सा दूध डालें।"
    assert [p["cues"] for p in moments[1]["photos"]] == [["glossy"], ["spoonful"]]
    assert any("spoon size" in h for h in moments[1]["hints"])
    assert all(i.quantity is None for i in flow.result.ingredients)
    assert guide(recipe, [dict(seconds=55)])[1]["photos"] == []
    assert {5.25, 7.875} <= set(targets(segments, "aws"))


def test_bounded_sampling_and_demo():
    segments = [dict(start=i, end=i+1, text="Add a little milk.") for i in range(200)]
    assert not targets(segments, "demo")
    times = sample_times(7200, targets(segments, "local"))
    assert 0.5 in times and len(times) <= 120 and times[-1] >= 7080
