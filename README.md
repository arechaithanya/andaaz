# Andaaz Se

## Problem statement

Family recipes are often taught through spoken instructions, gestures, and visual cues. Details such as “add a little,” “cook until golden,” or “stop when the oil separates” may never appear as exact measurements in the recording.

Andaaz Se turns a family cooking recording into an editable recipe while preserving the original speech, timestamps, visual evidence, uncertain quantities, and cooking checkpoints. The result helps a first-time cook follow the recipe and verify details against the original recording.

## Working process

1. The user uploads an audio or video recording and chooses the language.
2. Video recordings are converted to audio and sampled into timestamped frames.
3. Faster-Whisper or Amazon Transcribe creates timestamped speech segments.
4. Hindi, Telugu, and English extraction identifies ingredients, quantities, preparation, instructions, timings, and warnings.
5. English translation supplements Hindi speech when available.
6. OCR reads on-screen captions to recover measurements shown in the video.
7. Optional Strands Agents and Ollama analysis classify transcript evidence and inspect selected frames.
8. Speech, frames, captions, and visual observations are aligned into cooking checkpoints.
9. The user reviews and edits uncertain details before saving the recipe.
10. The recipe can be saved to the cookbook and exported as a PDF.

## Technologies used

- Python 3.12 and FastAPI
- SQLAlchemy and SQLite
- HTML, CSS, and vanilla JavaScript
- Faster-Whisper and Amazon Transcribe
- Strands Agents with Ollama
- OpenCV, PyAV, and FFmpeg
- Tesseract OCR or macOS Vision OCR
- ReportLab PDF export
- Local filesystem storage or Amazon S3
- Vercel, Render, or EC2 deployment options

## Processing pipeline

```text
Upload recording
      ↓
Validate and store media
      ↓
Extract audio and sample frames
      ↓
Transcribe speech with timestamps
      ↓
Translate Hindi speech when available
      ↓
Read on-screen captions with OCR
      ↓
Extract ingredients, quantities, steps, and timings
      ↓
Run optional Strands and vision analysis
      ↓
Align speech, captions, and frames
      ↓
Validate evidence and mark uncertainty
      ↓
Review, edit, save, and export the recipe
```

## Accuracy and evaluation

The automated regression suite reports **155 passed tests and 2 skipped optional tests**. The core suite passes at **100%**, with the skipped tests requiring optional external packages.

On the Chikkar Chole video evaluation, the system recovered **18 ingredients**, **29 caption observations**, and **24 recipe instructions** by combining Hindi transcription, English translation, OCR captions, and timestamped video frames.

These figures measure software validation and evidence recovery. They are not a universal speech-recognition accuracy score. Recipe quantities and visual cues remain marked for user verification when the recording does not provide conclusive evidence.

## Local setup

```bash
python3.12 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
pip install -r requirements-media.txt
cp .env.example .env
uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

Open [http://127.0.0.1:8000](http://127.0.0.1:8000).

## Configuration

```env
ANDAAZ_STORAGE=local
ANDAAZ_TRANSCRIBER=local
ANDAAZ_AGENT_PROVIDER=local
ANDAAZ_WHISPER_MODEL=base
ANDAAZ_MAX_UPLOAD_MB=100
```

For hosted deployment, use persistent storage and a worker with enough memory for media processing. Vercel suits lightweight requests. EC2 suits the complete Whisper, FFmpeg, SQLite, and background-processing workflow.
