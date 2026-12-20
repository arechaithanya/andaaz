import logging
from uuid import uuid4
from ..database import Session
from ..models import Recording, Recipe
from ..config import DATA
from ..providers.transcribe import AmazonTranscriber
from ..providers.demo_transcriber import DemoTranscriber
from ..providers.local_transcriber import LocalTranscriber
from ..providers.demo_recipe_provider import DemoRecipeProvider
from ..providers.local_recipe_provider import LocalReviewProvider
from .storage_service import provider_for
from .audio_service import audio_source
from .video_service import extract_frames
from .cooking_guide import targets
from .caption_ocr import recognize

def update(recording_id, **fields):
    with Session.begin() as db:
        record = db.get(Recording, recording_id)
        for key, value in fields.items():
            setattr(record, key, value)

logger = logging.getLogger("andaaz.processing")


def process_recording(recording_id, recipe_provider="local"):
    try:
        with Session() as db:
            rec = db.get(Recording, recording_id)
        logger.info("Processing started kind=%s mode=%s provider=%s", rec.kind, rec.mode, recipe_provider)
        storage = provider_for(rec.storage_key)
        with storage.materialize(rec.storage_key, rec.size) as path:
            process_media(rec, path, storage, recipe_provider)
    except Exception as exc:
        logger.error("Processing failed (%s)", type(exc).__name__)
        message = str(exc) if isinstance(exc, RuntimeError) else "Processing failed. Check the recording and try again."
        update(recording_id, state="error", error=message)


def process_media(rec, path, storage, recipe_provider="local"):
    recording_id = rec.id
    directory = DATA / "processing" / recording_id
    directory.mkdir(parents=True, exist_ok=True)
    update(recording_id, stage=2)
    frames, observations = [], []
    failure = None
    audio = None
    job = {}

    def progress(name, status):
        job.update(name=name, status=status)
        update(recording_id, transcript={"transcription_job": dict(job)})

    try:
        audio = audio_source(path, rec.kind, directory, rec.mode)
        update(recording_id, stage=3)
        if rec.mode == "demo":
            transcriber = DemoTranscriber()
        elif rec.mode == "aws":
            transcriber = AmazonTranscriber(progress)
        else:
            transcriber = LocalTranscriber()
        transcript = transcriber.transcribe(audio, rec.language)
    except Exception as exc:
        reason = str(exc) if isinstance(exc, RuntimeError) else "Audio processing failed. Check the recording."
        if job and job["status"] not in {"FAILED", "CANCELLED", "CANCELED", "TIMED_OUT"}:
            progress(job["name"], "RESULT_ERROR" if job["status"] == "COMPLETED" else "REQUEST_ERROR")
        failure = reason
        transcript = {
            "text": "", "segments": [], "language": "" if rec.mode == "aws" else rec.language, "demo": False,
            "warnings": [reason + " Frames retained for manual review."],
        }
    update(recording_id, stage=4)
    if rec.kind == "video":
        try:
            focus = targets(transcript["segments"], rec.mode)
            frames, observations = extract_frames(path, directory, focus) if focus else extract_frames(path, directory)
        except Exception:
            observations = ["Frame extraction failed. Check the video codec and disk space."]
    if frames and rec.mode != "demo" and transcript.get("segments"):
        transcript["captions"] = recognize(frames, directory)
    if failure and not frames:
        raise RuntimeError(" ".join([failure, *observations]))
    if job:
        transcript["transcription_job"] = job
    artifacts = [directory / frame["filename"] for frame in frames]
    if audio is not None and audio != path:
        artifacts.insert(0, audio)
    observations = transcript.get("warnings", []) + observations
    update(recording_id, stage=5, frames=frames, transcript=transcript)
    storage.store_artifacts(recording_id, artifacts)
    provider = DemoRecipeProvider() if rec.mode == "demo" else LocalReviewProvider()
    if recipe_provider == "ollama" and rec.mode != "demo":
        from ..providers.ollama_provider import OllamaStrandsAdapter
        provider = OllamaStrandsAdapter(frames, directory)
    update(recording_id, stage=6)
    content = provider.extract(transcript, observations, {"dish": rec.dish, "description": rec.description, "mode": rec.mode})
    if rec.mode == "aws":
        content.mode = "aws"
    update(recording_id, stage=7)
    with Session.begin() as db:
        record = db.get(Recording, recording_id)
        recipe = Recipe(id=uuid4().hex, recording_id=recording_id, content=content.model_dump())
        db.add(recipe)
        record.recipe_id = recipe.id
        record.state = "complete"
    logger.info("Processing complete frames=%d segments=%d", len(frames), len(content.segments))
