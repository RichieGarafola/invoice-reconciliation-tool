# Architecture — Invoice Reconciliation Tool

## Domain Context

**Domain:** Federal contractor accounts receivable management
**Target user:** Contracts Administrator, Accounts Receivable Analyst, or Finance Staff at a U.S. federal contractor billing government agency clients
**Regulatory context:** Prompt Payment Act (FAR 52.232-25) — U.S. Government agencies must pay contractor invoices within 30 days of receipt; late payments accrue interest at the Treasury rate; contractors must track aging against this window to initiate timely collection action
**Sample data represents:** Professional services invoices to federal government agency clients (DHS IT Modernization, NASA Systems Integration, HHS Interoperability, Treasury FMS, DoD Cyber Division) — invoice-level billing tracked at the `invoice_id` grain

**This tool does NOT:**
- Connect to any government payment system, financial ERP, or agency accounting platform
- Perform accrual accounting, revenue recognition, or deferred revenue calculations
- Replace a certified accounts receivable or enterprise resource planning (ERP) system
- Support CLIN-level (contract line item number) reconciliation — tracks at the invoice level only
- Calculate Prompt Payment Act interest penalty amounts
- Submit or retrieve data from IPPS, Wide Area WorkFlow (WAWF), or any government invoicing portal

---

## System Diagram

```
┌──────────────────────────────┐
│  data/sample_invoices.csv    │
│  OR uploaded invoices CSV    │
└───────────────┬──────────────┘
                │
                ▼
         load_invoices()           ── required-column validation via _validate()
                │                  ── date parsing: issue_date, due_date
                │                  ── sort by issue_date ascending
                │
┌──────────────────────────────┐
│  data/sample_payments.csv    │
│  OR uploaded payments CSV    │
└───────────────┬──────────────┘
                │
                ▼
         load_payments()           ── required-column validation via _validate()
                │                  ── date parsing: payment_date
                │                  ── sort by payment_date ascending
                │
                ▼
           reconcile()             ── groupby invoice_id → total_paid, payment_count, last_payment_date
                │                  ── left-join to invoice register (preserves unpaid invoices)
                │                  ── _classify_row() → status (PAID / PARTIAL / UNPAID / OVERPAID)
                │                  ── _days_outstanding(row, as_of) → int (clamped to 0)
                │                  ── _aging_bucket(row, as_of) → bucket label
                │
                ▼
            recon_df               ── enriched DataFrame: input columns + 7 computed columns
                │
        ┌───────┴────────┐
        │                │
 filter_by_status()  filter_by_client()     ── sidebar multiselect filters
        │                │
        └───────┬────────┘
                │
                ▼
           filtered_df
                │
   ┌────────────┼──────────────────────────────┐
   │            │            │            │     │
   ▼            ▼            ▼            ▼     ▼
 Tab 1        Tab 2        Tab 3        Tab 4  Tab 5
 Reconcil.  Discrepancy   Aging       Client  Charts
 Table        Report      Report      Summary
   │            │            │            │
   ▼            ▼            ▼            ▼
 reconcil.  discrepancy  aging_      client_
  .csv        .csv       summary()   summary.csv
```

---

## Module Reference

| Module | Functions | Responsibility |
|---|---|---|
| `src/data_loader.py` | `load_invoices()`, `load_payments()` | CSV ingestion, required-column validation via `_validate()`, date parsing, sort by date |
| `src/reconciler.py` | `reconcile()`, `_classify_row()`, `_days_outstanding()`, `_aging_bucket()`, `filter_by_status()`, `filter_by_client()` | Payment aggregation via groupby, invoice-payment left-join, status classification, aging computation, interactive filtering |
| `src/reporter.py` | `portfolio_summary()`, `status_summary()`, `client_summary()`, `aging_summary()`, `discrepancy_report()` | Summary report generation from the reconciled DataFrame |
| `app/main.py` | (Streamlit entry point) | Data loading, caching via `@st.cache_data`, sidebar controls, tab layout, chart rendering, CSV export |

---

## Output Format Reference (Type E)

Three CSV exports are produced. This section documents their schemas for downstream compatibility with financial reporting tools.

### `reconciliation.csv`

Full reconciled invoice register. Downloaded from Tab 1 (Reconciliation Table) via `filtered.to_csv(index=False)`. Includes all filtered invoices with all computed columns.

