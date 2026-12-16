"""Build the visual ERD SVG drawings for docs/blueprint/erd-visual.html."""

from html import escape
from pathlib import Path

OUT = Path(__file__).resolve().parent
FONT = "Segoe UI, Arial, sans-serif"
NAVY = "#18324f"
BLUE = "#1f6fb2"
GOLD = "#b7791f"
LINE = "#7f8fa3"
PAPER = "#f7f5ef"


class Box:
    def __init__(self, key, title, fields, x, y, w=260):
        self.key = key
        self.title = title
        self.fields = fields
        self.x = x
        self.y = y
        self.w = w
        self.h = 34 + len(fields) * 18 + 12

    def anchor(self, side, offset=0):
        if side == "left":
            return self.x, self.y + self.h / 2 + offset
        if side == "right":
            return self.x + self.w, self.y + self.h / 2 + offset
        if side == "top":
            return self.x + self.w / 2 + offset, self.y
        return self.x + self.w / 2 + offset, self.y + self.h


def box(defn, x, y, w=260):
    return Box(defn[0], defn[1], defn[2], x, y, w)


def render_box(b):
    parts = [
        f'<rect x="{b.x}" y="{b.y}" width="{b.w}" height="{b.h}" rx="10" fill="#ffffff" stroke="#b9c4cf" stroke-width="1.5"/>',
        f'<path d="M{b.x} {b.y + 12} Q{b.x} {b.y} {b.x + 12} {b.y} H{b.x + b.w - 12} Q{b.x + b.w} {b.y} {b.x + b.w} {b.y + 12} V{b.y + 34} H{b.x} Z" fill="{NAVY}"/>',
        f'<text x="{b.x + 12}" y="{b.y + 23}" font-family="{FONT}" font-size="15" font-weight="700" fill="#ffffff">{escape(b.title)}</text>',
    ]
    for i, field in enumerate(b.fields):
        y = b.y + 54 + i * 18
        name = field
        tag = ""
        if field.endswith(" PK"):
            name, tag = field[:-3], "PK"
        elif field.endswith(" FK"):
            name, tag = field[:-3], "FK"
        color = NAVY
        parts.append(
            f'<text x="{b.x + 14}" y="{y}" font-family="{FONT}" font-size="12.5" fill="{color}">{escape(name)}</text>'
        )
        if tag:
            tx = b.x + b.w - 34 if tag == "PK" else b.x + b.w - 34
            fill = "#fbf1dd" if tag == "PK" else "#e6f0fb"
            text_fill = GOLD if tag == "PK" else BLUE
            parts.append(
                f'<rect x="{tx}" y="{y - 12}" width="24" height="15" rx="4" fill="{fill}"/>'
                f'<text x="{tx + 12}" y="{y}" text-anchor="middle" font-family="{FONT}" font-size="10" font-weight="700" fill="{text_fill}">{tag}</text>'
            )
    return "\n".join(parts)


def render_edge(a, side_a, b, side_b, label="", off_a=0, off_b=0, bend=0):
    x1, y1 = a.anchor(side_a, off_a)
    x2, y2 = b.anchor(side_b, off_b)
    dx1 = {"left": -70, "right": 70}.get(side_a, 0)
    dy1 = {"top": -55, "bottom": 55}.get(side_a, 0)
    dx2 = {"left": -70, "right": 70}.get(side_b, 0)
    dy2 = {"top": -55, "bottom": 55}.get(side_b, 0)
    c1x, c1y = x1 + dx1, y1 + dy1
    c2x, c2y = x2 + dx2, y2 + dy2
    if bend:
        if side_a in ("top", "bottom"):
            c1x += bend
            c2x += bend
        else:
            c1y += bend
            c2y += bend
    # approximate midpoint of cubic curve
    mx = (x1 + 3 * c1x + 3 * c2x + x2) / 8
    my = (y1 + 3 * c1y + 3 * c2y + y2) / 8
    parts = [
        f'<path d="M{x1:.1f} {y1:.1f} C{c1x:.1f} {c1y:.1f} {c2x:.1f} {c2y:.1f} {x2:.1f} {y2:.1f}" fill="none" stroke="{LINE}" stroke-width="1.7"/>',
        f'<circle cx="{x2:.1f}" cy="{y2:.1f}" r="3" fill="{LINE}"/>',
    ]
    if label:
        w = 7 * len(label) + 13
        parts.append(
            f'<rect x="{mx - w / 2:.1f}" y="{my - 10:.1f}" width="{w:.1f}" height="18" rx="5" fill="{PAPER}" stroke="#d8d2c4" stroke-width="0.8"/>'
            f'<text x="{mx:.1f}" y="{my + 3:.1f}" text-anchor="middle" font-family="{FONT}" font-size="10.5" font-weight="600" fill="#465b72">{escape(label)}</text>'
        )
    return "\n".join(parts)


