"""Step 22 — manual payments, allocations and receipts."""

import pytest

from ledger import services
from ledger.blueprint_models import JournalEntry

from .conftest import item

pytestmark = pytest.mark.django_db


def test_payment_posts_journal_and_receipt(owner, customer, paper):
    inv = services.record_sale(owner, customer, [item(paper, 1)]).invoice
    payment, extra = services.record_payment(
        owner, customer, amount=inv.total, method="cash", reference="", overpay="refund"
    )
    assert extra == 0
    entry = JournalEntry.objects.get(source_type="payment", source_id=str(payment.pk))
    codes = [ln.account.code for ln in entry.lines.all()]
    assert "1000" in codes and "1100" in codes

    receipt = services.make_receipt(owner, payment)
    assert receipt.doc_type == "RCP"
    assert receipt.lines.count() == 1
