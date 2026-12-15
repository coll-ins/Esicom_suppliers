import os
from pathlib import Path

import pytest
from django.conf import settings
from django.core.exceptions import ImproperlyConfigured
from django.db import connection

from config.postgres_test_environment import load_postgres_test_config
from config.settings_test import validate_test_environment

pytestmark = pytest.mark.django_db


def test_database_aliases_use_disposable_test_targets():
    default = settings.DATABASES["default"]
    neon = settings.DATABASES["neon"]
    if default["ENGINE"] == "django.db.backends.sqlite3":
        assert neon["ENGINE"] == "django.db.backends.sqlite3"
        assert "memory" in str(default["NAME"]).lower()
        assert "memory" in str(neon["NAME"]).lower()
        return

    assert default["ENGINE"] == neon["ENGINE"] == "django.db.backends.postgresql"
    assert default["TEST"]["NAME"].startswith("test_esicom_test_")
    assert neon["TEST"]["NAME"].startswith("test_esicom_test_")
    assert default["TEST"]["NAME"] != neon["TEST"]["NAME"]
    assert connection.settings_dict["NAME"] == default["TEST"]["NAME"]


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


def postgres_environment(**overrides):
    environment = {
        "ESICOM_TEST_PG_HOST": "127.0.0.1",
        "ESICOM_TEST_PG_PORT": "5432",
        "ESICOM_TEST_PG_USER": "esicom_test",
        "ESICOM_TEST_PG_PASSWORD": "test-only-password",
        "ESICOM_TEST_PG_ALLOWED_HOSTS": "127.0.0.1",
        "ESICOM_TEST_PG_ALLOWED_SERVER_ADDRESSES": "127.0.0.1",
        "ESICOM_TEST_PG_DEFAULT_DB": "esicom_test_default",
        "ESICOM_TEST_PG_NEON_DB": "esicom_test_neon",
    }
    environment.update(overrides)
    return environment


def test_postgres_test_config_requires_explicit_disposable_targets():
    config = load_postgres_test_config(postgres_environment())
    assert config["default_database"] == "esicom_test_default"
    assert config["neon_database"] == "esicom_test_neon"
    assert config["default_database"] != config["neon_database"]
    assert config["allowed_server_addresses"] == {"127.0.0.1"}

    with pytest.raises(ImproperlyConfigured, match="configuration is incomplete"):
        load_postgres_test_config({})


def test_postgres_test_config_allows_only_explicit_private_server_addresses():
    config = load_postgres_test_config(
        postgres_environment(ESICOM_TEST_PG_ALLOWED_SERVER_ADDRESSES="127.0.0.1,172.18.0.2")
    )
    assert config["allowed_server_addresses"] == {"127.0.0.1", "172.18.0.2"}


@pytest.mark.parametrize(
    "overrides",
    [
        {"DATABASE_URL": "postgresql://user:pass@db.example.com/esicom"},
        {"NEON_DATABASE_URL": "postgresql://user:pass@db.example.com/esicom"},
        {"ESICOM_TEST_PG_HOST": "ep-example.neon.tech"},
        {"ESICOM_TEST_PG_ALLOWED_HOSTS": "ep-example.neon.tech"},
        {"ESICOM_TEST_PG_ALLOWED_SERVER_ADDRESSES": "db.example.com"},
        {"ESICOM_TEST_PG_ALLOWED_SERVER_ADDRESSES": "8.8.8.8"},
        {"ESICOM_TEST_PG_DEFAULT_DB": "esicom_production"},
        {"ESICOM_TEST_PG_DEFAULT_DB": "esicom_test_live"},
        {"ESICOM_TEST_PG_NEON_DB": "esicom_test_default"},
    ],
)
def test_postgres_test_config_rejects_production_or_shared_targets(overrides):
    with pytest.raises(ImproperlyConfigured):
        load_postgres_test_config(postgres_environment(**overrides))
