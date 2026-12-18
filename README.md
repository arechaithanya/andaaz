# Andaaz Se 

A local-first family recipe archive, built with HTML/CSS/vanilla JavaScript, Python FastAPI, SQLAlchemy/SQLite and ReportLab. Upload family cooking recordings, review a structured recipe, edit uncertain details, save it to your cookbook and export PDFs.

## 1. Setup on Windows (Windows 10/11)

Use **PowerShell** for the following commands. Python **3.12 (64-bit)** is recommended. The basic demo runs without AWS, FFmpeg or any AI model.

### Step 1 — Install prerequisites

- Install [Python 3.12](https://www.python.org/downloads/) (enable the Python launcher/PATH option during installation).
- Install [Git for Windows](https://git-scm.com/download/win).
- Open a new PowerShell window and confirm:

```powershell
py -3.12 --version
git --version
```

### Step 2 — Clone the repository

```powershell
git clone https://github.com/arechaithanya/andaaz.git
cd andaaz
```

If you already downloaded or cloned the project, open PowerShell in that folder instead. Confirm `requirements.txt`, `backend/` and `frontend/` are present.

### Step 3 — Create the virtual environment and install dependencies

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
```

The commands use the virtual environment's Python directly, so activation is not required. If desired, activate using `.\.venv\Scripts\Activate.ps1`. If PowerShell blocks activation, use the direct Python commands instead of changing your execution policy.

Only copy `.env.example` to `.env` the first time; preserve an existing configuration.

### Step 4 — Start the local application

```powershell
.\.venv\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

Open **http://127.0.0.1:8000** in your browser. API documentation: **http://127.0.0.1:8000/docs**.

Keep the PowerShell window running. Press **Ctrl+C** to stop the server.

### Step 5 — Optional: enable real speech and video processing

For actual recording transcription and English translation, install the media dependencies:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-media.txt
```

Install FFmpeg using Windows Package Manager if it is available:

```powershell
winget search ffmpeg
winget install --id Gyan.FFmpeg --exact
```

Alternatively, use a Windows build linked from the [official FFmpeg download page](https://ffmpeg.org/download.html) and add its `bin` directory to PATH as instructed by the provider. Close and reopen PowerShell after installation, return to the project folder and verify:

```powershell
ffmpeg -version
.\.venv\Scripts\python.exe -c "import faster_whisper, cv2; print('Media dependencies ready')"
```

Restart Uvicorn with the Step 4 command, upload a recording and choose **Local speech transcription — manual recipe review**.

## 2. Setup on macOS (including Apple Silicon)

### Step 1 — Install prerequisites

Install [Homebrew](https://brew.sh/) if needed, then:

```bash
brew install python@3.12 git
python3.12 --version
git --version
```

### Step 2 — Clone the repository

```bash
git clone https://github.com/arechaithanya/andaaz.git
cd andaaz
```

### Step 3 — Create the virtual environment and install dependencies

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
cp -n .env.example .env
```

### Step 4 — Start the local application

```bash
python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

Open **http://127.0.0.1:8000**. API documentation: **http://127.0.0.1:8000/docs**. Keep the terminal running; press **Ctrl+C** to stop the server.

### Step 5 — Optional: enable real speech and video processing

```bash
source .venv/bin/activate
python -m pip install -r requirements-media.txt
brew install ffmpeg
ffmpeg -version
python -c "import faster_whisper, cv2; print('Media dependencies ready')"
```

Restart Uvicorn with the Step 4 command. Select **Local speech transcription — manual recipe review** when uploading your recording.

## Setup troubleshooting (Windows and macOS)

| Problem | Solution |
|---|---|
| Python or pip not found | Install Python 3.12, reopen the terminal, and use the virtual environment's Python with `-m pip`. |
| requirements.txt not found | Change into the cloned `andaaz` folder before running installation commands. |
| No module named uvicorn | Install `requirements.txt` using the same Python executable used to launch Uvicorn. |
| Faster-Whisper unavailable | Activate the correct environment or use its Python directly, install `requirements-media.txt`, and restart the server. |
| FFmpeg unavailable | Install FFmpeg, ensure `ffmpeg -version` works, and restart the terminal/server. |
| Port 8000 already in use | Stop the previous Uvicorn process with Ctrl+C or start the server with `--port 8001` and open `http://127.0.0.1:8001`. |
| First transcription is slow | Allow the speech-model download to finish. Long recordings and English translation can take several minutes on CPU. |
| Processing interrupted | Keep the server running, check the error message, and retry when the previous job has failed. |

Internet access is needed for the first dependency installation and initial speech-model download. No AWS account is required. Windows media wheels and FFmpeg depend on your CPU architecture; 64-bit Windows/x86-64 is the intended setup.

## Demo walkthrough

1. Record a short audio clip using Voice Memos, or record a short video of a family member explaining a dish.
2. Click **Preserve a recipe** and choose the file. Check the preview and choose a language.
3. Select **Demo — sample recipe** and start processing. The fixed English example is clearly marked *Demo · Cumin rice*, irrespective of your actual recording. It has an intentionally missing quantity and does **not** analyze the uploaded speech.
4. Open **Edit recipe**, correct the recipe details, and save changes. Choose **Save recipe** to add it to the Family Cookbook. The demo source label remains immutable.
5. Search/filter the cookbook, open the recipe, and download a PDF.

The cookbook initially contains no saved recipes.

## Real transcription (optional)

Follow the optional media setup in the Windows or macOS section above. Select **Local speech transcription — manual recipe review**, with Telugu, Hindi, English or automatic language identification. Faster-Whisper may download a model on first use; the model name is configurable via `ANDAAZ_WHISPER_MODEL`. CPU inference uses int8. Transcription produces original text and timestamped speech segments, plus an English translation for non-English speech when available. English is displayed first; the original is retained in a collapsible section. Translation can misinterpret ingredient names, measurements and times, so verify against the audio. English is also preferred in PDF exports. Video audio is extracted via FFmpeg, and OpenCV samples representative frames at the configured interval (maximum 120 frames). For video-only frame sampling without Whisper, install `opencv-python-headless` independently.

**Scope:** local transcription does not semantically extract ingredients or instructions. It produces an editable, empty recipe draft alongside the transcript instead of inventing facts. Video observations report sampling/decoding status, not semantic cooking observations; no visual model has been configured. Demo audio extraction is intentionally skipped. PDF output uses ReportLab built-in fonts; complex Telugu/Hindi scripts may not render correctly in PDFs, although the web app stores Unicode text.

## Architecture

```
Browser (HTML / CSS / Vanilla JS)
  -> FastAPI upload + processing + cookbook REST routes
      -> LocalStorage (default) or private S3Storage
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
  providers/       Local and optional private S3 providers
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

The default `data/` directory contains `cookbook.db`, original recordings, and per-recording sampled frame/audio files. Back it up to preserve your archive. Deleting a recipe deletes its database recipe, but intentionally retains its original recording and processing files. Back up SQLite and local processing outputs separately from S3. Removing the local directory does not delete remote objects.

Filename extensions, basic media signatures and size limits are checked. File storage uses generated names and path boundary checks. Signatures do not prove the entire file is valid; actual media decoding depends on optional providers. Uploaded files are never executed. This application is intended for trusted local use only: it has **no authentication, rate limiting, encryption at rest, or production job isolation**. Do not expose it to the internet without implementing access controls, request limits and deployment security. The framework may spool multipart uploads before the application's size check.

Configuration is read from environment variables or .env. No AWS credentials are required or bundled. Never commit .env.

## Tests

```bash
python -m pytest -q
python tests/offline_checks.py
node --check frontend/app.js
```

The API tests use isolated SQLite storage. Install the optional media dependencies and FFmpeg on PATH for real generated video tests. The S3 suite uses Moto and needs no AWS account.

## Optional private S3 storage

Local storage is the default. Choosing S3 changes where uploads go for **both** demo and local transcription. Demo uses sample speech but still stores the selected file. Use only recordings you have permission to upload.

1. Install the runtime package with `python -m pip install -r requirements-s3.txt`. For offline tests install `python -m pip install -r requirements-s3-test.txt` and run `python -m pytest tests/test_s3.py -q`. Without Moto the S3 suite skips. Ordinary tests force local storage.
2. Use an existing private general purpose bucket in its actual region. Keep all four Block Public Access settings enabled, Object Ownership set to Bucket owner enforced (ACLs disabled), and SSE-S3 encryption. Require TLS in the bucket policy. This provider requests AES256 on each PUT. A policy requiring a customer-managed KMS key is incompatible.
3. Use the boto3 credential chain, preferably a workload IAM role or a temporary local AWS profile. Never put keys in this repository. For an IAM Identity Center profile, sign in with `aws sso login --profile YOUR_PROFILE` first.
4. Grant only object access. Replace YOUR_BUCKET in this IAM identity policy. The app does not list buckets or change bucket settings.

```json
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Effect": "Allow",
      "Action": ["s3:PutObject", "s3:GetObject", "s3:DeleteObject"],
      "Resource": "arn:aws:s3:::YOUR_BUCKET/andaaz/recordings/*"
    },
    {
      "Effect": "Allow",
      "Action": "s3:PutObject",
      "Resource": "arn:aws:s3:::YOUR_BUCKET/andaaz/processing/*"
    }
  ]
}
```

5. Set process variables before starting the server. In PowerShell with the virtual environment activated, replace the example values. Omit AWS_PROFILE for a workload role.

```powershell
$env:ANDAAZ_STORAGE = "s3"
$env:AWS_REGION = "YOUR_REGION"
$env:AWS_S3_BUCKET = "YOUR_BUCKET"
$env:AWS_PROFILE = "YOUR_PROFILE"
python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

