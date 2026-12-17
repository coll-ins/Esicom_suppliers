"""Outgoing email. The backend is set by DJANGO_EMAIL_BACKEND (Gmail SMTP in production)."""

import logging

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.mail import EmailMessage
from django.utils import timezone

logger = logging.getLogger(__name__)

SIGN_OFF = (
    "\n\nEsicom Suppliers\nChaka Place Building, Argwings Kodhek Road, Nairobi\n"
    "0728 942 669 · esicomsuppliers@gmail.com"
)


def _send(subject: str, body: str, to: list[str], attachments=()) -> bool:
    to = [t for t in to if t]
    if not to:
        return False
    msg = EmailMessage(
        subject, body + SIGN_OFF, settings.DEFAULT_FROM_EMAIL, to, reply_to=[settings.ESICOM_ENQUIRY_EMAIL]
    )
    for name, content, mime in attachments:
        msg.attach(name, content, mime)
    try:
        msg.send(fail_silently=False)
        return True
    except Exception:
        logger.exception("Email to %s failed: %s", to, subject)
        return False


def team_emails() -> list[str]:
    """Owner and active staff."""
    User = get_user_model()
    return list(
        User.objects.filter(is_active=True, ledger_profile__isnull=False)
        .exclude(email="")
        .values_list("email", flat=True)
    )


def owner_emails() -> list[str]:
    """Owner account addresses plus the configured LEDGER_OWNER_EMAIL fallback."""
    User = get_user_model()
    emails = list(
        User.objects.filter(is_active=True, ledger_profile__role="owner")
        .exclude(email="")
        .values_list("email", flat=True)
    )
    configured = (getattr(settings, "LEDGER_OWNER_EMAIL", "") or "").strip()
    if configured and configured.lower() not in {e.lower() for e in emails}:
        emails.append(configured)
    return emails


def send_alert(alert_id: int) -> bool:
    from .models import Alert

    alert = Alert.objects.filter(pk=alert_id).first()
    if not alert:
        return False
    return _send(f"Esicom alert: {alert.message[:80]}", alert.message, team_emails())


def send_document(doc, to: str, note: str = "") -> bool:
    from .pdf import document_pdf

    kind = doc.get_doc_type_display().lower()
    body = f"Dear {doc.customer.name},\n\nPlease find attached {kind} {doc.number}"
    if doc.doc_type == "INV":
        body += f" for KES {doc.total:,}, due on {doc.due_on:%d %b %Y}" if doc.due_on else f" for KES {doc.total:,}"
    body += "."
    if note:
        body += f"\n\n{note}"
    return _send(
        f"Esicom Suppliers {kind} {doc.number}",
        body,
        [to],
        [(f"{doc.number}.pdf", document_pdf(doc), "application/pdf")],
    )


REMINDER_TEXT = {
    "before_3": "is due in 3 days, on {due}",
    "due": "is due today, {due}",
    "after_7": "was due on {due} and is now 7 days overdue",
}


def send_reminder(invoice, kind: str, balance: int) -> bool:
    from .pdf import document_pdf

    due = f"{invoice.due_on:%d %b %Y}"
    body = (
        f"Dear {invoice.customer.name},\n\nThis is a reminder that invoice {invoice.number} "
        f"{REMINDER_TEXT[kind].format(due=due)}. The balance is KES {balance:,}.\n\n"
        "If you have already paid, please ignore this message or reply with your payment reference."
    )
    return _send(
        f"Reminder: invoice {invoice.number}, KES {balance:,}",
        body,
        [invoice.customer.email],
        [(f"{invoice.number}.pdf", document_pdf(invoice), "application/pdf")],
    )


def send_reset_code(user, code: str) -> bool:
    body = (
        f"Your Esicom account password reset code is {code}.\n\n"
        "It works once and expires in 15 minutes. If you did not ask for it, ignore this email."
    )
    return _send("Your Esicom password reset code", body, [user.email])


def send_invitation(user, code: str, role_label: str) -> bool:
    body = (
        f"You have been added to the Esicom dashboard as {role_label}.\n\n"
        f"Set your password with this 6-digit code: {code}\n\n"
        "The code works once and expires in 15 minutes. If you did not expect this, ignore this email."
    )
    return _send("You are invited to the Esicom dashboard", body, [user.email])


def send_two_step_code(user, code: str, purpose: str) -> bool:
    if purpose == "enable":
        subject = "Your Esicom two-step setup code"
        lead = "Use this code to turn on two-step login for your Esicom account."
    elif purpose == "recover":
        subject = "Your Esicom owner recovery code"
        lead = "Use this code to recover the owner account and turn off two-step login."
    else:
        subject = "Your Esicom login code"
        lead = "Use this code to finish logging in to the Esicom dashboard."
    body = (
        f"{lead}\n\nCode: {code}\n\n"
        "It works once and expires in 10 minutes. If you did not ask for it, ignore this email "
        "and change your password."
    )
    return _send(subject, body, [user.email])


def send_customer_verification(customer, code: str) -> bool:
    body = (
        f"Dear {customer.name},\n\nYour Esicom customer account verification code is {code}.\n\n"
        "It expires in 15 minutes. Enter it before you place an order."
    )
    return _send("Verify your Esicom customer email", body, [customer.email])


def send_statement(customer, pdf: bytes, period: str) -> bool:
    body = f"Dear {customer.name},\n\nPlease find attached your statement for {period}."
    return _send("Your Esicom Suppliers statement", body, [customer.email], [("statement.pdf", pdf, "application/pdf")])


