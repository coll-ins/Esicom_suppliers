import pytest
from django.contrib.auth import get_user_model
from django.test import Client

from ledger import services
from ledger.models import BusinessSettings, Customer, Profile, Role, TaxTreatment
from ledger.services import Item

PASSWORD = "Correct-Horse-Battery-9"


@pytest.fixture(autouse=True)
def legacy_vat_enabled(db):
    settings = BusinessSettings.load()
    settings.vat_enabled = True
    settings.save(update_fields=["vat_enabled"])


def make_user(email, role):
    User = get_user_model()
    user = User.objects.create_user(username=email, email=email, password=PASSWORD, first_name=role.title())
    Profile.objects.create(user=user, role=role)
    return user


@pytest.fixture
def owner(db):
    return make_user("owner@example.com", Role.OWNER)


@pytest.fixture
def staff(db):
    return make_user("staff@example.com", Role.STAFF)


def logged_in(user) -> Client:
    c = Client()
    r = c.post("/api/ledger/auth/login/", {"email": user.email, "password": PASSWORD}, content_type="application/json")
    assert r.status_code == 200, r.content
    return c


@pytest.fixture
def owner_client(owner):
    return logged_in(owner)


@pytest.fixture
def staff_client(staff):
    return logged_in(staff)


@pytest.fixture
def customer(db):
    return Customer.objects.create(name="Acme Ltd", phone="+254712345678", email="acme@example.com")


@pytest.fixture
def tab_customer(db):
    return Customer.objects.create(name="Tab Co", billing=Customer.Billing.TAB, email="tab@example.com")


@pytest.fixture
def paper(owner):
    return services.add_product(
        owner,
        opening_qty=20,
        name="A4 paper ream",
        price=650,
        cost_price=500,
        reorder_level=5,
        tax_treatment=TaxTreatment.STANDARD_RATED,
    )


@pytest.fixture
def books(owner):
    return services.add_product(
        owner,
        opening_qty=100,
        name="Exercise book",
        price=45,
        cost_price=30,
        tax_treatment=TaxTreatment.EXEMPT,
    )


def item(product, qty, price=None):
    return Item(
        product.name,
        qty,
        product.price if price is None else price,
        tax_treatment=product.tax_treatment,
        product=product,
        apply_vat=True,
        price_includes_vat=False,
    )


def custom(desc, qty, price, treatment=TaxTreatment.STANDARD_RATED):
    return Item(desc, qty, price, tax_treatment=treatment, apply_vat=True, price_includes_vat=False)
