"""PyMongo connection management and document serialization utilities."""

import os
import threading
from datetime import date, datetime
from typing import Any

from bson import ObjectId
from dotenv import load_dotenv
from pymongo import MongoClient
from pymongo.errors import PyMongoError

load_dotenv()

COLLECTIONS = (
    "users",
    "sessions",
    "students",
    "faculty",
    "departments",
    "courses",
    "subjects",
    "admissions",
    "attendance",
    "examinations",
    "results",
    "fees",
    "payments",
    "timetable",
    "assignments",
    "submissions",
    "study_materials",
    "books",
    "library_transactions",
    "leave_requests",
    "announcements",
    "notifications",
    "events",
    "contact_messages",
)

_lock = threading.Lock()
_client = None


def _get_config():
    """Read MongoDB URI and database name from Django settings or environment."""
    uri = os.getenv("MONGODB_URI", "mongodb://localhost:27017/")
    db_name = os.getenv("MONGODB_DB_NAME", "campusnexus_db")
    try:
        from django.conf import settings

        if settings.configured:
            uri = getattr(settings, "MONGODB_URI", uri)
            db_name = getattr(settings, "MONGODB_DB_NAME", db_name)
    except Exception:
        pass
    return uri, db_name


def get_client():
    """Return a singleton MongoClient (or mongomock client when explicitly enabled for tests)."""
    global _client
    if _client is not None:
        return _client

    with _lock:
        if _client is not None:
            return _client

        if os.getenv("USE_MONGOMOCK") == "1":
            import mongomock

            _client = mongomock.MongoClient()
            return _client

        uri, _ = _get_config()
        _client = MongoClient(
            uri,
            serverSelectionTimeoutMS=5000,
            connectTimeoutMS=5000,
            socketTimeoutMS=15000,
        )
        return _client


def reset_client():
    """Close and reset cached client (useful in tests or config reloads)."""
    global _client
    with _lock:
        if _client is not None:
            try:
                _client.close()
            except Exception:
                pass
            _client = None


def get_db():
    """Return the active campusnexus_db database handle."""
    _, db_name = _get_config()
    return get_client()[db_name]


def get_collection(name: str):
    """Return a MongoDB collection by name."""
    return get_db()[name]


def ping_db() -> tuple[bool, str]:
    """Verify live MongoDB connectivity."""
    try:
        client = get_client()
        client.admin.command("ping")
        return True, "Connected to MongoDB"
    except PyMongoError as exc:
        return False, str(exc)
    except Exception as exc:
        return False, str(exc)


def to_object_id(value: Any) -> ObjectId | None:
    """Safely convert a string or ObjectId into an ObjectId, or return None if invalid."""
    if isinstance(value, ObjectId):
        return value
    if isinstance(value, str):
        cleaned = value.strip()
        if ObjectId.is_valid(cleaned):
            return ObjectId(cleaned)
    return None


def _convert_value(val: Any) -> Any:
    """Recursively convert BSON types into JSON- and template-friendly Python types."""
    if isinstance(val, ObjectId):
        return str(val)
    if isinstance(val, datetime):
        return val.isoformat()
    if isinstance(val, date):
        return val.isoformat()
    if isinstance(val, list):
        return [_convert_value(item) for item in val]
    if isinstance(val, dict):
        return serialize_doc(val)
    return val


def serialize_doc(doc: dict | None) -> dict | None:
    """Convert a MongoDB document into a clean dict with string `id` and serialized nested fields."""
    if doc is None:
        return None
    result = {}
    for key, val in doc.items():
        if key == "_id":
            result["id"] = str(val)
        else:
            result[key] = _convert_value(val)
    return result


def serialize_list(docs: list[dict]) -> list[dict]:
    """Serialize a list of MongoDB documents."""
    return [serialize_doc(doc) for doc in docs if doc is not None]
