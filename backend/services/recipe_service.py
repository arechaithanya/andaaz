from uuid import uuid4
from ..database import Session
from ..models import Recording, Recipe
from ..config import DATA
from ..providers.demo_transcriber import DemoTranscriber
from ..providers.local_transcriber import LocalTranscriber
from ..providers.demo_recipe_provider import DemoRecipeProvider
from ..providers.local_recipe_provider import LocalReviewProvider
from .storage_service import provider_for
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
        storage = provider_for(rec.storage_key)
        with storage.materialize(rec.storage_key, rec.size) as path:
            process_media(rec, path, storage)
    except Exception as exc:
        message = str(exc) if isinstance(exc, RuntimeError) else "Processing failed. Check the recording and try again."
        update(recording_id, state="error", error=message)


def process_media(rec, path, storage):
    recording_id = rec.id
    directory = DATA / "processing" / recording_id
    directory.mkdir(parents=True, exist_ok=True)
    update(recording_id, stage=2)
    frames, observations = [], []
    if rec.kind == "video":
        try:
            frames, observations = extract_frames(path, directory)
        except Exception:
            observations = ["Frame extraction failed. Check the video codec and disk space."]
    update(recording_id, stage=3, frames=frames)
    audio = None
    try:
        audio = audio_source(path, rec.kind, directory, rec.mode)
        update(recording_id, stage=4)
        transcriber = DemoTranscriber() if rec.mode == "demo" else LocalTranscriber()
        transcript = transcriber.transcribe(audio, rec.language)
    except Exception as exc:
        reason = str(exc) if isinstance(exc, RuntimeError) else "Audio processing failed. Check the recording."
        if not frames:
            raise RuntimeError(" ".join([reason, *observations])) from exc
        transcript = {
            "text": "", "segments": [], "language": rec.language, "demo": False,
            "warnings": [reason + " Frames retained for manual review."],
        }
    artifacts = [directory / frame["filename"] for frame in frames]
    if audio is not None and audio != path:
        artifacts.insert(0, audio)
    observations = transcript.get("warnings", []) + observations
    update(recording_id, stage=5, transcript=transcript)
    storage.store_artifacts(recording_id, artifacts)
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
