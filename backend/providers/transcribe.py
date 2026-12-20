"""Optional batch transcription. AWS imports and client creation happen only on use."""
import json
import math
import re
import time
from contextlib import closing
from uuid import uuid4

from .. import config
from .base import Transcriber
from .s3_storage import S3Storage


def normalize(document, language):
    """Use the service's complete text and word timings without estimating missing data."""
    try:
        results = document["results"]
        text = results["transcripts"][0]["transcript"]
        if not isinstance(text, str) or not text.strip():
            raise ValueError
        labels = {}
        for group in results.get("speaker_labels", {}).get("segments", []):
            for word in group.get("items", []):
                labels[float(word["start_time"])] = word.get("speaker_label") or group.get("speaker_label")
        segments = []
        for item in results.get("items", []):
            content = item["alternatives"][0]["content"]
            if not isinstance(content, str) or not content:
                raise ValueError
            if item["type"] == "punctuation":
                if segments:
                    segments[-1]["text"] += content
                continue
            if item["type"] != "pronunciation":
                raise ValueError
            start, end = float(item["start_time"]), float(item["end_time"])
            if not 0 <= start <= end or not math.isfinite(end):
                raise ValueError
            segment = {"start": start, "end": end, "text": content}
            speaker = item.get("speaker_label") or labels.get(start)
            if speaker:
                segment["speaker"] = speaker
            segments.append(segment)
        code = language or results.get("language_code") or ""
        if not isinstance(code, str):
            raise ValueError
        return {"text": text.strip(), "language": code, "segments": segments,
                "english_transcript": "", "english_segments": [], "demo": False}
    except (ValueError, TypeError, KeyError, IndexError, AttributeError, OverflowError) as exc:
        raise RuntimeError("Invalid or empty Amazon Transcribe result. Check the recording for speech.") from exc


class AmazonTranscriber(Transcriber):
    def __init__(self, progress):
        self.progress = progress
        self.storage = S3Storage(config.S3_BUCKET, config.AWS_REGION)
        self.prefix = config.TRANSCRIBE_PREFIX
        if not re.fullmatch(r"[\w-]+(?:/[\w-]+)*", self.prefix, re.ASCII):
            raise RuntimeError("Invalid ANDAAZ_TRANSCRIBE_PREFIX.")
        try:
            self.poll = int(config.TRANSCRIBE_POLL)
            self.timeout = int(config.TRANSCRIBE_TIMEOUT)
            self.speakers = int(config.TRANSCRIBE_SPEAKERS)
        except ValueError as exc:
            raise RuntimeError("Transcribe timing and speaker settings must be integers.") from exc
        if not (1 <= self.poll <= 300 and self.poll <= self.timeout <= 86400):
            raise RuntimeError("Check Transcribe polling interval and timeout.")
        if self.speakers != 0 and not 2 <= self.speakers <= 30:
            raise RuntimeError("Choose 0 or 2-30 speakers.")

    def _request(self, name, path, language):
        codes = {"en": config.TRANSCRIBE_ENGLISH, "hi": "hi-IN", "te": "te-IN"}
        if codes["en"] not in {"en-IN", "en-US", "en-GB"} or language not in (*codes, "auto"):
            raise RuntimeError("Unsupported Transcribe language setting.")
        fmt = path.suffix.lower().lstrip(".")
        if fmt not in {"wav", "mp3", "flac", "ogg", "m4a", "webm", "mp4"}:
            raise RuntimeError("Convert the recording to WAV for Amazon Transcribe.")
        key = f"{self.prefix}/input/{name}.{fmt}"
        request = {
            "TranscriptionJobName": name, "MediaFormat": fmt,
            "Media": {"MediaFileUri": f"s3://{self.storage.bucket}/{key}"},
            "OutputBucketName": self.storage.bucket,
            "OutputKey": f"{self.prefix}/output/{name}.json",
        }
        if language == "auto":
            request["IdentifyLanguage"] = True
        else:
            request["LanguageCode"] = codes[language]
        if self.speakers:
            request["Settings"] = {"ShowSpeakerLabels": True, "MaxSpeakerLabels": self.speakers}
        return key, request

    def _wait(self, client, request):
        name = request["TranscriptionJobName"]
        deadline = time.monotonic() + self.timeout
        response = client.start_transcription_job(**request)
        previous = None
        while True:
            job = response["TranscriptionJob"]
            status = job["TranscriptionJobStatus"]
            if job["TranscriptionJobName"] != name or status not in {
                "QUEUED", "IN_PROGRESS", "COMPLETED", "FAILED", "CANCELLED", "CANCELED"
            }:
                raise ValueError("Invalid job response")
            if status != previous:
                self.progress(name, status)
                previous = status
            if status == "COMPLETED":
                return job
            if status == "FAILED":
                raise RuntimeError("Amazon Transcribe job failed. Check media format, language and S3 permissions.")
            if status in {"CANCELLED", "CANCELED"}:
                raise RuntimeError("Amazon Transcribe job was cancelled.")
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise TimeoutError
            time.sleep(min(self.poll, remaining))
            if time.monotonic() >= deadline:
                raise TimeoutError
            response = client.get_transcription_job(TranscriptionJobName=name)

    def transcribe(self, path, language):
        try:
            import boto3
            from botocore.config import Config
            from botocore.exceptions import BotoCoreError, ClientError, NoCredentialsError
        except ImportError as exc:
            raise RuntimeError("Install requirements-s3.txt for Amazon Transcribe.") from exc

        name = "andaaz-" + uuid4().hex
        key, request = self._request(name, path, language)
        self.progress(name, "UPLOADING")
        try:
            client = boto3.client("transcribe", region_name=self.storage.region,
                                  config=Config(ignore_configured_endpoint_urls=True,
                                                connect_timeout=5, read_timeout=15,
                                                retries={"total_max_attempts": 3, "mode": "standard"}))
            with path.open("rb") as stream:
                self.storage.client.put_object(Bucket=self.storage.bucket, Key=key, Body=stream,
                                               ServerSideEncryption="AES256")
            self.progress(name, "SUBMITTING")
            job = self._wait(client, request)
            response = self.storage.client.get_object(Bucket=self.storage.bucket, Key=request["OutputKey"])
            with closing(response["Body"]) as body:
                document = json.load(body)
            return normalize(document, job.get("LanguageCode"))
        except TimeoutError as exc:
            self.progress(name, "TIMED_OUT")
            raise RuntimeError("Stopped waiting for Amazon Transcribe. Check the job before retrying to avoid duplicate charges.") from exc
        except NoCredentialsError as exc:
            raise RuntimeError("AWS credentials unavailable. Check the configured profile or IAM role.") from exc
        except ClientError as exc:
            code = exc.response.get("Error", {}).get("Code")
            if code in {"AccessDenied", "AccessDeniedException", "Forbidden", "403"}:
                raise RuntimeError("Access denied. Check IAM permissions for Transcribe and S3.") from exc
            if code == "NotFoundException":
                raise RuntimeError("Transcription job unavailable. Check whether it was deleted.") from exc
            raise RuntimeError("AWS request failed. Check the region, bucket and Transcribe settings.") from exc
        except (BotoCoreError, OSError) as exc:
            raise RuntimeError("AWS transcription unavailable. Check credentials, files and connectivity.") from exc
        except (ValueError, KeyError, TypeError, AttributeError) as exc:
            raise RuntimeError("Invalid Amazon Transcribe job or result response.") from exc