def document(title, subtitle, width, height, boxes, edges, extra=""):
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
        f'<rect width="{width}" height="{height}" fill="{PAPER}"/>',
        f'<text x="40" y="48" font-family="{FONT}" font-size="28" font-weight="800" fill="{NAVY}">{escape(title)}</text>',
        f'<text x="40" y="74" font-family="{FONT}" font-size="14" fill="#53677d">{escape(subtitle)}</text>',
        f'<rect x="40" y="90" width="{width - 80}" height="3" rx="1.5" fill="{NAVY}"/>',
    ]
    for e in edges:
        parts.append(render_edge(*e))
    for b in boxes:
        parts.append(render_box(b))
    parts.append(extra)
    parts.append("</svg>")
    return "\n".join(parts)


def core_svg():
    boxes = {}
    def add(key, title, fields, x, y, w=270):
        boxes[key] = box((key, title, fields), x, y, w)
        return boxes[key]

    add("user", "User", ["id PK", "username", "email", "is_active"], 40, 120)
    add("profile", "Profile", ["id PK", "user FK", "role", "mfa_enabled"], 40, 270)
    add("customer", "Customer", ["id PK", "name", "phone", "email", "credit_limit", "pay_first", "credit_blocked", "account_user FK"], 40, 420)
    add("tab", "Tab", ["id PK", "customer FK", "opened_at", "closed_at"], 40, 640)
    add("saleline", "SaleLine", ["id PK", "customer FK", "tab FK", "product FK", "invoice FK", "qty", "unit_price", "sold_at"], 40, 790)

    add("document", "Document", ["id PK", "doc_type", "number", "customer FK", "issued_on", "total", "void", "payment FK"], 400, 120)
    add("docline", "DocumentLine", ["id PK", "document FK", "product FK", "qty", "unit_price", "amount", "vat"], 400, 410)
    add("payment", "Payment", ["id PK", "customer FK", "amount", "method", "received_on", "void"], 400, 640)
    add("alloc", "PaymentAllocation", ["id PK", "payment FK", "invoice FK", "amount"], 400, 850)
    add("refund", "Refund", ["id PK", "payment FK", "amount", "on", "note"], 400, 1010)

    add("product", "Product", ["id PK", "name", "unit", "price", "cost_price", "vat_exempt", "reorder_level"], 760, 120)
    add("layer", "StockLayer", ["id PK", "product FK", "supplier FK", "quantity_received", "quantity_remaining", "unit_cost"], 760, 380)
    add("consumption", "LayerConsumption", ["id PK", "layer FK", "source_type", "source_id", "quantity", "unit_cost"], 760, 610)
    add("balance", "StockBalance", ["id PK", "product FK", "quantity_on_hand"], 760, 840)
    add("movement", "StockMovement", ["id PK", "product FK", "kind", "qty", "sale_line FK", "created_by FK"], 760, 1000)

    add("supplier", "Supplier", ["id PK", "name", "phone", "email", "kra_pin"], 1120, 120)
    add("purchase", "Purchase", ["id PK", "number", "supplier FK", "total", "vat_amount", "occurred_at"], 1120, 330)
    add("purchline", "PurchaseLine", ["id PK", "purchase FK", "product FK", "quantity", "unit_cost", "line_total"], 1120, 550)
    add("pricehist", "ProductPriceHistory", ["id PK", "product FK", "old_price", "new_price", "changed_by FK"], 1120, 770)
    add("stockevent", "StockEvent", ["id PK", "product FK", "kind", "quantity", "status", "requested_by FK", "decided_by FK"], 1120, 960)

    add("approval", "ApprovalRequest", ["id PK", "type", "source_type", "source_id", "requested_by FK", "status", "decided_by FK", "reason"], 1480, 120)
    add("settings", "BusinessSettings", ["id PK", "kra_pin", "vat_percent", "payment_terms_days", "order_auto_confirm_hours"], 1480, 380)
    add("accounts", "Account", ["id PK", "code", "name", "type", "active"], 1480, 590)
    add("entry", "JournalEntry", ["id PK", "number", "effective_date", "source_type", "source_id", "reversal_of FK", "created_by FK"], 1480, 780)
    add("journal", "JournalLine", ["id PK", "entry FK", "account FK", "debit", "credit"], 1480, 1050)

    add("settings2", "SystemSetting", ["id PK", "key", "value", "updated_by FK"], 1840, 120)
    add("role", "Role", ["id PK", "name", "label", "description"], 1840, 280)
    add("userrole", "UserRole", ["id PK", "user FK", "role FK", "assigned_by FK"], 1840, 440)
    add("period", "AccountingPeriod", ["id PK", "month", "status", "locked_at", "reopened_by FK"], 1840, 610)
    add("expense", "Expense", ["id PK", "category", "account FK", "amount", "method", "created_by FK"], 1840, 820)
    add("audit", "AuditLog", ["id PK", "user FK", "action", "entity", "entity_id", "reason", "at"], 1840, 1040)

    edges = [
        (boxes["profile"], "top", boxes["user"], "bottom", "user 1:1"),
        (boxes["customer"], "top", boxes["user"], "bottom", "account_user", 90, -60),
        (boxes["tab"], "top", boxes["customer"], "bottom", "1:*"),
        (boxes["saleline"], "top", boxes["tab"], "bottom", "1:*"),
        (boxes["saleline"], "right", boxes["product"], "left", "product FK", 0, 80),
        (boxes["saleline"], "right", boxes["document"], "left", "invoice FK", -30, 40),
        (boxes["document"], "bottom", boxes["docline"], "top", "1:*"),
        (boxes["docline"], "left", boxes["product"], "left", "product FK", 0, 55),
        (boxes["document"], "right", boxes["payment"], "top", "receipt/payment", 40, -70),
        (boxes["payment"], "bottom", boxes["alloc"], "top", "1:*"),
        (boxes["alloc"], "right", boxes["document"], "right", "invoice FK", 0, 80),
        (boxes["alloc"], "bottom", boxes["refund"], "top", "payment FK", 0, -20),
        (boxes["product"], "bottom", boxes["layer"], "top", "1:*"),
        (boxes["layer"], "bottom", boxes["consumption"], "top", "1:*"),
        (boxes["product"], "right", boxes["balance"], "top", "1:1", 20, -70),
        (boxes["product"], "right", boxes["movement"], "top", "1:*", 60, -180),
        (boxes["supplier"], "bottom", boxes["layer"], "right", "supplier FK", -20, -20),
        (boxes["supplier"], "bottom", boxes["purchase"], "top", "1:*", 0, 0),
        (boxes["purchase"], "bottom", boxes["purchline"], "top", "1:*"),
        (boxes["purchline"], "left", boxes["product"], "right", "product FK", 0, 60),
        (boxes["product"], "right", boxes["pricehist"], "left", "1:*", 40, 0),
        (boxes["product"], "right", boxes["stockevent"], "left", "1:*", 60, 10),
        (boxes["stockevent"], "top", boxes["approval"], "left", "source_type/id", 20, 30),
        (boxes["accounts"], "bottom", boxes["journal"], "left", "account FK", 0, 0),
        (boxes["entry"], "bottom", boxes["journal"], "top", "1:*", -20, 0),
        (boxes["userrole"], "top", boxes["role"], "bottom", "role FK"),
        (boxes["userrole"], "left", boxes["user"], "right", "user FK", 0, -100),
        (boxes["period"], "bottom", boxes["journal"], "right", "locks month", 0, 60),
    ]
    return document(
        "Esicom Suppliers — Core ERD: Users, Sales, Stock and Money",
        "Table boxes show key columns. PK = primary key. FK = foreign key. Connector labels show relationship meaning.",
        2260, 1320, list(boxes.values()), edges,
    )


