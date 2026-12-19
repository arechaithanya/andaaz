import shutil
import subprocess
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from backend.database import Session
from backend.main import app
from backend.models import Recording
from backend.providers.s3_storage import S3Storage, StorageError
from backend.services import storage_service

moto = pytest.importorskip("moto")
BUCKET = "andaaz-mock-only"
WAV = b"RIFF1234WAVE" + bytes(128)


@pytest.fixture
def cloud(monkeypatch):
    for key in ("AWS_PROFILE", "AWS_DEFAULT_PROFILE"):
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setenv("AWS_EC2_METADATA_DISABLED", "true")
    with moto.mock_aws():
        provider = S3Storage(BUCKET, "us-east-1")
        provider.client.create_bucket(Bucket=BUCKET)
        monkeypatch.setattr(storage_service, "storage", provider)
        with TestClient(app) as client:
            yield client, provider


def upload(client, name="family.wav", data=WAV, mime="audio/wav"):
    return client.post("/api/upload", files={"file": (name, data, mime)})


def process(client, rid, mode="demo"):
    assert client.post("/api/process/" + rid, json={"mode": mode}).status_code == 202
    return client.get("/api/status/" + rid).json()


def test_private_round_trip(cloud):
    client, store = cloud
    response = upload(client, "../family.wav", mime="application/octet-stream")
    assert response.status_code == 201
    assert response.json()["filename"] == "family.wav"
    rid = response.json()["recording_id"]
    with Session() as db:
        ref = db.get(Recording, rid).storage_key
    assert ref.startswith(store.prefix) and "family" not in ref
    key = ref.split("/", 3)[3]
    obj = store.client.head_object(Bucket=BUCKET, Key=key)
    assert obj["ContentType"] == "audio/wav"
    assert obj["ServerSideEncryption"] == "AES256"
    acl = store.client.get_object_acl(Bucket=BUCKET, Key=key)
    assert all(g["Grantee"]["Type"] == "CanonicalUser" for g in acl["Grants"])
    with store.materialize(ref, len(WAV)) as path:
        assert path.read_bytes() == WAV
    assert not path.exists()
    with pytest.raises(StorageError, match="size"):
        with store.materialize(ref, 1):
            pytest.fail("wrong size accepted")
    assert process(client, rid)["state"] == "complete"
    assert storage_service.provider_for("legacy.wav") is storage_service.local


def test_video_artifacts(cloud, tmp_path):
    pytest.importorskip("cv2")
    if not shutil.which("ffmpeg"):
        pytest.skip("FFmpeg required")
    client, store = cloud
    path = tmp_path / "food.mp4"
    subprocess.run(["ffmpeg", "-loglevel", "error", "-f", "lavfi", "-i", "color=size=64x64",
                    "-f", "lavfi", "-i", "sine=frequency=440", "-t", "2", "-c:v", "mpeg4",
                    str(path)], check=True, timeout=60)
    rid = upload(client, path.name, path.read_bytes(), "video/mp4").json()["recording_id"]
    with patch("backend.services.recipe_service.LocalTranscriber.transcribe",
               return_value={"text": "rice", "language": "en", "segments": []}):
        status = process(client, rid, "local")
    assert status["state"] == "complete" and status["frame_count"] == 1
    files = store.client.list_objects_v2(Bucket=BUCKET)["Contents"]
    objects = {o["Key"]: store.client.get_object(Bucket=BUCKET, Key=o["Key"]) for o in files}
    assert sorted(o["ContentType"] for o in objects.values()) == ["audio/wav", "image/jpeg", "video/mp4"]
    assert objects[f"andaaz/processing/{rid}/audio.wav"]["Body"].read(4) == b"RIFF"
    assert objects[f"andaaz/processing/{rid}/frame-0.jpg"]["Body"].read(2) == bytes([255, 216])


def test_failed_put_and_validation(cloud):
    client, store = cloud
    with Session() as db:
        count = db.query(Recording).count()
    with patch.object(store.client, "put_object", side_effect=OSError("sensitive details")) as put:
        assert upload(client, data=WAV + bytes(1024**2)).status_code == 413
        assert upload(client, data=b"bad").status_code == 415
        put.assert_not_called()
        response = upload(client)
        assert response.status_code == 503 and "sensitive" not in response.text
    with Session() as db:
        assert db.query(Recording).count() == count


def test_database_rollback(cloud):
    client, store = cloud
    with patch("backend.api.upload.Session.begin", side_effect=RuntimeError("db down")):
        with pytest.raises(RuntimeError, match="db down"):
            upload(client)
    assert store.client.list_objects_v2(Bucket=BUCKET)["KeyCount"] == 0


def test_artifact_failure_retries_without_duplicate_recipe(cloud):
    client, store = cloud
    rid = upload(client, "test.mp4", b"1234ftypisom", "video/mp4").json()["recording_id"]

    def sample(path, directory):
        (directory / "frame-0.jpg").write_bytes(b"sample frame")
        return [{"filename": "frame-0.jpg", "seconds": 0}], []

    with patch("backend.services.recipe_service.extract_frames", side_effect=sample):
        with patch.object(store.client, "put_object", side_effect=OSError("sensitive details")):
            status = process(client, rid)
            assert status["state"] == "error" and status["recipe_id"] is None
            assert "output upload" in status["error"] and "sensitive" not in status["error"]
        assert process(client, rid)["state"] == "complete"
    assert store.client.list_objects_v2(Bucket=BUCKET)["KeyCount"] == 2


def test_failed_get_can_retry(cloud):
    client, store = cloud
    rid = upload(client).json()["recording_id"]
    with patch.object(store.client, "get_object", side_effect=OSError("private details")):
        result = process(client, rid)
        assert result["state"] == "error"
        assert "S3 download" in result["error"] and "private" not in result["error"]
    assert process(client, rid)["state"] == "complete"


def test_location_guards(cloud, monkeypatch):
    _, store = cloud
    with pytest.raises(StorageError):
        S3Storage("", "")
    for key in [store.prefix + "../secret", "s3://other-bucket/file.wav"]:
        with pytest.raises(StorageError):
            store.delete(key)
    monkeypatch.setattr(storage_service, "storage", storage_service.local)
    with pytest.raises(StorageError):
        storage_service.provider_for(store.prefix + "file.wav")
