from .base import RecipeProvider
from ..schemas import RecipeContent

class LocalReviewProvider(RecipeProvider):
    """Conservative fallback: capture speech verbatim; never infer directions or measurements."""
    def extract(self, transcript, observations, metadata):
        return RecipeContent(recipe_name=metadata["dish"] or "Untitled family recipe",
            description=metadata["description"], language=transcript["language"],
            original_transcript=transcript["text"], segments=transcript["segments"], observations=observations,
            english_transcript=transcript.get("english_transcript", ""), english_segments=transcript.get("english_segments", []),
            uncertainties=["Real speech transcription only. Review the transcript and manually enter ingredients, measurements, steps, timings and servings. No semantic AI extractor is configured."], mode="local")
