from django.db import migrations


def seed_rbac(apps, schema_editor):
    from ledger import permissions

    permissions.seed_defaults()


def unseed_rbac(apps, schema_editor):
    from ledger.permissions import PERMISSIONS, ROLE_DEFINITIONS, SETTING_KEY

    SystemSetting = apps.get_model("ledger", "SystemSetting")
    UserRole = apps.get_model("ledger", "UserRole")
    Permission = apps.get_model("ledger", "Permission")
    Role = apps.get_model("ledger", "Role")
    UserRole.objects.filter(role__name__in=list(ROLE_DEFINITIONS)).delete()
    SystemSetting.objects.filter(key=SETTING_KEY).delete()
    Permission.objects.filter(codename__in=list(PERMISSIONS)).delete()
    Role.objects.filter(name__in=list(ROLE_DEFINITIONS)).delete()


class Migration(migrations.Migration):
    dependencies = [
        ("ledger", "0007_step08_auth"),
    ]

    operations = [
        migrations.RunPython(seed_rbac, unseed_rbac),
    ]
