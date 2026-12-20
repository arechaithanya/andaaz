from uuid import uuid4

from fastapi import APIRouter, HTTPException, Request, Response
from fastapi.responses import FileResponse
from ..database import Session
from ..config import DATA
from ..services.cooking_guide import guide
from ..models import Recipe, Recording
from ..schemas import RecipeContent
from ..services.recipe_quality import refresh_review
from ..providers.text_translation import translate_telugu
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
        "recording": {"filename": rec.filename, "kind": rec.kind, "size": rec.size, "dish": rec.dish, "language": rec.language, "description": rec.description, "frames": rec.frames, "guide": guide(RecipeContent(**recipe.content), rec.frames)} if rec else None}

@router.get("")
def list_recipes():
    with Session() as db:
        return [serialize(db, r) for r in db.query(Recipe).filter_by(saved=True).order_by(Recipe.created_at.desc())]

@router.get("/{recipe_id}")
def detail(recipe_id: str):
    with Session() as db:
        return serialize(db, get(db, recipe_id))

@router.get("/{recipe_id}/frames/{index}")
def frame(recipe_id: str, index: int):
    with Session() as db:
        rec = db.get(Recording, get(db, recipe_id).recording_id)
        if rec is None or not 0 <= index < len(rec.frames):
            raise HTTPException(404, "Frame unavailable.")
        directory = DATA / "processing" / rec.id
        path = (directory / rec.frames[index]["filename"]).resolve()
        if path.parent != directory.resolve() or path.suffix != ".jpg" or not path.is_file():
            raise HTTPException(404, "Frame unavailable.")
        return FileResponse(path, media_type="image/jpeg", headers={"Cache-Control": "private, no-store"})


@router.put("/{recipe_id}")
def edit(recipe_id: str, content: RecipeContent):
    with Session.begin() as db:
        recipe = get(db, recipe_id)
        # Preserve source metadata; editing cannot relabel sample results as real analysis.
        new = content.model_dump()
        new["captions"] = recipe.content.get("captions", [])
        new["visual_evidence"] = recipe.content.get("visual_evidence", [])
        for key in ("mode", "original_transcript", "segments", "language"):
            new[key] = recipe.content[key]
        new["english_transcript"] = recipe.content.get("english_transcript", "")
        new["english_segments"] = recipe.content.get("english_segments", [])
        if "corrections" not in content.model_fields_set:
            new["corrections"] = recipe.content.get("corrections", [])
        if new["corrections"] and len(new["corrections"]) != len(new["segments"]):
            raise HTTPException(422, "Correct each segment without changing its timing.")
        if new["language"].startswith("te") and "transcript_quality" not in recipe.content:
            # Do not expose a legacy audio-to-English guess as text translation after an edit.
            new["english_transcript"] = ""
            new["english_segments"] = []
        if new["corrections"] != recipe.content.get("corrections", []):
            new["english_segments"] = []
            new["english_transcript"] = ""
            new["uncertainties"] = [note for note in new["uncertainties"] if note not in {
                "Some translations were withheld. Verify the original.",
                "Machine translation requires review against the original.",
                "Telugu text translation unavailable. Check the local translation model.",
                "Some Telugu translations unavailable. Check the local translation model.",
            }]
            if new["language"].split("-")[0] == "te" and new["mode"] == "local":
                source = [
                    {"text": text, "start": segment["start"], "end": segment["end"]}
                    if segment["text"] != text else segment
                    for segment, text in zip(new["segments"], new["corrections"])
                ]
                translated, warning = translate_telugu(source or new["segments"])
                new["english_segments"] = translated
                new["english_transcript"] = " ".join(s["text"] for s in translated)
                if warning and warning not in new["uncertainties"]:
                    new["uncertainties"].append(warning)
        if new["mode"] != "demo":
            reviewed = RecipeContent(**new)
            refresh_review(reviewed, RecipeContent(**recipe.content))
            new = reviewed.model_dump()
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
def pdf(recipe_id: str, request: Request):
    with Session() as db:
        content = serialize(db, get(db, recipe_id))
    document = recipe_pdf(content)
    archive = getattr(request.app.state, "pdf_archive", None)
    if archive:
        archive.mkdir(parents=True, exist_ok=True)
        path = archive / f"{recipe_id}-{uuid4().hex}.pdf"
        with path.open("xb") as output:
            output.write(document)
    return Response(document, media_type="application/pdf",
                    headers={"Content-Disposition": 'attachment; filename="andaaz-recipe.pdf"'})
