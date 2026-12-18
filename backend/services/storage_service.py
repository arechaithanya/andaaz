from pathlib import Path
from uuid import uuid4
from fastapi import HTTPException
from ..config import MAX_BYTES
from ..providers.local_storage import LocalStorage
from ..utils.file_validation import validate

storage = LocalStorage()

async def save_upload(file):
    name = Path((file.filename or "").replace("\\", "/")).name[:240]
    header = await file.read(64)
    try:
        ext, kind = validate(name, file.content_type or "", header)
    except ValueError as exc:
        raise HTTPException(415, str(exc)) from exc
    key = uuid4().hex + ext
    size = 0
    try:
        with storage.path(key).open("wb") as handle:
            chunk = header
            while chunk:
                size += len(chunk)
                if size > MAX_BYTES:
                    raise HTTPException(413, "Recording exceeds the configured upload limit.")
                handle.write(chunk)
                chunk = await file.read(1024 * 1024)
    except Exception:
        storage.delete(key)
        raise
    return name, key, size, kind
