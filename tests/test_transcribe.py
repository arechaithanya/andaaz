import io
import json
import shutil
import subprocess
from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient

from backend import config
from backend.main import app
from backend.providers import transcribe as aws

boto3 = pytest.importorskip("boto3")
from botocore.exceptions import ClientError, NoCredentialsError


def result():
    return {"results": {
        "transcripts": [{"transcript": "Rice."}],
        "items": [
            {"type": "pronunciation", "start_time": "1.23", "end_time": "2.5",
             "alternatives": [{"content": "Rice"}]},
            {"type": "punctuation", "alternatives": [{"content": "."}]},
        ],
        "speaker_labels": {"segments": [{"speaker_label": "spk_0", "items": [{"start_time": "1.23"}]}]},
    }}


@pytest.fixture
def cloud(monkeypatch, tmp_path):
    for key, value in {
        "TRANSCRIBER": "aws", "AWS_REGION": "ap-south-1", "S3_BUCKET": "andaaz-test",
        "TRANSCRIBE_PREFIX": "test/jobs", "TRANSCRIBE_POLL": "1", "TRANSCRIBE_TIMEOUT": "10",
        "TRANSCRIBE_SPEAKERS": "2", "TRANSCRIBE_ENGLISH": "en-IN",
    }.items():
        monkeypatch.setattr(config, key, value)
    s3, jobs = Mock(), Mock()
    monkeypatch.setattr(boto3, "client", lambda service, **kw: {"s3": s3, "transcribe": jobs}[service])
    monkeypatch.setattr(aws, "time", Mock(monotonic=Mock(return_value=0)))
    jobs.start_transcription_job.side_effect = lambda **kw: response(kw, "QUEUED")
    jobs.get_transcription_job.side_effect = lambda **kw: response(kw, "COMPLETED")
    s3.get_object.side_effect = lambda **kw: {"Body": io.BytesIO(json.dumps(result()).encode())}
    path = tmp_path / "speech.wav"
    path.write_bytes(b"RIFF1234WAVE")
    return aws.AmazonTranscriber(Mock()), path, jobs, s3


def response(params, status):
    return {"TranscriptionJob": {
        "TranscriptionJobName": params["TranscriptionJobName"], "TranscriptionJobStatus": status,
        "LanguageCode": params.get("LanguageCode", "te-IN"),
    }}


def test_submission_poll_result(cloud):
    provider, path, jobs, s3 = cloud
    states = iter(["IN_PROGRESS", "COMPLETED", "COMPLETED"])
    jobs.get_transcription_job.side_effect = lambda **kw: response(kw, next(states))
    transcript = provider.transcribe(path, "auto")
    args = jobs.start_transcription_job.call_args.kwargs
    assert args["IdentifyLanguage"] and "LanguageCode" not in args
    assert args["Settings"] == {"ShowSpeakerLabels": True, "MaxSpeakerLabels": 2}
    assert args["Media"]["MediaFileUri"] == "s3://andaaz-test/" + s3.put_object.call_args.kwargs["Key"]
    assert args["OutputKey"].endswith(".json")
    s3.get_object.assert_called_once_with(Bucket="andaaz-test", Key=args["OutputKey"])
    assert [call.args[1] for call in provider.progress.call_args_list] == [
        "UPLOADING", "SUBMITTING", "QUEUED", "IN_PROGRESS", "COMPLETED"]
    assert transcript["text"] == "Rice." and transcript["language"] == "te-IN"
    assert transcript["segments"] == [{"start": 1.23, "end": 2.5, "speaker": "spk_0", "text": "Rice."}]
    assert not transcript["english_transcript"]
    provider.transcribe(path, "en")
    assert args["TranscriptionJobName"] != jobs.start_transcription_job.call_args.kwargs["TranscriptionJobName"]


@pytest.mark.parametrize("language,code", [("te", "te-IN"), ("hi", "hi-IN"), ("en", "en-IN")])
def test_explicit_language(cloud, language, code):
    provider, path, jobs, _ = cloud
    jobs.get_transcription_job.side_effect = lambda **kw: response(dict(kw, LanguageCode=code), "COMPLETED")
    assert provider.transcribe(path, language)["language"] == code
    args = jobs.start_transcription_job.call_args.kwargs
    assert args["LanguageCode"] == code and "IdentifyLanguage" not in args


@pytest.mark.parametrize("status", ["FAILED", "CANCELLED", "UNKNOWN"])
def test_terminal_failures(cloud, status):
    provider, path, jobs, s3 = cloud
    jobs.get_transcription_job.side_effect = lambda **kw: response(kw, status)
    with pytest.raises(RuntimeError, match="failed|cancelled|Invalid"):
        provider.transcribe(path, "auto")
    s3.get_object.assert_not_called()


def test_sdk_request_shape(cloud):
    from botocore.session import get_session
    from botocore.validate import validate_parameters

    provider, path, _, _ = cloud
    model = get_session().get_service_model("transcribe")
    operation = model.operation_model("StartTranscriptionJob")
    for language in ("auto", "en", "hi", "te"):
        for fmt in ("wav", "mp3", "m4a", "flac", "webm", "ogg"):
            _, request = provider._request("andaaz-test", path.with_suffix("." + fmt), language)
            validate_parameters(request, operation.input_shape)
            assert fmt in model.shape_for("MediaFormat").enum
            if language != "auto":
                assert request["LanguageCode"] in model.shape_for("LanguageCode").enum