| Column | Type | Source | Description |
|---|---|---|---|
| `invoice_id` | str | invoices input | Unique invoice identifier; join key |
| `client` | str | invoices input | Client (government agency) name |
| `issue_date` | date | invoices input | Invoice issue date |
| `due_date` | date | invoices input | Payment due date; Prompt Payment Act 30-day clock starts here |
| `amount` | float | invoices input | Invoice amount in USD |
| `description` | str | invoices input (optional) | Line item description; passed through unchanged |
| `total_paid` | float | computed | Sum of all `amount_paid` records for this invoice; 0.0 if no payments received |
| `payment_count` | int | computed | Count of individual payment records matched to this invoice |
| `last_payment_date` | date or NaT | computed | Most recent `payment_date` for this invoice; NaT if no payments |
| `balance` | float | computed | `amount - total_paid`; negative for overpaid invoices |
| `status` | str | computed | PAID / PARTIAL / UNPAID / OVERPAID (see Status Classification Logic) |
| `days_outstanding` | int | computed | `max(0, (as_of - due_date).days)`; 0 for current and paid invoices |
| `aging_bucket` | str | computed | Current / 1-30 Days / 31-60 Days / 61-90 Days / 90+ Days / Paid |

### `discrepancies.csv`

PARTIAL, UNPAID, and OVERPAID invoices only, sorted by `days_outstanding` descending. Downloaded from Tab 2. Columns: `invoice_id`, `client`, `due_date`, `amount`, `total_paid`, `balance`, `status`, `days_outstanding`, `aging_bucket`.

### `client_summary.csv`

Per-client aggregation. Downloaded from Tab 4. Columns: `client`, `invoices`, `total_invoiced`, `total_paid`, `outstanding`, `collection_rate`.

**Excel export note:** Formatted Excel (.xlsx) output with aging color-coding is a planned enhancement. All current exports are CSV only.

---

## Computed Metrics Reference (Type B)

### `portfolio_summary()` — 9-key dict

| Key | Formula | Type | Interpretation |
|---|---|---|---|
| `total_invoices` | `len(df)` | int | Total invoice count in the reconciled dataset |
| `total_invoiced` | `df["amount"].sum()` | float | Sum of all invoice amounts in USD |
| `total_collected` | `df["total_paid"].sum()` | float | Sum of all payments received in USD |
| `total_outstanding` | `df.loc[df["balance"] > 0, "balance"].sum()` | float | Sum of positive balances only; overpayment credits excluded |
| `collection_rate` | `total_collected / total_invoiced`; `0` if no invoiced amount | float [0, 1] | 1.0 = 100% of invoiced amount collected; 0 = nothing collected |
| `count_paid` | `(df["status"] == STATUS_PAID).sum()` | int | Fully settled invoices |
| `count_partial` | `(df["status"] == STATUS_PARTIAL).sum()` | int | Invoices with an outstanding balance greater than $0.01 |
| `count_unpaid` | `(df["status"] == STATUS_UNPAID).sum()` | int | Invoices with no payment received at all |
| `count_overpaid` | `(df["status"] == STATUS_OVERPAID).sum()` | int | Invoices where total payments exceed the invoice amount by more than $0.01 |

### `status_summary()` — DataFrame (5 columns)

`status` (str), `count` (int), `total_invoiced` (float), `total_paid` (float), `balance` (float). Sorted by `total_invoiced` descending.

### `client_summary()` — DataFrame (6 columns)

`client` (str), `invoices` (int), `total_invoiced` (float), `total_paid` (float), `outstanding` (float — `.clip(lower=0)` applied to prevent overpayments from reducing exposure), `collection_rate` (float). Sorted by `outstanding` descending.

### `aging_summary()` — DataFrame (3 columns)

`aging_bucket` (str), `invoices` (int), `outstanding` (float). Reindexed to all 5 fixed bucket positions and filled with 0 for empty buckets. PAID invoices excluded. Bucket order: Current, 1-30 Days, 31-60 Days, 61-90 Days, 90+ Days.

### `discrepancy_report()` — DataFrame

PARTIAL + UNPAID + OVERPAID invoices, sorted by `days_outstanding` descending. Returns empty DataFrame when all invoices are fully paid.

---

## Status Classification Logic

