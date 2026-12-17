from datetime import date

from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.test import TransactionTestCase


class Phase1DataMigrationTests(TransactionTestCase):
    serialized_rollback = False
    migrate_from = ("ledger", "0004_product_pack_size")
    migrate_to = ("ledger", "0007_documentline_apply_vat_and_more")

    def setUp(self):
        executor = MigrationExecutor(connection)
        executor.migrate([self.migrate_from])
        old_apps = MigrationExecutor(connection).loader.project_state([self.migrate_from]).apps

        User = old_apps.get_model("auth", "User")
        user = User.objects.create_user(username="migration-owner", password="test")
        BusinessSettings = old_apps.get_model("ledger", "BusinessSettings")
        Customer = old_apps.get_model("ledger", "Customer")
        Document = old_apps.get_model("ledger", "Document")
        DocumentLine = old_apps.get_model("ledger", "DocumentLine")
        Product = old_apps.get_model("ledger", "Product")
        SaleLine = old_apps.get_model("ledger", "SaleLine")
        StockMovement = old_apps.get_model("ledger", "StockMovement")

        BusinessSettings.objects.update_or_create(pk=1, defaults={"staff_can_set_vat_exempt": True})
        customer = Customer.objects.create(name="Legacy customer")
        standard = Product.objects.create(name="Legacy standard", price=100, vat_exempt=False)
        exempt = Product.objects.create(name="Legacy exempt", price=50, vat_exempt=True)
        invoice = Document.objects.create(
            doc_type="INV",
            number="LEGACY-INV-1",
            year=2025,
            seq=1,
            customer=customer,
            issued_on=date(2025, 1, 1),
            subtotal=150,
            vat=16,
            total=166,
            vat_percent=16,
            created_by=user,
        )
        sale_lines = [
            SaleLine.objects.create(
                customer=customer,
                product=product,
                description=product.name,
                qty=1,
                unit_price=product.price,
                unit_cost=25,
                invoice=invoice,
                created_by=user,
                vat_exempt=vat_exempt,
            )
            for product, vat_exempt in ((standard, False), (exempt, True))
        ]
        DocumentLine.objects.create(
            document=invoice,
            position=1,
            product=standard,
            description=standard.name,
            qty=1,
            unit_price=100,
            vat_exempt=False,
            amount=100,
            vat=16,
            restock=True,
        )
        DocumentLine.objects.create(
            document=invoice,
            position=2,
            product=exempt,
            description=exempt.name,
            qty=1,
            unit_price=50,
            vat_exempt=True,
            amount=50,
            vat=0,
            restock=False,
        )
        StockMovement.objects.create(product=standard, kind="opening", qty=5, created_by=user)
        StockMovement.objects.create(
            product=standard,
            kind="sale",
            qty=-1,
            sale_line=sale_lines[0],
            created_by=user,
        )

        executor = MigrationExecutor(connection)
        executor.migrate([self.migrate_to])
        self.apps = MigrationExecutor(connection).loader.project_state([self.migrate_to]).apps

    def tearDown(self):
        executor = MigrationExecutor(connection)
        executor.migrate(executor.loader.graph.leaf_nodes())

    def test_preserves_classification_lineage_and_stock_snapshots(self):
        BusinessSettings = self.apps.get_model("ledger", "BusinessSettings")
        Document = self.apps.get_model("ledger", "Document")
        Product = self.apps.get_model("ledger", "Product")
        SaleLine = self.apps.get_model("ledger", "SaleLine")
        StockMovement = self.apps.get_model("ledger", "StockMovement")

        self.assertTrue(BusinessSettings.objects.get(pk=1).staff_can_set_tax_treatment)
        standard = Product.objects.get(name="Legacy standard")
        exempt = Product.objects.get(name="Legacy exempt")
        self.assertEqual(standard.tax_treatment, "unclassified")
        self.assertEqual(exempt.tax_treatment, "exempt")

        invoice = Document.objects.get(number="LEGACY-INV-1")
        lines = list(invoice.lines.order_by("position"))
        self.assertEqual(lines[0].tax_treatment, "standard_rated")
        self.assertEqual(lines[0].return_disposition, "restock")
        self.assertTrue(lines[0].apply_vat)
        self.assertFalse(lines[0].price_includes_vat)
        self.assertEqual(lines[1].tax_treatment, "unclassified")
        self.assertFalse(lines[1].apply_vat)
        self.assertEqual(lines[0].sale_line.description, "Legacy standard")
        self.assertEqual(lines[0].sale_line.tax_rate, 16)

        sale_line = SaleLine.objects.get(description="Legacy standard")
        movement = StockMovement.objects.get(kind="sale")
        self.assertEqual(sale_line.tax_treatment, "standard_rated")
        self.assertTrue(sale_line.apply_vat)
        self.assertFalse(sale_line.price_includes_vat)
        self.assertEqual((movement.qty_before, movement.qty_after), (5, 4))
        self.assertEqual(movement.occurred_at, movement.created_at)
        self.assertEqual(invoice.issued_at, invoice.created_at)
