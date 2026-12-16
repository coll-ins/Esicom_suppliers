# Esicom Suppliers — Entity Relationship Diagram and Process Flows

Generated for the Blueprint Version 3 final audit. Money is whole KES integers; quantities are whole numbers (G-11).
`ProtectedModel` tables reject edits and deletes after posting and are corrected with reversals or voids.
Polymorphic links use `source_type` and `source_id` strings where shown below.

## 1. Existing ledger tables (`backend/ledger/models.py`)

```mermaid
erDiagram
    User ||--|| Profile : "has role"
    User ||--o{ AuditLog : "creates"
    User ||--o{ StockMovement : "records"
    User ||--o{ SaleLine : "records"
    User ||--o{ Document : "issues"
    User ||--o{ Payment : "records"
    User ||--o{ Refund : "records"
    User ||--o{ LoginAttempt : "login attempts"
    User ||--o{ PasswordResetCode : "reset codes"
    User ||--o{ TwoStepCode : "two-step codes"
    User ||--o{ RequestKey : "idempotency keys"

    Customer ||--o{ SaleLine : "buys"
    Customer ||--o| Tab : "open tab"
    Customer ||--o{ Document : "receives"
    Customer ||--o{ Payment : "pays"
    Customer ||--o| User : "portal account"
    Customer ||--o{ Alert : "may raise"
    Customer ||--o{ ReminderSent : "invoice reminders"

    Tab ||--o{ SaleLine : "holds"
    SaleLine }o--|| Product : "sells"
    SaleLine }o--o| Document : "billed on"

    Document ||--|{ DocumentLine : "lines"
    Document ||--o{ Document : "credit notes (related)"
    Document ||--o| Payment : "receipt for"
    Document ||--o{ ReminderSent : "reminders"
    DocumentLine }o--o| Product : "product"

    Payment ||--o{ PaymentAllocation : "allocates"
    Payment ||--o{ Refund : "refunded by"
    PaymentAllocation }o--|| Document : "pays invoice"
    Product ||--o{ StockMovement : "moves"
    Product ||--o{ DocumentLine : "sold on"
    Product ||--o{ SaleLine : "sold on"
    Sequence ||--o{ Document : "numbers (conceptual)"
```

| Table | Purpose |
| --- | --- |
| `Profile` | Role per user (`owner`, `admin`, `staff`, `delivery`, `customer`, `walk_in`), two-step flag, session version. |
| `LoginAttempt`, `PasswordResetCode`, `TwoStepCode` | Login throttling and one-use codes (Step 08). |
| `BusinessSettings` | Single row (pk=1): KRA PIN, M-Pesa/bank details, VAT %, terms, auto-confirm hours. |
| `Customer` | Customer, credit limit, terms, credit block, portal account link. |
| `Product` | Name, unit, price, cost price, VAT exempt, reorder level, pack size. |
| `StockMovement` | Immutable signed stock movements (`opening`, `receive`, `return`, `sale`, `take_out`, `void`). |
| `Tab`, `SaleLine` | One open tab per tab-billing customer; sale lines wait on a tab or bill to an invoice. |
| `Document`, `DocumentLine` | Invoice (`INV`), receipt (`RCP`), quotation (`QTN`), credit note (`CN`). |
| `Payment`, `PaymentAllocation`, `Refund` | Manual payments, allocation to invoices, refunds of customer credit. |
| `Sequence` | Per type/year gap-free document numbers (`ESI-INV-2026-0001`). |
| `AuditLog` | Append-only audit trail with before/after values and reason. |
| `ReminderSent` | Dedupe row for each invoice reminder kind. |
| `JobRun` | Marker for daily jobs and per-day refund reminder dedupe. |
| `RequestKey` | Idempotency-key store for API requests. |
| `Alert` | In-app alerts (backorder, credit limit, low stock, etc.). |

## 2. Blueprint tables (`backend/ledger/blueprint_models.py`)

