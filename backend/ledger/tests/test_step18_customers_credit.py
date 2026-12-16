"""Step 18 — customer profiles, credit eligibility and credit limits."""

import pytest

from ledger import services
from ledger.models import Customer, Role

from .conftest import make_user

pytestmark = pytest.mark.django_db


def _owner():
    return make_user("step18-owner@example.com", Role.OWNER)


def test_self_registered_customer_starts_pay_first():
    customer = Customer.objects.create(
        name="Self registered",
        email="self@example.com",
        billing=Customer.Billing.PER_SALE,
        allow_partial=False,
        payment_terms_days=0,
        pay_first=True,
        credit_eligible=False,
    )
    assert customer.pay_first is True
    assert services.can_extend_credit(customer) is False


def test_owner_can_approve_credit():
    owner = _owner()
    customer = Customer.objects.create(name="Credit customer", pay_first=True, credit_eligible=False)
    services.approve_credit(owner, customer, credit_limit=1000, payment_terms_days=30)
    customer.refresh_from_db()
    assert customer.pay_first is False
    assert customer.credit_eligible is True
    assert customer.credit_blocked is False
    assert customer.credit_limit == 1000
    assert customer.payment_terms_days == 30
    assert services.can_extend_credit(customer) is True


def test_owner_can_block_and_unblock_credit():
    owner = _owner()
    customer = Customer.objects.create(name="Blocked customer", credit_eligible=True)
    services.block_customer(owner, customer, "Overdue invoices")
    customer.refresh_from_db()
    assert customer.credit_blocked is True
    assert services.can_extend_credit(customer) is False
    services.unblock_customer(owner, customer, "Paid in full")
    customer.refresh_from_db()
    assert customer.credit_blocked is False
    assert services.can_extend_credit(customer) is True


