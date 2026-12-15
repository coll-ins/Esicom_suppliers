"""Posted financial and stock records stay in place. Correct them with a void or a reversal."""

from django.db import models


class ImmutableRecordError(Exception):
    """Raised when code tries to change or delete a posted record."""


class ProtectedQuerySet(models.QuerySet):
    def update(self, **kwargs):
        allowed = set(getattr(self.model, "ALLOWED_UPDATE_FIELDS", ()))
        blocked = sorted(set(kwargs) - allowed)
        if blocked:
            raise ImmutableRecordError(
                f"{self.model.__name__}: cannot change {', '.join(blocked)} after posting."
            )
        return super().update(**kwargs)

    def delete(self):
        raise ImmutableRecordError(
            f"{self.model.__name__}: records are kept. Use a void or a reversal."
        )


class ProtectedManager(models.Manager.from_queryset(ProtectedQuerySet)):
    pass


class ProtectedModel(models.Model):
    ALLOWED_UPDATE_FIELDS = frozenset()
    objects = ProtectedManager()

    class Meta:
        abstract = True

    def save(self, *args, **kwargs):
        if self._state.adding:
            return super().save(*args, **kwargs)
        old = type(self).objects.filter(pk=self.pk).values().first()
        if old is None:
            raise ImmutableRecordError(f"{type(self).__name__}: record no longer exists.")
        changed = []
        for field in self._meta.concrete_fields:
            if field.primary_key or field.name in self.ALLOWED_UPDATE_FIELDS:
                continue
            if field.attname not in old:
                continue
            if getattr(self, field.attname) != old[field.attname]:
                changed.append(field.name)
        if changed:
            raise ImmutableRecordError(
                f"{type(self).__name__}: cannot change {', '.join(sorted(changed))} after posting."
            )
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ImmutableRecordError(
            f"{type(self).__name__}: records are kept. Use a void or a reversal."
        )
