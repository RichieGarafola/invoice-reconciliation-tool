![Tests](https://github.com/RichieGarafola/invoice-reconciliation-tool/actions/workflows/tests.yml/badge.svg)
![Python](https://img.shields.io/badge/python-3.11-blue.svg)
![License](https://img.shields.io/badge/license-MIT-green.svg)

# Invoice Reconciliation Tool

A Streamlit application that reconciles federal contractor invoices against payment records, classifies each invoice's payment status, ages outstanding balances across five standard buckets, and surfaces discrepancies for immediate follow-up. Reconciliation logic lives in pure Python modules, tested independently of the UI.

## Business Problem

Contracts Administrators and accounts receivable analysts at federal contractors routinely manage two disconnected data sources: the invoice register and the payment ledger. Under the Prompt Payment Act (FAR 52.232-25), U.S. Government agencies are required to pay contractor invoices within 30 days of receipt; unpaid balances beyond that window begin accruing interest penalties that must be tracked and claimed. Reconciling which invoices have been fully paid, which carry a remaining balance, and which have missed their payment window — across dozens of active government agency clients — requires manually matching rows between two separate spreadsheets and computing balances by hand.

That manual process introduces classification errors. An invoice paid in two installments may appear unpaid because the first payment was recorded but the second was filed in a different spreadsheet tab. An overpayment from a prior quarter may cancel out a current balance in a naive sum, hiding an active collection item. The resulting status report can be days old by the time it reaches the collection team, and there is no consistent way to identify which aging bucket an invoice falls into without running the calculation again from scratch.

This tool ingests both CSV files, joins them on `invoice_id`, aggregates all payment records per invoice before matching, classifies each invoice as PAID, PARTIAL, UNPAID, or OVERPAID using a $0.01 payment tolerance boundary, ages outstanding balances against a configurable as-of date, and produces a complete reconciliation report with discrepancy isolation and per-client receivables breakdown ready for collection action.

## Key Features

| Feature | Description |
|---|---|
| Four-status classification | Classifies each invoice as PAID, PARTIAL, UNPAID, or OVERPAID using a $0.01 tolerance boundary to handle float rounding in payment records |
| Payment aggregation | Sums all payment records per invoice before matching; correctly handles split payments and multi-payment invoices |
| AR aging schedule | Groups open balances into five standard buckets (Current, 1–30, 31–60, 61–90, 90+ Days) relative to a configurable as-of date |
| Discrepancy report | Isolates PARTIAL, UNPAID, and OVERPAID invoices sorted by days past due for immediate collection follow-up |
| Client receivables | Per-client breakdown with total invoiced, collected, outstanding balance, and collection rate; sorted by outstanding exposure |
| Interactive filters | Sidebar status and client multiselects apply across all five tabs simultaneously |
| Multi-chart analysis | Status donut (by invoice value), top clients by outstanding (horizontal bar), invoiced vs collected trend (monthly), aging bar |
| CSV export | Download reconciliation table, discrepancy report, and client summary from their respective tabs |

## Skills Demonstrated

| Skill | Implementation |
|---|---|
| Accounts receivable reconciliation | `src/reconciler.py`: `reconcile()` — left-join of aggregated payment sums to invoice register; preserves all invoices including those with no payments |
| Four-status classification with tolerance | `src/reconciler.py`: `_classify_row()` — TOLERANCE = 0.01; `paid == 0` → UNPAID; `paid > amount + 0.01` → OVERPAID; `paid >= amount - 0.01` → PAID; else PARTIAL |
| AR aging analysis | `src/reconciler.py`: `_aging_bucket()` — five-bucket schedule; `_days_outstanding()` clamped to 0 for current invoices; configurable `as_of` date parameter |
| Payment aggregation | `src/reconciler.py`: `payments.groupby("invoice_id").agg(total_paid, payment_count, last_payment_date)` — sums all payments before the join |
| Financial KPI computation | `src/reporter.py`: `portfolio_summary()` — 9-key dict including collection rate, total outstanding (positive balances only via `df["balance"] > 0`), and per-status counts |
| Per-client receivables | `src/reporter.py`: `client_summary()` — outstanding clamped with `.clip(lower=0)` to prevent overpayments from reducing reported exposure; sorted by outstanding descending |
| Multi-file data integration | `src/data_loader.py`: `load_invoices()`, `load_payments()` — required-column validation via `_validate()` with descriptive error; date parsing; sort on issue/payment date |
| Plotly multi-chart dashboard | `app/main.py` — four chart types across five tabs: Pie (status donut), px.bar (horizontal client ranking), Bar + Scatter overlay (monthly trend), px.bar (aging); sidebar filters applied before each render |

## Architecture

```
sample_invoices.csv ──► load_invoices()  ──┐
                                            ├──► reconcile() ──► recon_df
sample_payments.csv ──► load_payments() ──┘          │
                                                      ├──► portfolio_summary() ──► KPI tiles
                                                      ├──► status_summary()    ──► Charts tab
                                                      ├──► client_summary()    ──► Client Summary tab
                                                      ├──► aging_summary()     ──► Aging Report tab
                                                      └──► discrepancy_report() ──► Discrepancies tab
```

Reconciliation runs as a pure Python computation in `src/reconciler.py`. The Streamlit app (`app/main.py`) renders the result and applies sidebar filters before each tab render. All computations run once on load via `@st.cache_data` using the uploaded file bytes as the cache key — preventing full re-reconciliation on every UI interaction while correctly invalidating the cache when a new file is uploaded.

The five-tab layout separates the output by audience: **Reconciliation Table** provides the complete auditable record; **Discrepancies** shows the collection-action list sorted by days past due; **Aging Report** shows the open-balance schedule for the controller; **Client Summary** shows per-agency exposure for program management; **Charts** provides an executive overview with four Plotly visualizations.

**Status classification** — `_classify_row()` in `src/reconciler.py` applies a $0.01 TOLERANCE boundary:

| Status | Condition |
|---|---|
| PAID | `total_paid >= amount − $0.01` |
| OVERPAID | `total_paid > amount + $0.01` |
| PARTIAL | Payment received, balance > $0.01 |
| UNPAID | No payments recorded (`total_paid == 0`) |

**Aging buckets** — `_aging_bucket()` measures days from `due_date` to the configurable `as_of` date. PAID invoices receive the "Paid" bucket and are excluded from the aging schedule.

| Bucket | Days Past Due |
|---|---|
| Current | 0 (not yet due) |
| 1-30 Days | 1–30 |
| 31-60 Days | 31–60 |
| 61-90 Days | 61–90 |
| 90+ Days | > 90 |

See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) for full design detail including output format reference, computed metrics schema, color-coding logic, and engineering design decisions.

## Project Structure

```
invoice-reconciliation-tool/
├── .github/
│   └── workflows/
│       └── tests.yml             # CI: Python 3.11, ubuntu-latest, pytest
├── .streamlit/
│   └── config.toml               # Light theme, primary color #2E5FA3
├── app/
│   └── main.py                   # Streamlit dashboard — 5 tabs, sidebar filters, CSV export
├── src/
│   ├── __init__.py               # Public API (16 exports: 10 functions, 6 constants)
│   ├── data_loader.py            # CSV loading and required-column validation
│   ├── reconciler.py             # Payment aggregation, classification, and aging logic
│   └── reporter.py               # Portfolio, status, client, and aging summaries
├── data/
│   ├── sample_invoices.csv       # 35 invoices across 12 government agency clients
│   └── sample_payments.csv       # 33 payment records including split and multi-payment invoices
├── docs/
│   ├── ARCHITECTURE.md           # System design, output format reference, computed metrics schema
│   ├── TESTING.md                # Test structure, per-class breakdown, known gaps
│   ├── DATA_DICTIONARY.md        # Input schemas, computed columns, export file schemas
│   └── ENGINEERING_DECISIONS.md  # Six annotated design decisions with alternatives and rationale
├── screenshots/
│   ├── 01_overview.png           # Dashboard overview — KPI tiles and reconciliation table
│   ├── 02_core_feature.png       # Discrepancy report — PARTIAL/UNPAID/OVERPAID sorted by days past due
│   └── 03_results.png            # Client summary tab — per-agency outstanding with heat-map shading
├── scripts/
│   └── generate_sample_data.py   # Script that produced the sample CSVs
├── tests/
│   ├── test_reconciler.py        # 30 tests — classification, aging, reconcile join, filters
│   └── test_reporter.py          # 26 tests — portfolio KPIs, status, client, aging, discrepancy
├── CHANGELOG.md
├── LICENSE
├── README.md
└── requirements.txt
```

## Installation

```bash
git clone https://github.com/RichieGarafola/invoice-reconciliation-tool.git
cd invoice-reconciliation-tool

python -m venv .venv

# Windows
.venv\Scripts\activate
# macOS / Linux
source .venv/bin/activate

pip install -r requirements.txt
streamlit run app/main.py
```

The app opens at `http://localhost:8501`.

## Usage

1. Open the app. Sample data loads automatically via the **Use sample data** toggle in the sidebar.
2. To reconcile your own data: toggle off **Use sample data** and upload two CSV files.
   - **Invoices CSV** — required columns: `invoice_id`, `client`, `issue_date`, `due_date`, `amount`
   - **Payments CSV** — required columns: `payment_id`, `invoice_id`, `payment_date`, `amount_paid`
3. Use the **Status** and **Client** multiselects in the sidebar to filter across all tabs simultaneously.
4. Navigate tabs to review results by audience:
   - **Reconciliation Table** — full classified invoice register with color-coded status and `balance` column; download as `reconciliation.csv`
   - **Discrepancies** — PARTIAL, UNPAID, and OVERPAID invoices sorted by days past due; download as `discrepancies.csv`
   - **Aging Report** — open-balance schedule by aging bucket with bar chart; excludes PAID invoices
   - **Client Summary** — per-client breakdown with collection rate and heat-map shading on outstanding balance; download as `client_summary.csv`
   - **Charts** — status donut, top clients by outstanding, monthly invoiced vs collected trend, aging bar
5. Download results via the CSV export button on each applicable tab.

If either uploaded file is missing required columns, the app displays a validation error identifying the specific missing columns by name. Dates must be parseable by pandas (e.g., `YYYY-MM-DD`). Optional columns (`description`, `payment_method`) are accepted but not required.

For programmatic use, the full reconciliation pipeline is available via the public API:

```python
from src import load_invoices, load_payments, reconcile, portfolio_summary

invoices = load_invoices("my_invoices.csv")
payments = load_payments("my_payments.csv")
recon    = reconcile(invoices, payments)
summary  = portfolio_summary(recon)
print(f"Collection rate: {summary['collection_rate']:.1%}")
```

## Sample Data

`data/sample_invoices.csv` — 35 invoices ranging from approximately $13,000 to $389,000, issued between January 2025 and March 2026. The dataset covers 12 U.S. federal government agency clients: DHS IT Modernization, NASA Systems Integration, HHS Interoperability, Treasury FMS, DoD Cyber Division, DOE Budget Analytics, DoS Digital Services, SBA Grants Management, OPM HR Support, USDA Data Platform, VA Health Analytics, and GSA Cloud Services.

`data/sample_payments.csv` — 33 payment records via ACH, Check, Wire Transfer, and EFT. The dataset is constructed to exercise all four status paths: split payments (multiple payment records summing to the full invoice amount), partial payments (some but not all of the invoice amount received), unpaid invoices (no matching payment records), and one deliberate overpayment to confirm OVERPAID classification. The mix of payment methods reflects standard government disbursement channels.

Required columns:

| File | Required Columns |
|---|---|
| Invoices | `invoice_id`, `client`, `issue_date`, `due_date`, `amount` |
| Payments | `payment_id`, `invoice_id`, `payment_date`, `amount_paid` |

## Testing

```bash
pytest tests/ -v
```

56 tests across 10 test classes in 2 files. All tests pass in under 5 seconds with no external dependencies or file I/O beyond `pip install -r requirements.txt`. Tests do not mock any internal library functions — all assertions run against real reconciliation logic with inline-constructed DataFrames.

```
tests/test_reconciler.py  30 tests  — classification, aging buckets, reconcile join, filter helpers
tests/test_reporter.py    26 tests  — portfolio KPIs, status breakdown, client aggregation, aging, discrepancy report
```

The classification tests use exact numeric inputs designed to sit at and just inside/outside the $0.01 TOLERANCE boundary, confirming that the boundary conditions are correctly applied in both directions. The aging tests use a fixed `as_of=date(2026, 6, 12)` date to produce deterministic assertions independent of when the suite runs.

See [docs/TESTING.md](docs/TESTING.md) for per-class test breakdown, assertion detail, and known gaps.

## Limitations

- **Join is on `invoice_id` only.** Both files must share a consistent invoice identifier. Vendor-name fuzzy matching is not performed.
- **No duplicate invoice detection.** If the same `invoice_id` appears twice in the invoices file, both rows are kept and reconciled independently, producing inflated totals.
- **`as_of` date defaults to today.** Aging results shift each day the app runs against the same data. The as-of date is not exposed as a UI control; it must be passed programmatically via `reconcile(as_of=date(...))`.
- **CSV input only.** Excel (.xlsx) files require manual conversion before upload.
- **No persistent storage.** Uploaded files and reconciliation results are not saved between sessions; all state is in-memory.
- **CLIN-level tracking not supported.** The tool reconciles at the invoice level. Contract line item number (CLIN) detail requires a more structured input schema not currently implemented.
- **Excel export with aging color-coding deferred.** Formatted Excel output with color-coded aging buckets is a planned enhancement; current exports are CSV only.

## Roadmap

- As-of date picker in the sidebar to pin aging calculations to a specific reporting date
- Excel (.xlsx) export with color-coded aging buckets and formatted currency columns
- CLIN-level reconciliation support via an optional `clin_id` column in the invoices file
- Configurable payment tolerance (currently fixed at $0.01 in `src/reconciler.py`)
- Duplicate invoice ID detection with a warning before reconciling
- Period-over-period DSO trend tracking across multiple reconciliation runs

## Screenshots

| Overview | Core Feature | Results |
|---|---|---|
| ![Overview](screenshots/01_overview.png) | ![Core Feature](screenshots/02_core_feature.png) | ![Results](screenshots/03_results.png) |
| KPI tiles and reconciliation table | Discrepancy report sorted by days past due | Client summary with outstanding heat-map |

## Documentation

| Document | Description |
|---|---|
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | System design, output format reference, computed metrics schema, status classification logic, color-coding logic |
| [docs/TESTING.md](docs/TESTING.md) | Test suite structure, per-class breakdown, known gaps, and testing philosophy |
| [docs/DATA_DICTIONARY.md](docs/DATA_DICTIONARY.md) | Input column schemas, all computed columns with formulas, export file schemas, `portfolio_summary()` key reference |
| [docs/ENGINEERING_DECISIONS.md](docs/ENGINEERING_DECISIONS.md) | Six annotated design decisions: left join, float tolerance, configurable as-of date, clip outstanding, reindex aging buckets, cache key strategy |

## License

MIT — see [LICENSE](LICENSE)
