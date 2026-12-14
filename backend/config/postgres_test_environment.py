import ipaddress
import os
import re

import psycopg
from django.core.exceptions import ImproperlyConfigured

_REQUIRED_ENVIRONMENT = (
    "ESICOM_TEST_PG_HOST",
    "ESICOM_TEST_PG_PORT",
    "ESICOM_TEST_PG_USER",
    "ESICOM_TEST_PG_PASSWORD",
    "ESICOM_TEST_PG_ALLOWED_HOSTS",
    "ESICOM_TEST_PG_ALLOWED_SERVER_ADDRESSES",
    "ESICOM_TEST_PG_DEFAULT_DB",
    "ESICOM_TEST_PG_NEON_DB",
)
_DATABASE_NAME = re.compile(r"^esicom_test_[a-z0-9_]{1,51}$")
_LOOPBACK_HOSTS = {"localhost", "127.0.0.1", "::1"}


def load_postgres_test_config(environment=None):
    environment = os.environ if environment is None else environment
    for key in ("DATABASE_URL", "NEON_DATABASE_URL"):
        if (environment.get(key) or "").strip():
            raise ImproperlyConfigured(f"{key} must not be set for PostgreSQL tests.")

    missing = [key for key in _REQUIRED_ENVIRONMENT if key not in environment]
    if missing:
        raise ImproperlyConfigured(
            "PostgreSQL test configuration is incomplete; set: " + ", ".join(missing)
        )

    host = environment["ESICOM_TEST_PG_HOST"].strip().lower()
    allowed_hosts = {
        value.strip().lower()
        for value in environment["ESICOM_TEST_PG_ALLOWED_HOSTS"].split(",")
        if value.strip()
    }
    if not allowed_hosts or not allowed_hosts.issubset(_LOOPBACK_HOSTS):
        raise ImproperlyConfigured(
            "ESICOM_TEST_PG_ALLOWED_HOSTS must contain only localhost, 127.0.0.1, or ::1."
        )
    try:
        host_is_loopback = host == "localhost" or ipaddress.ip_address(host).is_loopback
    except ValueError:
        host_is_loopback = False
    if host not in allowed_hosts or not host_is_loopback:
        raise ImproperlyConfigured(
            "ESICOM_TEST_PG_HOST must be an explicitly allowed loopback host; remote databases are forbidden."
        )

    allowed_server_addresses = set()
    for value in environment["ESICOM_TEST_PG_ALLOWED_SERVER_ADDRESSES"].split(","):
        try:
            address = ipaddress.ip_address(value.strip())
        except ValueError as exc:
            raise ImproperlyConfigured(
                "ESICOM_TEST_PG_ALLOWED_SERVER_ADDRESSES must contain explicit private or loopback IP addresses."
            ) from exc
        if not (address.is_loopback or address.is_private):
            raise ImproperlyConfigured(
                "ESICOM_TEST_PG_ALLOWED_SERVER_ADDRESSES must contain only private or loopback IP addresses."
            )
        allowed_server_addresses.add(str(address))
    if not allowed_server_addresses:
        raise ImproperlyConfigured("ESICOM_TEST_PG_ALLOWED_SERVER_ADDRESSES must not be empty.")

    try:
        port = int(environment["ESICOM_TEST_PG_PORT"])
    except ValueError as exc:
        raise ImproperlyConfigured("ESICOM_TEST_PG_PORT must be an integer from 1 to 65535.") from exc
    if not 1 <= port <= 65535:
        raise ImproperlyConfigured("ESICOM_TEST_PG_PORT must be an integer from 1 to 65535.")

    user = environment["ESICOM_TEST_PG_USER"].strip()
    if not user:
        raise ImproperlyConfigured("ESICOM_TEST_PG_USER must not be empty.")

    default_database = environment["ESICOM_TEST_PG_DEFAULT_DB"].strip().lower()
    neon_database = environment["ESICOM_TEST_PG_NEON_DB"].strip().lower()
    for key, database in (
        ("ESICOM_TEST_PG_DEFAULT_DB", default_database),
        ("ESICOM_TEST_PG_NEON_DB", neon_database),
    ):
        if not _DATABASE_NAME.fullmatch(database):
            raise ImproperlyConfigured(
                f"{key} must be a disposable database name beginning with esicom_test_."
            )
        if re.search(r"(?:^|_)(?:prod|production|live)(?:_|$)", database):
            raise ImproperlyConfigured(f"{key} must not name a production database.")
    if default_database == neon_database:
        raise ImproperlyConfigured("The default and neon PostgreSQL test databases must be different.")

    return {
        "host": host,
        "port": port,
        "user": user,
        "password": environment["ESICOM_TEST_PG_PASSWORD"],
        "allowed_hosts": allowed_hosts,
        "allowed_server_addresses": allowed_server_addresses,
        "default_database": default_database,
        "neon_database": neon_database,
    }


def verify_permitted_postgres_server(config):
    try:
        with psycopg.connect(
            host=config["host"],
            port=config["port"],
            user=config["user"],
            password=config["password"],
            dbname="postgres",
            connect_timeout=5,
            sslmode="disable",
        ) as connection:
            with connection.cursor() as cursor:
                cursor.execute("SELECT host(inet_server_addr())")
                server_address = cursor.fetchone()[0]
    except psycopg.Error:
        raise ImproperlyConfigured(
            "Could not verify the configured PostgreSQL test server; check its availability and test-user access."
        ) from None
    if server_address is None or server_address not in config["allowed_server_addresses"]:
        raise ImproperlyConfigured(
            "The PostgreSQL test server must report an explicitly permitted private or loopback server address."
        )
