# Esicom Suppliers — Entity Relationship Diagram

Generated for the Blueprint Version 3 final audit. Money is whole KES integers; quantities are whole numbers (G-11).
`ProtectedModel` tables reject edits/deletes after posting and are corrected with reversals or voids.

## Existing tables (`backend/ledger/models.py`)

```mermaid
erDiagram
    User ||--|| Profile : "has role"
    User ||--o{ AuditLog : "creates"
    User ||--o{ StockMovement : "records"
    User ||--o{ SaleLine : "records"
    User ||--o{ Document : "issues"
    User ||--o{ Payment : "records"
    User ||--o{ Refund : "records"

    Customer ||--o{ SaleLine : "buys"
    Customer ||--o| Tab : "has one open tab"
    Customer ||--o{ Document : "receives"
    Customer ||--o{ Payment : "pays"
    Customer ||--o| User : "portal account (account_user)"
    Tab ||--o{ SaleLine : "holds"
    SaleLine }o--|| Product : "sells"
    SaleLine }o--o| Document : "billed on"
    Document ||--|{ DocumentLine : "lines"
    Document ||--o{ Document : "credit notes (related)"
    Document ||--o| Payment : "receipt for"
    DocumentLine }o--o| Product : "product"
    Payment ||--o{ PaymentAllocation : "allocates"
    Payment ||--o{ Refund : "refunded by"
    PaymentAllocation }o--|| Document : "pays invoice"
    Product ||--o{ StockMovement : "moves"
    Sequence ||--o{ Document : "numbers"
    JobRun ||--o{ ReminderSent : "daily run"
    Alert }o--o| Customer : "about"
    RequestKey }o--|| User : "idempotency"
```

| Table | Purpose |
| --- | --- |
| `Profile` | Role per user (`owner`, `admin`, `staff`, `delivery`), two-step flag, session version. |
| `LoginAttempt`, `PasswordResetCode`, `TwoStepCode` | Auth throttling and one-use codes (Step 08). |
| `BusinessSettings` | Single row (pk=1): KRA PIN, M-Pesa/bank details, VAT %, terms, auto-confirm hours. |
| `Customer` | Customer, credit limit, terms, credit block, portal account link. |
| `Product` | Name, unit, price, cost price (owner only), VAT exempt, reorder level, pack size. |
| `StockMovement` | Immutable signed stock movements (`opening`, `receive`, `return`, `sale`, `take_out`, `void`). |
| `Tab`, `SaleLine` | One open tab per tab-billing customer; sale lines wait on a tab or bill to an invoice. |
| `Document`, `DocumentLine` | Invoice (`INV`), receipt (`RCP`), quotation (`QTN`), credit note (`CN`). |
| `Payment`, `PaymentAllocation`, `Refund` | Manual payments, allocation to invoices, refunds of customer credit. |
| `Sequence` | Per type/year gap-free document numbers (`ESI-INV-2026-0001`). |
| `AuditLog` | Immutable append-only audit trail with before/after values and reason. |
| `ReminderSent`, `JobRun` | Reminder dedupe and daily job marker. |
| `RequestKey` | Idempotency-key store for API requests. |
| `Alert` | In-app alerts (backorder, credit limit, low stock, etc.). |

## Blueprint tables (`backend/ledger/blueprint_models.py`)

