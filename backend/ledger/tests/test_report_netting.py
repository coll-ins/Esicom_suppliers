import pytest

from ledger import services
from ledger.models import Payment

from .conftest import item

pytestmark = pytest.mark.django_db


def test_sales_report_nets_credit_notes_and_voids(owner, owner_client, customer, paper):
    today = services.today()
    kept = services.record_sale(owner, customer, [item(paper, 2)]).invoice
    voided = services.record_sale(owner, customer, [item(paper, 1)]).invoice
    voided_total = voided.total
    credit = services.credit_note(owner, kept, [item(paper, 1)], "Returned one", overpay="credit")
    services.void_document(owner, voided, "Captured by mistake")

    data = owner_client.get(f"/api/ledger/reports/sales/?from={today}&to={today}").json()

    assert data["gross_invoiced"] == kept.total + voided_total
    assert data["credits_issued"] == credit.total
    assert data["voided_invoices"] == voided_total
    assert data["voided_credit_notes"] == 0
    assert data["total"] == kept.total - credit.total
    row = next(r for r in data["by_customer"] if r["id"] == customer.pk)
    assert row["invoice_count"] == 1
    assert row["credit_note_count"] == 1
    assert row["total"] == kept.total - credit.total


def test_money_report_shows_voided_payments_as_outflow(owner, owner_client, customer, paper):
    today = services.today()
    invoice = services.record_sale(
        owner, customer, [item(paper, 2)], payment={"amount": 1508, "method": "cash"}
    ).invoice
    payment = Payment.objects.get(customer=customer, method="cash")
    assert payment.amount == invoice.total
    services.void_payment(owner, payment, "Bounced")

    data = owner_client.get(f"/api/ledger/reports/money/?from={today}&to={today}").json()

    assert data["money_in"] == payment.amount
    assert data["voided_payments"] == payment.amount
    assert data["money_net"] == data["money_in"] - data["refunds_out"] - data["voided_payments"]
    assert data["money_net"] == 0
