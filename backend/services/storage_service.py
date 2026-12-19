from pathlib import Path
from uuid import uuid4

from fastapi import HTTPException
from starlette.concurrency import run_in_threadpool

from ..config import MAX_BYTES, STORAGE, S3_BUCKET, AWS_REGION
from ..providers.base import StorageError
from ..providers.local_storage import LocalStorage
from ..providers.s3_storage import S3Storage
from ..utils.file_validation import validate

TYPES = {
    ".wav": "audio/wav", ".mp3": "audio/mpeg", ".aac": "audio/aac",
    ".flac": "audio/flac", ".ogg": "audio/ogg", ".m4a": "audio/mp4",
    ".mp4": "video/mp4", ".mov": "video/quicktime", ".avi": "video/x-msvideo",
    ".mkv": "video/x-matroska",
}

local = LocalStorage()
if STORAGE not in {"local", "s3"}:
    raise StorageError("ANDAAZ_STORAGE must be local or s3.")
storage = S3Storage(S3_BUCKET, AWS_REGION) if STORAGE == "s3" else local


def provider_for(key):
    if not key.startswith("s3://"):
        return local
    if not isinstance(storage, S3Storage):
        raise StorageError("Enable S3 storage to retrieve this recording.")
    return storage


def persist(stream, ext, kind):
    size = stream.seek(0, 2)
    if size > MAX_BYTES:
        raise HTTPException(413, "Recording exceeds the configured upload limit.")
    stream.seek(0)
    mime = f"{kind}/webm" if ext == ".webm" else TYPES[ext]
    return storage.save(uuid4().hex + ext, stream, mime), size


async def save_upload(file):
    name = Path((file.filename or "").replace("\\", "/")).name
    name = "".join(c for c in name if c.isprintable()).strip()
    header = await file.read(64)
    try:
        ext, kind = validate(name, (file.content_type or "").split(";")[0].lower(), header)
    except ValueError as exc:
        raise HTTPException(415, str(exc)) from exc
    if len(name) > 240:
        name = name[:240-len(ext)] + ext
    try:
        key, size = await run_in_threadpool(persist, file.file, ext, kind)
    except StorageError as exc:
        raise HTTPException(503, str(exc)) from exc
    except OSError as exc:
        raise HTTPException(503, "Could not save recording. Check storage space.") from exc
    return name, key, size, kind