```mermaid
erDiagram
    User ||--o{ UserRole : "has"
    Role ||--o{ UserRole : "assigned"
    Permission }o--o{ Role : "role_permissions setting"
    User ||--o{ ApprovalRequest : "requests"
    User ||--o{ ApprovalRequest : "decides"
    Product ||--o{ ProductPriceHistory : "price changes"
    User ||--o{ ProductPriceHistory : "changes"

    Supplier ||--o{ Purchase : "supplied"
    Supplier ||--o{ SupplierIssue : "issues"
    Purchase ||--|{ PurchaseLine : "lines"
    PurchaseLine }o--|| Product : "buys"
    PurchaseLine }o--|| Purchase : "belongs to"
    Product ||--o{ StockLayer : "FIFO layers"
    Product ||--|| StockBalance : "on hand"
    StockLayer ||--o{ LayerConsumption : "consumed by"
    Product ||--o{ StockEvent : "stock events"
    User ||--o{ StockEvent : "requests"
    User ||--o{ StockEvent : "decides"
    ApprovalRequest }o--o| StockEvent : "source_type/source_id"

    ReturnCase ||--|{ ReturnLine : "lines"
    ReturnCase }o--|| Document : "invoice"
    ReturnCase }o--|| Customer : "customer"
    ReturnCase }o--o| SalesOrder : "order"
    Product ||--o{ ReturnLine : "returned"
    ReturnLine ||--o| ReturnInspection : "inspected by"
    ReturnLine }o--o| StockLayer : "original layer"
    User ||--o{ ReturnInspection : "inspector"
    ReturnInspection ||--o{ SupplierIssue : "raises"
    Product ||--o{ SupplierIssue : "about"

    Account ||--o{ JournalLine : "posts"
    JournalEntry ||--|{ JournalLine : "lines"
    JournalEntry ||--o| JournalEntry : "reversal_of"
    Account ||--o{ Expense : "expense account"
    User ||--o{ Expense : "created_by"
    User ||--o{ JournalEntry : "posts"

    Customer ||--o{ SalesOrder : "orders"
    User ||--o{ SalesOrder : "handles"
    SalesOrder ||--|{ OrderLine : "lines"
    OrderLine }o--o| Product : "product"
    OrderLine ||--o| BackorderNeed : "shortfall"
    SalesOrder ||--o| OrderCancellation : "cancelled by"
    User ||--o{ OrderCancellation : "cancels"

    Customer ||--o{ BrandingJob : "branding"
    User ||--o{ BrandingJob : "handles"
    BrandingJob ||--o{ DesignVersion : "versions"
    BrandingJob ||--o{ JobMeeting : "meetings"
    BrandingJob ||--o{ JobFile : "files"
    BrandingJob ||--o{ JobCost : "WIP costs"
    BrandingJob }o--o| DesignVersion : "approved version"
    User ||--o{ JobMeeting : "records"
    User ||--o{ JobCost : "records"

    ReportRun ||--o| ReportRun : "corrected_of"
    User ||--o{ ReportRun : "generates"
    DarajaTransaction ||--o| PaymentReviewQueue : "review (future scope)"
    DarajaTransaction }o--o| Payment : "matched"
```

| Group | Models | Notes |
| --- | --- | --- |
| Access | `Role`, `Permission`, `UserRole`, `SystemSetting` | Database-backed RBAC; default matrix in `permissions.py`; owner-only setting key `role_permissions`. |
| Approvals | `ApprovalRequest` | Staff stock events wait here for owner approval. |
| Pricing | `ProductPriceHistory` | Every selling-price change with actor and time. |
| Purchasing / FIFO | `Supplier`, `Purchase`, `PurchaseLine`, `StockLayer`, `StockBalance`, `LayerConsumption` | FIFO layers per receipt; consumption rows link source type/id and unit cost. |
| Stock events | `StockEvent` | Internal use (business), internal use (personal), damaged, missing, count difference. Owner/admin post at once; staff waits for owner approval. |
| Returns | `ReturnCase`, `ReturnLine`, `ReturnInspection`, `SupplierIssue` | Three-day window, inspection, passed stock back to original layer, faulty write-off. |
| Accounting | `Account`, `JournalEntry`, `JournalLine`, `AccountingPeriod` | Chart of accounts; balanced journals through `journal.post_journal`; monthly lock/reopen. |
| Expenses | `Expense` | Owner/admin only; posts debit expense / credit cash, M-Pesa or bank. |
| Orders / delivery | `SalesOrder`, `OrderLine`, `BackorderNeed`, `OrderCancellation` | Deposit liability before delivery; sale and COGS post on delivery; cancellation refund workflow and 24-hour deadline. |
| Branding | `BrandingJob`, `DesignVersion`, `JobMeeting`, `JobFile`, `JobCost` | Immutable design versions, price lock on approval, WIP cost, plain-stock FIFO to WIP, COGS on delivery. |
| Reports | `ReportRun` | Immutable daily/weekly/monthly archive record with email timestamp; monthly generation locks the month. |
| Future scope | `DarajaTransaction`, `PaymentReviewQueue` | Disabled in Release 1 (G-01); M-Pesa is recorded manually. |

## 3. Public website tables (`backend/quotes/models.py`)

`QuoteRequest` (public quote/contact form with status workflow) and `FileSubmission` (private customer
attachments) link to the dashboard leads and uploads views. `PageContent`, `PageSection`, `SitePhoto`
and `VisualEdit` hold the editable public site content. The public content tables do not expose any
ledger or customer data.

## 4. How it all moves — process flows

### 4.1 Counter sale, tab and payment

```mermaid
flowchart LR
    A["Customer / walk-in"] --> B["Sale form (POS or tab)"]
    B --> C["Check price snapshot, VAT flag and stock"]
    C --> D["Document + DocumentLine (INV)"]
    D --> E["StockMovement out / FIFO LayerConsumption"]
    D --> F["JournalEntry: Dr cash or receivable, Cr sales, Cr VAT"]
    D --> G["Payment + PaymentAllocation"]
    G --> H["Receipt document (optional)"]
    H --> I["Email PDF to customer"]
    D --> J["AuditLog"]
```

