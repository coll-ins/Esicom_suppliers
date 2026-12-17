"""Database-backed media storage for deployments without a persistent disk.

Private uploads and generated report files are stored in PostgreSQL so they
survive Render restarts, redeploys and free-plan spin-downs.
"""

from urllib.parse import quote

from django.conf import settings
from django.core.files.base import ContentFile
from django.core.files.storage import Storage
from django.db import IntegrityError, transaction


class DatabaseStorage(Storage):
    """Store each file as one row in the ledger_storedfile table."""

    def _model(self):
        from ledger.models import StoredFile

        return StoredFile

    @staticmethod
    def _clean_name(name):
        value = str(name).replace("\\", "/").lstrip("/")
        parts = [part for part in value.split("/") if part not in ("", ".")]
        if not parts or any(part == ".." for part in parts):
            raise ValueError("Invalid file name.")
        return "/".join(parts)

    def save(self, name, content, max_length=None):
        name = self._clean_name(name)
        if hasattr(content, "seek"):
            content.seek(0)
        if hasattr(content, "chunks"):
            data = b"".join(content.chunks())
        else:
            data = content.read()
        if isinstance(data, str):
            data = data.encode("utf-8")
        model = self._model()
        candidate = self._clean_name(self.get_available_name(name, max_length=max_length))
        for _ in range(5):
            try:
                with transaction.atomic():
                    model.objects.create(name=candidate, content=data, size=len(data))
                return candidate
            except IntegrityError:
                candidate = self._clean_name(self.get_available_name(candidate, max_length=max_length))
        raise OSError("Could not store the file with a unique name.")

    def open(self, name, mode="rb"):
        name = self._clean_name(name)
        row = self._model().objects.filter(name=name).only("content").first()
        if row is None:
            raise FileNotFoundError(name)
        return ContentFile(bytes(row.content), name=name)

    def exists(self, name):
        try:
            name = self._clean_name(name)
        except ValueError:
            return False
        return self._model().objects.filter(name=name).exists()

    def size(self, name):
        name = self._clean_name(name)
        row = self._model().objects.filter(name=name).only("size").first()
        if row is None:
            raise FileNotFoundError(name)
        return row.size

    def delete(self, name):
        try:
            name = self._clean_name(name)
        except ValueError:
            return
        self._model().objects.filter(name=name).delete()

    def url(self, name):
        name = self._clean_name(name)
        base = str(getattr(settings, "MEDIA_URL", "/media/") or "/media/").rstrip("/")
        return f"{base}/{quote(name)}"
