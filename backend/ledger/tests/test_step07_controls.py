"""Step 07 — audit log, idempotency, document sequences and immutable records."""

from datetime import date

import pytest
from django.db import IntegrityError, transaction

from ledger import blueprint_models as bm
from ledger import controls, money, services
from ledger.immutability import ImmutableRecordError
from ledger.models import (
    AuditLog,
    Document,
    DocumentLine,
    Payment,
    Refund,
    RequestKey,
    Sequence,
    StockMovement,
)

from .conftest import item

pytestmark = pytest.mark.django_db


def test_audit_records_actor_role_object_before_after_reason_and_time(owner):
    services.audit(
        owner,
        "update",
        "product",
        7,
        "Changed price",
        before={"price": 650},
        after={"price": 700},
        reason="Supplier raised cost",
    )
    event = AuditLog.objects.latest("id")
    assert event.user_id == owner.pk and event.role == "owner"
    assert event.action == "update" and event.entity == "product" and event.entity_id == "7"
    assert event.before == {"price": 650} and event.after == {"price": 700}
    assert event.reason == "Supplier raised cost" and event.at is not None


def test_api_update_audits_before_after_role_and_request_id(owner_client, paper):
    response = owner_client.patch(
        f"/api/ledger/products/{paper.pk}/", {"price": 700}, content_type="application/json"
    )
    assert response.status_code == 200
    request_id = response["X-Request-Id"]
    assert request_id
    event = AuditLog.objects.filter(action="update", entity="product", entity_id=str(paper.pk)).latest("id")
    assert event.role == "owner"
    assert event.before == {"price": 650} and event.after == {"price": 700}
    assert event.request_id == request_id


def test_document_void_audits_before_after_and_reason(owner, customer, paper):
    invoice = services.record_sale(owner, customer, [item(paper, 1)]).invoice
    services.void_document(owner, invoice, "Wrong customer")
    event = AuditLog.objects.filter(action="void", entity="document", entity_id=str(invoice.pk)).latest("id")
    assert event.before["void"] is False and event.before["total"] == invoice.total
    assert event.after == {"void": True}
    assert event.reason == "Wrong customer" and event.role == "owner"
    assert Document.objects.get(pk=invoice.pk).void is True


def test_audit_failure_rolls_back_the_sensitive_action(owner, customer, paper, monkeypatch):
    audit_count = AuditLog.objects.count()
    stock_before = paper.on_hand()

    def fail(*args, **kwargs):
        raise RuntimeError("audit down")

    monkeypatch.setattr(services, "audit", fail)
    with pytest.raises(RuntimeError):
        services.record_sale(owner, customer, [item(paper, 1)])

    assert Document.objects.count() == 0
    assert StockMovement.objects.filter(kind=StockMovement.Kind.SALE).count() == 0
    assert paper.on_hand() == stock_before
    assert AuditLog.objects.count() == audit_count


def test_identical_retry_returns_original_and_different_payload_is_rejected(staff_client, customer, paper):
    body = {
        "walk_in": True,
        "items": [{"product_id": paper.pk, "qty": 1}],
        "paid_now": {"amount": 754, "method": "cash"},
    }
    first = staff_client.post(
        "/api/ledger/sales/", body, content_type="application/json", HTTP_IDEMPOTENCY_KEY="key-a"
    )
    again = staff_client.post(
        "/api/ledger/sales/", body, content_type="application/json", HTTP_IDEMPOTENCY_KEY="key-a"
    )
    assert first.status_code == again.status_code == 201
    assert first.json()["invoice"]["number"] == again.json()["invoice"]["number"]
    assert paper.on_hand() == 19

    different = {**body, "items": [{"product_id": paper.pk, "qty": 2}]}
    conflict = staff_client.post(
        "/api/ledger/sales/", different, content_type="application/json", HTTP_IDEMPOTENCY_KEY="key-a"
    )
    assert conflict.status_code == 409
    assert "different request" in conflict.json()["detail"]
    assert paper.on_hand() == 19
    assert Document.objects.count() == 1
    assert RequestKey.objects.filter(key="key-a").count() == 1
    event = AuditLog.objects.filter(action="idempotency_conflict", entity="request_key").latest("id")
    assert event.user_id is not None and event.after["path"] == "/api/ledger/sales/"

    replay = staff_client.post(
        "/api/ledger/sales/", body, content_type="application/json", HTTP_IDEMPOTENCY_KEY="key-a"
    )
    assert replay.status_code == 201
    assert replay.json()["invoice"]["number"] == first.json()["invoice"]["number"]


def test_idempotency_key_scope_is_per_user(staff_client, owner_client, paper):
    staff_body = {
        "walk_in": True,
        "items": [{"product_id": paper.pk, "qty": 1}],
        "paid_now": {"amount": 754, "method": "cash"},
    }
    owner_body = {
        "walk_in": True,
        "items": [{"product_id": paper.pk, "qty": 1}],
        "paid_now": {"amount": 754, "method": "cash"},
    }
    assert (
        staff_client.post(
            "/api/ledger/sales/", staff_body, content_type="application/json", HTTP_IDEMPOTENCY_KEY="shared"
        ).status_code
        == 201
    )
    assert (
        owner_client.post(
            "/api/ledger/sales/", owner_body, content_type="application/json", HTTP_IDEMPOTENCY_KEY="shared"
        ).status_code
        == 201
    )
    assert RequestKey.objects.filter(key="shared").count() == 2


