"""Step 20 — customer tabs and one-open-tab rule."""

import pytest

from ledger import services
from ledger.blueprint_models import JournalEntry

from .conftest import item

pytestmark = pytest.mark.django_db


def test_one_open_tab_reused_and_billing_posts_journal(owner, tab_customer, paper):
    services.record_sale(owner, tab_customer, [item(paper, 2)])
    services.record_sale(owner, tab_customer, [item(paper, 1)])
    assert tab_customer.tabs.filter(closed_at__isnull=True).count() == 1

    invoice = services.bill_tab(owner, tab_customer)
    assert invoice is not None
    assert tab_customer.tabs.filter(closed_at__isnull=True).count() == 1
    entry = JournalEntry.objects.get(source_type="sale", source_id=invoice.number)
    assert entry is not None

    services.bill_tab(owner, tab_customer, close=True)
    assert not tab_customer.tabs.filter(closed_at__isnull=True).exists()

    services.record_sale(owner, tab_customer, [item(paper, 1)])
    assert tab_customer.tabs.filter(closed_at__isnull=True).count() == 1
