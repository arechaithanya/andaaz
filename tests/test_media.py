import shutil
import subprocess
import wave
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from backend.main import app
from backend.providers import local_transcriber as local
from backend.services import recipe_service as pipeline
from backend.services.video_service import sample_times


@pytest.fixture
def client():
    with TestClient(app) as client:
        yield client


def process(client, path, mode="local"):
    mime = "audio/wav" if path.suffix == ".wav" else "video/mp4"
    upload = client.post("/api/upload", files={"file": (path.name, path.read_bytes(), mime)})
    assert upload.status_code == 201
    rid = upload.json()["recording_id"]
    assert client.post(f"/api/process/{rid}", json={"mode": mode}).status_code == 202
    status = client.get(f"/api/status/{rid}").json()
    if status["state"] == "error":
        return status
    assert status["state"] == "complete"
    recipe = client.get("/api/recipes/" + status["recipe_id"]).json()
    assert len(recipe["recording"]["frames"]) == status["frame_count"]
    return recipe


def video(tmp_path, silent=False, long=False):
    pytest.importorskip("cv2")
    if not shutil.which("ffmpeg"):
        pytest.skip("FFmpeg required")
    path = tmp_path / "sample.mp4"
    args = ["ffmpeg", "-loglevel", "error", "-f", "lavfi", "-i", "color=size=64x64:rate=1"]
    if not silent:
        args.extend(["-f", "lavfi", "-i", "sine=frequency=440"])
    subprocess.run(args + ["-t", "2400" if long else "3", "-c:v", "mpeg4", str(path)],
                   check=True, timeout=60)
    return path


def test_long_silent_video(client, tmp_path):
    recipe = process(client, video(tmp_path, silent=True, long=True))
    frames = recipe["recording"]["frames"]
    assert len(frames) == 120
    assert frames[0]["seconds"] == 0
    assert frames[-1]["seconds"] >= 2379
    assert not recipe["original_transcript"]
    assert "audio track" in recipe["observations"][0]


def test_sampling_budget():
    assert sample_times(1) == [0]
    assert sample_times(20) == [0, 10]
    assert len(sample_times(86400)) == 120


def fail(*args):
    raise RuntimeError("Simulated failure")


@pytest.mark.parametrize("failure", ["audio", "transcription", "frames", None])
def test_video_steps(client, tmp_path, monkeypatch, failure):
    def transcribe(self, path, language):
        with wave.open(str(path)) as track:
            assert (track.getframerate(), track.getnchannels()) == (16000, 1)
        return {"text": "rice", "language": "en", "segments": []}

    monkeypatch.setattr(local.LocalTranscriber, "transcribe", fail if failure == "transcription" else transcribe)
    if failure == "audio":
        monkeypatch.setattr(pipeline, "audio_source", fail)
    if failure == "frames":
        monkeypatch.setattr(pipeline, "extract_frames", fail)
    recipe = process(client, video(tmp_path))
    assert bool(recipe["recording"]["frames"]) == (failure != "frames")
    assert recipe["original_transcript"] == ("" if failure in ("audio", "transcription") else "rice")
    if failure:
        assert "fail" in recipe["observations"][0]


def test_bad_media(client, tmp_path):
    pytest.importorskip("av")
    for name, content in [("bad.wav", b"RIFF1234WAVEbad"), ("bad.mp4", b"1234ftypisomjunk")]:
        path = tmp_path / name
        path.write_bytes(content)
        result = process(client, path)
        assert result["state"] == "error" and result["error"]
    for name, content, mime in [("empty.wav", b"", "audio/wav"), ("bad.aac", b"xx", "audio/aac"),
                                ("bad.wav", b"RIFF1234WAVE", "video/mp4")]:
        assert client.post("/api/upload", files={"file": (name, content, mime)}).status_code == 415