def test_posted_financial_and_stock_records_cannot_be_edited_or_deleted(owner, customer, paper):
    invoice = services.record_sale(owner, customer, [item(paper, 1)]).invoice
    line = invoice.lines.first()
    movement = StockMovement.objects.get(kind=StockMovement.Kind.SALE)
    payment, _ = services.record_payment(owner, customer, amount=invoice.total, method="cash")
    refund = Refund.objects.create(payment=payment, amount=10, on=services.today())

    invoice.total = 1
    with pytest.raises(ImmutableRecordError):
        invoice.save()
    with pytest.raises(ImmutableRecordError):
        invoice.delete()
    with pytest.raises(ImmutableRecordError):
        Document.objects.filter(pk=invoice.pk).delete()
    with pytest.raises(ImmutableRecordError):
        Document.objects.filter(pk=invoice.pk).update(total=1)

    line.qty = 99
    with pytest.raises(ImmutableRecordError):
        line.save()
    with pytest.raises(ImmutableRecordError):
        line.delete()
    with pytest.raises(ImmutableRecordError):
        DocumentLine.objects.filter(pk=line.pk).delete()

    movement.qty = 1
    with pytest.raises(ImmutableRecordError):
        movement.save()
    with pytest.raises(ImmutableRecordError):
        movement.delete()
    with pytest.raises(ImmutableRecordError):
        StockMovement.objects.filter(pk=movement.pk).update(qty=1)

    payment.amount = 1
    with pytest.raises(ImmutableRecordError):
        payment.save()
    with pytest.raises(ImmutableRecordError):
        payment.delete()
    with pytest.raises(ImmutableRecordError):
        Payment.objects.filter(pk=payment.pk).update(amount=1)

    refund.amount = 1
    with pytest.raises(ImmutableRecordError):
        refund.save()
    with pytest.raises(ImmutableRecordError):
        refund.delete()

    # Void flags are the approved transition and still work.
    services.void_document(owner, invoice, "Test void")
    services.void_payment(owner, payment, "Test payment void")
    invoice.refresh_from_db()
    payment.refresh_from_db()
    assert invoice.void is True and payment.void is True


def test_api_cannot_edit_or_delete_an_issued_document(owner_client, owner, customer, paper):
    invoice = services.record_sale(owner, customer, [item(paper, 1)]).invoice
    response = owner_client.patch(
        f"/api/ledger/documents/{invoice.pk}/update/", {"total": 1}, content_type="application/json"
    )
    assert response.status_code == 400
    delete = owner_client.delete(f"/api/ledger/documents/{invoice.pk}/")
    assert delete.status_code == 405
    assert Document.objects.get(pk=invoice.pk).total == invoice.total


def test_journal_reversal_links_to_original_and_preserves_it(owner):
    debit_account = bm.Account.objects.create(code="1000", name="Cash", type=bm.Account.Type.ASSET)
    credit_account = bm.Account.objects.create(code="4000", name="Sales", type=bm.Account.Type.INCOME)
    today = services.today()
    number, _, _ = services.next_number("JRN", today)
    original = bm.JournalEntry.objects.create(
        number=number,
        effective_date=today,
        source_type="sale",
        source_id="1",
        idempotency_key="sale:1",
        created_by=owner,
    )
    bm.JournalLine.objects.create(entry=original, account=debit_account, debit=650, credit=0)
    bm.JournalLine.objects.create(entry=original, account=credit_account, debit=0, credit=650)

    reversal = controls.reverse_journal(original, owner, "Posted in error")
    assert reversal.pk != original.pk
    assert reversal.reversal_of_id == original.pk
    assert reversal.number.startswith("ESI-JRN-")
    assert reversal.reason == "Posted in error"
    original.refresh_from_db()
    assert original.reversal_of_id is None and original.lines.count() == 2
    assert [
        (line.account_id, line.debit, line.credit) for line in reversal.lines.order_by("id")
    ] == [(debit_account.pk, 0, 650), (credit_account.pk, 650, 0)]

    again = controls.reverse_journal(original, owner, "Retry")
    assert again.pk == reversal.pk
    assert bm.JournalEntry.objects.filter(reversal_of=original).count() == 1

    original.reason = "changed"
    with pytest.raises(ImmutableRecordError):
        original.save()
    with pytest.raises(ImmutableRecordError):
        original.delete()
    with pytest.raises(ImmutableRecordError):
        controls.reverse_journal(reversal, owner, "Reverse again")
    with pytest.raises(IntegrityError):
        with transaction.atomic():
            bm.JournalEntry.objects.create(
                number="ESI-JRN-2999-9999",
                effective_date=today,
                source_type="reversal",
                source_id="999",
                idempotency_key="extra-reversal",
                reversal_of=original,
            )


def test_document_sequences_cover_all_approved_g16_types():
    expected = {"INV", "RCP", "QTN", "CN", "PUR", "JOB", "ORD", "RET", "JRN"}
    assert set(money.NUMBER_TYPES) == expected
    on = date(2026, 12, 15)
    for code in sorted(expected):
        number, year, seq = services.next_number(code, on)
        assert (number, year, seq) == (f"ESI-{code}-2026-0001", 2026, 1)
        assert services.next_number(code, on)[0] == f"ESI-{code}-2026-0002"
        assert services.next_number(code, date(2027, 1, 1))[0] == f"ESI-{code}-2027-0001"
    with pytest.raises(ValueError):
        services.next_number("XYZ", on)
    assert not Sequence.objects.filter(doc_type="XYZ").exists()


def test_failed_transaction_rolls_back_sequence_counter():
    on = date(2026, 12, 15)
    with pytest.raises(RuntimeError):
        with transaction.atomic():
            services.next_number("ORD", on)
            raise RuntimeError("stop")
    assert not Sequence.objects.filter(doc_type="ORD", year=2026).exists()
    assert services.next_number("ORD", on)[0] == "ESI-ORD-2026-0001"
