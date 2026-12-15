import os
import secrets
import shutil
import subprocess
import tempfile
from pathlib import Path

import psycopg
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from psycopg import sql

from config.postgres_test_environment import load_postgres_test_config


class Command(BaseCommand):
    help = "Run a real pg_dump/pg_restore round trip using synthetic disposable PostgreSQL databases."

    def handle(self, *args, **options):
        if settings.SETTINGS_MODULE != "config.settings_test_postgres":
            raise CommandError("Run this command only with config.settings_test_postgres.")

        config = load_postgres_test_config()
        for alias, database in (
            ("default", config["default_database"]),
            ("neon", config["neon_database"]),
        ):
            database_settings = settings.DATABASES[alias]
            if (
                database_settings["ENGINE"] != "django.db.backends.postgresql"
                or database_settings["HOST"] != config["host"]
                or database_settings["NAME"] != database
            ):
                raise CommandError(f"The {alias} connection is not the validated disposable PostgreSQL target.")

        utilities = ("createdb", "dropdb", "pg_dump", "pg_restore")
        for utility in utilities:
            if shutil.which(utility) is None:
                raise CommandError(f"Required PostgreSQL utility is not installed: {utility}.")

        utility_environment = os.environ.copy()
        for key in tuple(utility_environment):
            if key.startswith("PG"):
                utility_environment.pop(key)
        utility_environment.update(
            {
                "PGHOST": config["host"],
                "PGPORT": str(config["port"]),
                "PGUSER": config["user"],
                "PGPASSWORD": config["password"],
                "PGSSLMODE": "disable",
                "PGCONNECT_TIMEOUT": "5",
            }
        )

        created_databases = []
        temporary_directory = tempfile.TemporaryDirectory(prefix="esicom-pg-backup-test-")
        try:
            suffix = secrets.token_hex(12)
            source_database = f"esicom_test_backup_source_{suffix}"
            restored_database = f"esicom_test_backup_restore_{suffix}"
            dump_path = Path(temporary_directory.name) / "synthetic.backup"
            source_marker = f"esicom-backup-verifier:{suffix}:source"
            restored_marker = f"esicom-backup-verifier:{suffix}:restore"
            self._create_database(
                config, source_database, source_marker, utility_environment, created_databases
            )
            self._create_synthetic_data(config, source_database)
            if dump_path.exists():
                raise CommandError("Refusing to overwrite an existing temporary backup file.")
            self._run(
                [
                    "pg_dump",
                    "--no-password",
                    "--format=custom",
                    "--no-owner",
                    "--no-acl",
                    f"--file={dump_path}",
                    f"--dbname={source_database}",
                ],
                utility_environment,
            )
            self._create_database(
                config, restored_database, restored_marker, utility_environment, created_databases
            )
            self._run(
                [
                    "pg_restore",
                    "--no-password",
                    "--exit-on-error",
                    "--no-owner",
                    "--no-privileges",
                    f"--dbname={restored_database}",
                    str(dump_path),
                ],
                utility_environment,
            )
            self._verify_restoration(config, restored_database)
            self.stdout.write(
                self.style.SUCCESS(
                    "PostgreSQL backup restore verification passed: pg_dump restored synthetic records, "
                    "relationships, constraints, indexes, and sequences into a separate disposable database."
                )
            )
        finally:
            cleanup_error = None
            for database, marker in reversed(created_databases):
                try:
                    self._drop_database(config, database, marker, utility_environment)
                except CommandError as exc:
                    if cleanup_error is None:
                        cleanup_error = exc
            temporary_directory.cleanup()
            if cleanup_error is not None:
                raise cleanup_error

    def _create_database(self, config, database, marker, environment, created_databases):
        self._run(
            [
                "createdb",
                "--no-password",
                "--maintenance-db=postgres",
                "--template=template0",
                f"--username={config['user']}",
                f"--host={config['host']}",
                f"--port={config['port']}",
                database,
            ],
            environment,
        )
        created_databases.append((database, marker))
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
                cursor.execute(
                    sql.SQL("COMMENT ON DATABASE {} IS {}").format(
                        sql.Identifier(database), sql.Literal(marker)
                    )
                )

    def _drop_database(self, config, database, marker, environment):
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
                cursor.execute(
                    "SELECT shobj_description(oid, 'pg_database') FROM pg_database WHERE datname = %s",
                    (database,),
                )
                row = cursor.fetchone()
        if row is None:
            return
        if row[0] != marker:
            raise CommandError(
                f"Refusing to drop {database}: its verifier ownership marker does not match."
            )
        self._run(
            [
                "dropdb",
                "--no-password",
                "--maintenance-db=postgres",
                f"--username={config['user']}",
                f"--host={config['host']}",
                f"--port={config['port']}",
                database,
            ],
            environment,
        )

    def _create_synthetic_data(self, config, database):
        with psycopg.connect(
            host=config["host"],
            port=config["port"],
            user=config["user"],
            password=config["password"],
            dbname=database,
            connect_timeout=5,
            sslmode="disable",
        ) as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    CREATE TABLE backup_customers (
                        id BIGSERIAL,
                        code TEXT NOT NULL,
                        CONSTRAINT backup_customers_pk PRIMARY KEY (id),
                        CONSTRAINT backup_customers_code_unique UNIQUE (code)
                    );
                    CREATE TABLE backup_orders (
                        id BIGSERIAL,
                        customer_id BIGINT NOT NULL,
                        reference TEXT NOT NULL,
                        total INTEGER NOT NULL,
                        CONSTRAINT backup_orders_pk PRIMARY KEY (id),
                        CONSTRAINT backup_orders_customer_fk
                            FOREIGN KEY (customer_id) REFERENCES backup_customers (id),
                        CONSTRAINT backup_orders_reference_unique UNIQUE (reference),
                        CONSTRAINT backup_orders_total_positive CHECK (total > 0)
                    );
                    CREATE INDEX backup_orders_customer_id_idx ON backup_orders (customer_id);
                    """
                )
                cursor.executemany(
                    "INSERT INTO backup_customers (id, code) VALUES (%s, %s)",
                    [(101, "CUST-001"), (202, "CUST-002")],
                )
                cursor.executemany(
                    "INSERT INTO backup_orders (id, customer_id, reference, total) VALUES (%s, %s, %s, %s)",
                    [(301, 101, "ORDER-001", 1350), (302, 202, "ORDER-002", 275)],
                )
                cursor.execute(
                    "SELECT setval(pg_get_serial_sequence('backup_customers', 'id'), 202, true)"
                )
                cursor.execute("SELECT setval(pg_get_serial_sequence('backup_orders', 'id'), 302, true)")

    def _verify_restoration(self, config, database):
        with psycopg.connect(
            host=config["host"],
            port=config["port"],
            user=config["user"],
            password=config["password"],
            dbname=database,
            connect_timeout=5,
            sslmode="disable",
        ) as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    SELECT c.id, c.code, o.id, o.reference, o.total
                    FROM backup_customers AS c
                    JOIN backup_orders AS o ON o.customer_id = c.id
                    ORDER BY c.id
                    """
                )
                expected_rows = [
                    (101, "CUST-001", 301, "ORDER-001", 1350),
                    (202, "CUST-002", 302, "ORDER-002", 275),
                ]
                if cursor.fetchall() != expected_rows:
                    raise CommandError("Restored synthetic records or their relationships did not match.")

                cursor.execute(
                    """
                    SELECT COUNT(*)
                    FROM backup_orders AS o
                    LEFT JOIN backup_customers AS c ON c.id = o.customer_id
                    WHERE c.id IS NULL
                    """
                )
                if cursor.fetchone()[0] != 0:
                    raise CommandError("Restored data contains an order without its customer.")

                cursor.execute(
                    """
                    SELECT conname, contype
                    FROM pg_constraint
                    WHERE conrelid IN (
                        'public.backup_customers'::regclass,
                        'public.backup_orders'::regclass
                    )
                    """
                )
                constraints = dict(cursor.fetchall())
                expected_constraints = {
                    "backup_customers_pk": "p",
                    "backup_customers_code_unique": "u",
                    "backup_orders_pk": "p",
                    "backup_orders_customer_fk": "f",
                    "backup_orders_reference_unique": "u",
                    "backup_orders_total_positive": "c",
                }
                if not all(constraints.get(name) == kind for name, kind in expected_constraints.items()):
                    raise CommandError("Restored schema is missing an expected constraint.")

                cursor.execute(
                    """
                    SELECT indexname
                    FROM pg_indexes
                    WHERE schemaname = 'public'
                      AND tablename IN ('backup_customers', 'backup_orders')
                    """
                )
                indexes = {row[0] for row in cursor.fetchall()}
                if "backup_orders_customer_id_idx" not in indexes:
                    raise CommandError("The restored customer lookup index is missing.")

                for sequence, expected_last, expected_next in (
                    ("backup_customers_id_seq", 202, 203),
                    ("backup_orders_id_seq", 302, 303),
                ):
                    cursor.execute(
                        sql.SQL("SELECT last_value, is_called FROM {}.{}").format(
                            sql.Identifier("public"), sql.Identifier(sequence)
                        )
                    )
                    if cursor.fetchone() != (expected_last, True):
                        raise CommandError(f"Restored sequence state is incorrect: {sequence}.")
                    cursor.execute("SELECT nextval(%s::regclass)", (f"public.{sequence}",))
                    if cursor.fetchone()[0] != expected_next:
                        raise CommandError(f"Restored sequence does not advance correctly: {sequence}.")

    def _run(self, arguments, environment):
        try:
            # Utility names and database identifiers are internally generated; shell parsing is never used.
            subprocess.run(  # noqa: S603
                arguments,
                check=True,
                env=environment,
                capture_output=True,
                text=True,
            )
        except subprocess.CalledProcessError as exc:
            details = exc.stderr.strip() or f"exit status {exc.returncode}"
            raise CommandError(f"{arguments[0]} failed: {details}") from exc
