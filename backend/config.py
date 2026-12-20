import os
from pathlib import Path
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")
DEFAULT_DATA_DIR = "/tmp/andaaz" if os.getenv("VERCEL") else str(ROOT / "data")
DATA = Path(os.getenv("ANDAAZ_DATA_DIR", DEFAULT_DATA_DIR)).resolve()
MAX_BYTES = max(1, int(os.getenv("ANDAAZ_MAX_UPLOAD_MB", "100"))) * 1024 * 1024
FRAME_INTERVAL = max(1, int(os.getenv("ANDAAZ_FRAME_INTERVAL", "10")))
STORAGE = os.getenv("ANDAAZ_STORAGE", "local").strip().lower()
AWS_REGION = os.getenv("AWS_REGION", "").strip()
S3_BUCKET = os.getenv("AWS_S3_BUCKET", "").strip()
TRANSCRIBER = os.getenv("ANDAAZ_TRANSCRIBER", "local").strip().lower()
TRANSCRIBE_PREFIX = os.getenv("ANDAAZ_TRANSCRIBE_PREFIX", "andaaz/transcribe").strip("/")
TRANSCRIBE_ENGLISH = os.getenv("ANDAAZ_TRANSCRIBE_ENGLISH", "en-IN")
TRANSCRIBE_POLL = os.getenv("ANDAAZ_TRANSCRIBE_POLL_SECONDS", "5")
TRANSCRIBE_TIMEOUT = os.getenv("ANDAAZ_TRANSCRIBE_TIMEOUT_SECONDS", "1800")
TRANSCRIBE_SPEAKERS = os.getenv("ANDAAZ_TRANSCRIBE_MAX_SPEAKERS", "0")
TELUGU_MODEL = os.getenv("ANDAAZ_TELUGU_MODEL", "indicconformer")
DEFAULT_WHISPER_MODEL = "tiny" if os.getenv("RENDER") else "base"
WHISPER_MODEL = os.getenv("ANDAAZ_WHISPER_MODEL", DEFAULT_WHISPER_MODEL)
AGENT_PROVIDER = os.getenv("ANDAAZ_AGENT_PROVIDER", "local").strip().lower()
OLLAMA_HOST = os.getenv("OLLAMA_HOST", "http://127.0.0.1:11434").strip()
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "llama3.2:latest").strip()
