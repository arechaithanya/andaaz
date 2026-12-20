from typing import Literal
from pydantic import BaseModel, Field, ConfigDict

class Ingredient(BaseModel):
    name: str = Field(min_length=1, max_length=300)
    quantity: str | None = None
    unit: str | None = None
    confidence: Literal["low", "medium", "high"] = "low"
    source: str = "user"

class RecipeContent(BaseModel):
    model_config = ConfigDict(extra="forbid")
    recipe_name: str = Field(min_length=1, max_length=200)
    description: str = ""
    category: str = "Family recipes"
    ingredients: list[Ingredient] = Field(default_factory=list, max_length=200)
    preparation_time: str | None = None
    cooking_time: str | None = None
    servings: str | None = None
    instructions: list[str] = Field(default_factory=list, max_length=200)
    tips: list[str] = Field(default_factory=list)
    observations: list[str] = Field(default_factory=list)
    variations: list[str] = Field(default_factory=list)
    uncertainties: list[str] = Field(default_factory=list)
    language: str = ""
    original_transcript: str = ""
    segments: list[dict] = Field(default_factory=list)
    english_transcript: str = ""
    english_segments: list[dict] = Field(default_factory=list)
    mode: Literal["demo", "local", "aws"] = "demo"

class ProcessRequest(BaseModel):
    mode: Literal["demo", "local", "aws"] = "demo"
