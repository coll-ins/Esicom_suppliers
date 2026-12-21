from django.db import migrations


DESIRED = [
    ("Printing", "page", 10),
    ("Printing (Colour)", "page", 20),
    ("Photocopy", "page", 10),
    ("Photocopy (Colour)", "page", 20),
    ("Scanning", "page", 30),
    ("Lamination", "sheet", 100),
    ("Binding", "book", 150),
    ("Typing", "page", 0),
]


def forwards(apps, schema_editor):
    Service = apps.get_model("ledger", "Service")
    for name, unit, price in DESIRED:
        obj = Service.objects.filter(name__iexact=name).first()
        if obj is None:
            Service.objects.create(name=name, unit=unit, price=price, active=True)
        else:
            # Only fix the base price for the original seed rows; keep user edits otherwise.
            if name in {"Printing", "Photocopy", "Scanning", "Lamination", "Binding", "Typing"}:
                obj.unit = unit
                obj.price = price
                obj.save(update_fields=["unit", "price"])


class Migration(migrations.Migration):
    dependencies = [("ledger", "0019_service_table")]
    operations = [migrations.RunPython(forwards, migrations.RunPython.noop)]