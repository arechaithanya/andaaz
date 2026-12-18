from uuid import uuid4
from fastapi import APIRouter, File, Form, UploadFile, HTTPException
from ..database import Session
from ..models import Recording
from ..services.storage_service import save_upload, storage

router = APIRouter(prefix="/api")

@router.post("/upload", status_code=201)
async def upload(file: UploadFile = File(...), language: str = Form("auto"), dish: str = Form(""), description: str = Form("")):
    if language not in {"auto", "en", "hi", "te"} or len(dish)>200 or len(description)>3000:
        raise HTTPException(422, "Invalid language, dish name or description.")
    try:
        name, key, size, kind = await save_upload(file)
    finally:
        await file.close()
    try:
        with Session.begin() as db:
            record = Recording(id=uuid4().hex, filename=name, storage_key=key, size=size, kind=kind, language=language, dish=dish.strip(), description=description.strip())
            db.add(record)
    except Exception:
        storage.delete(key)
        raise
    return {"recording_id": record.id, "filename": name, "size": size, "kind": kind}
