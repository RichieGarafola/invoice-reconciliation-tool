# Data Dictionary — Invoice Reconciliation Tool

## Input Files

### `data/sample_invoices.csv` (35 rows, 6 columns)

Represents professional services invoices issued by a federal contractor to U.S. government agency clients. Invoice amounts range from approximately $13,000 to $389,000, covering dates from January 2025 through March 2026.

| Column | Type | Required | Validation | Description |
|---|---|---|---|---|
| `invoice_id` | str | Yes | Must be present; no uniqueness check enforced | Unique invoice identifier; join key to payments file |
| `client` | str | Yes | Must be present | Client (government agency) name used for grouping and filtering |
| `issue_date` | date | Yes | Parsed by `pd.read_csv(parse_dates=["issue_date"])`; invalid dates raise ParseError | Invoice issue date; used for monthly trend aggregation |
| `due_date` | date | Yes | Parsed by `pd.read_csv(parse_dates=["due_date"])`; NaT treated as 0 days outstanding | Payment due date; Prompt Payment Act 30-day clock starts here |
| `amount` | float | Yes | Must be present; no range validation | Invoice amount in USD; basis for all financial computations |
| `description` | str | No | Accepted if present; not used in reconciliation logic | Line item description; passed through to reconciliation output unchanged |

### `data/sample_payments.csv` (33 rows, 5 columns)

Represents payment records from government agency clients. Includes split payments (multiple records for one invoice), partial payments, and one overpayment record to exercise all four status classification paths.

| Column | Type | Required | Validation | Description |
|---|---|---|---|---|
| `payment_id` | str | Yes | Must be present | Unique payment identifier; used for `payment_count` aggregation via `count()` |
| `invoice_id` | str | Yes | Must be present | Invoice this payment applies to; join key to invoices file |
| `payment_date` | date | Yes | Parsed by `pd.read_csv(parse_dates=["payment_date"])` | Date payment was received; used for `last_payment_date` via `max()` |
| `amount_paid` | float | Yes | Must be present | Payment amount in USD; aggregated via `sum()` per `invoice_id` |
| `payment_method` | str | No | Accepted if present; not used in reconciliation logic | Payment method (ACH, Check, Wire Transfer, EFT); passed through unchanged |

**Column validation:** `_validate()` in `src/data_loader.py` checks that all required columns are present using set difference. If any required column is missing, it raises `ValueError("[label] Missing columns: [sorted list]")`. This check runs before any data processing.

---

## Computed Columns

`reconciler.py:reconcile()` adds the following columns to the invoice DataFrame via a left-join with aggregated payment data.

| Column | Type | Formula | Source | Range | Description |
|---|---|---|---|---|---|
| `total_paid` | float | `payments.groupby("invoice_id")["amount_paid"].sum()`; `fillna(0.0)` for unmatched | `src/reconciler.py` | ≥ 0 | Sum of all payment amounts received for this invoice; 0.0 if no payments matched |
| `payment_count` | int | `payments.groupby("invoice_id")["payment_id"].count()`; `fillna(0).astype(int)` | `src/reconciler.py` | ≥ 0 | Number of individual payment records matched to this invoice |
| `last_payment_date` | date or NaT | `payments.groupby("invoice_id")["payment_date"].max()` | `src/reconciler.py` | Any date or NaT | Most recent payment date for this invoice; NaT if no payments received |
| `balance` | float | `amount - total_paid` | `src/reconciler.py` | Any (negative = overpaid) | Remaining unpaid balance; negative for OVERPAID invoices |
| `status` | str | `_classify_row(row)` — see Status Classification | `src/reconciler.py` | PAID / PARTIAL / UNPAID / OVERPAID | Payment status classification |
| `days_outstanding` | int | `max(0, (as_of - due_date).days)`; 0 for NaT due_date | `src/reconciler.py` | ≥ 0 | Calendar days past the `due_date` as of `as_of`; 0 for current and paid invoices |
| `aging_bucket` | str | `_aging_bucket(row, as_of)` — see Aging Buckets | `src/reconciler.py` | See below | Aging period classification |

**Aging bucket values:**

| Bucket | Condition | Applies To |
|---|---|---|
| `"Paid"` | `status == STATUS_PAID` | PAID invoices only |
| `"Current"` | `days_outstanding == 0` and not PAID | Current open invoices (due date not yet passed) |
| `"1-30 Days"` | `1 ≤ days_outstanding ≤ 30` | Invoices 1–30 days past due |
| `"31-60 Days"` | `31 ≤ days_outstanding ≤ 60` | Invoices 31–60 days past due |
| `"61-90 Days"` | `61 ≤ days_outstanding ≤ 90` | Invoices 61–90 days past due |
| `"90+ Days"` | `days_outstanding > 90` | Invoices more than 90 days past due |

---

## Constants

