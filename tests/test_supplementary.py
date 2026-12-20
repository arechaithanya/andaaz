from backend.providers.local_recipe_provider import LocalReviewProvider
from backend.services.video_service import sample_times


def test_caption_and_translation_recover_measures_and_steps():
    text = "नमक डालें।"
    recipe = LocalReviewProvider().extract(dict(
        text=text, language="hi", segments=[dict(start=0, end=2, text=text)],
        english_segments=[dict(start=0, end=2, text="Add half cup boiled chole and potato.")],
        captions=[dict(start=21.5, text="Coriander Powder - 1tsp"),
                  dict(start=23.5, text="Chole Masala - 1tbsp"),
                  dict(start=33, text="Cover & Cook it for 8 mins on medium flame")]),
        [], dict(dish="Chole", description="", mode="local"))
    items = {i.name: i for i in recipe.ingredients}
    assert items["chickpeas"].quantity == "half"
    assert items["coriander powder"].unit == "tsp"
    assert items["chole masala"].quantity == "1"
    assert len([i for i in recipe.ingredients if i.name in {"salt", "नमक"}]) == 1
    assert all(i.confidence == "low" for i in items.values())
    assert any("8 mins" in s and "Caption 33s" in s for s in recipe.instructions)
    assert recipe.original_transcript == text


def test_dense_sampling_covers_end_of_short_video():
    times = sample_times(42.8, [1.25, 15.7, 40.2])
    assert len(times) <= 120 and times[-1] >= 42.5


def test_ocr_caption_does_not_use_stray_number_as_quantity():
    from backend.schemas import RecipeContent
    from backend.services.supplementary import supplement
    recipe = RecipeContent(recipe_name="Chole", mode="local", language="hi",
                           captions=[dict(start=21, text="4 Coriander Powder - itsp")])
    item = supplement(recipe).ingredients[0]
    assert (item.name, item.quantity, item.unit) == ("coriander powder", "1", "tsp")
    assert item.confidence == "low"