```mermaid
erDiagram
    Role ||--o{ UserRole : "assigned"
    User ||--o{ UserRole : "has"
    Permission }o--o{ Role : "role_permissions setting"
    User ||--o{ ApprovalRequest : "requests"
    Product ||--o{ ProductPriceHistory : "price changes"
    Supplier ||--o{ Purchase : "supplied"
    Supplier ||--o{ SupplierIssue : "issues"
    Purchase ||--|{ PurchaseLine : "lines"
    PurchaseLine }o--|| Product : "buys"
    PurchaseLine }o--|| Purchase : "belongs to"
    Product ||--o{ StockLayer : "FIFO layers"
    Product ||--|| StockBalance : "on hand"
    StockLayer ||--o{ LayerConsumption : "consumed by"
    Product ||--o{ StockEvent : "stock events"
    ApprovalRequest }o--o| StockEvent : "source"
    Product ||--o{ ReturnLine : "returned"
    ReturnCase ||--|{ ReturnLine : "lines"
    ReturnCase }o--|| Document : "invoice"
    ReturnCase }o--|| Customer : "customer"
    ReturnCase }o--o| SalesOrder : "order"
    ReturnLine ||--o| ReturnInspection : "inspected by"
    ReturnLine }o--o| StockLayer : "original layer"
    ReturnInspection ||--o{ SupplierIssue : "raises"
    User ||--o{ ReturnInspection : "inspector"
    Account ||--o{ JournalLine : "posts"
    JournalEntry ||--|{ JournalLine : "lines"
    JournalEntry ||--o| JournalEntry : "reversal_of"
    Account ||--o{ Expense : "expense account"
    Expense }o--|| User : "created_by"
    Customer ||--o{ SalesOrder : "orders"
    SalesOrder ||--|{ OrderLine : "lines"
    OrderLine ||--o| BackorderNeed : "shortfall"
    OrderLine }o--o| Product : "product"
    SalesOrder ||--o| OrderCancellation : "cancelled by"
    Customer ||--o{ BrandingJob : "branding"
    BrandingJob ||--o{ DesignVersion : "versions"
    BrandingJob ||--o{ JobMeeting : "meetings"
    BrandingJob ||--o{ JobFile : "files"
    BrandingJob ||--o{ JobCost : "WIP costs"
    BrandingJob }o--o| DesignVersion : "approved version"
    ReportRun ||--o| ReportRun : "corrected_of"
    DarajaTransaction ||--o| PaymentReviewQueue : "review (future scope)"
    DarajaTransaction }o--o| Payment : "matched"
```

| Group | Models | Notes |
| --- | --- | --- |
| Access | `Role`, `Permission`, `UserRole`, `SystemSetting` | Database-backed RBAC; default matrix in `permissions.py`; owner-only setting key `role_permissions`. |
| Approvals | `ApprovalRequest` | Staff stock events wait here for owner approval. |
| Pricing | `ProductPriceHistory` | Every selling-price change with actor and time. |
| Purchasing / FIFO | `Supplier`, `Purchase`, `PurchaseLine`, `StockLayer`, `StockBalance`, `LayerConsumption` | FIFO layers per receipt; consumption rows link source type/id and unit cost. |
| Stock events | `StockEvent` | Internal use, damaged, missing, count difference; posted only on approval for staff. |
| Returns | `ReturnCase`, `ReturnLine`, `ReturnInspection`, `SupplierIssue` | Three-day window, inspection, passed stock back to original layer, faulty write-off. |
| Accounting | `Account`, `JournalEntry`, `JournalLine`, `AccountingPeriod` | 23 Appendix A accounts; balanced journals through `journal.post_journal`; monthly lock/reopen. |
| Expenses | `Expense` | Owner/admin only; posts debit expense / credit cash, M-Pesa or bank. |
| Orders / delivery | `SalesOrder`, `OrderLine`, `BackorderNeed`, `OrderCancellation` | Deposit liability before delivery; sale and COGS post on delivery; cancellation refund workflow. |
| Branding | `BrandingJob`, `DesignVersion`, `JobMeeting`, `JobFile`, `JobCost` | Immutable design versions, price lock on approval, WIP cost and COGS on delivery. |
| Reports | `ReportRun` | Daily/weekly/monthly archive record; monthly generation locks the month. |
| Future scope | `DarajaTransaction`, `PaymentReviewQueue` | Disabled in Release 1 (G-01); M-Pesa is recorded manually. |

## Quotations and public site (`backend/quotes/models.py`)

`QuoteRequest` (public quote/contact form, status workflow) and `FileSubmission` (private customer attachments) link to the dashboard leads views. `PageContent`, `PageSection`, `SitePhoto`, `VisualEdit` hold the editable public site content.
