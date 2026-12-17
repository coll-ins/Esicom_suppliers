from django.db import migrations, models


def preserve_legacy_values(apps, schema_editor):
    database = schema_editor.connection.alias
    BusinessSettings = apps.get_model("ledger", "BusinessSettings")
    Document = apps.get_model("ledger", "Document")
    DocumentLine = apps.get_model("ledger", "DocumentLine")
    Product = apps.get_model("ledger", "Product")
    Refund = apps.get_model("ledger", "Refund")
    SaleLine = apps.get_model("ledger", "SaleLine")
    StockMovement = apps.get_model("ledger", "StockMovement")

    for business_settings in BusinessSettings.objects.using(database).all().iterator():
        business_settings.staff_can_set_tax_treatment = business_settings.staff_can_set_vat_exempt
        business_settings.save(update_fields=["staff_can_set_tax_treatment"])

    for product in Product.objects.using(database).all().iterator():
        # Legacy False only meant "not marked exempt". It did not prove that
        # the owner had confirmed the product's tax classification.
        product.tax_treatment = "exempt" if product.vat_exempt else "unclassified"
        product.save(update_fields=["tax_treatment"])

    for line in DocumentLine.objects.using(database).select_related("document").all().iterator():
        line.tax_treatment = "standard_rated" if line.vat else "unclassified"
        line.tax_rate = line.document.vat_percent
        line.return_disposition = "restock" if line.restock else "none"
        line.save(update_fields=["tax_treatment", "tax_rate", "return_disposition"])

    # Historic transaction flags do not distinguish an explicit exemption from VAT
    # being disabled for that sale. Preserve that uncertainty.
    SaleLine.objects.using(database).update(tax_treatment="unclassified")
    for document in Document.objects.using(database).filter(doc_type="INV").iterator():
        sale_lines = list(SaleLine.objects.using(database).filter(invoice_id=document.pk).order_by("created_at", "id"))
        document_lines = list(
            DocumentLine.objects.using(database).filter(document_id=document.pk).order_by("position", "id")
        )
        if len(sale_lines) != len(document_lines):
            continue
        if any(
            sale_line.product_id != document_line.product_id
            or sale_line.description != document_line.description
            or sale_line.qty != document_line.qty
            or sale_line.unit_price != document_line.unit_price
            for sale_line, document_line in zip(sale_lines, document_lines, strict=True)
        ):
            continue
        for sale_line, document_line in zip(sale_lines, document_lines, strict=True):
            document_line.sale_line_id = sale_line.pk
            document_line.save(update_fields=["sale_line"])
            sale_line.tax_rate = document.vat_percent
            if document_line.vat:
                sale_line.tax_treatment = "standard_rated"
            sale_line.save(update_fields=["tax_rate", "tax_treatment"])

    Document.objects.using(database).update(issued_at=models.F("created_at"))
    SaleLine.objects.using(database).update(sold_at=models.F("created_at"))
    StockMovement.objects.using(database).update(occurred_at=models.F("created_at"))
    Refund.objects.using(database).update(refunded_at=models.F("created_at"))

    levels = {}
    for movement in StockMovement.objects.using(database).order_by("product_id", "created_at", "id").iterator():
        before = levels.get(movement.product_id, 0)
        after = before + movement.qty
        StockMovement.objects.using(database).filter(pk=movement.pk).update(
            qty_before=before,
            qty_after=after,
        )
        levels[movement.product_id] = after


def restore_legacy_values(apps, schema_editor):
    database = schema_editor.connection.alias
    BusinessSettings = apps.get_model("ledger", "BusinessSettings")
    DocumentLine = apps.get_model("ledger", "DocumentLine")
    Product = apps.get_model("ledger", "Product")
    SaleLine = apps.get_model("ledger", "SaleLine")

    for business_settings in BusinessSettings.objects.using(database).all().iterator():
        business_settings.staff_can_set_vat_exempt = business_settings.staff_can_set_tax_treatment
        business_settings.save(update_fields=["staff_can_set_vat_exempt"])
    Product.objects.using(database).update(
        vat_exempt=models.Case(
            models.When(tax_treatment="exempt", then=True),
            default=False,
            output_field=models.BooleanField(),
        )
    )
    SaleLine.objects.using(database).update(
        vat_exempt=models.Case(
            models.When(tax_treatment="exempt", then=True),
            default=False,
            output_field=models.BooleanField(),
        )
    )
    DocumentLine.objects.using(database).update(
        restock=models.Case(
            models.When(return_disposition="restock", then=True),
            default=False,
            output_field=models.BooleanField(),
        )
    )
    DocumentLine.objects.using(database).update(
        vat_exempt=models.Case(
            models.When(tax_treatment="exempt", then=True),
            default=False,
            output_field=models.BooleanField(),
        )
    )


class Migration(migrations.Migration):
    dependencies = [
        ("ledger", "0005_remove_businesssettings_staff_can_set_vat_exempt_and_more"),
    ]

    operations = [
        migrations.RunPython(preserve_legacy_values, restore_legacy_values),
        migrations.RemoveField(
            model_name="businesssettings",
            name="staff_can_set_vat_exempt",
        ),
        migrations.RemoveField(
            model_name="documentline",
            name="restock",
        ),
        migrations.RemoveField(
            model_name="documentline",
            name="vat_exempt",
        ),
        migrations.RemoveField(
            model_name="product",
            name="vat_exempt",
        ),
        migrations.RemoveField(
            model_name="saleline",
            name="vat_exempt",
        ),
    ]
