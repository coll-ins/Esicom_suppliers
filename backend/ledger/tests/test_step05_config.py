"""Step 05 — configuration contract tests."""

from zoneinfo import ZoneInfo

import pytest
from django.conf import settings
from django.core.exceptions import ImproperlyConfigured
from django.test import Client
from django.utils import timezone

from config.configuration import currency_code, database_storage_enabled, environment_name


def test_environment_defaults_to_development_only_when_debug_is_on():
    assert environment_name({"DJANGO_DEBUG": "true"}) == "development"
    assert environment_name({"DJANGO_DEBUG": "false"}) == "production"
    assert environment_name({}) == "production"


@pytest.mark.parametrize(
    "env",
    [
        {"ESICOM_ENV": "local"},
        {"ESICOM_ENV": "production", "DJANGO_DEBUG": "true"},
        {"ESICOM_ENV": "staging", "DJANGO_DEBUG": "true"},
    ],
)
def test_environment_contract_rejects_invalid_or_unsafe_values(env):
    with pytest.raises(ImproperlyConfigured):
        environment_name(env)


def test_environment_accepts_documented_environments():
    assert environment_name({"ESICOM_ENV": "test", "DJANGO_DEBUG": "true"}) == "test"
    assert environment_name({"ESICOM_ENV": "staging"}) == "staging"
    assert environment_name({"ESICOM_ENV": "production", "DJANGO_DEBUG": "false"}) == "production"


def test_database_storage_is_automatic_in_production_without_a_media_disk_path():
    assert database_storage_enabled({"DJANGO_DEBUG": "false"}) is True
    assert database_storage_enabled({"ESICOM_ENV": "staging"}) is True
    assert database_storage_enabled({"DJANGO_DEBUG": "true"}) is False
    assert database_storage_enabled({"ESICOM_ENV": "test", "DJANGO_DEBUG": "true"}) is False
    assert database_storage_enabled({"DJANGO_DEBUG": "false", "DJANGO_MEDIA_ROOT": "/var/data/media"}) is False
    assert database_storage_enabled({"ESICOM_DATABASE_STORAGE": "true"}) is True
    assert database_storage_enabled({"ESICOM_DATABASE_STORAGE": "false"}) is False
    assert database_storage_enabled({"ESICOM_DATABASE_STORAGE": "false", "DJANGO_DEBUG": "false"}) is False


def test_currency_defaults_to_kes_and_rejects_other_currencies():
    assert currency_code({}) == "KES"
    assert currency_code({"ESICOM_CURRENCY": "kes"}) == "KES"
    for value in ("USD", "EUR", "GBP", "TZS"):
        with pytest.raises(ImproperlyConfigured):
            currency_code({"ESICOM_CURRENCY": value})


def test_runtime_settings_are_kes_only_with_utc_storage_and_nairobi_display():
    assert settings.CURRENCY_CODE == "KES"
    assert settings.ENVIRONMENT == "test"
    assert settings.USE_TZ is True
    assert settings.TIME_ZONE == "Africa/Nairobi"
    assert timezone.get_current_timezone() == ZoneInfo("Africa/Nairobi")


def test_vat_is_off_by_default_in_fresh_configuration():
    assert settings.VAT_ENABLED_BY_DEFAULT is False


def test_health_check_returns_only_status_without_secrets():
    response = Client().get("/api/health/")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
