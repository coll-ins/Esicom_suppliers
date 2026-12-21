from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("ledger", "0017_openingbalance"),
    ]

    operations = [
        migrations.AddField(
            model_name="product",
            name="photo",
            field=models.CharField(blank=True, max_length=300),
        ),
    ]