def test_audio_windows(client, tmp_path, monkeypatch):
    pytest.importorskip("av")
    path = tmp_path / "speech.wav"
    with wave.open(str(path), "wb") as track:
        track.setparams((1, 2, 16000, 0, "NONE", ""))
        track.writeframes(bytes(80000))
    monkeypatch.setattr(local, "CHUNK_SECONDS", 1)
    calls = []

    def recognize(samples, language, task="transcribe", **kwargs):
        calls.append((len(samples), language))
        text = "rice" if task == "translate" else "chawal"
        return [SimpleNamespace(start=0.1, end=0.4, text=text)], SimpleNamespace(language="hi")

    monkeypatch.setattr(local.LocalTranscriber, "_load_model", lambda self: SimpleNamespace(transcribe=recognize))
    recipe = process(client, path)
    assert recipe["language"] == "hi"
    assert calls == [(16000, None), (16000, "hi"), (16000, "hi"), (16000, "hi"),
                     (8000, "hi"), (8000, "hi")]
    for key in ("segments", "english_segments"):
        assert [s["start"] for s in recipe[key]] == [0.1, 1.1, 2.1]
    assert recipe["original_transcript"] == "chawal chawal chawal"
    assert recipe["english_transcript"] == "rice rice rice"


def test_partial_audio_preserves_segments(monkeypatch):
    def windows(path):
        yield 0, [1]
        yield 300, [2]
        yield 600, [3]
        raise RuntimeError("Damaged audio")

    def recognize(samples, language, **kwargs):
        if samples == [2]:
            raise ValueError("unreadable")
        if kwargs.get("task") == "translate":
            raise ValueError("translation unavailable")
        return [SimpleNamespace(start=1, end=2, text="chawal")], SimpleNamespace(language="hi")

    monkeypatch.setattr(local, "audio_chunks", windows)
    monkeypatch.setattr(local.LocalTranscriber, "_load_model", lambda self: SimpleNamespace(transcribe=recognize))
    result = local.LocalTranscriber().transcribe("unused", "auto")
    assert [item["start"] for item in result["segments"]] == [1, 601]
    assert result["language"] == "hi" and not result["english_segments"]
    warnings = " ".join(result["warnings"])
    assert "300s" in warnings and "Damaged audio" in warnings and "translation" in warnings


def test_oversized_frame_is_skipped(monkeypatch):
    cv2 = pytest.importorskip("cv2")
    capture = SimpleNamespace(isOpened=lambda: True, get=lambda key: 10000, release=lambda: None)
    monkeypatch.setattr(cv2, "VideoCapture", lambda path: capture)
    frames, notes = pipeline.extract_frames("huge.mp4", None)
    assert not frames and "resolution" in notes[0]


def test_hindi_frame_review_and_pdf(client, tmp_path, monkeypatch):
    text = "थोड़ा सा घी डालें।"
    monkeypatch.setattr(local.LocalTranscriber, "transcribe", lambda *args: {
        "language": "hi", "text": text, "segments": [dict(start=1, end=2, text=text)]})
    recipe = process(client, video(tmp_path))
    url = "/api/recipes/" + recipe["id"]
    moment = recipe["recording"]["guide"][0]
    assert moment["quote"] == text
    assert [p["label"] for p in moment["photos"]] == ["Before", "During"]
    for photo in moment["photos"]:
        response = client.get(f"{url}/frames/{photo['index']}")
        assert response.content.startswith(b"\xff\xd8")
    assert client.get(url + "/frames/-1").status_code == 404
    assert client.get(url + "/frames/200").status_code == 404
    assert client.get(url + "/pdf").content.startswith(b"%PDF")
    edit = dict(recipe_name="Halwa", corrections=["घी डालें।"],
                visual_evidence=[dict(seconds=1, visible="pinching")])
    updated = client.put(url, json=edit).json()
    assert not updated["visual_evidence"]
    assert updated["recording"]["guide"][0]["quote"] == "घी डालें।"
    assert updated["segments"][0]["text"] == text