def ops_svg():
    boxes = {}
    def add(key, title, fields, x, y, w=270):
        boxes[key] = box((key, title, fields), x, y, w)
        return boxes[key]

    add("order", "SalesOrder", ["id PK", "number", "customer FK", "status", "paid_now", "delivery_person FK", "delivered_at", "dispatched_at"], 40, 120)
    add("orderline", "OrderLine", ["id PK", "order FK", "product FK", "quantity", "unit_price", "discount", "tab FK"], 40, 420)
    add("backorder", "BackorderNeed", ["id PK", "order_line FK", "shortfall_quantity", "status"], 40, 660)
    add("cancel", "OrderCancellation", ["id PK", "order FK", "reason", "cancelled_at", "refund_status", "refund_method", "refunded_at"], 40, 850)

    add("returncase", "ReturnCase", ["id PK", "number", "invoice FK", "customer FK", "order FK", "status", "delivered_at"], 400, 120)
    add("returnline", "ReturnLine", ["id PK", "case FK", "product FK", "original_layer FK", "quantity", "status"], 400, 390)
    add("inspection", "ReturnInspection", ["id PK", "line FK", "inspector FK", "outcome", "cause", "inspected_at"], 400, 630)
    add("issue", "SupplierIssue", ["id PK", "supplier FK", "product FK", "inspection FK", "status", "note"], 400, 840)
    add("report", "ReportRun", ["id PK", "kind", "period", "file_path", "emailed_at", "corrected_of FK"], 400, 1060)

    add("brand", "BrandingJob", ["id PK", "number", "customer FK", "internal_status", "agreed_price", "deposit", "approved_design_version FK"], 760, 120)
    add("design", "DesignVersion", ["id PK", "job FK", "version_number", "status", "approved_by FK"], 760, 430)
    add("meeting", "JobMeeting", ["id PK", "job FK", "meeting_time", "visibility", "created_by FK"], 760, 650)
    add("jobfile", "JobFile", ["id PK", "job FK", "file", "visibility"], 760, 860)
    add("jobcost", "JobCost", ["id PK", "job FK", "kind", "amount", "created_by FK"], 760, 1040)

    add("jobrun", "JobRun", ["id PK", "name", "day", "at"], 1120, 120)
    add("reminder", "ReminderSent", ["id PK", "invoice FK", "kind", "skipped"], 1120, 290)
    add("alert", "Alert", ["id PK", "kind", "message", "customer FK", "resolved"], 1120, 460)
    add("requestkey", "RequestKey", ["id PK", "key", "user FK", "fingerprint", "response"], 1120, 650)

    edges = [
        (boxes["order"], "bottom", boxes["orderline"], "top", "1:*"),
        (boxes["orderline"], "bottom", boxes["backorder"], "top", "1:0..1"),
        (boxes["order"], "left", boxes["cancel"], "top", "1:0..1", -80, -20),
        (boxes["returncase"], "bottom", boxes["returnline"], "top", "1:*"),
        (boxes["returnline"], "bottom", boxes["inspection"], "top", "1:0..1"),
        (boxes["inspection"], "bottom", boxes["issue"], "top", "1:0..*"),
        (boxes["brand"], "bottom", boxes["design"], "top", "1:*"),
        (boxes["brand"], "left", boxes["meeting"], "right", "1:*", -30, 0),
        (boxes["brand"], "left", boxes["jobfile"], "right", "1:*", 40, 0),
        (boxes["brand"], "left", boxes["jobcost"], "right", "1:*", -40, 0),
    ]
    # self loop on ReportRun
    r = boxes["report"]
    x, y, w, h = r.x, r.y, r.w, r.h
    loop = (
        f'<path d="M{x + w - 40} {y} C{x + w - 10} {y - 55} {x + w + 60} {y - 35} {x + w + 55} {y + 35} C{x + w + 50} {y + 70} {x + w + 10} {y + 58} {x + w} {y + 42}" '
        f'fill="none" stroke="{LINE}" stroke-width="1.7"/>'
        f'<text x="{x + 16}" y="{y + h + 18}" font-family="{FONT}" font-size="11" font-weight="600" fill="#465b72">corrected_of self-link</text>'
    )
    svg = document(
        "Esicom Suppliers — Operations ERD: Orders, Returns, Branding, Approvals and Reports",
        "These tables connect to Customer, Product, Document, StockLayer, JournalEntry and User in the Core ERD.",
        1680, 1300, list(boxes.values()), edges, loop,
    )
    return svg


