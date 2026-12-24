"""S3 / MinIO compatible object storage backend using boto3."""

import io
from collections.abc import Iterator
from typing import Any, BinaryIO

import boto3
from botocore.exceptions import ClientError

from app.core.config import Settings
from app.core.exceptions import NotFoundError, StorageError
from app.storage.base import StorageBackend, validate_storage_key


class S3StorageBackend(StorageBackend):
    """Stores dataset artifacts in an S3-compatible bucket (AWS S3 or MinIO)."""

    def __init__(self, settings: Settings) -> None:
        self.bucket = settings.s3_bucket_name
        self.client: Any = boto3.client(
            "s3",
            endpoint_url=settings.s3_endpoint_url or None,
            aws_access_key_id=settings.s3_access_key,
            aws_secret_access_key=settings.s3_secret_key,
            region_name=settings.s3_region,
            use_ssl=settings.s3_use_ssl,
        )
        self._bucket_checked = False

    def _ensure_bucket(self) -> None:
        if self._bucket_checked:
            return
        try:
            self.client.head_bucket(Bucket=self.bucket)
        except ClientError:
            try:
                self.client.create_bucket(Bucket=self.bucket)
            except Exception as exc:
                raise StorageError(
                    f"Unable to initialize S3 bucket '{self.bucket}': {exc}"
                ) from exc
        self._bucket_checked = True

    def put_stream(
        self, key: str, stream: BinaryIO, *, content_type: str = "application/octet-stream"
    ) -> int:
        safe_key = validate_storage_key(key)
        self._ensure_bucket()
        start_pos = stream.tell() if stream.seekable() else 0
        try:
            self.client.upload_fileobj(
                stream,
                self.bucket,
                safe_key,
                ExtraArgs={"ContentType": content_type},
            )
            if stream.seekable():
                return int(stream.tell() - start_pos)
            head = self.client.head_object(Bucket=self.bucket, Key=safe_key)
            return int(head.get("ContentLength", 0))
        except Exception as exc:
            raise StorageError(f"S3 upload failed: {exc}") from exc

    def put_bytes(
        self, key: str, data: bytes, *, content_type: str = "application/octet-stream"
    ) -> int:
        self.put_stream(key, io.BytesIO(data), content_type=content_type)
        return len(data)

    def iter_chunks(self, key: str, chunk_size: int = 1_048_576) -> Iterator[bytes]:
        safe_key = validate_storage_key(key)
        try:
            obj = self.client.get_object(Bucket=self.bucket, Key=safe_key)
        except ClientError as exc:
            code = exc.response.get("Error", {}).get("Code", "")
            if code in ("NoSuchKey", "404"):
                raise NotFoundError("Stored dataset object not found.") from exc
            raise StorageError(f"S3 read failed: {exc}") from exc
        body = obj["Body"]
        try:
            while True:
                chunk = body.read(chunk_size)
                if not chunk:
                    break
                yield chunk
        finally:
            body.close()

    def read_bytes(self, key: str, *, max_bytes: int | None = None) -> bytes:
        chunks: list[bytes] = []
        total = 0
        for chunk in self.iter_chunks(key):
            if max_bytes is not None and total + len(chunk) > max_bytes:
                chunks.append(chunk[: max_bytes - total])
                break
            chunks.append(chunk)
            total += len(chunk)
        return b"".join(chunks)

    def exists(self, key: str) -> bool:
        safe_key = validate_storage_key(key)
        try:
            self.client.head_object(Bucket=self.bucket, Key=safe_key)
            return True
        except ClientError:
            return False

    def delete(self, key: str) -> None:
        safe_key = validate_storage_key(key)
        try:
            self.client.delete_object(Bucket=self.bucket, Key=safe_key)
        except ClientError as exc:
            raise StorageError(f"S3 delete failed: {exc}") from exc
