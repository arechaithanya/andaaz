from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from .database import engine, initialize
from . import config as settings
from .config import ROOT, MAX_BYTES
from .api import upload, processing, recipes

@asynccontextmanager
async def lifespan(app):
    initialize()
    try:
        yield
    finally:
        engine.dispose()

app = FastAPI(title="Andaaz Se", lifespan=lifespan)
app.include_router(upload.router)
app.include_router(processing.router)
app.include_router(recipes.router)

@app.get("/api/config")
def config():
    import importlib.util
    import shutil
    return {"storage": settings.STORAGE, "recipe_provider": settings.AGENT_PROVIDER,
            "amazon_transcribe": settings.TRANSCRIBER == "aws", "max_upload_mb": MAX_BYTES // 1024 // 1024, "local_transcription": importlib.util.find_spec("faster_whisper") is not None, "opencv": importlib.util.find_spec("cv2") is not None, "ffmpeg": shutil.which("ffmpeg") is not None}

app.mount("/", StaticFiles(directory=ROOT / "frontend", html=True), name="frontend")