def flow_box(x, y, w, h, title, sub="", kind="step"):
    fills = {"start": "#e8f2ea", "end": "#e8f2ea", "decision": "#fbf1dd", "step": "#ffffff"}
    strokes = {"start": "#5a8f68", "end": "#5a8f68", "decision": GOLD, "step": "#b9c4cf"}
    text = (
        f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="10" fill="{fills[kind]}" stroke="{strokes[kind]}" stroke-width="1.6"/>'
        f'<text x="{x + w / 2}" y="{y + (h / 2 - 2 if sub else h / 2 + 4)}" text-anchor="middle" font-family="{FONT}" font-size="13" font-weight="700" fill="{NAVY}">{escape(title)}</text>'
    )
    if sub:
        text += f'<text x="{x + w / 2}" y="{y + h / 2 + 16}" text-anchor="middle" font-family="{FONT}" font-size="10.5" fill="#53677d">{escape(sub)}</text>'
    return text


def arrow(x1, y1, x2, y2, label=""):
    out = [
        f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="{LINE}" stroke-width="2" marker-end="url(#arrow)"/>'
    ]
    if label:
        out.append(
            f'<text x="{(x1 + x2) / 2}" y="{(y1 + y2) / 2 - 7}" text-anchor="middle" font-family="{FONT}" font-size="10.5" font-weight="600" fill="#465b72">{escape(label)}</text>'
        )
    return "\n".join(out)


