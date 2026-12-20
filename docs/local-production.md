# Andaaz Se on this Windows laptop

Run from the project root in PowerShell with the existing .venv, FFmpeg on PATH,
Ollama desktop running locally, llama3.2:latest installed, and cached speech
and translation models under .venv/hf. No downloads occur on startup.

```powershell
ollama list
.\.venv\Scripts\python.exe -B local_server.py start
```

Open http://127.0.0.1:8765/ in Edge. Keep the terminal open. In another terminal use

```powershell
.\.venv\Scripts\python.exe -B local_server.py status
.\.venv\Scripts\python.exe -B local_server.py stop
```

Wait for shutdown before restarting. Start manually after a reboot. Development
startup is unchanged. This single-worker, no-reload profile sets process-local
overrides, disables dotenv loading with python-dotenv 1.2.4, binds only to IPv4
loopback, and restricts Python socket connections to loopback. It has no user
authentication. Use only on a trusted laptop. Keep Ollama local. One job runs
at a time. An interrupted job is marked for retry on startup.

The upload limit is 200 MiB. English uses Faster-Whisper base, Telugu prefers
IndicConformer. Strands uses local Ollama. Review all drafts against the recording.
Video frames are sampled every 10 seconds up to 120 frames. PyAV supplies WebM
timestamps when available. OpenCV writes JPEGs. Llama 3.2 is text-only.

Back up the whole data/local-production directory while stopped. It contains
cookbook.db, recordings/, processing/ (audio and frames), pdfs/ (a new copy
per export) and application.log (2 MB with four rotations). Recordings and
PDFs are private and accumulate on disk. The development cookbook is separate.
Verification directories contain sensitive test snapshots and should stay local.

## English recording and attribution

[Cooking with Laura Homemade Pasta](https://commons.wikimedia.org/wiki/File:Cooking_with_Laura_Homemade_Pasta.webm)
by Northampton Community Television, featuring Laura Alpern, edited by Julia
Alpern, 12 August 2014. [CC BY 3.0](https://creativecommons.org/licenses/by/3.0/).
[Unmodified original](https://upload.wikimedia.org/wikipedia/commons/d/d7/Cooking_with_Laura_Homemade_Pasta.webm)
saved as data/test-videos/Cooking_with_Laura_Homemade_Pasta.webm.
The local test derives audio, frames, thumbnails and machine transcripts.

- SHA-256 `dc2830bf5ac94dc7ba7d723d4375eb419849e724162185099b5acadcef786dc4`
- 151,942,357 bytes, 669.55 seconds, VP8 1280 x 720, Vorbis stereo 44,100 Hz.
- No embedded captions or Commons timed-text tracks. The
  [English subtitle page](https://commons.wikimedia.org/wiki/TimedText:Cooking_with_Laura_Homemade_Pasta.webm.en.srt)
  had no subtitles. Twelve sampled frames showed no burned-in captions.
  Independent offline large-v3-turbo recognition on 15-second audio excerpts
  found English about equal proportions at 00:45, cleaning sliced produce
  in water at 05:20 and stirring in boiling water at 09:50.
  This is a speech spot check, not a reference-caption accuracy score.

## Local verification on 20 December 2026

Edge uploaded the full WebM. The initial OpenCV random-seek attempt stalled
and remains as an interrupted job. After switching WebM to sequential PyAV
decoding, a fresh upload produced 67 frames, 16 kHz mono audio and 138
Faster-Whisper segments. The three spot checks agreed on the general meaning,
but the last one garbled the direction to separate pasta as it goes in.

The English draft needed review. All five ingredient rows were spurious.
The transcript exceeded the Ollama evidence budget. On six selected segments
(74-76 and 117-119, zero-based), the Strands workflow completed two local
model calls. Validation rejected unsupported references and retained a stir
instruction. The original Telugu MP4 produced six frames, 19 IndicConformer
segments and a poor rating. No verified instructions were extracted.

Draft snapshots are under data/local-production/verification-j4rss7w3/.
The cookbook test entries are edited drafts. Review markers were added to
transcript copies. No uncertain words were reconstructed. English ingredients
were manually reduced to salt, pepper and lemon juice with unknown quantities,
and instructions were shortened. Neither entry is a complete recipe.

Edge downloaded both PDFs. Rendered pages and the pre-restart hash manifest
are in data/local-production/verification-b_qryrpm/. A graceful restart
preserved both saved recipe payloads and 88 files including the interrupted
attempt. SQLite integrity returned ok. Edge reopened both entries.

Run the regression checks from the root with the local environment.

```powershell
.\.venv\Scripts\python.exe -B -m pytest -q -p no:cacheprovider
.\.venv\Scripts\python.exe -X utf8 tests/offline_checks.py
node --check frontend/app.js
.\.venv\Scripts\python.exe -m pip check
```
