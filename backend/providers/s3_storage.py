import re
import shutil
from contextlib import closing, contextmanager
from functools import cached_property
from pathlib import Path
from tempfile import TemporaryDirectory

from .base import StorageError, StorageProvider


@contextmanager
def s3_operation(action):
    try:
        yield
    except StorageError:
        raise
    except Exception as exc:
        raise StorageError(
            f"S3 {action} failed. Check credentials, bucket region, permissions and connectivity."
        ) from exc


class S3Storage(StorageProvider):
    def __init__(self, bucket, region):
        if not region or not re.fullmatch(r"[a-z0-9][a-z0-9.-]{1,61}[a-z0-9]", bucket):
            raise StorageError("Set AWS_REGION and AWS_S3_BUCKET for S3 storage.")
        self.bucket = bucket
        self.region = region
        self.prefix = f"s3://{bucket}/andaaz/recordings/"

    @cached_property
    def client(self):
        try:
            import boto3
            from botocore.config import Config
        except ImportError as exc:
            raise StorageError("Install requirements-s3.txt to use S3 storage.") from exc
        return boto3.client("s3", region_name=self.region, use_ssl=True,
                            config=Config(connect_timeout=5, read_timeout=60,
                                          ignore_configured_endpoint_urls=True,
                                          retries={"total_max_attempts": 3, "mode": "standard"}))

    def _key(self, reference):
        name = reference.removeprefix(self.prefix)
        if name == reference or not re.fullmatch(r"[0-9a-f]{32}\.[a-z0-9]+", name):
            raise StorageError("Recording does not belong to the configured S3 location.")
        return "andaaz/recordings/" + name

    def _put(self, key, stream, content_type):
        self.client.put_object(Bucket=self.bucket, Key=key, Body=stream,
                               ContentType=content_type, ServerSideEncryption="AES256")

    def save(self, name, stream, content_type):
        reference = self.prefix + name
        with s3_operation("upload"):
            self._put(self._key(reference), stream, content_type)
        return reference

    @contextmanager
    def materialize(self, key, size):
        with TemporaryDirectory(prefix="andaaz-s3-") as directory:
            object_key = self._key(key)
            path = Path(directory) / Path(object_key).name
            with s3_operation("download"):
                response = self.client.get_object(Bucket=self.bucket, Key=object_key)
                with closing(response["Body"]) as body:
                    if response["ContentLength"] != size:
                        raise StorageError("Stored recording size changed. Check the original upload.")
                    with path.open("wb") as output:
                        shutil.copyfileobj(body, output, 1024 * 1024)
                if path.stat().st_size != size:
                    raise StorageError("Incomplete S3 download. Please retry.")
            yield path

    def store_artifacts(self, recording_id, files):
        with s3_operation("processing output upload"):
            for path in files:
                mime = "audio/wav" if path.suffix == ".wav" else "image/jpeg"
                with path.open("rb") as stream:
                    self._put(f"andaaz/processing/{recording_id}/{path.name}", stream, mime)

    def delete(self, key):
        with s3_operation("rollback"):
            self.client.delete_object(Bucket=self.bucket, Key=self._key(key))
