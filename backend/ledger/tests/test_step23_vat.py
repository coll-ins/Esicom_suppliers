"""Step 23 — VAT line calculation, settings and tax snapshots."""

import pytest

from ledger import services
from ledger.models import BusinessSettings

from .conftest import custom, item

pytestmark = pytest.mark.django_db


def test_apply_vat_snapshot_and_settings_rate(owner, customer, paper):
    settings = BusinessSettings.load()
    settings.vat_percent = 12
    settings.save()

    inv = services.record_sale(owner, customer, [item(paper, 1), custom("Exempt line", 1, 100, exempt=True)]).invoice
    assert inv.vat_percent == 12
    assert inv.lines.get(description__icontains="paper").apply_vat is True
    assert inv.lines.get(description__icontains="Exempt").apply_vat is False

    # Restore default for other tests.
    settings.vat_percent = 16
    settings.save()
