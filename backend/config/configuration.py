"""Environment configuration contract for Esicom Suppliers.

Used by config.settings so that every environment (development, test, staging,
production) reads the same documented settings and fails closed on bad values.
"""

import os

from django.core.exceptions import ImproperlyConfigured

VALID_ENVIRONMENTS = ("development", "test", "staging", "production")
SUPPORTED_CURRENCIES = ("KES",)


def environment_name(environment=None) -> str:
    """Return the environment name. Production/staging require DEBUG off."""
    environment = os.environ if environment is None else environment
    raw = (environment.get("ESICOM_ENV") or "").strip().lower()
    debug = (environment.get("DJANGO_DEBUG", "false") or "").strip().lower() == "true"
    if not raw:
        return "development" if debug else "production"
    if raw not in VALID_ENVIRONMENTS:
        raise ImproperlyConfigured(
            f"ESICOM_ENV must be one of {', '.join(VALID_ENVIRONMENTS)}; got {raw!r}."
        )
    if raw in ("staging", "production") and debug:
        raise ImproperlyConfigured(f"DJANGO_DEBUG must be false in {raw}.")
    return raw


def database_storage_enabled(environment=None) -> bool:
    """Keep uploaded files in PostgreSQL when the host disk is not permanent.

    An explicit ESICOM_DATABASE_STORAGE value always wins. When it is not set,
    staging and production without a DJANGO_MEDIA_ROOT disk path use database
    storage, because a container disk is erased on restart.
    """
    environment = os.environ if environment is None else environment
    raw = (environment.get("ESICOM_DATABASE_STORAGE") or "").strip().lower()
    if raw:
        return raw in {"1", "true", "yes"}
    if (environment.get("DJANGO_MEDIA_ROOT") or "").strip():
        return False
    return environment_name(environment) in ("staging", "production")


def currency_code(environment=None) -> str:
    """Return the one supported transaction currency (KES). Reject anything else."""
    environment = os.environ if environment is None else environment
    raw = (environment.get("ESICOM_CURRENCY") or "KES").strip().upper()
    if raw not in SUPPORTED_CURRENCIES:
        raise ImproperlyConfigured(
            "Only KES is supported. Remove ESICOM_CURRENCY or set it to KES."
        )
    return raw