def flows_svg():
    parts = []
    parts.append(
        '<defs><marker id="arrow" markerWidth="10" markerHeight="10" refX="8" refY="3" orient="auto" markerUnits="strokeWidth">'
        '<path d="M0,0 L0,6 L9,3 z" fill="#7f8fa3"/></marker></defs>'
    )
    lanes = [
        ("1. Counter sale and payment", 120, [
            ("Customer or walk-in", "choose items"), ("Invoice + lines", "price and VAT snapshot"), ("Stock out / FIFO", "layers consumed"),
            ("Journal", "cash or receivable / sales / VAT"), ("Payment + receipt", "optional email PDF"), ("Audit log", "who did what"),
        ]),
        ("2. Portal order and delivery", 330, [
            ("Portal order", "SalesOrder"), ("Deposit 2100", "paid now = liability"), ("Stock reserved", "FIFO or backorder"),
            ("Dispatch + deliver", "delivery confirmed"), ("Sale + COGS", "posted once, deposit cleared"), ("Stock out", "layers consumed"),
        ]),
        ("3. Cancellation and refund (24-hour deadline)", 540, [
            ("Paid order cancelled", "before delivery"), ("OrderCancellation", "refund status pending"), ("Refund due", "cancelled_at + 24h"),
            ("Owner reminder", "once per day until paid"), ("Owner records refund", "Dr 2100 / Cr cash or bank"), ("Refund paid", "reminders stop"),
        ]),
        ("4. Returns, inspection and supplier issue", 750, [
            ("ReturnCase", "within 3 days"), ("Inspect line", "staff posts immediately"), ("Passed", "back to original FIFO layer"),
            ("Faulty", "Dr 5100 / Cr 1200 write-off"), ("SupplierIssue", "linked to supplier"), ("Credit note / refund", "when invoice was paid"),
        ]),
        ("5. Branding job, WIP and delivery", 960, [
            ("BrandingJob + deposit", "deposit liability 2100"), ("Design versions", "sequential and immutable"), ("Approval", "locks price"),
            ("Start production", "plain stock FIFO to WIP"), ("Printer charge", "cost to WIP 1250"), ("Deliver", "revenue 4000, COGS 5000"),
        ]),
        ("6. Reports, emails and scheduled jobs", 1170, [
            ("Ledger transactions", "documents and journals"), ("ReportRun", "daily / weekly / monthly"), ("CSV archive", "download + emailed"),
            ("Scheduled jobs", "Nairobi times"), ("Weekly/monthly email", "owner + CSV attached"), ("Refund reminders", "owner once per day"),
        ]),
    ]
    for lane_title, y, steps in lanes:
        parts.append(
            f'<text x="40" y="{y - 28}" font-family="{FONT}" font-size="17" font-weight="800" fill="{NAVY}">{escape(lane_title)}</text>'
        )
        parts.append(f'<rect x="40" y="{y - 16}" width="2200" height="168" rx="14" fill="#ffffff" stroke="#e1dccf"/>')
        x = 60
        w = 300
        h = 58
        for i, (title, sub) in enumerate(steps):
            parts.append(flow_box(x, y + 15, w, h, title, sub, "start" if i == 0 else "step"))
            if i < len(steps) - 1:
                parts.append(arrow(x + w + 4, y + 15 + h / 2, x + w + 54, y + 15 + h / 2))
            x += w + 58
    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="2280" height="1400" viewBox="0 0 2280 1400">'
        f'<rect width="2280" height="1400" fill="{PAPER}"/>'
        f'<text x="40" y="48" font-family="{FONT}" font-size="28" font-weight="800" fill="{NAVY}">Esicom Suppliers — How It All Moves</text>'
        f'<text x="40" y="74" font-family="{FONT}" font-size="14" fill="#53677d">Six process lanes: counter sales, portal orders, refunds, returns, branding, and scheduled reports.</text>'
        f'<rect x="40" y="90" width="2200" height="3" rx="1.5" fill="{NAVY}"/>'
        + "\n".join(parts) + "</svg>"
    )
    return svg


