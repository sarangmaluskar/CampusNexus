"""MongoDB authentication helpers, password hashing, rate limiting, and notifications."""

from datetime import datetime, timedelta, timezone
import bcrypt
from bson import ObjectId
from django.conf import settings

from database.mongo import get_collection, to_object_id
from database.validators import sanitize_text


class AnonymousMongoUser:
    """Represents an unauthenticated visitor."""

    id = None
    username = ""
    email = ""
    full_name = "Guest"
    role = None
    avatar_url = ""
    permissions = []
    is_active = False
    is_authenticated = False
    is_anonymous = True

    def has_permission(self, perm: str) -> bool:
        return False


class MongoUser:
    """Authenticated user loaded from MongoDB `users` collection."""

    is_authenticated = True
    is_anonymous = False

    def __init__(self, doc: dict):
        self.id = str(doc["_id"])
        self.object_id = doc["_id"]
        self.username = doc.get("username", "")
        self.email = doc.get("email", "")
        self.full_name = doc.get("full_name", self.username)
        self.role = doc.get("role", "student")
        self.avatar_url = doc.get("avatar_url", "")
        self.permissions = doc.get("permissions", [])
        self.is_active = doc.get("is_active", True)

    def has_permission(self, perm: str) -> bool:
        if self.role == "admin":
            return True
        return perm in self.permissions


def hash_password(plain_password: str) -> str:
    """Hash a plaintext password using bcrypt."""
    salt = bcrypt.gensalt(rounds=12)
    return bcrypt.hashpw(plain_password.encode("utf-8"), salt).decode("utf-8")


def verify_password(plain_password: str, password_hash: str) -> bool:
    """Verify a plaintext password against a stored bcrypt hash."""
    if not plain_password or not password_hash:
        return False
    try:
        return bcrypt.checkpw(
            plain_password.encode("utf-8"),
            password_hash.encode("utf-8"),
        )
    except Exception:
        return False


def get_client_ip(request) -> str:
    """Extract client IP address safely."""
    xff = request.META.get("HTTP_X_FORWARDED_FOR")
    if xff:
        return xff.split(",")[0].strip()[:64]
    return request.META.get("REMOTE_ADDR", "0.0.0.0")[:64]


def _rate_limit_key(ip: str, identifier: str) -> str:
    ident = sanitize_text(identifier, 120).lower()
    return f"ratelimit:{ip}:{ident}"


def is_login_rate_limited(ip: str, identifier: str) -> tuple[bool, int]:
    """Check if login attempts exceeded threshold within the configured window."""
    max_attempts = getattr(settings, "LOGIN_RATE_LIMIT_MAX_ATTEMPTS", 5)
    now = datetime.now(timezone.utc)
    doc = get_collection("sessions").find_one(
        {
            "session_key": _rate_limit_key(ip, identifier),
            "type": "rate_limit",
            "expire_date": {"$gt": now},
        }
    )
    if not doc:
        return False, 0
    attempts = int(doc.get("attempts", 0))
    if attempts >= max_attempts:
        exp = doc["expire_date"]
        if exp.tzinfo is None:
            exp = exp.replace(tzinfo=timezone.utc)
        remaining = max(1, int((exp - now).total_seconds()))
        return True, remaining
    return False, 0


def record_failed_login(ip: str, identifier: str):
    """Increment failed login attempts for IP + identifier in MongoDB TTL store."""
    window = getattr(settings, "LOGIN_RATE_LIMIT_WINDOW_SECONDS", 300)
    now = datetime.now(timezone.utc)
    expire_date = now + timedelta(seconds=window)
    key = _rate_limit_key(ip, identifier)
    col = get_collection("sessions")
    existing = col.find_one({"session_key": key, "type": "rate_limit", "expire_date": {"$gt": now}})
    if existing:
        col.update_one(
            {"_id": existing["_id"]},
            {"$inc": {"attempts": 1}, "$set": {"updated_at": now}},
        )
    else:
        col.update_one(
            {"session_key": key},
            {
                "$set": {
                    "session_key": key,
                    "type": "rate_limit",
                    "attempts": 1,
                    "expire_date": expire_date,
                    "updated_at": now,
                }
            },
            upsert=True,
        )


def clear_failed_logins(ip: str, identifier: str):
    """Reset failed login counter after successful authentication."""
    get_collection("sessions").delete_one(
        {"session_key": _rate_limit_key(ip, identifier), "type": "rate_limit"}
    )


def authenticate_user(identifier: str, password: str, expected_role: str | None = None) -> tuple[dict | None, str]:
    """Authenticate a user by email, username, student_id, or employee_id with optional role check."""
    raw_ident = sanitize_text(identifier, 120)
    ident = raw_ident.lower()
    upper_ident = raw_ident.upper()
    if not ident or not password:
        return None, "Email/Username and password are required."

    users = get_collection("users")
    user_doc = users.find_one({"$or": [{"email": ident}, {"username": ident}, {"username": raw_ident}]})

    if not user_doc:
        stu = get_collection("students").find_one({"student_id": upper_ident})
        if stu and stu.get("user_id"):
            user_doc = users.find_one({"_id": stu["user_id"]})

    if not user_doc:
        fac = get_collection("faculty").find_one({"employee_id": upper_ident})
        if fac and fac.get("user_id"):
            user_doc = users.find_one({"_id": fac["user_id"]})

    if not user_doc:
        return None, "Invalid credentials. Please check your email/username/ID and password."

    if not user_doc.get("is_active", True):
        return None, "Your account is currently deactivated. Contact the administrator."

    if not verify_password(password, user_doc.get("password_hash", "")):
        return None, "Invalid credentials. Please check your email/username and password."

    if expected_role and user_doc.get("role") != expected_role:
        return None, f"This portal is restricted to {expected_role.title()} accounts."

    return user_doc, ""


def login_user(request, user_doc: dict):
    """Persist authenticated user in MongoDB-backed session and rotate session key."""
    request.session.cycle_key()
    request.session["user_id"] = str(user_doc["_id"])
    request.session["role"] = user_doc.get("role", "student")
    request.session.modified = True

    get_collection("users").update_one(
        {"_id": user_doc["_id"]},
        {"$set": {"last_login": datetime.now(timezone.utc)}},
    )

    mongo_user = MongoUser(user_doc)
    request.mongo_user = mongo_user
    request.user = mongo_user


def logout_user(request):
    """Clear current user's MongoDB session."""
    request.session.flush()
    anon = AnonymousMongoUser()
    request.mongo_user = anon
    request.user = anon


def create_notification(
    user_id: str | ObjectId,
    title: str,
    message: str,
    category: str = "info",
    link: str = "",
):
    """Insert a persistent notification document for a user."""
    uid = to_object_id(user_id)
    if not uid:
        return None
    doc = {
        "user_id": uid,
        "title": sanitize_text(title, 150),
        "message": sanitize_text(message, 500),
        "category": sanitize_text(category, 30) or "info",
        "link": sanitize_text(link, 250),
        "is_read": False,
        "created_at": datetime.now(timezone.utc),
    }
    return get_collection("notifications").insert_one(doc).inserted_id


def role_dashboard_url(role: str) -> str:
    """Return the default portal dashboard URL for a given role."""
    if role == "admin":
        return "/admin-portal/"
    if role == "faculty":
        return "/faculty/"
    return "/student/"
