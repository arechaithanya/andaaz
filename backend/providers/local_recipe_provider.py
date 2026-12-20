from .base import RecipeProvider
from ..schemas import RecipeContent
from ..services.recipe_quality import extract
from ..services.supplementary import supplement

class LocalReviewProvider(RecipeProvider):
    def extract(self, transcript, observations, metadata):
        recipe = RecipeContent(recipe_name=metadata["dish"] or "Untitled family recipe",
            description=metadata["description"], language=transcript["language"],
            original_transcript=transcript["text"], segments=transcript["segments"], observations=observations,
            english_transcript=transcript.get("english_transcript", ""), english_segments=transcript.get("english_segments", []),
            captions=transcript.get("captions", []),
            uncertainties=list(transcript.get("warnings", [])), mode=metadata.get("mode", "local"))
        return supplement(extract(recipe))
