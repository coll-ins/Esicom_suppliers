from django.core.management.base import BaseCommand
from django.utils import timezone

from ledger.jobs import run_daily_jobs, run_scheduled_jobs
from ledger.services import today


class Command(BaseCommand):
    help = (
        "Run due-date reminders, scheduled report emails and refund-due reminders. "
        "They normally run by themselves on API requests."
    )

    def add_arguments(self, parser):
        parser.add_argument("--force", action="store_true", help="Run even if today's reminder run already happened.")

    def handle(self, *args, force=False, **options):
        result = run_daily_jobs(today(), force=force)
        scheduled = run_scheduled_jobs(timezone.now())
        self.stdout.write("Already ran today." if result is None else f"Daily jobs: {result}")
        self.stdout.write(f"Scheduled jobs: {scheduled}")
