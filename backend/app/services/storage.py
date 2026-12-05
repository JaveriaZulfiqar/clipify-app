"""Object storage abstraction — S3 in any deployed environment, MinIO (S3-compatible)
for local dev via docker-compose. Every generated artifact (audio today, video/
thumbnails/templates in later phases) goes through here instead of local disk,
so Artifact.storage_url is always an object-storage URL, never a filesystem path.
"""
import os
from pathlib import Path
from typing import BinaryIO, Union

import boto3
from botocore.client import Config
from botocore.exceptions import ClientError

S3_BUCKET_NAME = os.getenv("S3_BUCKET_NAME", "clipify-artifacts")
S3_ENDPOINT_URL = os.getenv("S3_ENDPOINT_URL")  # set for MinIO; unset uses real AWS S3
# Presigned URLs are handed to the browser, which can't resolve the internal
# Docker network hostname (S3_ENDPOINT_URL=http://minio:9000). Falls back to
# S3_ENDPOINT_URL when unset — same behavior as before this existed (fine for
# real AWS S3, which is publicly reachable either way).
S3_PUBLIC_ENDPOINT_URL = os.getenv("S3_PUBLIC_ENDPOINT_URL", S3_ENDPOINT_URL)
AWS_REGION = os.getenv("AWS_REGION", "us-east-1")


def _resolve_endpoint(explicit: str | None) -> str:
    if explicit:
        return explicit
    if S3_ENDPOINT_URL:
        return S3_ENDPOINT_URL
    # Real AWS S3 — an explicit regional endpoint, not boto3's ambient
    # resolution. A real deploy hit SignatureDoesNotMatch on presigned URLs
    # because boto3 resolved the legacy global s3.amazonaws.com endpoint
    # while signing for this region's credential scope; forcing the
    # regional host here keeps signing and the request URL consistent.
    return f"https://s3.{AWS_REGION}.amazonaws.com"


def _client(endpoint_url: str | None = None):
    return boto3.client(
        "s3",
        endpoint_url=_resolve_endpoint(endpoint_url),
        aws_access_key_id=os.getenv("AWS_ACCESS_KEY_ID"),
        aws_secret_access_key=os.getenv("AWS_SECRET_ACCESS_KEY"),
        region_name=AWS_REGION,
        config=Config(signature_version="s3v4"),
    )


def ensure_bucket() -> None:
    client = _client()
    try:
        client.head_bucket(Bucket=S3_BUCKET_NAME)
    except ClientError:
        client.create_bucket(Bucket=S3_BUCKET_NAME)


def upload_file(local_path: Union[str, Path], key: str, content_type: str | None = None) -> str:
    """Upload a local file to object storage under `key`, return its storage_url."""
    client = _client()
    extra_args = {"ContentType": content_type} if content_type else {}
    client.upload_file(str(local_path), S3_BUCKET_NAME, key, ExtraArgs=extra_args)
    return f"s3://{S3_BUCKET_NAME}/{key}"


def upload_fileobj(fileobj: BinaryIO, key: str, content_type: str | None = None) -> str:
    client = _client()
    extra_args = {"ContentType": content_type} if content_type else {}
    client.upload_fileobj(fileobj, S3_BUCKET_NAME, key, ExtraArgs=extra_args)
    return f"s3://{S3_BUCKET_NAME}/{key}"


def download_bytes(key: str) -> bytes:
    """Fetch an object's full contents through the backend rather than handing
    the browser a presigned URL — the presigned host (S3_PUBLIC_ENDPOINT_URL)
    is only guaranteed reachable from wherever it was configured for (e.g. the
    server itself, over plain HTTP), not from an arbitrary client's browser
    sitting behind the site's HTTPS origin. Same reasoning /voice/generate
    already uses for streaming audio back in the response body."""
    client = _client()
    obj = client.get_object(Bucket=S3_BUCKET_NAME, Key=key)
    return obj["Body"].read()


def object_exists(key: str) -> bool:
    """True when the object is stored (a HEAD request, nothing downloaded)."""
    try:
        _client().head_object(Bucket=S3_BUCKET_NAME, Key=key)
        return True
    except Exception:  # noqa: BLE001 (missing key, or storage unreachable: either way it cannot be used)
        return False


def download_to_path(key: str, local_path: Union[str, Path]) -> str:
    client = _client()
    Path(local_path).parent.mkdir(parents=True, exist_ok=True)
    client.download_file(S3_BUCKET_NAME, key, str(local_path))
    return str(local_path)


def presigned_url(key: str, expires_in: int = 3600) -> str:
    """A time-limited HTTPS URL the frontend can hit directly (e.g. for playback/download)."""
    client = _client(endpoint_url=S3_PUBLIC_ENDPOINT_URL)
    return client.generate_presigned_url(
        "get_object",
        Params={"Bucket": S3_BUCKET_NAME, "Key": key},
        ExpiresIn=expires_in,
    )


def key_from_storage_url(storage_url: str) -> str:
    """s3://bucket/some/key.mp3 -> some/key.mp3"""
    prefix = f"s3://{S3_BUCKET_NAME}/"
    if storage_url.startswith(prefix):
        return storage_url[len(prefix):]
    raise ValueError(f"storage_url {storage_url!r} is not in this bucket ({S3_BUCKET_NAME})")


def delete_object(key: str) -> None:
    """Removes one stored file. Missing files are not an error (deleting twice must be harmless)."""
    try:
        _client().delete_object(Bucket=S3_BUCKET_NAME, Key=key)
    except ClientError:
        pass

