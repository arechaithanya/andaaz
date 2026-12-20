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

## Local Telugu transcription and recipe review

Choose Telugu explicitly for known Telugu recordings. Auto uses Faster-Whisper language detection. The optional local Telugu path uses the [AI4Bharat IndicConformer Telugu CTC export](https://huggingface.co/sulabhkatiyar/indicconformer-120m-onnx) with Silero speech detection and approximate timestamps. The default `ANDAAZ_TELUGU_MODEL=indicconformer` uses cached weights only. Select `whisper` to use the configured multilingual Whisper model instead. If the Telugu weights are missing the app falls back with a warning.

Install in the activated virtual environment, using the same HF_HOME at setup and runtime. The following downloads public model weights only. Review model terms before use. The optional [NLLB text translator](https://huggingface.co/facebook/nllb-200-distilled-600M) is a noncommercial research model, unsuitable for production deployment. Omit the second download to leave full translation unavailable.

```powershell
$env:HF_HOME = "$PWD\.venv\hf"
$env:HF_HUB_OFFLINE = "0"
python -m pip install -r requirements-telugu.txt
python -c "from huggingface_hub import snapshot_download; snapshot_download('sulabhkatiyar/indicconformer-120m-onnx', allow_patterns=['te/model.onnx','te/vocab.json'])"
python -c "from huggingface_hub import snapshot_download; from backend.providers.text_translation import MODEL, FILES; snapshot_download(MODEL,allow_patterns=FILES)"
```

Local Telugu translation operates on the original text. Weak sections may show only literal measures or an unclear marker. Script, repetition, token score, numeric and back-translation checks are heuristics. Telugu accuracy requires an independently checked reference. For Hindi, the existing Whisper speech translation remains available. AWS mode supplies original speech only.

The draft parser uses transcript clauses, never translation or visual observations. It recognizes limited Hindi, Telugu and English cooking patterns and can miss steps. Review all quantities. Corrections are saved separately from the original segments. Edit recipe fields alongside corrections. Existing drafts are not automatically regenerated. For private local testing set ANDAAZ_STORAGE=local before startup.

## Real transcription (optional)

Follow the optional media setup in the Windows or macOS section above. Select **Local speech transcription — manual recipe review**, with Telugu, Hindi, English or automatic language identification. Faster-Whisper may download a model on first use; the model name is configurable via `ANDAAZ_WHISPER_MODEL`. CPU inference uses int8. Transcription produces original text and timestamped speech segments, plus an English translation for non-English speech when available. The original is displayed first with a separate English view. Translation can misinterpret ingredient names, measurements and times, so verify against the audio. English is also preferred in PDF exports. Video audio is extracted via FFmpeg, and OpenCV combines interval sampling with speech-timed frames (maximum 120 frames). For video-only frame sampling without Whisper, install `opencv-python-headless` independently.

**Scope:** Rule-based extraction produces an editable draft where supported. The optional Strands workflow can suggest visual cues with a vision-capable Ollama model. Demo audio extraction is intentionally skipped. PDF output depends on available system fonts; complex Telugu/Hindi scripts may not render correctly in PDFs, although the web app stores Unicode text.

## Architecture

```
Browser (HTML / CSS / Vanilla JS)
  -> FastAPI upload + processing + cookbook REST routes
      -> LocalStorage (default) or private S3Storage
      -> SQLite via SQLAlchemy (recordings, status, recipes)
      -> Background task
         -> FFmpeg (optional video audio extraction)
         -> Transcriber (sample, Faster-Whisper or optional Amazon Transcribe)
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
| POST | /api/process/{recording_id} | Start or retry; JSON `{"mode":"demo"}`, `{"mode":"local"}` or enabled `{"mode":"aws"}` |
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

## Optional Amazon Transcribe batch jobs

The default `ANDAAZ_TRANSCRIBER=local` keeps demo and Faster-Whisper available with no AWS dependency. With local storage, neither needs AWS credentials. Install the existing optional SDK with `python -m pip install -r requirements-s3.txt` for AWS mode. Use FFmpeg for video and raw AAC conversion. Restart after changing environment settings.

| Variable | Setting |
|---|---|
| ANDAAZ_TRANSCRIBER | `aws` enables the explicit Amazon Transcribe choice in addition to local and demo |
| ANDAAZ_STORAGE | Independent setting for original recordings and derived artifacts. Defaults to `local` |
| AWS_REGION | Region of the private input and output bucket and Transcribe endpoint |
| AWS_S3_BUCKET | Existing private general purpose bucket name, without s3:// |
| ANDAAZ_TRANSCRIBE_PREFIX | Default `andaaz/transcribe`. Use alphanumeric, underscore or hyphen components separated by slashes |
| ANDAAZ_TRANSCRIBE_ENGLISH | English locale, one of en-IN (default), en-US or en-GB |
| ANDAAZ_TRANSCRIBE_POLL_SECONDS | Integer 1-300, default 5 |
| ANDAAZ_TRANSCRIBE_TIMEOUT_SECONDS | Polling budget in seconds from submission, default 1800, at least one poll interval and at most 86400 |
| ANDAAZ_TRANSCRIBE_MAX_SPEAKERS | 0 disables diarization (default), 2-30 requests speaker labels |

For an authorized future live test, set the region, bucket and role or profile as above, set `$env:ANDAAZ_TRANSCRIBER = "aws"` in PowerShell and start the server. Keep this single-user application on localhost. Select Amazon Transcribe explicitly for an authorized recording. The config flag indicates opt-in only and does not test access. AWS mode sends audio to S3 even when original storage is local. With S3 storage the original recording is uploaded independently in every mode.

### How a job runs

1. FFmpeg extracts mono WAV audio before transcription. The worker then samples video around timed speech. Standalone WAV, MP3, M4A, FLAC, OGG and WebM pass through. AAC is converted to WAV. Codec and service limits still apply.
2. The worker uploads a dedicated encrypted input to `<prefix>/input/<job>.<format>` and calls StartTranscriptionJob with a unique andaaz UUID name. It polls GetTranscriptionJob and reads `<prefix>/output/<job>.json` via authenticated S3 GetObject. No arbitrary result URL is fetched.
3. GET `/api/status/{recording_id}` includes `transcription_job` with the current name and status when available. SQLite keeps the current attempt. The draft preserves original text, reported language and word timestamps with optional speaker labels. Unknown language remains blank. AWS mode provides no English translation. Faster-Whisper translation is unchanged.
4. Failed audio-only jobs can be retried. When video frames survive, the existing fallback can complete a manual draft with a warning. A timeout stops polling locally. An in-flight SDK call can finish later. The [batch job API](https://docs.aws.amazon.com/transcribe/latest/APIReference/API_TranscriptionJob.html) lists QUEUED, IN_PROGRESS, FAILED and COMPLETED. The provider also handles cancellation responses defensively. It cannot cancel a running AWS job. A restart interrupts the local worker. Check the original job before retrying, since a retry uses a new name and may be charged again.

### Language and region

AWS lists [batch transcription](https://docs.aws.amazon.com/transcribe/latest/dg/supported-languages.html) for Telugu (te-IN), Hindi (hi-IN) and Indian English (en-IN), and [a Mumbai endpoint](https://docs.aws.amazon.com/general/latest/gr/transcribe.html) in ap-south-1. Auto uses [dominant-language identification](https://docs.aws.amazon.com/transcribe/latest/dg/lang-id-batch.html). It does not split multilingual audio into languages. Confirm feature availability, audio limits, quotas and accuracy for the chosen account, language and region before relying on them.

### IAM and costs

Use the boto3 credential chain with an IAM role or approved temporary profile. Keep Block Public Access on, TLS and SSE-S3 enabled. In addition to any Phase 3 storage policy, grant the application `transcribe:StartTranscriptionJob` and `transcribe:GetTranscriptionJob` for its jobs and `s3:PutObject` and `s3:GetObject` on the bucket's configured input and output prefixes. Ensure Transcribe can read the input and write the output under applicable bucket policies. AWS's [permissions example](https://docs.aws.amazon.com/transcribe/latest/dg/getting-started.html) also covers bucket-level `s3:ListBucket` for service access. Scope listing by prefix where required. The application does not list objects, create buckets or pass a custom data role.

[Transcribe pricing](https://aws.amazon.com/transcribe/pricing/) depends on region and duration, with a 15-second minimum per standard request. S3 requests, storage and transfer may add cost. Staged copies and results persist after success, error or timeout. Arrange private retention and lifecycle rules for these prefixes, including noncurrent versions. Do not expire inputs during active jobs.

### Offline verification

With the regular dependencies installed, run the following in the virtual environment. Include requirements-media.txt and FFmpeg on PATH for video tests.

```powershell
python -m pip install -r requirements-s3-test.txt
python -m pytest tests/test_transcribe.py -q
python -m pytest -q
python -X utf8 tests/offline_checks.py
node --check frontend/app.js
```

Tests force local defaults, mock AWS requests and validate submission shapes against botocore. The optional Transcribe tests skip without boto3. No live job, bucket permissions or transcription accuracy is verified by these tests.

## Local Strands Agents with Ollama

Install Ollama and start its local server. In the application virtual environment run
`python -m pip install -r requirements-ollama.txt`. Use `ollama list` to check installed models.
If needed, `ollama pull llama3.2:latest` downloads approximately 2 GB. The tested 3.2B Q4_K_M
model used about 3.1 GB on CPU with an 8192-token context. Allow additional RAM for
Windows, transcription and video processing.

Set these values in the root .env and restart FastAPI to use AI for new recordings.

```dotenv
ANDAAZ_AGENT_PROVIDER=ollama
OLLAMA_HOST=http://127.0.0.1:11434
OLLAMA_MODEL=llama3.2:latest
```

ANDAAZ_AGENT_PROVIDER defaults to local for plain deterministic extraction.
Set ANDAAZ_STORAGE=local and ANDAAZ_TRANSCRIBER=local for a fully offline workflow.
S3 and Amazon Transcribe remain independent options with their existing AWS credentials.
The existing frontend follows the configured recipe provider. POST /api/process/{recording_id}
accepts optional recipe_provider values local or ollama. The server must enable ollama first.
Demo always bypasses AI. Existing recipes, edits and exports never trigger inference.

### Cooking checkpoints

Upload a cooking video and choose Hindi with either local speech transcription or
Amazon Transcribe. In the recipe, open Cooking checkpoints to see nearby pictures,
the spoken words and beginner tips. Select a time to inspect the transcript or a
picture to enlarge it. Transcript corrections update the guide while retaining the
original speech. PDF exports include the checkpoint text and times.

The worker prioritizes phrases such as “थोड़ा सा”, appearance cues and the moment
just before an addition. It samples up to 60 targeted frames within the 120-frame
limit. The guide displays up to 200 matching moments. The app serves sampled JPEGs
from local processing storage at /api/recipes/{recipe_id}/frames/{index}. Keep the
app on localhost and retain that directory even when using S3.

With ANDAAZ_AGENT_PROVIDER=ollama and a vision-capable model, Strands can flag
possible pinches, spoonfuls, handfuls and changes in appearance. Timing is approximate.
Check the pictures and enter confirmed quantities through Edit recipe. A gesture
alone cannot establish grams or tablespoons. For caption OCR, install Tesseract
(e.g. `brew install tesseract` on macOS). macOS Vision is an optional fallback.
Short videos with timed cooking speech are sampled every half second within the
120-frame cap. OCR captions and Hindi-to-English speech translation supplement
the recipe with provisional quantities and step suggestions. The original
transcript and timestamps remain available. When the configured vision model is
LLaVA and Llama 3.2 is installed locally, Strands uses Llama 3.2 for text
classification and bounded single-image LLaVA requests for vision. Audio-only recordings retain spoken
cues. Demo mode skips alignment.

The Strands graph explicitly uses OllamaModel at a loopback HTTP address. It checks
/api/show for capabilities and rejects remote models. Transcript analysis selects
passage IDs. Optional visual analysis uses up to eight sampled, deduplicated JPEGs
only for vision-capable models. Llama 3.2 3B is text-only. OpenCV frames remain
available for manual review. Visual observations never establish ingredients or amounts.
Extraction groups IDs by field using structured JSON. Python validation checks source
support, then refinement preserves conflicts, timestamps and uncertainties. Review
all proposed changes. Small models can omit passages or misclassify evidence.

Each recording has a four-inference budget including read timeout retries, a 180-second
graph timeout and a 1500-token response limit per call. Model metadata checks do not
run inference. Missing dependencies, an offline server, malformed output or serialized
evidence over 6000 UTF-8 bytes leave deterministic extraction available with review notes.
The stored transcript is never shortened to fit the model.

Run `python -m pytest -q` and `python -X utf8 tests/offline_checks.py` for regression
checks. Install the optional dependencies for complete coverage. Automated tests mock
Ollama and AWS. They do not require model downloads.