def table_directory_html():
    rows = [
        ("Users and access", "Profile, LoginAttempt, PasswordResetCode, TwoStepCode, Role, Permission, UserRole, SystemSetting", "Role per user, login safety, reset codes, database-backed permissions and owner settings."),
        ("Customers and tabs", "Customer, Tab, SaleLine", "Profiles, pay-first and credit limits, one open tab, waiting sale lines and price snapshots."),
        ("Products and stock", "Product, ProductPriceHistory, Supplier, Purchase, PurchaseLine, StockLayer, StockBalance, LayerConsumption, StockMovement, StockEvent, ApprovalRequest", "Price history, purchases, FIFO layers, stock balance, consumption, movements, stock events and approvals."),
        ("Sales, documents and money", "Document, DocumentLine, Payment, PaymentAllocation, Refund, Sequence, BusinessSettings, RequestKey", "Invoices, receipts, quotations, credit notes, payments, refunds, numbering and idempotency."),
        ("Orders and delivery", "SalesOrder, OrderLine, BackorderNeed, OrderCancellation", "Portal orders, deposits, backorders, delivery status, cancellation and refund deadline."),
        ("Returns", "ReturnCase, ReturnLine, ReturnInspection, SupplierIssue", "3-day return window, inspection, restock to original layer or write-off, supplier issue."),
        ("Branding", "BrandingJob, DesignVersion, JobMeeting, JobFile, JobCost", "Design versions, approval, price lock, meetings, files, WIP costs and delivery."),
        ("Accounting", "Account, AccountingPeriod, JournalEntry, JournalLine, Expense", "Chart of accounts, period lock, balanced journals, reversals and expenses."),
        ("Reports and jobs", "ReportRun, JobRun, ReminderSent, Alert", "Daily/weekly/monthly report archive, job markers, reminder dedupe and owner alerts."),
        ("Audit", "AuditLog", "Permanent record of who did what, before/after values and reasons."),
        ("Public website", "QuoteRequest, FileSubmission, PageContent, PageSection, SitePhoto, VisualEdit", "Public quotes, private uploads and editable website content."),
    ]
    trs = "".join(
        f"<tr><td><b>{escape(a)}</b></td><td>{escape(b)}</td><td>{escape(c)}</td></tr>" for a, b, c in rows
    )
    return f"""
<section class="tables">
  <h2>Table directory</h2>
  <table>
    <thead><tr><th>Group</th><th>Tables</th><th>What they hold</th></tr></thead>
    <tbody>{trs}</tbody>
  </table>
</section>
"""


