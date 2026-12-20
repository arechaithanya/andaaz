from fastapi import APIRouter, BackgroundTasks, HTTPException
from sqlalchemy import update
from .. import config
from ..database import Session
from ..models import Recording
from ..schemas import ProcessRequest
from ..services.recipe_service import process_recording

router = APIRouter(prefix="/api")

@router.post("/process/{recording_id}", status_code=202)
def start(recording_id: str, request: ProcessRequest, tasks: BackgroundTasks):
    if request.mode == "aws" and config.TRANSCRIBER != "aws":
        raise HTTPException(422, "Enable ANDAAZ_TRANSCRIBER=aws to use Amazon Transcribe.")
    with Session.begin() as db:
        result = db.execute(update(Recording).where(Recording.id == recording_id, Recording.state.in_(["uploaded", "error"])).values(state="processing", stage=1, error=None, mode=request.mode, frames=[], transcript={}))
        if not result.rowcount:
            if not db.get(Recording, recording_id):
                raise HTTPException(404, "Recording not found.")
            raise HTTPException(409, "Recording already processing or complete.")
    tasks.add_task(process_recording, recording_id)
    return {"state": "processing"}

@router.get("/status/{recording_id}")
def status(recording_id: str):
    with Session() as db:
        rec = db.get(Recording, recording_id)
        if not rec:
            raise HTTPException(404, "Recording not found.")
        return {
            "state": rec.state, "stage": rec.stage, "error": rec.error,
            "recipe_id": rec.recipe_id, "mode": rec.mode, "kind": rec.kind,
            "transcription_job": rec.transcript.get("transcription_job"),
            "frame_count": len(rec.frames), "warnings": rec.transcript.get("warnings", []),
        }
