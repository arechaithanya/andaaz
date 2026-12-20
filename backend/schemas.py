from typing import Literal
from pydantic import BaseModel, Field, ConfigDict

class Ingredient(BaseModel):
    name: str = Field(min_length=1, max_length=300)
    quantity: str | None = None
    unit: str | None = None
    confidence: Literal["low", "medium", "high"] = "low"
    evidence_ids: list[int] = Field(default_factory=list)
    quantity_status: Literal["confirmed", "tentative", "unknown"] = "unknown"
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
    step_evidence: dict[str, list[int]] = Field(default_factory=dict)
    instructions: list[str] = Field(default_factory=list, max_length=200)
    tips: list[str] = Field(default_factory=list)
    captions: list[dict] = Field(default_factory=list)
    visual_evidence: list[dict] = Field(default_factory=list)
    observations: list[str] = Field(default_factory=list)
    variations: list[str] = Field(default_factory=list)
    uncertainties: list[str] = Field(default_factory=list)
    cuisine: str = ""
    preparation_steps: list[str] = Field(default_factory=list)
    heat: list[str] = Field(default_factory=list)
    pressure_cooking: list[str] = Field(default_factory=list)
    frying: list[str] = Field(default_factory=list)
    serving_suggestions: list[str] = Field(default_factory=list)
    corrections: list[str] = Field(default_factory=list)
    validation_notes: list[str] = Field(default_factory=list)
    quality: str = "Needs review"
    transcript_quality: str = "Needs review"
    language: str = ""
    original_transcript: str = ""
    segments: list[dict] = Field(default_factory=list)
    english_transcript: str = ""
    english_segments: list[dict] = Field(default_factory=list)
    mode: Literal["demo", "local", "aws"] = "demo"

class ProcessRequest(BaseModel):
    recipe_provider: Literal["local", "ollama"] | None = None
    mode: Literal["demo", "local", "aws"] = "demo"
