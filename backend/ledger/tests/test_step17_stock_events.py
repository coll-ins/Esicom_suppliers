"""Step 17 — stock events, internal use and stock loss."""

import pytest

from ledger import services
from ledger.blueprint_models import JournalEntry, StockEvent
from ledger.models import Role

from .conftest import make_user

pytestmark = pytest.mark.django_db


def _owner():
    return make_user("step17-owner@example.com", Role.OWNER)


def _lines_by_account(entry):
    return {line.account.code: (line.debit, line.credit) for line in entry.lines.all()}


def test_business_internal_use_posts_expense_journal(owner=None):
    owner = _owner()
    # create product via services to ensure FIFO layers
    product = services.add_product(owner, opening_qty=5, name="Step17 business", price=100, cost_price=50)
    event, approval = services.create_stock_event(
        owner, product, StockEvent.Kind.BUSINESS_USE, 2, "Office use"
    )
    assert approval is None
    assert product.on_hand() == 3
    entry = JournalEntry.objects.get(source_type="stock_event", source_id=str(event.pk))
    lines = _lines_by_account(entry)
    assert lines["5200"] == (100, 0)
    assert lines["1200"] == (0, 100)


def test_personal_internal_use_posts_drawings_journal():
    owner = _owner()
    product = services.add_product(owner, opening_qty=5, name="Step17 personal", price=100, cost_price=50)
    event, approval = services.create_stock_event(
        owner, product, StockEvent.Kind.PERSONAL_USE, 1, "Personal use"
    )
    assert approval is None
    entry = JournalEntry.objects.get(source_type="stock_event", source_id=str(event.pk))
    lines = _lines_by_account(entry)
    assert lines["3200"] == (50, 0)
    assert lines["1200"] == (0, 50)


def test_damaged_stock_posts_loss_journal():
    owner = _owner()
    product = services.add_product(owner, opening_qty=5, name="Step17 damaged", price=100, cost_price=50)
    event, approval = services.create_stock_event(
        owner, product, StockEvent.Kind.DAMAGED, 2, "Crushed"
    )
    assert approval is None
    entry = JournalEntry.objects.get(source_type="stock_event", source_id=str(event.pk))
    lines = _lines_by_account(entry)
    assert lines["5100"] == (100, 0)
    assert lines["1200"] == (0, 100)


def test_staff_stock_event_posts_journal_only_on_approval():
    owner = _owner()
    staff = make_user("step17-staff@example.com", Role.STAFF)
    product = services.add_product(owner, opening_qty=5, name="Step17 approval", price=100, cost_price=50)
    # staff cannot post immediately
    event, approval = services.create_stock_event(
        staff, product, StockEvent.Kind.MISSING, 1, "Count check"
    )
    assert event.status == StockEvent.Status.PENDING
    assert JournalEntry.objects.filter(source_type="stock_event", source_id=str(event.pk)).count() == 0
    services.decide_stock_event_approval(owner, approval, "approve", "Confirmed")
    entry = JournalEntry.objects.get(source_type="stock_event", source_id=str(event.pk))
    lines = _lines_by_account(entry)
    assert lines["5100"] == (50, 0)
    assert lines["1200"] == (0, 50)
