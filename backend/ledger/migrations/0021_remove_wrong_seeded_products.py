from django.db import migrations
from django.db.models import ProtectedError

# Names that the earlier website seeding added by mistake. Branded items are branding
# jobs, not stock products. Only rows still at the seeded price of 0 are touched, so
# any product the owner edited or created stays as it is.
REJECTED = [
    "Bulk print materials",
    "Computer consumables",
    "Computer and printer supplies",
    "Esicom asset tags",
    "Esicom branded diary",
    "Esicom business cards",
    "Esicom notebook (ivory)",
    "Esicom polo shirt",
    "Notebook design reference",
    "Office stationery",
    "Paper and filing",
    "Printed business cards",
]


def forwards(apps, schema_editor):
    Product = apps.get_model("ledger", "Product")
    for name in REJECTED:
        for product in Product.objects.filter(name__iexact=name, price=0):
            try:
                product.delete()
            except ProtectedError:
                # Keep the row for the audit trail, but hide it from lists.
                product.active = False
                product.save(update_fields=["active"])


class Migration(migrations.Migration):
    dependencies = [("ledger", "0020_service_prices")]
    operations = [migrations.RunPython(forwards, migrations.RunPython.noop)]