| Constant | Value | Module | Description |
|---|---|---|---|
| `TOLERANCE` | `0.01` | `src/reconciler.py` | $0.01 payment tolerance for float comparison; symmetric ±$0.01 window around invoice amount |
| `STATUS_PAID` | `"PAID"` | `src/reconciler.py` | Label for fully settled invoices |
| `STATUS_PARTIAL` | `"PARTIAL"` | `src/reconciler.py` | Label for invoices with outstanding balance |
| `STATUS_UNPAID` | `"UNPAID"` | `src/reconciler.py` | Label for invoices with no payments received |
| `STATUS_OVERPAID` | `"OVERPAID"` | `src/reconciler.py` | Label for invoices where payments exceed the invoice amount |
| `AGING_BUCKETS` | `["Current", "1-30 Days", "31-60 Days", "61-90 Days", "90+ Days"]` | `src/reconciler.py` | Ordered list of 5 open-invoice aging bucket labels; used as the `reindex` key in `aging_summary()` |

---

## Public API Functions

### `load_invoices(path=None) → pd.DataFrame`

| Parameter | Type | Default | Description |
|---|---|---|---|
| `path` | Path or None | `data/sample_invoices.csv` | Path to invoices CSV; uses sample data if None |

Returns: DataFrame sorted by `issue_date` ascending. Raises `ValueError` if required columns are missing or file is empty.

### `load_payments(path=None) → pd.DataFrame`

| Parameter | Type | Default | Description |
|---|---|---|---|
| `path` | Path or None | `data/sample_payments.csv` | Path to payments CSV; uses sample data if None |

Returns: DataFrame sorted by `payment_date` ascending. Raises `ValueError` if required columns are missing or file is empty.

### `reconcile(invoices, payments, as_of=None) → pd.DataFrame`

| Parameter | Type | Default | Description |
|---|---|---|---|
| `invoices` | pd.DataFrame | — | Invoice register with at least `INVOICE_COLUMNS` |
| `payments` | pd.DataFrame | — | Payment ledger with at least `PAYMENT_COLUMNS` |
| `as_of` | date or None | `date.today()` | Reference date for aging calculations |

Returns: Enriched DataFrame with all input columns plus 7 computed columns (total_paid, payment_count, last_payment_date, balance, status, days_outstanding, aging_bucket). Row count equals `len(invoices)`.

### `portfolio_summary(df) → dict`

| Parameter | Type | Description |
|---|---|---|
| `df` | pd.DataFrame | Reconciled DataFrame from `reconcile()` |

Returns: 9-key dict. See Computed Metrics Reference in ARCHITECTURE.md.

### `status_summary(df) → pd.DataFrame`

Returns: DataFrame with columns `status`, `count`, `total_invoiced`, `total_paid`, `balance`. Sorted by `total_invoiced` descending.

### `client_summary(df) → pd.DataFrame`

Returns: DataFrame with columns `client`, `invoices`, `total_invoiced`, `total_paid`, `outstanding`, `collection_rate`. Sorted by `outstanding` descending. Outstanding uses `.clip(lower=0)` — overpayments do not reduce client-level exposure.

### `aging_summary(df) → pd.DataFrame`

Returns: DataFrame with columns `aging_bucket`, `invoices`, `outstanding`. Always returns 5 rows (one per bucket), filled with 0 for empty buckets. PAID invoices are excluded.

### `discrepancy_report(df) → pd.DataFrame`

Returns: Subset of `df` where `status` is PARTIAL, UNPAID, or OVERPAID. Columns: `invoice_id`, `client`, `due_date`, `amount`, `total_paid`, `balance`, `status`, `days_outstanding`, `aging_bucket`. Sorted by `days_outstanding` descending. Returns empty DataFrame if all invoices are PAID.

### `filter_by_status(df, statuses) → pd.DataFrame`

Returns: Filtered DataFrame where `status` is in `statuses`. Returns `df` unchanged if `statuses` is an empty list.

### `filter_by_client(df, clients) → pd.DataFrame`

Returns: Filtered DataFrame where `client` is in `clients`. Returns `df` unchanged if `clients` is an empty list.

---

## Export File Schemas

### `reconciliation.csv`

All columns from `reconcile()` output for the current filter selection. Source: `filtered.to_csv(index=False)` from Tab 1.

### `discrepancies.csv`

PARTIAL, UNPAID, OVERPAID invoices only. Columns: `invoice_id`, `client`, `due_date`, `amount`, `total_paid`, `balance`, `status`, `days_outstanding`, `aging_bucket`. Source: `discrepancy_report(filtered).to_csv(index=False)` from Tab 2.

### `client_summary.csv`

Per-client aggregation. Columns: `client`, `invoices`, `total_invoiced`, `total_paid`, `outstanding`, `collection_rate`. Source: `client_summary(filtered).to_csv(index=False)` from Tab 4.

**Note:** This tool does not write any files to disk during normal operation. All exports are produced on-demand via `st.download_button` and delivered to the user's browser.
