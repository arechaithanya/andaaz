import os
from pathlib import Path
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")
DATA = Path(os.getenv("ANDAAZ_DATA_DIR", str(ROOT / "data"))).resolve()
MAX_BYTES = max(1, int(os.getenv("ANDAAZ_MAX_UPLOAD_MB", "100"))) * 1024 * 1024
FRAME_INTERVAL = max(1, int(os.getenv("ANDAAZ_FRAME_INTERVAL", "10")))
STORAGE = os.getenv("ANDAAZ_STORAGE", "local").strip().lower()
AWS_REGION = os.getenv("AWS_REGION", "").strip()
S3_BUCKET = os.getenv("AWS_S3_BUCKET", "").strip()
WHISPER_MODEL = os.getenv("ANDAAZ_WHISPER_MODEL", "base")
