from pathlib import Path
import subprocess
import sys
from threading import Lock

import pytest
from fastapi.testclient import TestClient

from backend.main import app


def test_isolated_local_configuration():
    # Run in a child so the permanent audit hook never affects the test runner.
    subprocess.run([sys.executable, "-B", "-c", """
import os, local_server
os.environ.update(ANDAAZ_STORAGE='s3', ANDAAZ_TRANSCRIBER='aws')
local_server.configure()
from backend import config
assert config.DATA == local_server.DATA
assert config.STORAGE == config.TRANSCRIBER == 'local'
assert config.AGENT_PROVIDER == 'ollama'
assert config.TELUGU_MODEL == 'indicconformer'
assert config.MAX_BYTES == 200 * 1024**2
"""], check=True, cwd=Path(__file__).resolve().parents[1])


def test_busy_and_release_after_missing_recording(monkeypatch):
    lock = Lock()
    monkeypatch.setattr(app.state, "processing_lock", lock, raising=False)
    with TestClient(app) as client:
        def submit():
            return client.post("/api/process/not-found", json={"mode": "local"})
        with lock:
            assert submit().status_code == 503
        assert submit().status_code == 404
        assert not lock.locked()


def test_webm_uses_presentation_time(tmp_path, monkeypatch):
    av = pytest.importorskip("av")
    pytest.importorskip("cv2")
    from backend.services import video_service
    monkeypatch.setattr(video_service, "FRAME_INTERVAL", 1)
    path = tmp_path / "timing.webm"
    with av.open(str(path), "w") as output:
        stream = output.add_stream("libvpx", rate=5)
        stream.codec_context.width = stream.codec_context.height = 32
        for i in range(12):
            frame = av.VideoFrame(32, 32, "yuv420p")
            for plane in frame.planes:
                plane.update(bytes(plane.buffer_size))
            frame.pts = i
            output.mux(stream.encode(frame))
        output.mux(stream.encode())
    frames, _ = video_service.extract_frames(path, tmp_path)
    assert [row["seconds"] for row in frames] == [0, 1, 2]
    assert all((tmp_path / row["filename"]).stat().st_size for row in frames)
