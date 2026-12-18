from .base import RecipeProvider
from ..schemas import RecipeContent, Ingredient

class DemoRecipeProvider(RecipeProvider):
    def extract(self, transcript, observations, metadata):
        return RecipeContent(recipe_name="Demo · Cumin rice", description="An illustrative sample, not a recipe extracted from your recording.",
            category="Rice", ingredients=[
                Ingredient(name="Rice", quantity="1/2", unit="cup", confidence="high", source="sample transcript"),
                Ingredient(name="Ghee", confidence="low", source="sample transcript"),
                Ingredient(name="Cumin", confidence="low", source="sample transcript")],
            instructions=["Wash the rice.", "Add a little ghee and cumin.", "Cook until the rice is soft."],
            observations=observations, uncertainties=["Ghee and cumin measurements are unspecified.", "Water quantity, cooking time, preparation time and servings are unknown."],
            language="en", original_transcript=transcript["text"], mode="demo")
