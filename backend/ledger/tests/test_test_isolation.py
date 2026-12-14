import os
from pathlib import Path

import pytest
from django.conf import settings
from django.core.exceptions import ImproperlyConfigured

from config.settings_test import validate_test_environment

pytestmark = pytest.mark.django_db


def test_default_database_is_disposable_in_memory_sqlite():
    assert settings.DATABASES["default"]["ENGINE"] == "django.db.backends.sqlite3"
    assert settings.DATABASES["neon"]["ENGINE"] == "django.db.backends.sqlite3"
    default_name = str(settings.DATABASES["default"]["NAME"])
    neon_name = str(settings.DATABASES["neon"]["NAME"])
    assert "memory" in default_name.lower()
    assert "memory" in neon_name.lower()


def test_cache_is_local_memory():
    assert settings.CACHES["default"]["BACKEND"].endswith(
        "django.core.cache.backends.locmem.LocMemCache"
    )


def test_media_storage_is_temporary_and_local():
    assert settings.STORAGES["default"]["BACKEND"].endswith(
        "django.core.files.storage.FileSystemStorage"
    )
    media_root = Path(settings.MEDIA_ROOT)
    assert media_root.is_dir()
    assert media_root.name.startswith("esicom-test-media-")


def test_cloudinary_and_remote_storage_are_disabled():
    assert "cloudinary" not in settings.INSTALLED_APPS
    assert "cloudinary_storage" not in settings.INSTALLED_APPS
    assert not os.environ.get("CLOUDINARY_URL")


def test_email_is_in_memory():
    assert settings.EMAIL_BACKEND == "django.core.mail.backends.locmem.EmailBackend"
    assert settings.EMAIL_HOST == ""
    assert settings.EMAIL_HOST_USER == ""
    assert settings.EMAIL_HOST_PASSWORD == ""
    assert not settings.BREVO_API_KEY
    assert not settings.GMAIL_CLIENT_ID
    assert not settings.GMAIL_CLIENT_SECRET
    assert not settings.GMAIL_REFRESH_TOKEN


def test_scheduled_jobs_are_disabled():
    assert settings.LEDGER_RUN_DAILY_JOBS is False
    assert "ledger.middleware.DailyJobsMiddleware" not in settings.MIDDLEWARE


@pytest.mark.parametrize(
    "key,value",
    [
        ("DATABASE_URL", "postgresql://user:password@db.example.com/esicom"),
        ("DATABASE_URL", "postgres://user:password@ep-example.neon.tech/esicom"),
        ("NEON_DATABASE_URL", "postgresql://user:password@db.example.com/esicom"),
        ("DATABASE_URL", "sqlite:///C:/production/esicom.sqlite3"),
        ("REDIS_URL", "redis://production-cache.example.com:6379/0"),
        ("CLOUDINARY_URL", "cloudinary://key:secret@cloud-name"),
    ],
)
def test_unsafe_external_service_configuration_is_rejected(key, value):
    environment = {key: value}
    with pytest.raises(ImproperlyConfigured):
        validate_test_environment(environment)


def test_production_environment_variables_are_not_inherited():
    for key in (
        "DATABASE_URL",
        "NEON_DATABASE_URL",
        "REDIS_URL",
        "CLOUDINARY_URL",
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
    ):
        assert not os.environ.get(key)