### 4.2 Portal order, deposit, delivery, cancel and refund

```mermaid
flowchart TD
    A["Customer portal order"] --> B["SalesOrder + OrderLine"]
    B --> C{"Stock enough?"}
    C -- "No" --> D["BackorderNeed + buy-list alert"]
    C -- "Yes" --> E["Reserve FIFO layers"]
    B --> F["Paid now -> Deposit liability (Dr cash/M-Pesa/bank, Cr 2100)"]
    B --> G{"Cancel before delivery?"}
    G -- "Yes" --> H["OrderCancellation"]
    H --> I{"Deposit paid?"}
    I -- "No" --> J["No journal; close order"]
    I -- "Yes" --> K["Refund pending + 24h due_by + owner reminder"]
    K --> L["Owner records refund -> Dr 2100, Cr cash/M-Pesa/bank + audit"]
    G -- "No" --> M["Delivery assigned / dispatched / delivered"]
    M --> N["Sale + COGS journal once; deposit cleared"]
    N --> O["StockMovement out / FIFO LayerConsumption"]
```

### 4.3 Return, inspection, supplier issue and write-off

```mermaid
flowchart LR
    A["Invoice delivered within 3 days"] --> B["ReturnCase + ReturnLine (in_inspection)"]
    B --> C["Staff inspection"]
    C -- "Passed" --> D["Restock original StockLayer; ReturnLine restocked"]
    C -- "Faulty" --> E["Journal: Dr 5100 write-off, Cr 1200 inventory"]
    E --> F["SupplierIssue linked to supplier and inspection"]
    B --> G["Credit note / refund when invoice was paid"]
```

### 4.4 Purchasing, FIFO and stock events

```mermaid
flowchart LR
    A["Supplier"] --> B["Purchase + PurchaseLine"]
    B --> C["StockLayer (quantity, unit cost, supplier)"]
    C --> D["StockBalance + StockMovement receive"]
    B --> E["Journal: Dr inventory, Dr input VAT, Cr cash/M-Pesa/bank"]
    D --> F["Sale / Return / Branding WIP / StockEvent consume FIFO"]
    G["Staff stock event"] --> H["ApprovalRequest pending"]
    H --> I{"Owner approves?"}
    I -- "Yes" --> J["StockEvent posted + StockMovement + journal"]
    I -- "No" --> K["StockEvent rejected; stock unchanged"]
    L["Owner/admin stock event"] --> J
```

### 4.5 Branding job, WIP and delivery

```mermaid
flowchart TD
    A["BrandingJob + deposit"] --> B["DesignVersion versions"]
    B --> C{"Owner approves a version?"}
    C -- "Yes" --> D["Price locked; deposit in 2100"]
    D --> E["Start production with optional plain items"]
    E --> F["Plain stock FIFO -> JobCost + WIP 1250"]
    E --> G["Printer charge -> JobCost + WIP 1250"]
    F --> H["Deliver branding job"]
    G --> H
    H --> I["Journal: revenue 4000, clear deposit 2100, COGS 5000 from WIP 1250"]
    D --> J{"Cancel job?"}
    J -- "Yes" --> K["Owner decision: keep agreed amount, write off WIP"]
```

### 4.6 Reports, KRA exports, emails and scheduled jobs

```mermaid
flowchart LR
    A["Ledger transactions"] --> B["Report summaries"]
    B --> C["Daily / weekly / monthly ReportRun + CSV archive"]
    C --> D["Monthly report locks AccountingPeriod"]
    C --> E["Weekly/monthly email to owner with CSV attachment"]
    C --> F["Archive download link (owner/staff with report.view)"]
    B --> G["KRA sales, VAT and purchases CSV/XLSX"]
    H["Daily jobs (first API request + 10-minute ping)"] --> I["Due-date reminders (once per day)"]
    H --> J["Scheduled reports in Africa/Nairobi"]
    H --> K["Refund-due reminders (once per pending cancellation per day)"]
    J --> E
    E --> L["On failure: owner alert email, emailed_at unchanged"]
```

### 4.7 Approval and access path

```mermaid
flowchart LR
    A["Login / session"] --> B["Django session + CSRF"]
    B --> C["ledger_view permission check"]
    C --> D{"Role matrix / permissions"}
    D -- "Allowed" --> E["Service transaction + AuditLog"]
    D -- "Denied" --> F["403 plain message; no state change"]
    E --> G["Journal + stock + document atomic commit"]
    E --> H["ProtectedModel blocks edits/deletes; use reversal or void"]
```

## 5. ERD change record

- Added `due_by` (computed, not stored) to the owner dashboard refund-due payload.
- Added report archive download route and report email scheduling; no new tables or migrations.
- Added owner UI actions for refunds and pending approvals, stock-event type selection, and plain-item
  consumption when starting branding production.
