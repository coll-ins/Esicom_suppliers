"""Fail-closed PostgreSQL settings for tests; all external services stay disabled."""

from .postgres_test_environment import load_postgres_test_config, verify_permitted_postgres_server

_postgres_test = load_postgres_test_config()
verify_permitted_postgres_server(_postgres_test)

from .settings_test import *  # noqa: F403,E402

DATABASES = {
    alias: {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": database,
        "USER": _postgres_test["user"],
        "PASSWORD": _postgres_test["password"],
        "HOST": _postgres_test["host"],
        "PORT": _postgres_test["port"],
        "CONN_MAX_AGE": None,
        "OPTIONS": {"connect_timeout": 5, "sslmode": "disable"},
        "TEST": {"NAME": f"test_{database}"},
    }
    for alias, database in (
        ("default", _postgres_test["default_database"]),
        ("neon", _postgres_test["neon_database"]),
    )
}
