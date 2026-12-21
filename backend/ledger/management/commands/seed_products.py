from django.core.management.base import BaseCommand

from ledger import api


class Command(BaseCommand):
    help = "Seed ledger products from the website product photos."

    def add_arguments(self, parser):
        parser.add_argument("--force", action="store_true", help="Seed missing products even if products already exist.")

    def handle(self, *args, **options):
        api.seed_products(force=options["force"])
        self.stdout.write(self.style.SUCCESS("Website products seeded."))