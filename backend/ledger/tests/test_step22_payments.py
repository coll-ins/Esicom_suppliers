"""Step 22 — manual payments, allocations and receipts."""

from unittest import mock

import pytest
from django.core import mail

from ledger import services
from ledger.blueprint_models import JournalEntry
from ledger.models import Refund

from .conftest import item

pytestmark = pytest.mark.django_db


def test_payment_posts_journal_and_receipt(owner, customer, paper):
    inv = services.record_sale(owner, customer, [item(paper, 1)]).invoice
    payment, extra = services.record_payment(
        owner, customer, amount=inv.total, method="cash", reference="", invoice_ids=[inv.pk]
    )
    assert extra == 0
    entry = JournalEntry.objects.get(source_type="payment", source_id=str(payment.pk))
    codes = [ln.account.code for ln in entry.lines.all()]
    assert "1000" in codes and "1100" in codes

    receipt = services.make_receipt(owner, payment)
    assert receipt.doc_type == "RCP"
    assert receipt.lines.count() == 1


def test_payment_requires_an_invoice_reference(owner, customer, paper):
    services.record_sale(owner, customer, [item(paper, 1)])
    with pytest.raises(services.LedgerError, match="Choose at least one invoice"):
        services.record_payment(owner, customer, amount=100, method="cash")


def test_overpayment_is_a_refund_liability_until_owner_records_payout(
    owner, staff, customer, paper, django_capture_on_commit_callbacks
):
    invoice = services.record_sale(owner, customer, [item(paper, 1)]).invoice
    with mock.patch("ledger.emails.send_payment_refund_due") as owner_notice:
        with django_capture_on_commit_callbacks(execute=True):
            payment, extra = services.record_payment(
                staff,
                customer,
                amount=1000,
                method="mpesa",
                reference="IN-001",
                invoice_ids=[invoice.pk],
            )
    assert extra == payment.refund_due == 246
    assert payment.refunded == payment.unallocated() == 0
    owner_notice.assert_called_once()
    assert owner_notice.call_args.args[0].pk == payment.pk
    assert not mail.outbox  # customer contact stays with the owner

    entry = JournalEntry.objects.get(source_type="payment", source_id=str(payment.pk))
    amounts = {line.account.code: (line.debit, line.credit) for line in entry.lines.all()}
    assert amounts == {"1010": (1000, 0), "1100": (0, 754), "2100": (0, 246)}
    assert services.customer_balance(customer)["refund_due"] == 246
    assert services.customer_balance(customer)["credit"] == 0

    next_invoice = services.record_sale(owner, customer, [item(paper, 1)]).invoice
    assert next_invoice.balance() == next_invoice.total  # pending refund never pays another invoice

    with mock.patch("ledger.emails.send_payment_refund_assigned") as staff_notice:
        with django_capture_on_commit_callbacks(execute=True):
            services.assign_payment_refund(owner, payment, staff.pk)
    staff_notice.assert_called_once()
    payment.refresh_from_db()
    assert payment.refund_assigned_to_id == staff.pk

    with pytest.raises(services.LedgerError, match="Only the owner"):
        services.record_payment_refund(staff, payment, amount=100, method="bank", reference="OUT-1")

    payment, refund = services.record_payment_refund(
        owner, payment, amount=100, method="bank", reference="OUT-1", note="First part"
    )
    assert payment.refund_due == 146 and payment.refunded == 100
    payout = JournalEntry.objects.get(source_type="payment_refund", source_id=str(refund.pk))
    amounts = {line.account.code: (line.debit, line.credit) for line in payout.lines.all()}
    assert amounts == {"2100": (100, 0), "1020": (0, 100)}

    payment, duplicate = services.record_payment_refund(
        owner, payment, amount=100, method="bank", reference="OUT-1", note="First part"
    )
    assert duplicate.pk == refund.pk and payment.refund_due == 146
    payment, _ = services.record_payment_refund(owner, payment, amount=146, method="cash")
    assert payment.refund_due == 0 and payment.refunded == 246
    assert Refund.objects.filter(payment=payment).count() == 2
    assert services.customer_balance(customer)["refund_due"] == 0