def send_order_received(order) -> bool:
    """Notify the team (owner/staff) of a new portal order. Never sent to customers."""
    body = (
        f"New order {order.number} from {order.customer.name}.\n\n"
        f"Requested date: {order.requested_date:%d %b %Y}.\n"
        "Sign in to the dashboard to confirm and dispatch it."
    )
    return _send(f"New order {order.number}", body, team_emails())


def send_design_event(job, event: str) -> bool:
    """Internal team notice when a design is submitted or approved (G-24 recipients)."""
    label = "submitted" if event == "submitted" else "approved"
    body = f"Branding job {job.number} ({job.customer.name}): design version {label}.\n\nSign in to review it."
    return _send(f"Branding {job.number}: design {label}", body, team_emails())


def send_credit_limit_alert(customer, amount: int) -> bool:
    """Internal alert to the owner when a customer passes their credit limit."""
    body = (
        f"{customer.name} now owes KES {amount:,}, above the agreed credit limit "
        f"of KES {customer.credit_limit or 0:,}.\n\nDecide whether to block further credit."
    )
    return _send(f"Credit limit exceeded: {customer.name}", body, owner_emails())


def send_low_stock_alert(products) -> bool:
    """Internal low-stock notice. Repeat behaviour follows G-24 alert rules."""
    lines = [f"- {p['name']}: {p['on_hand']} left (reorder level {p['reorder_level']})" for p in products]
    if not lines:
        return False
    body = "These items are at or below the reorder level:\n\n" + "\n".join(lines)
    return _send("Esicom low stock alert", body, team_emails())


def send_refund_due(order, amount: int, due_by=None, now=None) -> bool:
    """Owner notice that a cancelled paid order needs a refund within 24 hours."""
    body = f"Order {order.number} was cancelled after payment of KES {amount:,}."
    if due_by is not None:
        when = timezone.localtime(due_by).strftime("%d %b %Y, %H:%M")
        current = now or timezone.now()
        if current > due_by:
            body += f"\n\nThe 24-hour refund deadline was {when} and has passed."
        else:
            body += f"\n\nThe 24-hour refund deadline is {when}."
    body += "\n\nContact the customer, pay the agreed refund and record the method and reference."
    return _send(f"Refund due: order {order.number}", body, owner_emails())


def send_payment_refund_due(payment) -> bool:
    """Notify the owner that a payment overage is waiting for an assigned refund."""
    invoices = ", ".join(
        a.invoice.number for a in payment.allocations.select_related("invoice")
    ) or "No invoice"
    body = (
        f"{payment.customer.name} paid KES {payment.amount:,}; "
        f"KES {payment.refund_due:,} is due back to the customer.\n\n"
        f"Invoices: {invoices}.\n"
        f"Payment method: {payment.get_method_display()}. Reference: {payment.reference or 'not provided'}.\n\n"
        "Contact the customer, assign a staff member to follow up, and record the refund when it is paid. "
        "The excess is held in Customer Deposits (2100), not applied to another invoice."
    )
    return _send(
        f"Overpayment refund due: {payment.customer.name}", body, owner_emails()
    )


def send_payment_refund_assigned(payment, assignee) -> bool:
    """Notify the owner-selected staff member assigned to follow up an overpayment refund."""
    invoices = ", ".join(a.invoice.number for a in payment.allocations.select_related("invoice")) or "No invoice"
    body = (
        f"You were assigned to follow up a KES {payment.refund_due:,} refund due to {payment.customer.name}.\n\n"
        f"Invoices: {invoices}. Contact the owner for the customer-contact and payout process. "
        "Only the owner can record the refund as paid."
    )
    return _send(f"Refund follow-up assigned: {payment.customer.name}", body, [assignee.email])


def send_report_ready(run, to=None) -> bool:
    """Email a generated report file to the owner (or the given address)."""
    from .reports import report_download_name, report_file_path

    recipients = [to] if isinstance(to, str) else list(to) if to else owner_emails()
    path = report_file_path(run)
    if path is None:
        logger.error("Report file for run %s is missing", run.pk)
        return False
    try:
        content = path.read_bytes()
    except OSError:
        logger.exception("Could not read report file for run %s", run.pk)
        return False
    body = (
        f"The {run.get_kind_display().lower()} report for {run.period} is ready. "
        "The report file is attached."
    )
    return _send(
        f"Esicom {run.kind} report {run.period}",
        body,
        recipients,
        [(report_download_name(run), content, "text/csv")],
    )


def send_job_failure_alert(job: str, period: str, error: str) -> bool:
    """Tell the owner when a scheduled report job or email fails (G-20)."""
    body = (
        f"The scheduled {job} for {period} failed.\n\n"
        f"Error: {str(error)[:500]}\n\n"
        "Check the backend logs and fix the cause before the next scheduled run."
    )
    return _send(f"Esicom scheduled job failed: {job} {period}", body, owner_emails())


def whatsapp_text(doc) -> str:
    kind = doc.get_doc_type_display().lower()
    text = f"Hello {doc.customer.name}, here is your Esicom Suppliers {kind} {doc.number} for KES {doc.total:,}."
    if doc.doc_type == "INV" and doc.due_on:
        text += f" Due on {doc.due_on:%d %b %Y}."
    return text + " Thank you."


def whatsapp_phone(customer) -> str:
    """wa.me wants digits only: 2547XXXXXXXX."""
    return customer.phone.lstrip("+") if customer.phone else ""
