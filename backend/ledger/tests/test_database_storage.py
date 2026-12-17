from datetime import date

import pytest
from django.core.files.base import ContentFile
from django.test import override_settings

from config.storage import DatabaseStorage
from ledger import reports
from ledger.models import StoredFile

pytestmark = pytest.mark.django_db

DB_STORAGE = {"default": {"BACKEND": "config.storage.DatabaseStorage"}}


def test_database_storage_saves_opens_sizes_and_deletes():
    storage = DatabaseStorage()
    name = storage.save("private/test/doc.txt", ContentFile(b"hello"))
    assert name == "private/test/doc.txt"
    assert storage.exists(name)
    assert storage.size(name) == 5
    with storage.open(name, "rb") as handle:
        assert handle.read() == b"hello"
    assert storage.url("pages/photo.png") == "/media/pages/photo.png"
    storage.delete(name)
    assert not storage.exists(name)


def test_database_storage_keeps_both_files_on_name_clash():
    storage = DatabaseStorage()
    first = storage.save("reports/daily.csv", ContentFile(b"one"))
    second = storage.save("reports/daily.csv", ContentFile(b"two"))
    assert first != second
    with storage.open(first, "rb") as handle:
        assert handle.read() == b"one"
    with storage.open(second, "rb") as handle:
        assert handle.read() == b"two"


def test_database_storage_rejects_path_traversal():
    storage = DatabaseStorage()
    with pytest.raises(ValueError):
        storage.save("../outside.txt", ContentFile(b"no"))


def test_reports_use_database_storage_when_enabled(owner, customer, paper):
    from ledger import services

    from .conftest import item

    services.record_sale(owner, customer, [item(paper, 1)])
    with override_settings(STORAGES=DB_STORAGE):
        run = reports.generate_daily_report(owner, date(2026, 12, 17))
        assert run.file_path.startswith("reports/") and run.file_path.endswith("daily-2026-12-17.csv")
        assert StoredFile.objects.filter(name=run.file_path).exists()
        content = reports.read_report_file(run)
        assert content is not None and b"metric,value" in content
        corrected = reports.generate_daily_report(owner, date(2026, 12, 17), corrected_of=run)
        assert StoredFile.objects.filter(name=corrected.file_path).exists()
        assert StoredFile.objects.filter(name=run.file_path).exists()


def test_private_upload_uses_database_storage_when_enabled():
    from quotes.models import FileSubmission

    with override_settings(STORAGES=DB_STORAGE):
        submission = FileSubmission(original_filename="note.txt")
        submission.uploaded_file.save("note.txt", ContentFile(b"client file"), save=True)
        name = submission.uploaded_file.name
        assert name.startswith("private/file-submissions/")
        assert StoredFile.objects.filter(name=name).exists()
        assert submission.uploaded_file.url.startswith("/media/private/")
        with submission.uploaded_file.open("rb") as handle:
            assert handle.read() == b"client file"
        submission.delete()
        assert not StoredFile.objects.filter(name=name).exists()
