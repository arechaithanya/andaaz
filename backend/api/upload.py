from uuid import uuid4
from fastapi import APIRouter, File, Form, UploadFile, HTTPException
from ..database import Session
from ..models import Recording
from starlette.concurrency import run_in_threadpool
from ..services import storage_service

router = APIRouter(prefix="/api")

@router.post("/upload", status_code=201)
async def upload(file: UploadFile = File(...), language: str = Form("auto"), dish: str = Form(""), description: str = Form("")):
    if language not in {"auto", "en", "hi", "te"} or len(dish)>200 or len(description)>3000:
        raise HTTPException(422, "Invalid language, dish name or description.")
    try:
        name, key, size, kind = await storage_service.save_upload(file)
    finally:
        await file.close()
    try:
        with Session.begin() as db:
            record = Recording(id=uuid4().hex, filename=name, storage_key=key, size=size, kind=kind, language=language, dish=dish.strip(), description=description.strip())
            db.add(record)
    except Exception:
        try:
            await run_in_threadpool(storage_service.provider_for(key).delete, key)
        except (OSError, RuntimeError) as exc:
            raise HTTPException(503, "Database save and recording cleanup failed. Check storage.") from exc
        raise
    return {"recording_id": record.id, "filename": name, "size": size, "kind": kind}
