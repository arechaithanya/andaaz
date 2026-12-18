from uuid import uuid4
from ..database import Session
from ..models import Recording, Recipe
from ..config import DATA
from ..providers.demo_transcriber import DemoTranscriber
from ..providers.local_transcriber import LocalTranscriber
from ..providers.demo_recipe_provider import DemoRecipeProvider
from ..providers.local_recipe_provider import LocalReviewProvider
from .storage_service import storage
from .audio_service import audio_source
from .video_service import extract_frames

def update(recording_id, **fields):
    with Session.begin() as db:
        record = db.get(Recording, recording_id)
        for key, value in fields.items():
            setattr(record, key, value)

def process_recording(recording_id):
    try:
        with Session() as db:
            rec = db.get(Recording, recording_id)
        path = storage.path(rec.storage_key)
        directory = DATA / "processing" / recording_id
        directory.mkdir(parents=True, exist_ok=True)
        update(recording_id, stage=2)
        audio = audio_source(path, rec.kind, directory, rec.mode)
        update(recording_id, stage=3)
        transcriber = DemoTranscriber() if rec.mode == "demo" else LocalTranscriber()
        transcript = transcriber.transcribe(audio, rec.language)
        update(recording_id, stage=4, transcript=transcript)
        frames, observations = extract_frames(path, directory) if rec.kind == "video" else ([], [])
        update(recording_id, stage=5, frames=frames)
        provider = DemoRecipeProvider() if rec.mode == "demo" else LocalReviewProvider()
        update(recording_id, stage=6)
        content = provider.extract(transcript, observations, {"dish": rec.dish, "description": rec.description})
        update(recording_id, stage=7)
        with Session.begin() as db:
            record = db.get(Recording, recording_id)
            recipe = Recipe(id=uuid4().hex, recording_id=recording_id, content=content.model_dump())
            db.add(recipe)
            record.recipe_id = recipe.id
            record.state = "complete"
    except Exception as exc:
        message = str(exc) if isinstance(exc, RuntimeError) else "Processing failed. Check the recording and try again."
        update(recording_id, state="error", error=message)
