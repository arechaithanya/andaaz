# Andaaz Se — Every recipe has a story. Let's preserve it.

A local-first family recipe archive, built with HTML/CSS/vanilla JavaScript, Python FastAPI, SQLAlchemy/SQLite and ReportLab. Upload family cooking recordings, review a structured recipe, edit uncertain details, save it to your cookbook and export PDFs.

## Run locally (MacBook / macOS)

Python **3.12** is recommended for optional speech and video dependencies.

```bash
cd andaaz-se
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
cp .env.example .env
python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

Open **http://127.0.0.1:8000**. Interactive API docs: **http://127.0.0.1:8000/docs**.

If Python 3.12 is unavailable, install it first or use another compatible Python 3.10–3.13 installation. Demo mode needs no AWS account, FFmpeg, OpenCV or Whisper. Internet access is required for the initial package installation.

## Demo walkthrough

1. Record a short audio clip using Voice Memos, or record a short video of a family member explaining a dish.
2. Click **Preserve a recipe** and choose the file. Check the preview and choose a language.
3. Select **Demo — sample recipe** and start processing. The fixed English example is clearly marked *Demo · Cumin rice*, irrespective of your actual recording. It has an intentionally missing quantity and does **not** analyze the uploaded speech.
4. Open **Edit recipe**, correct the recipe details, and save changes. Choose **Save recipe** to add it to the Family Cookbook. The demo source label remains immutable.
5. Search/filter the cookbook, open the recipe, and download a PDF.

The cookbook initially contains no saved recipes.

## Real transcription (optional)

```bash
source .venv/bin/activate
python -m pip install -r requirements-media.txt
brew install ffmpeg
```

Restart Uvicorn. Select **Local speech transcription — manual recipe review**, with Telugu, Hindi, English or automatic language identification. Faster-Whisper may download a model on first use; the model name is configurable via `ANDAAZ_WHISPER_MODEL`. CPU inference uses int8. Transcription produces original text and timestamped speech segments, plus an English translation for non-English speech when available. English is displayed first; the original is retained in a collapsible section. Translation can misinterpret ingredient names, measurements and times, so verify against the audio. English is also preferred in PDF exports. Video audio is extracted via FFmpeg, and OpenCV samples representative frames at the configured interval (maximum 120 frames). For video-only frame sampling without Whisper, install `opencv-python-headless` independently.

**Scope:** local transcription does not semantically extract ingredients or instructions. It produces an editable, empty recipe draft alongside the transcript instead of inventing facts. Video observations report sampling/decoding status, not semantic cooking observations; no visual model has been configured. Demo audio extraction is intentionally skipped. PDF output uses ReportLab built-in fonts; complex Telugu/Hindi scripts may not render correctly in PDFs, although the web app stores Unicode text.

## Architecture

```
Browser (HTML / CSS / Vanilla JS)
  -> FastAPI upload + processing + cookbook REST routes
      -> LocalStorage (recordings on disk)
      -> SQLite via SQLAlchemy (recordings, status, recipes)
      -> Background task
         -> FFmpeg (optional video audio extraction)
         -> Transcriber (sample or optional Faster-Whisper)
         -> OpenCV (optional sampled frames)
         -> RecipeProvider (demo sample or evidence-only review draft)
      -> ReportLab PDF export
```

```
backend/
  main.py, config.py, database.py, models.py, schemas.py
  api/             Upload, status and recipe REST routes
  services/        Media, storage, pipeline and PDF services
  providers/       Abstract provider interfaces and local implementations
  utils/           File signature validation
frontend/          Responsive single-page interface
tests/             pytest API tests and offline smoke checks
requirements.txt
requirements-media.txt
.env.example
```

The background job records actual stages in SQLite. A restarted server marks interrupted jobs as failed so they can be retried. The demo stages complete quickly, so polling may jump directly to the result. Processing is designed for one local server, not a distributed task queue.

## REST API

| Method | Endpoint | Purpose |
|---|---|---|
| GET | /api/config | Upload limit and optional provider availability |
| POST | /api/upload | Multipart file, language, dish, description |
| POST | /api/process/{recording_id} | Start or retry; JSON `{"mode":"demo"}` or `{"mode":"local"}` |
| GET | /api/status/{recording_id} | Persisted state and recipe ID |
| GET | /api/recipes | List saved recipes |
| GET | /api/recipes/{recipe_id} | Read draft or saved recipe |
| PUT | /api/recipes/{recipe_id} | Update recipe content |
| POST | /api/recipes/{recipe_id}/save | Add to cookbook |
| DELETE | /api/recipes/{recipe_id} | Delete recipe (recording retained) |
| GET | /api/recipes/{recipe_id}/pdf | Download recipe PDF |

## Storage, safety and configuration

The default `data/` directory contains `cookbook.db`, original recordings, and per-recording sampled frame/audio files. Back it up to preserve your archive. Deleting a recipe deletes its database recipe, but intentionally retains its original recording and processing files. To remove everything, stop the server and remove the data directory after backing up anything you want to keep.

Filename extensions, basic media signatures and size limits are checked. File storage uses generated names and path boundary checks. Signatures do not prove the entire file is valid; actual media decoding depends on optional providers. Uploaded files are never executed. This application is intended for trusted local use only: it has **no authentication, rate limiting, encryption at rest, or production job isolation**. Do not expose it to the internet without implementing access controls, request limits and deployment security. The framework may spool multipart uploads before the application's size check.

Configuration is read from environment variables or .env. No AWS credentials are required or bundled. Never commit .env.

## Tests

```bash
python -m pytest -q
python tests/offline_checks.py
node --check frontend/app.js
```

The API tests create isolated temporary SQLite storage. They cover startup, upload validation and limits, audio processing, video routing, optional-dependency failures and retry, recipe editing, deletion, saving, PDF response and invalid requests. Video routing is tested with a fixture header and mocked frame extraction; physical video decoding and real model transcription require installed optional dependencies and suitable actual recordings.

## Future AWS integration

- Implement an S3 storage adapter (extend StorageProvider; adapt processing to materialize remote objects).
- Implement Amazon Transcribe as a Transcriber with timestamped segments.
- Replace the conservative local review provider with a Bedrock-backed RecipeProvider that cites transcript/frame evidence, validates the structured response and marks uncertain quantities.
- Implement Strands Agents orchestration for the worker pipeline. The included BedrockStrandsAdapter explicitly raises until configured.
- Use IAM roles or the AWS SDK's credential chain, not hardcoded keys.

AWS integration is **not implemented or tested**. No deployment or public URL is included.

## Verification status

Python compilation, JavaScript syntax and offline smoke checks were run during implementation. Installation from PyPI was blocked by network/DNS restrictions in the development environment; the FastAPI server and dependency-based pytest suite could not run there. Run the installation and API tests above on a network-enabled machine before relying on the application.
