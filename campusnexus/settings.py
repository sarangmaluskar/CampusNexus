"""
Django settings for CampusNexus - Smart College Management System.

All persistent data (users, sessions, academic records) is stored in MongoDB
via PyMongo. No SQL database is configured.
"""

import os
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")

SECRET_KEY = os.getenv(
    "DJANGO_SECRET_KEY",
    "dev-only-fallback-change-in-production-campusnexus-secret-key",
)

IS_VERCEL = bool(os.getenv("VERCEL"))

DEBUG = os.getenv("DJANGO_DEBUG", "False" if IS_VERCEL else "True").lower() in ("true", "1", "yes")

ALLOWED_HOSTS = [
    h.strip()
    for h in os.getenv("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1,.vercel.app").split(",")
    if h.strip()
]

if IS_VERCEL and ".vercel.app" not in ALLOWED_HOSTS:
    ALLOWED_HOSTS.append(".vercel.app")

CSRF_TRUSTED_ORIGINS = [
    o.strip()
    for o in os.getenv("DJANGO_CSRF_TRUSTED_ORIGINS", "https://*.vercel.app").split(",")
    if o.strip()
]

# MongoDB Configuration
MONGODB_URI = os.getenv("MONGODB_URI", "mongodb://localhost:27017/")
MONGODB_DB_NAME = os.getenv("MONGODB_DB_NAME", "campusnexus_db")

# No SQL database is used; MongoDB handles all persistence including sessions.
DATABASES = {}

INSTALLED_APPS = [
    "django.contrib.staticfiles",
    "django.contrib.messages",
    "accounts",
    "students",
    "faculty",
    "academics",
    "attendance",
    "examinations",
    "admissions",
    "fees",
    "library",
    "dashboard",
    "api",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "accounts.middleware.MongoAuthMiddleware",
    "accounts.middleware.SecurityHeadersMiddleware",
]

ROOT_URLCONF = "campusnexus.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.debug",
                "django.template.context_processors.request",
                "django.contrib.messages.context_processors.messages",
                "campusnexus.context_processors.site_context",
            ],
        },
    },
]

WSGI_APPLICATION = "campusnexus.wsgi.application"
ASGI_APPLICATION = "campusnexus.asgi.application"

# Custom MongoDB-backed session engine
SESSION_ENGINE = "accounts.session_backend"
SESSION_COOKIE_NAME = "campusnexus_session"
SESSION_COOKIE_AGE = int(os.getenv("SESSION_COOKIE_AGE", "86400"))
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Lax"
SESSION_COOKIE_SECURE = os.getenv("SESSION_COOKIE_SECURE", "True" if IS_VERCEL else "False").lower() == "true"
SESSION_SAVE_EVERY_REQUEST = False

CSRF_COOKIE_HTTPONLY = False
CSRF_COOKIE_SAMESITE = "Lax"
CSRF_COOKIE_SECURE = os.getenv("CSRF_COOKIE_SECURE", "True" if IS_VERCEL else "False").lower() == "true"

MESSAGE_STORAGE = "django.contrib.messages.storage.session.SessionStorage"

# Security & Rate Limiting
LOGIN_RATE_LIMIT_MAX_ATTEMPTS = int(os.getenv("LOGIN_RATE_LIMIT_MAX_ATTEMPTS", "5"))
LOGIN_RATE_LIMIT_WINDOW_SECONDS = int(os.getenv("LOGIN_RATE_LIMIT_WINDOW_SECONDS", "300"))
MAX_UPLOAD_SIZE_MB = 10

# Google OAuth 2.0
GOOGLE_CLIENT_ID = os.getenv("GOOGLE_CLIENT_ID", "")
GOOGLE_CLIENT_SECRET = os.getenv("GOOGLE_CLIENT_SECRET", "")

# Internationalization
LANGUAGE_CODE = "en-us"
TIME_ZONE = "Asia/Kolkata"
USE_I18N = True
USE_TZ = True

# Static & Media files
STATIC_URL = "/static/"
STATICFILES_DIRS = [BASE_DIR / "static"]
STATIC_ROOT = Path("/tmp/staticfiles") if IS_VERCEL else (BASE_DIR / "staticfiles")
if IS_VERCEL:
    STATIC_ROOT.mkdir(parents=True, exist_ok=True)
WHITENOISE_USE_FINDERS = True

MEDIA_URL = "/media/"
MEDIA_ROOT = Path("/tmp/media") if IS_VERCEL else (BASE_DIR / "media")
if IS_VERCEL:
    MEDIA_ROOT.mkdir(parents=True, exist_ok=True)

# Branding
SITE_NAME = os.getenv("SITE_NAME", "CampusNexus")
COLLEGE_NAME = os.getenv("COLLEGE_NAME", "CampusNexus Institute of Technology")
COLLEGE_SHORT_NAME = os.getenv("COLLEGE_SHORT_NAME", "CNIT")
COLLEGE_EMAIL = os.getenv("COLLEGE_EMAIL", "info@campusnexus.edu")
COLLEGE_PHONE = os.getenv("COLLEGE_PHONE", "+1 (555) 234-5678")
COLLEGE_ADDRESS = os.getenv("COLLEGE_ADDRESS", "100 Innovation Parkway, Tech Valley, CA 94025")
