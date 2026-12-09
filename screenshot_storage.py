"""Permanent storage for bug-report screenshots (Replit App Storage).

Files written to the server's own disk can disappear when the published app
is redeployed or restarted, so screenshots are kept in the App Storage
bucket under the private directory instead.
"""
import logging
import os

logger = logging.getLogger(__name__)

SCREENSHOT_PREFIX = "bug-screenshots"

_CONTENT_TYPES = {
    "png": "image/png",
    "jpg": "image/jpeg",
    "jpeg": "image/jpeg",
    "webp": "image/webp",
}


def _private_prefix():
    """Object-name prefix inside the bucket for private files (e.g. '.private')."""
    private_dir = os.environ.get("PRIVATE_OBJECT_DIR", "")
    if not private_dir:
        raise RuntimeError("PRIVATE_OBJECT_DIR is not set; App Storage is not configured")
    # PRIVATE_OBJECT_DIR looks like '/<bucket-id>/.private'
    parts = [p for p in private_dir.split("/") if p]
    return "/".join(parts[1:])


def screenshot_object_name(filename):
    return f"{_private_prefix()}/{SCREENSHOT_PREFIX}/{filename}"


def _client():
    from replit.object_storage import Client
    bucket_id = os.environ.get("DEFAULT_OBJECT_STORAGE_BUCKET_ID")
    if not bucket_id:
        raise RuntimeError("DEFAULT_OBJECT_STORAGE_BUCKET_ID is not set; App Storage is not configured")
    return Client(bucket_id=bucket_id)


def save_screenshot(data: bytes, filename: str) -> str:
    """Upload screenshot bytes and return the object name. Raises on failure."""
    name = screenshot_object_name(filename)
    _client().upload_from_bytes(name, data)
    return name


def load_screenshot(filename: str) -> bytes:
    """Download a stored screenshot by the filename saved on the bug report."""
    return _client().download_as_bytes(screenshot_object_name(filename))


def content_type_for(filename: str) -> str:
    return _CONTENT_TYPES.get(filename.rsplit(".", 1)[-1].lower(), "application/octet-stream")