def test_audio_failure_and_retry(cloud):
    _, path, jobs, _ = cloud
    with TestClient(app) as client:
        assert client.get("/api/config").json()["amazon_transcribe"]
        rid = client.post("/api/upload", files={"file": (path.name, path.read_bytes(), "audio/wav")}).json()["recording_id"]
        for state in ("FAILED", "COMPLETED"):
            jobs.get_transcription_job.side_effect = lambda **kw: response(kw, state)
            assert client.post("/api/process/" + rid, json={"mode": "aws"}).status_code == 202
            status = client.get("/api/status/" + rid).json()
            assert status["transcription_job"]["status"] == state
            assert status["state"] == ("error" if state == "FAILED" else "complete")
        url = "/api/recipes/" + status["recipe_id"]
        recipe = client.get(url).json()
        content = {k: v for k, v in recipe.items() if k not in {"saved", "recording", "id", "created_at"}}
        content.update(recipe_name="Edited", mode="demo", original_transcript="changed")
        edited = client.put(url, json=content).json()
        assert edited["mode"] == "aws" and edited["original_transcript"] == "Rice."
        assert client.post(url + "/save").json()["saved"]


def test_timeout(cloud):
    provider, path, jobs, _ = cloud
    aws.time.monotonic.side_effect = [0, 9.5, 10]
    with pytest.raises(RuntimeError, match="Stopped waiting"):
        provider.transcribe(path, "auto")
    aws.time.sleep.assert_called_once_with(0.5)
    jobs.get_transcription_job.assert_not_called()
    assert provider.progress.call_args.args[1] == "TIMED_OUT"


@pytest.mark.parametrize("error", [NoCredentialsError(), ClientError(
    {"Error": {"Code": "AccessDeniedException", "Message": "private details"}}, "StartTranscriptionJob")])
def test_aws_error(cloud, error):
    provider, path, jobs, _ = cloud
    jobs.start_transcription_job.side_effect = error
    with pytest.raises(RuntimeError, match="credentials|IAM") as caught:
        provider.transcribe(path, "en")
    assert "private details" not in str(caught.value)


@pytest.mark.parametrize("field", ["AWS_REGION", "S3_BUCKET", "TRANSCRIBE_PREFIX", "TRANSCRIBE_POLL"])
def test_missing_settings(cloud, monkeypatch, field):
    monkeypatch.setattr(config, field, "")
    with pytest.raises(RuntimeError):
        aws.AmazonTranscriber(Mock())


@pytest.mark.parametrize("data", [b"bad", b"{}", b'{"results":{"transcripts":[]}}'])
def test_invalid_output(cloud, data):
    provider, path, _, s3 = cloud
    s3.get_object.side_effect = lambda **kw: {"Body": io.BytesIO(data)}
    with pytest.raises(RuntimeError, match="Invalid"):
        provider.transcribe(path, "auto")


def test_no_invented_metadata():
    assert aws.normalize(result(), None)["language"] == ""
    doc = result()
    doc["results"]["items"][0]["end_time"] = "-1"
    with pytest.raises(RuntimeError):
        aws.normalize(doc, None)


def test_video_to_aws(cloud, tmp_path):
    if not shutil.which("ffmpeg"):
        pytest.skip("Requires FFmpeg")
    _, _, jobs, s3 = cloud
    path = tmp_path / "video.mp4"
    subprocess.run(["ffmpeg", "-loglevel", "error", "-f", "lavfi", "-i", "color=size=64x64",
                    "-f", "lavfi", "-i", "sine=frequency=440", "-t", "2", "-c:v", "mpeg4",
                    str(path)], check=True, timeout=60)
    audio = []
    s3.put_object.side_effect = lambda **kw: audio.append(kw["Body"].read(12))
    with TestClient(app) as client:
        rid = client.post("/api/upload", files={"file": (path.name, path.read_bytes(), "video/mp4")}).json()["recording_id"]
        assert client.post("/api/process/" + rid, json={"mode": "aws"}).status_code == 202
        status = client.get("/api/status/" + rid).json()
        assert status["state"] == "complete"
        assert status["transcription_job"]["status"] == "COMPLETED"
        assert audio[0][8:] == b"WAVE"
        assert jobs.start_transcription_job.call_args.kwargs["MediaFormat"] == "wav"
        url = "/api/recipes/" + status["recipe_id"]
        recipe = client.get(url).json()
        assert recipe["mode"] == "aws" and recipe["original_transcript"] == "Rice."
        assert client.get(url + "/pdf").content.startswith(b"%PDF")


def test_opt_in_and_demo(monkeypatch):
    factory = Mock(side_effect=AssertionError("unexpected AWS request"))
    monkeypatch.setattr(boto3, "client", factory)
    with TestClient(app) as client:
        rid = client.post("/api/upload", files={"file": ("x.wav", b"RIFF1234WAVE", "audio/wav")}).json()["recording_id"]
        assert client.post("/api/process/" + rid, json={"mode": "aws"}).status_code == 422
        assert client.post("/api/process/" + rid, json={"mode": "demo"}).status_code == 202
        assert client.get("/api/status/" + rid).json()["state"] == "complete"
    factory.assert_not_called()
