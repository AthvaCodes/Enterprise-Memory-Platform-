"""Local filesystem storage for uploaded source files."""

from __future__ import annotations

from pathlib import Path
from uuid import uuid4

from app.core.config import get_settings


def store_upload(original_name: str, content: bytes) -> str:
    settings = get_settings()
    safe_name = Path(original_name).name
    key = f"documents/{uuid4().hex}_{safe_name}"
    path = Path(settings.UPLOAD_DIR) / Path(key).name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content)
    return str(path)


def delete_upload(storage_path: str) -> None:
    if not storage_path:
        return
    path = Path(storage_path)
    try:
        path.unlink(missing_ok=True)
    except OSError:
        # Database deletion must not fail on an already-missing local file.
        pass
