import io
import wave
from unittest.mock import patch
import pytest
from fastapi.testclient import TestClient
from backend.main import app

def wav():
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as audio:
        audio.setnchannels(1)
        audio.setsampwidth(2)
        audio.setframerate(16000)
        audio.writeframes(b"\x00\x00" * 16000)
    return buffer.getvalue()

@pytest.fixture
def client():
    with TestClient(app) as c:
        yield c

def upload(client, data=None, name="family.wav", mime="audio/wav"):
    return client.post("/api/upload", files={"file": (name, wav() if data is None else data, mime)}, data={"language": "te", "dish": "Family dish"})

def create(client):
    result = upload(client)
    assert result.status_code == 201
    rid = result.json()["recording_id"]
    assert client.post(f"/api/process/{rid}", json={"mode":"demo"}).status_code == 202
    state = client.get(f"/api/status/{rid}").json()
    assert state["state"] == "complete", state
    return rid, state["recipe_id"]

def test_startup(client):
    assert client.get("/").status_code == 200
    assert "Andaaz" in client.get("/").text
    assert client.get("/api/config").json()["max_upload_mb"] == 1

@pytest.mark.parametrize("name,mime,data", [
    ("script.exe","application/octet-stream",b"bad"),
    ("fake.wav","audio/wav",b"not a wave"),
    ("fake.mp4","video/mp4",b"not a video"),
    ("file.wav","text/plain",b"RIFF1234WAVE"),
])
def test_invalid_upload(client,name,mime,data):
    assert upload(client,data,name,mime).status_code == 415

def test_upload_size(client):
    assert upload(client,b"RIFF1234WAVE" + b"x" * 1024*1024).status_code == 413

def test_invalid_language(client):
    assert client.post("/api/upload", files={"file":("x.wav",wav(),"audio/wav")},data={"language":"xx"}).status_code == 422

def test_audio_workflow(client):
    rid, recipe_id = create(client)
    url = f"/api/recipes/{recipe_id}"
    recipe = client.get(url).json()
    assert recipe["mode"] == "demo"
    assert recipe["ingredients"][1]["quantity"] is None
    assert recipe["recording"]["kind"] == "audio"
    assert not recipe["saved"]
    assert recipe_id not in [r["id"] for r in client.get("/api/recipes").json()]
    content = {k:v for k,v in recipe.items() if k not in {"id","saved","created_at","recording"}}
    content["recipe_name"] = "Grandma's rice"
    content["mode"] = "local"  # Source label must be immutable.
    content["ingredients"][1]["quantity"] = "1"
    content["ingredients"][1]["source"] = "user"
    edited = client.put(url,json=content)
    assert edited.status_code == 200
    assert edited.json()["mode"] == "demo"
    assert edited.json()["recipe_name"] == "Grandma's rice"
    assert client.post(url+"/save").json()["saved"]
    assert recipe_id in [r["id"] for r in client.get("/api/recipes").json()]
    pdf = client.get(url+"/pdf")
    assert pdf.status_code == 200
    assert pdf.headers["content-type"] == "application/pdf"
    assert pdf.content.startswith(b"%PDF")
    assert client.post(f"/api/process/{rid}",json={"mode":"demo"}).status_code == 409
    assert client.delete(url).status_code == 204
    assert client.get(url).status_code == 404

def test_video_optional_dependency(client):
    # Small ISO BMFF header only: validates routing, not successful video decoding.
    with patch("backend.services.recipe_service.extract_frames",return_value=([],["OpenCV unavailable; no video frames were analyzed."])):
        result=upload(client,b"\x00\x00\x00\x18ftypisom"+b"\x00"*16,"family.mp4","video/mp4")
        assert result.status_code==201
        rid=result.json()["recording_id"]
        assert client.post(f"/api/process/{rid}",json={"mode":"demo"}).status_code==202
        recipe=client.get("/api/recipes/"+client.get(f"/api/status/{rid}").json()["recipe_id"]).json()
        assert recipe["recording"]["kind"]=="video"
        assert "OpenCV unavailable" in recipe["observations"][0]

def test_local_dependency_error_can_retry(client):
    rid=upload(client).json()["recording_id"]
    with patch("backend.providers.local_transcriber.LocalTranscriber.transcribe",side_effect=RuntimeError("Faster-Whisper is not installed.")):
        assert client.post(f"/api/process/{rid}",json={"mode":"local"}).status_code==202
    assert client.get(f"/api/status/{rid}").json()["state"]=="error"
    assert client.post(f"/api/process/{rid}",json={"mode":"demo"}).status_code==202
    assert client.get(f"/api/status/{rid}").json()["state"]=="complete"

def test_invalid_requests(client):
    assert client.get("/api/status/nonexistent").status_code==404
    assert client.get("/api/recipes/nonexistent").status_code==404
    assert client.post("/api/process/nonexistent",json={"mode":"bad"}).status_code==422
    assert client.post("/api/upload").status_code==422