def main():
    core = core_svg()
    ops = ops_svg()
    flows = flows_svg()
    (OUT / "erd-core.svg").write_text(core, encoding="utf-8")
    (OUT / "erd-operations.svg").write_text(ops, encoding="utf-8")
    (OUT / "erd-flows.svg").write_text(flows, encoding="utf-8")
    html = f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>Esicom Suppliers — Visual ERD and Process Flows</title>
<style>
  body {{ margin: 0; padding: 24px; background: #f7f5ef; color: #18324f; font-family: {FONT}; }}
  h1 {{ margin: 0 0 8px; font-size: 30px; }}
  p.lead {{ margin: 0 0 24px; color: #53677d; max-width: 1000px; }}
  .panel {{ background: white; border: 1px solid #e1dccf; border-radius: 14px; padding: 12px; margin-bottom: 24px; overflow-x: auto; }}
  .panel img {{ display: block; max-width: 100%; height: auto; }}
  .tables {{ background: white; border: 1px solid #e1dccf; border-radius: 14px; padding: 20px; }}
  .tables h2 {{ margin-top: 0; }}
  table {{ width: 100%; border-collapse: collapse; font-size: 14px; }}
  th, td {{ border: 1px solid #d8d2c4; padding: 10px 12px; text-align: left; vertical-align: top; }}
  th {{ background: #18324f; color: white; }}
</style>
</head>
<body>
<h1>Esicom Suppliers — Visual ERD and Process Flows</h1>
<p class="lead">Generated from the current Django models after the final completion pass. The first two drawings show table boxes and relationships. The third shows how documents, stock, money, refunds, branding and scheduled jobs move through the system.</p>
<section class="panel">{core}</section>
<section class="panel">{ops}</section>
<section class="panel">{flows}</section>
{table_directory_html()}
</body>
</html>
"""
    (OUT / "erd-visual.html").write_text(html, encoding="utf-8")
    print("Wrote erd-core.svg, erd-operations.svg, erd-flows.svg and erd-visual.html")


if __name__ == "__main__":
    main()
