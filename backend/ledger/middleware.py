import logging
import uuid

from django.conf import settings

from .jobs import run_daily_jobs_in_background, run_scheduled_jobs_in_background
from .request_context import get_request_id, reset_request_id, set_request_id
from .services import today


class RequestIdMiddleware:
    """Give every request an ID for the audit log and the response header."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        request_id = (request.headers.get("X-Request-Id") or "").strip()[:64] or uuid.uuid4().hex
        token = set_request_id(request_id)
        try:
            response = self.get_response(request)
            response["X-Request-Id"] = get_request_id()
            return response
        finally:
            reset_request_id(token)


class DailyJobsMiddleware:
    """Starts daily reminders and scheduled report/refund jobs after an API request."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        if getattr(settings, "LEDGER_RUN_DAILY_JOBS", True) and request.path.startswith("/api/"):
            try:
                run_daily_jobs_in_background(today())
                run_scheduled_jobs_in_background()
            except Exception:  # noqa: BLE001  never break a request because of the job check
                logging.getLogger(__name__).exception("Could not start daily jobs")
        return response