`_classify_row()` in `src/reconciler.py` applies the following decision tree to each invoice row:

| Status | Condition | Boundary | Implication |
|---|---|---|---|
| UNPAID | `total_paid == 0` | — | No payment recorded; flag for immediate follow-up |
| OVERPAID | `total_paid > amount + 0.01` | Upper | Credit balance; client has overpaid; flag for refund or credit memo |
| PAID | `total_paid >= amount - 0.01` | Lower | Invoice settled within tolerance; enters "Paid" aging bucket |
| PARTIAL | All other cases | — | Some payment received but balance exceeds $0.01 |

`TOLERANCE = 0.01` is defined in `src/reconciler.py`. It applies as a symmetric ±$0.01 window around the invoice amount to handle floating-point representation of cent-denominated amounts (e.g., three payments of $333.33 on a $999.99 invoice may sum to $999.9900000001 in float arithmetic).

---

## Color-Coding Logic

**Status color map** (`STATUS_COLOR` dict in `src/reconciler.py`):

| Status | Color | Hex | Applied In |
|---|---|---|---|
| PAID | Green | `#2ECC71` | Reconciliation Table, Discrepancies tabs |
| PARTIAL | Amber | `#F39C12` | Reconciliation Table, Discrepancies tabs |
| UNPAID | Red | `#E74C3C` | Reconciliation Table, Discrepancies tabs |
| OVERPAID | Purple | `#9B59B6` | Reconciliation Table, Discrepancies tabs |

Applied via `df.style.map(color_status, subset=["status"])` where `color_status(val)` returns `f"color: {STATUS_COLOR.get(val, '#CCCCCC')}; font-weight: bold"`.

**Outstanding balance heat-map** (Client Summary tab, `app/main.py`): Row background color scales from white to red proportional to the client's outstanding balance as a fraction of the portfolio maximum. Formula: `intensity = int(255 - (val / max_val) * 180)`; applied as `f"background-color: rgb(255, {intensity}, {intensity})"`. Zero or negative outstanding values receive no background color.

---

## Engineering Design Decisions

| Decision | Chosen approach | Alternative considered | Rationale |
|---|---|---|---|
| Left join (not inner join) | `invoices.merge(pay_agg, on="invoice_id", how="left")` | Inner join | Left join preserves all invoices, including those with no matching payments. An inner join would silently exclude every unpaid invoice from the output, making the tool useless for cash visibility. |
| $0.01 float tolerance | `TOLERANCE = 0.01` symmetric boundary | Exact equality (`paid == amount`) | Invoice and payment amounts are stored as float. Three payments of $333.33 on a $999.99 invoice produce $999.9900000001 in floating-point arithmetic. The tolerance handles cents-level rounding without masking genuine underpayments. |
| Configurable `as_of` date | `reconcile(as_of: date = None)` defaulting to `date.today()` | Hardcoded `date.today()` | Allows tests to assert deterministic aging values using a fixed date (test suite uses `date(2026, 6, 12)`). Also enables future UI date-picker functionality without changing the library API. |
| `clip(lower=0)` on outstanding | `client_summary()`: `lambda s: s.clip(lower=0).sum()` | Raw `df["balance"].sum()` | OVERPAID invoices have a negative balance. Without clipping, a large overpayment reduces a client's reported outstanding balance, masking remaining collection exposure at that client. |
| `reindex` on aging buckets | `aging_summary()` reindexes to all 5 labels then `fillna(0)` | Return only non-empty buckets | Ensures the aging summary always returns exactly 5 rows in the defined display order. The bar chart renders a consistent axis regardless of whether all buckets have invoices. |
| Sample data at `data/` root | `DATA_DIR = Path(__file__).parent.parent / "data"` points to `data/` | `data/sample/` subdirectory per archetype standard | `data_loader.py` is frozen. Moving the sample files to `data/sample/` would require modifying the frozen loader's `DATA_DIR` path. The sample files remain at `data/` root; this discrepancy is documented here. |
| `@st.cache_data` with file bytes | Cache key is `inv_bytes, pay_bytes` (raw bytes from `file.read()`) | `df.to_json()` string key | File bytes are hashable by Streamlit's cache; caching on bytes prevents re-running the full reconciliation pipeline on every UI interaction with the same uploaded files. |

---

*Architecture documentation for Invoice Reconciliation Tool — committed to the repository.*
