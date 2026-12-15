from django.db import migrations

from ledger import accounting


def seed_chart(apps, schema_editor):
    Account = apps.get_model("ledger", "Account")
    accounting.seed_chart_of_accounts(Account)


def unseed_chart(apps, schema_editor):
    Account = apps.get_model("ledger", "Account")
    accounting.unseed_chart_of_accounts(Account)


class Migration(migrations.Migration):
    dependencies = [
        ("ledger", "0008_step09_rbac"),
    ]

    operations = [
        migrations.RunPython(seed_chart, unseed_chart),
    ]
