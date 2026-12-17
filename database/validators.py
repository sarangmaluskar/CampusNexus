"""Input validation, NoSQL injection prevention, and secure file upload checks."""

import os
import re
import uuid
from pathlib import Path
from typing import Any

from django.conf import settings
from PIL import Image

EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}$")
PHONE_RE = re.compile(r"^[+\d][\d\s\-()]{6,19}$")

ALLOWED_DOC_EXTENSIONS = {".pdf", ".doc", ".docx", ".ppt", ".pptx", ".txt", ".zip"}
ALLOWED_IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}


def sanitize_text(value: Any, max_len: int = 2000) -> str:
    """Coerce value to stripped string without null bytes."""
    if value is None:
        return ""
    text = str(value).replace("\x00", "").strip()
    return text[:max_len]


def sanitize_dict(data: dict) -> dict:
    """Reject or strip MongoDB operator keys (`$` / `.`) to prevent NoSQL injection."""
    if not isinstance(data, dict):
        return {}
    cleaned = {}
    for key, val in data.items():
        k = str(key)
        if k.startswith("$") or "." in k:
            continue
        if isinstance(val, dict):
            cleaned[k] = sanitize_dict(val)
        elif isinstance(val, list):
            cleaned[k] = [sanitize_dict(v) if isinstance(v, dict) else v for v in val]
        else:
            cleaned[k] = val
    return cleaned


def safe_regex_query(search_term: str) -> dict:
    """Return a safe case-insensitive regex filter with metacharacters escaped."""
    cleaned = sanitize_text(search_term, max_len=100)
    return {"$regex": re.escape(cleaned), "$options": "i"}


def validate_email(email: str) -> tuple[bool, str]:
    cleaned = sanitize_text(email, 254).lower()
    if not EMAIL_RE.match(cleaned):
        return False, "Please enter a valid email address."
    return True, cleaned


def validate_phone(phone: str) -> tuple[bool, str]:
    cleaned = sanitize_text(phone, 24)
    if not PHONE_RE.match(cleaned):
        return False, "Please enter a valid phone number."
    return True, cleaned


def validate_password_strength(password: str) -> tuple[bool, str]:
    if not password or len(password) < 8:
        return False, "Password must be at least 8 characters long."
    if not re.search(r"[A-Za-z]", password) or not re.search(r"\d", password):
        return False, "Password must include at least one letter and one number."
    return True, ""


def validate_int(value: Any, default: int = 0, min_val: int | None = None, max_val: int | None = None) -> int:
    try:
        num = int(value)
    except (TypeError, ValueError):
        return default
    if min_val is not None and num < min_val:
        return min_val
    if max_val is not None and num > max_val:
        return max_val
    return num


def validate_float(value: Any, default: float = 0.0, min_val: float | None = None, max_val: float | None = None) -> float:
    try:
        num = float(value)
    except (TypeError, ValueError):
        return default
    if min_val is not None and num < min_val:
        return min_val
    if max_val is not None and num > max_val:
        return max_val
    return num


def save_uploaded_file(uploaded_file, subdir: str, image_only: bool = False) -> tuple[bool, str]:
    """Validate and save an uploaded file inside MEDIA_ROOT/<subdir> safely."""
    if not uploaded_file:
        return False, "No file provided."

    max_bytes = getattr(settings, "MAX_UPLOAD_SIZE_MB", 10) * 1024 * 1024
    if uploaded_file.size > max_bytes:
        return False, f"File size exceeds {getattr(settings, 'MAX_UPLOAD_SIZE_MB', 10)} MB limit."

    ext = Path(uploaded_file.name).suffix.lower()
    allowed = ALLOWED_IMAGE_EXTENSIONS if image_only else (ALLOWED_DOC_EXTENSIONS | ALLOWED_IMAGE_EXTENSIONS)
    if ext not in allowed:
        return False, f"Unsupported file type '{ext}'. Allowed: {', '.join(sorted(allowed))}"

    if image_only:
        try:
            uploaded_file.seek(0)
            img = Image.open(uploaded_file)
            img.verify()
            uploaded_file.seek(0)
        except Exception:
            return False, "Uploaded file is not a valid image."

    safe_name = f"{uuid.uuid4().hex}{ext}"
    target_dir = Path(settings.MEDIA_ROOT) / subdir
    target_dir.mkdir(parents=True, exist_ok=True)
    target_path = target_dir / safe_name

    with open(target_path, "wb+") as dest:
        for chunk in uploaded_file.chunks():
            dest.write(chunk)

    return True, f"{subdir}/{safe_name}"
