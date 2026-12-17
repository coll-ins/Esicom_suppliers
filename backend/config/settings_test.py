"""Fail-closed settings for pytest: all external services are disabled."""

import atexit
import os
import tempfile
from pathlib import Path

from django.core.exceptions import ImproperlyConfigured


def validate_test_environment(environment=None):
    """Reject production service configuration before importing base settings."""
    environment = os.environ if environment is None else environment

    for key in ("DATABASE_URL", "NEON_DATABASE_URL"):
        value = (environment.get(key) or "").strip()
        if value:
            raise ImproperlyConfigured(
                f"{key} must not be set under test settings; tests use in-memory SQLite."
            )

    redis_url = (environment.get("REDIS_URL") or "").strip()
    if redis_url:
        raise ImproperlyConfigured(
            "REDIS_URL is unsafe under test settings; tests must use the local-memory cache."
        )

    if (environment.get("CLOUDINARY_URL") or "").strip():
        raise ImproperlyConfigured(
            "CLOUDINARY_URL is unsafe under test settings; tests must use local file storage."
        )


validate_test_environment()

os.environ["DJANGO_DEBUG"] = "true"
os.environ["ESICOM_ENV"] = "test"
for _key in (
    "DATABASE_URL",
    "NEON_DATABASE_URL",
    "ESICOM_CURRENCY",
    "REDIS_URL",
    "CLOUDINARY_URL",
    "ESICOM_DATABASE_STORAGE",
    "DJANGO_MEDIA_ROOT",
    "DJANGO_EMAIL_BACKEND",
    "EMAIL_HOST",
    "EMAIL_PORT",
    "EMAIL_USE_TLS",
    "EMAIL_HOST_USER",
    "EMAIL_HOST_PASSWORD",
    "DEFAULT_FROM_EMAIL",
    "GMAIL_CLIENT_ID",
    "GMAIL_CLIENT_SECRET",
    "GMAIL_REFRESH_TOKEN",
    "BREVO_API_KEY",
    "LEDGER_RUN_DAILY_JOBS",
    "LEDGER_OWNER_EMAIL",
):
    os.environ.pop(_key, None)

from .settings import *  # noqa: F403,E402

_test_media_directory = tempfile.TemporaryDirectory(prefix="esicom-test-media-")
atexit.register(_test_media_directory.cleanup)

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": ":memory:",
        "TEST": {"NAME": ":memory:"},
    },
    "neon": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": ":memory:",
        "TEST": {"NAME": ":memory:"},
    },
}

CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
        "LOCATION": "esicom-test-cache",
    }
}

STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {
        "BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage",
    },
}
MEDIA_ROOT = Path(_test_media_directory.name)
MEDIA_URL = "/media/"

INSTALLED_APPS = [
    app
    for app in INSTALLED_APPS  # noqa: F405
    if app not in {"cloudinary_storage", "cloudinary"}
]

EMAIL_BACKEND = "django.core.mail.backends.locmem.EmailBackend"
EMAIL_HOST = ""
EMAIL_HOST_USER = ""
EMAIL_HOST_PASSWORD = ""
GMAIL_CLIENT_ID = ""
GMAIL_CLIENT_SECRET = ""
GMAIL_REFRESH_TOKEN = ""
BREVO_API_KEY = ""
LEDGER_RUN_DAILY_JOBS = False
LEDGER_OWNER_EMAIL = ""

MIDDLEWARE = [
    middleware
    for middleware in MIDDLEWARE  # noqa: F405
    if middleware != "ledger.middleware.DailyJobsMiddleware"
]
