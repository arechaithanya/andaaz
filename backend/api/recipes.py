from fastapi import APIRouter, HTTPException, Response
from ..database import Session
from ..models import Recipe, Recording
from ..schemas import RecipeContent
from ..services.pdf_service import recipe_pdf

router = APIRouter(prefix="/api/recipes")

def get(db, recipe_id):
    recipe = db.get(Recipe, recipe_id)
    if recipe is None:
        raise HTTPException(404, "Recipe not found.")
    return recipe

def serialize(db, recipe):
    rec = db.get(Recording, recipe.recording_id)
    return {**recipe.content, "id": recipe.id, "saved": recipe.saved, "created_at": recipe.created_at,
        "recording": {"filename": rec.filename, "kind": rec.kind, "size": rec.size, "dish": rec.dish, "language": rec.language, "description": rec.description, "frames": rec.frames} if rec else None}

@router.get("")
def list_recipes():
    with Session() as db:
        return [serialize(db, r) for r in db.query(Recipe).filter_by(saved=True).order_by(Recipe.created_at.desc())]

@router.get("/{recipe_id}")
def detail(recipe_id: str):
    with Session() as db:
        return serialize(db, get(db, recipe_id))

@router.put("/{recipe_id}")
def edit(recipe_id: str, content: RecipeContent):
    with Session.begin() as db:
        recipe = get(db, recipe_id)
        # Preserve source metadata; editing cannot relabel sample results as real analysis.
        new = content.model_dump()
        for key in ("mode", "original_transcript", "segments", "language"):
            new[key] = recipe.content[key]
        new["english_transcript"] = recipe.content.get("english_transcript", "")
        new["english_segments"] = recipe.content.get("english_segments", [])
        recipe.content = new
        return serialize(db, recipe)

@router.post("/{recipe_id}/save")
def save(recipe_id: str):
    with Session.begin() as db:
        recipe = get(db, recipe_id)
        recipe.saved = True
        return serialize(db, recipe)

@router.delete("/{recipe_id}", status_code=204)
def delete(recipe_id: str):
    with Session.begin() as db:
        recipe = get(db, recipe_id)
        rec = db.get(Recording, recipe.recording_id)
        if rec:
            rec.recipe_id = None
            rec.state = "deleted"
        db.delete(recipe)
    return Response(status_code=204)

@router.get("/{recipe_id}/pdf")
def pdf(recipe_id: str):
    with Session() as db:
        recipe = get(db, recipe_id)
        return Response(recipe_pdf(recipe.content), media_type="application/pdf", headers={"Content-Disposition": 'attachment; filename="andaaz-recipe.pdf"'})
