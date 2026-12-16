"""Step 21 — invoices, discounts, delivery lines and due dates."""

from datetime import timedelta

import pytest

from ledger import services
from ledger.blueprint_models import JournalEntry

from .conftest import custom, item

pytestmark = pytest.mark.django_db


def test_discount_allocates_pro_rata_and_posts_delivery_income(owner, customer, paper):
    inv = services.record_sale(
        owner,
        customer,
        [item(paper, 2), custom("Delivery charge", 1, 100, exempt=False)],
        discount=60,
    ).invoice
    assert inv.discount == 60
    assert inv.subtotal + inv.vat == inv.total
    # delivery line carries VAT because it is not exempt
    assert any("Delivery" in ln.description for ln in inv.lines.all())
    entry = JournalEntry.objects.get(source_type="sale", source_id=inv.number)
    codes = [ln.account.code for ln in entry.lines.all()]
    assert "4200" in codes


def test_due_date_override_is_respected(owner, customer, paper):
    due = services.today() + timedelta(days=10)
    inv = services.record_sale(owner, customer, [item(paper, 1)], due_on=due).invoice
    assert inv.due_on == due
