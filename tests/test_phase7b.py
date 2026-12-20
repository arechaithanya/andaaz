"""Offline evidence and orchestration regressions. No network or live models."""
from unittest.mock import Mock

import pytest

from backend.agents.chunks import LIMIT, size
from backend.agents.recipe import Analysis, Draft, Workflow
from backend.providers.local_recipe_provider import LocalReviewProvider
from backend.services.recipe_quality import refresh_review


def draft(*lines):
    return LocalReviewProvider().extract(
        dict(text=" ".join(lines), language="en", segments=[
            dict(text=line, start=i, end=i+1) for i, line in enumerate(lines)]),
        ["Visible eggs"], dict(dish="", description=""))


def test_long_and_partial_failure():
    lines = [f"Add {i+1} grams of sugar." for i in range(145)]
    job = Workflow(draft(*lines), Mock())
    seen = []
    def ask(task, rows, schema):
        assert size(rows) <= LIMIT
        ids = [x["id"] for x in rows]
        for row in rows:
            assert row["start"] == row["id"] and row["speech"] == lines[row["id"]]
        if schema is Analysis:
            seen.append(ids)
            if len(seen) == 2:
                raise TimeoutError()
            return Analysis(cooking=ids, unclear=[])
        return Draft(ingredients=ids+[999], instructions=[], preparation=[], timing=[])
    job.client.ask.side_effect = ask
    job.transcript()
    job.extract()
    job.validate()
    job.refine()
    assert set().union(*map(set, seen)) == set(range(145))
    assert all(a[-1] == b[0] for a,b in zip(seen,seen[1:]))
    assert len(job.result.ingredients) == 145
    assert len(job.draft.ingredients) == len(set(job.draft.ingredients))
    assert 999 not in job.draft.ingredients and 144 in job.draft.ingredients
    assert "unavailable" in str(job.notes) and "Unsupported" in str(job.notes)
    assert job.result.quality == "Needs review"


def test_large_individual_segment():
    text = " ".join(f"Ingredient number {i}." for i in range(600))
    job = Workflow(draft(text), Mock())
    received = {}
    def ask(task, rows, schema):
        assert size(rows) <= LIMIT
        for row in rows:
            assert row["segment"] == 0
            received[row["id"]] = row["speech"]
        return Analysis(cooking=list(x["id"] for x in rows), unclear=[])
    job.client.ask.side_effect = ask
    job.transcript()
    assert "".join(received.values()) == text
    assert job.recipe.original_transcript == text


def test_overlap_boundary_and_citations():
    r = draft("Add 2 1/2 cups of", "rice and half a cup of milk.", "Cook 10–15 minutes.")
    assert [(x.name,x.quantity) for x in r.ingredients] == [("rice","2 1/2"),("milk","1/2")]
    assert all(i.evidence_ids == [0,1] and i.quantity_status=="confirmed" for i in r.ingredients)
    assert list(r.step_evidence.values()) == [[0,1],[2]]
    assert r.cooking_time == "10–15 minutes"


def test_repeated_and_conflicting():
    r = draft("Add 1 cup milk.", "Add 1 cup milk.", "Add 2 cups milk.", "Cook 5 minutes.", "Cook 5 minutes.")
    assert [(i.quantity,i.evidence_ids) for i in r.ingredients] == [("1",[0,1]), ("2",[2])]
    assert all(i.quantity_status=="tentative" for i in r.ingredients)
    assert r.instructions.count("Cook 5 minutes") == 1
    assert "Conflicting" in str(r.validation_notes)


def test_conversational_ingredients():
    r = draft("We're going to do equal parts of all-purpose flour and pasta flour.",
              "We're going to do two cups of each.", "We're going to add our salt and pepper.",
              "We're just going to add", "some frozen peas.")
    assert [i.name for i in r.ingredients] == ["all-purpose flour","pasta flour","salt","pepper","frozen peas"]
    assert all(x.quantity_status=="unknown" for x in r.ingredients)
    assert "two cups of each" in str(r.uncertainties)
    assert r.quality != "High confidence"


@pytest.mark.parametrize("text", ["Use a fork.", "Add a really nice color.", "So with each one.",
    "Then once you have each one.", "The other half.", "Do not add eggs.", "Maybe add eggs.",
    "Add [unclear] eggs.", "Add eggs?", "Use a bench scraper."])
def test_false_positives(text):
    assert not draft(text).ingredients


def test_manual_reassociation():
    old = draft("Add 1 cup rice and 2 cups water.", "Cook 5 minutes.")
    edited = old.model_copy(deep=True)
    edited.ingredients[0].quantity = "2"
    edited.instructions = ["Cook 45 minutes"]
    refresh_review(edited, old)
    assert not edited.ingredients[0].evidence_ids
    assert edited.ingredients[0].quantity_status == "tentative"
    assert edited.step_evidence == {"Cook 45 minutes":[]}
    assert edited.quality == "Needs review"