Upload a short authorized video in local transcription mode. Check the result and inspect the bucket through a separate authorized operator account. Expect `andaaz/recordings/<uuid>.<ext>` plus `andaaz/processing/<recording_id>/audio.wav` and `frame-*.jpg` when produced. The server uses authenticated GetObject into a temporary directory removed after processing. No raw media route, public URL or browser AWS credentials are exposed. Keep this single-user app on localhost.

SQLite retains the S3 reference and recipe data. Local output files are retained as before. Set `ANDAAZ_STORAGE=local` and restart to return to local uploads. Legacy local recordings remain readable in S3 mode. To reprocess an S3 recording, enable its original bucket. Switching modes does not migrate data.

A database failure triggers best-effort original object deletion. An artifact upload failure marks processing retryable. Retries reuse output keys. Interrupted uploads or database failures can leave orphaned objects and versioned buckets retain prior versions. Recipe deletion intentionally retains media. Plan retention for originals, derived objects and noncurrent versions. Budget for stored bytes, PUTs (up to 120 frames plus WAV and original), GETs and possible transfer charges. See [S3 pricing](https://aws.amazon.com/s3/pricing/), [bucket security](https://docs.aws.amazon.com/AmazonS3/latest/userguide/security-best-practices.html) and [SDK credentials](https://boto3.amazonaws.com/v1/documentation/api/latest/guide/credentials.html).

## Future AWS integration

- Implement Amazon Transcribe as a Transcriber with timestamped segments.
- Replace the conservative local review provider with a Bedrock-backed RecipeProvider that cites transcript/frame evidence, validates the structured response and marks uncertain quantities.
- Implement Strands Agents orchestration for the worker pipeline. The included BedrockStrandsAdapter explicitly raises until configured.
- Use IAM roles or the AWS SDK's credential chain, not hardcoded keys.

Only S3 storage is implemented. Tests use mocked S3. Live permissions and billing depend on your AWS environment. No deployment or public URL is included.
