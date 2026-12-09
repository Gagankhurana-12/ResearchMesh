from abc import ABC, abstractmethod
from pathlib import Path
import re

import boto3
from botocore.exceptions import BotoCoreError, ClientError

from app.core.config import Settings, get_settings
from app.core.exceptions import ConfigurationError, ExternalServiceError

_BACKEND_ROOT = Path(__file__).resolve().parents[2]


class StorageBackend(ABC):
    """Abstract storage interface for uploaded PDF files."""

    backend_name: str

    @abstractmethod
    def save(
        self, key: str, data: bytes, content_type: str = "application/pdf"
    ) -> str:
        """Persist raw bytes at the given storage key and return the canonical key."""

    @abstractmethod
    def read(self, key: str) -> bytes:
        """Read raw bytes stored at the given key."""

    @abstractmethod
    def delete(self, key: str) -> None:
        """Delete the object at the given key if it exists."""

    @abstractmethod
    def exists(self, key: str) -> bool:
        """Return True if the object exists in storage."""


class LocalStorageBackend(StorageBackend):
    """Local filesystem storage backend for development and testing."""

    backend_name = "local"

    def __init__(self, base_dir: Path) -> None:
        self.base_dir = base_dir.resolve()
        self.base_dir.mkdir(parents=True, exist_ok=True)

    def _resolve_key(self, key: str) -> Path:
        normalized = key.replace("\\", "/").lstrip("/")
        if not normalized:
            raise ValueError("Storage key cannot be empty.")
        target = (self.base_dir / normalized).resolve()
        if not target.is_relative_to(self.base_dir):
            raise ValueError("Invalid storage key path traversal detected.")
        return target

    def save(
        self, key: str, data: bytes, content_type: str = "application/pdf"
    ) -> str:
        target = self._resolve_key(key)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        return key.replace("\\", "/").lstrip("/")

    def read(self, key: str) -> bytes:
        target = self._resolve_key(key)
        if not target.is_file():
            raise FileNotFoundError(f"Stored file not found for key: {key}")
        return target.read_bytes()

    def delete(self, key: str) -> None:
        target = self._resolve_key(key)
        if target.is_file():
            target.unlink()

    def exists(self, key: str) -> bool:
        return self._resolve_key(key).is_file()


class S3StorageBackend(StorageBackend):
    """S3-compatible object storage backend (AWS S3, Cloudflare R2, Supabase S3)."""

    backend_name = "s3"

    def __init__(
        self,
        *,
        bucket: str,
        access_key_id: str,
        secret_access_key: str,
        region: str = "auto",
        endpoint_url: str | None = None,
    ) -> None:
        self.bucket = bucket
        self._client = boto3.client(
            "s3",
            region_name=region,
            endpoint_url=endpoint_url or None,
            aws_access_key_id=access_key_id,
            aws_secret_access_key=secret_access_key,
        )

    def save(
        self, key: str, data: bytes, content_type: str = "application/pdf"
    ) -> str:
        normalized = key.replace("\\", "/").lstrip("/")
        try:
            self._client.put_object(
                Bucket=self.bucket,
                Key=normalized,
                Body=data,
                ContentType=content_type,
            )
        except (BotoCoreError, ClientError) as exc:
            raise ExternalServiceError(
                f"Failed to upload file to object storage ({type(exc).__name__})."
            ) from exc
        return normalized

    def read(self, key: str) -> bytes:
        normalized = key.replace("\\", "/").lstrip("/")
        try:
            response = self._client.get_object(Bucket=self.bucket, Key=normalized)
            return response["Body"].read()
        except (BotoCoreError, ClientError) as exc:
            raise ExternalServiceError(
                f"Failed to read file from object storage ({type(exc).__name__})."
            ) from exc

    def delete(self, key: str) -> None:
        normalized = key.replace("\\", "/").lstrip("/")
        try:
            self._client.delete_object(Bucket=self.bucket, Key=normalized)
        except (BotoCoreError, ClientError) as exc:
            raise ExternalServiceError(
                f"Failed to delete file from object storage ({type(exc).__name__})."
            ) from exc

    def exists(self, key: str) -> bool:
        normalized = key.replace("\\", "/").lstrip("/")
        try:
            self._client.head_object(Bucket=self.bucket, Key=normalized)
            return True
        except ClientError as exc:
            error_code = str(exc.response.get("Error", {}).get("Code", ""))
            if error_code in {"404", "NoSuchKey", "NotFound"}:
                return False
            raise ExternalServiceError(
                f"Failed to check object storage ({type(exc).__name__})."
            ) from exc
        except BotoCoreError as exc:
            raise ExternalServiceError(
                f"Failed to check object storage ({type(exc).__name__})."
            ) from exc


def sanitize_filename(filename: str) -> str:
    """Return a safe filename without directory components."""
    base = Path(filename).name.strip()
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "_", base).strip("._")
    return cleaned or "document.pdf"


def get_storage_backend(settings: Settings | None = None) -> StorageBackend:
    """Instantiate the configured storage backend."""
    resolved = settings or get_settings()
    if resolved.STORAGE_BACKEND == "s3":
        if (
            not resolved.S3_BUCKET
            or not resolved.S3_ACCESS_KEY_ID
            or not resolved.S3_SECRET_ACCESS_KEY
        ):
            raise ConfigurationError(
                "S3 storage requires S3_BUCKET, S3_ACCESS_KEY_ID, and S3_SECRET_ACCESS_KEY."
            )
        return S3StorageBackend(
            bucket=resolved.S3_BUCKET,
            access_key_id=resolved.S3_ACCESS_KEY_ID,
            secret_access_key=resolved.S3_SECRET_ACCESS_KEY,
            region=resolved.S3_REGION,
            endpoint_url=resolved.S3_ENDPOINT_URL,
        )

    storage_path = Path(resolved.LOCAL_STORAGE_DIR)
    if not storage_path.is_absolute():
        storage_path = _BACKEND_ROOT / storage_path
    return LocalStorageBackend(base_dir=storage_path)
