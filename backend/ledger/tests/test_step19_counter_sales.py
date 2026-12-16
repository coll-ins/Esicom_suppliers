"""Step 19 — counter sales and walk-in checkout."""

import pytest

from ledger import services
from ledger.blueprint_models import JournalEntry
from ledger.models import Role

from .conftest import item, make_user

pytestmark = pytest.mark.django_db


def _owner():
    return make_user("step19-owner@example.com", Role.OWNER)


def test_walk_in_sale_requires_payment():
    owner = _owner()
    product = services.add_product(owner, opening_qty=5, name="Step19 product", price=100, cost_price=50)
    walk_in = services.walk_in_customer()
    with pytest.raises(services.LedgerError):
        services.record_sale(owner, walk_in, [item(product, 1)], payment=None)


def test_paid_walk_in_sale_posts_journal_and_reduces_stock():
    owner = _owner()
    product = services.add_product(owner, opening_qty=5, name="Step19 paid", price=100, cost_price=50)
    walk_in = services.walk_in_customer()
    result = services.record_sale(
        owner,
        walk_in,
        [item(product, 2)],
        payment={"amount": 232, "method": "cash", "reference": "", "overpay": "refund"},
    )
    assert result.invoice is not None
    assert product.on_hand() == 3
    entry = JournalEntry.objects.get(source_type="sale", source_id=result.invoice.number)
    codes = {line.account.code for line in entry.lines.all()}
    assert "4000" in codes
    assert "1000" in codes
    assert "5000" in codes
    assert "1200" in codes
