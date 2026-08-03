# Testing — Invoice Reconciliation Tool

## How to Run

```bash
pytest tests/ -v
```

Expected output: **56 passed** in under 5 seconds.

```bash
pytest tests/test_reconciler.py   # Run reconciler tests only
pytest tests/test_reporter.py     # Run reporter tests only
pytest -v -k "TestReconcile"      # Run a single class
```

No setup beyond `pip install -r requirements.txt` is required. Tests do not read from the file system; all input data is constructed inline using `pd.DataFrame`.

---

## Test Structure

| File | Classes | Tests | Coverage Focus |
|---|---|---|---|
| `tests/test_reconciler.py` | 5 | 30 | Status classification, aging buckets, reconcile join accuracy, filter helpers |
| `tests/test_reporter.py` | 5 | 26 | Portfolio KPIs, status breakdown, client aggregation, aging schedule, discrepancy isolation |
| **Total** | **10** | **56** | |

---

## Per-Class Breakdown

### `tests/test_reconciler.py`

**`TestClassifyRow`** (6 tests)

Exercises `_classify_row()` at all four status outcomes and the two tolerance boundaries. Inputs are minimal pd.Series with only `total_paid` and `amount`.

| Test | Input | Expected |
|---|---|---|
| `test_unpaid` | paid=0, amount=1000 | UNPAID |
| `test_paid_exact` | paid=1000, amount=1000 | PAID |
| `test_paid_within_tolerance` | paid=999.995, amount=1000 | PAID (within $0.01) |
| `test_partial` | paid=500, amount=1000 | PARTIAL |
| `test_overpaid` | paid=1001, amount=1000 | OVERPAID |
| `test_overpaid_boundary` | paid=1000 + TOLERANCE * 2, amount=1000 | OVERPAID (just above upper boundary) |

---

**`TestDaysOutstanding`** (4 tests)

Exercises `_days_outstanding()` with a fixed `as_of=date(2026, 6, 12)`. Uses pd.Timestamp as `due_date` values.

| Test | Due Date | Expected |
|---|---|---|
| `test_past_due` | 2026-01-01 | 162 |
| `test_not_yet_due_returns_zero` | 2026-12-31 | 0 (not yet due → clamped to 0) |
| `test_due_today_returns_zero` | 2026-06-12 | 0 |
| `test_nat_returns_zero` | pd.NaT | 0 |

---

**`TestAgingBucket`** (6 tests)

Exercises `_aging_bucket()`. Inputs are pd.Series with `status` and `days_outstanding`. One test per bucket plus the PAID override.

| Test | Status | Days | Expected |
|---|---|---|---|
| `test_paid_always_paid_bucket` | PAID | 100 | "Paid" |
| `test_current_zero_days` | UNPAID | 0 | "Current" |
| `test_1_to_30` | UNPAID | 15 | "1-30 Days" |
| `test_31_to_60` | UNPAID | 45 | "31-60 Days" |
| `test_61_to_90` | UNPAID | 75 | "61-90 Days" |
| `test_over_90` | UNPAID | 120 | "90+ Days" |

---

**`TestReconcile`** (10 tests)

Exercises `reconcile()` end-to-end using a shared 4-invoice fixture (INV-001 through INV-004) and a 3-payment fixture. Key coverage: split payments, partial payment, no payment, and overpayment via fixture mutation.

| Test | Assertion |
|---|---|
| `test_returns_dataframe` | isinstance(result, pd.DataFrame) |
| `test_row_count_equals_invoices` | `len(result) == len(make_invoices())` (4 rows) |
| `test_fully_paid_invoice` | INV-001 (600+400=1000): status=PAID, total_paid≈1000, balance≈0 |
| `test_partial_payment` | INV-002 (2000 of 2500): status=PARTIAL, balance≈500 |
| `test_unpaid_invoice` | INV-003 (no payments): status=UNPAID, total_paid≈0 |
| `test_overpaid_invoice` | INV-002 with amount_paid mutated to 9999: status=OVERPAID |
| `test_payment_count_correct` | INV-001 has payment_count=2 (two payment records) |
| `test_required_columns_present` | total_paid, balance, status, days_outstanding, aging_bucket, payment_count all present |
| `test_no_payments_at_all` | Empty payments DataFrame → all invoices UNPAID |
| `test_as_of_date_affects_days_outstanding` | Late as_of produces more days_outstanding for INV-003 than early as_of |

---

**`TestFilters`** (4 tests)

Exercises `filter_by_status()` and `filter_by_client()`. Uses `setup_method` to run `reconcile()` once per test instance.

| Test | Assertion |
|---|---|
| `test_filter_by_status_keeps_matching` | All rows in result have status == PAID |
| `test_filter_by_status_empty_list_returns_all` | Empty list → all rows returned unchanged |
| `test_filter_by_client` | All rows in result have client == "ClientA" |
| `test_filter_by_client_empty_returns_all` | Empty list → all rows returned unchanged |

---

### `tests/test_reporter.py`

All reporter tests use a shared `get_recon()` function that runs `reconcile(make_invoices(), make_payments(), as_of=date(2026, 6, 12))`. The fixture has 5 invoices across 3 clients with a deliberate overpayment on INV-002 (paid $2100 on a $2000 invoice).

**`TestPortfolioSummary`** (8 tests)

| Test | Assertion |
|---|---|
| `test_returns_dict` | isinstance result |
| `test_total_invoices` | 5 (fixture has 5 invoices) |
| `test_total_invoiced_correct` | 4550.0 (1000+2000+500+750+300) |
| `test_total_collected_correct` | 3100.0 (1000+1500+600; three payment records) |
| `test_collection_rate_range` | 0 ≤ collection_rate ≤ 1 |
| `test_count_paid` | 1 (INV-001: exactly 1000 paid on 1000) |
| `test_count_overpaid` | 1 (INV-002: 2100 paid on 2000) |
| `test_count_unpaid` | 3 (INV-003, INV-004, INV-005: no payments) |

---

**`TestStatusSummary`** (3 tests)

| Test | Assertion |
|---|---|
| `test_returns_dataframe` | isinstance result |
| `test_has_required_columns` | status, count, total_invoiced, total_paid all present |
| `test_count_sums_to_total` | `df["count"].sum() == 5` |

---

**`TestClientSummary`** (5 tests)

| Test | Assertion |
|---|---|
| `test_returns_dataframe` | isinstance result |
| `test_one_row_per_client` | 3 rows (Alpha, Beta, Gamma) |
| `test_alpha_invoices` | Alpha: invoices=2, total_invoiced=1500.0 |
| `test_collection_rate_in_range` | All collection_rate values ≥ 0 |
| `test_sorted_by_outstanding_descending` | `outstanding` column is monotonically decreasing |

---

**`TestAgingSummary`** (4 tests)

| Test | Assertion |
|---|---|
| `test_returns_dataframe` | isinstance result |
| `test_excludes_paid_invoices` | Total aging outstanding equals sum of positive balances for non-PAID invoices |
| `test_bucket_columns_present` | aging_bucket, outstanding, invoices all present |
| `test_no_negative_outstanding` | All outstanding values ≥ 0 |

---

**`TestDiscrepancyReport`** (6 tests)

| Test | Assertion |
|---|---|
| `test_returns_dataframe` | isinstance result |
| `test_excludes_paid` | "PAID" not in df["status"].values |
| `test_includes_unpaid` | "UNPAID" in df["status"].values |
| `test_includes_overpaid` | "OVERPAID" in df["status"].values |
| `test_sorted_by_days_outstanding_descending` | days_outstanding is monotonically decreasing |
| `test_empty_when_all_paid` | Single paid invoice returns empty DataFrame |

---

## Known Gaps

| Gap | Reason | Risk Level |
|---|---|---|
| Streamlit UI layer (`app/main.py`) not unit tested | Excluded by design for all Streamlit projects; UI composes tested library functions | Low |
| `load_invoices()` and `load_payments()` not directly unit tested | Indirectly exercised through every `TestReconcile` test; validation logic is straightforward | Low |
| No test for duplicate `invoice_id` in the invoices file | README Limitations documents this as a known behavioral gap (both rows are kept and reconciled independently) | Low-Medium |
| No test for `as_of` date of exactly `due_date` for an unpaid invoice | `test_due_today_returns_zero` covers the zero-days boundary; the specific UNPAID+zero-days path is implied by `TestAgingBucket.test_current_zero_days` | Low |
| `last_payment_date` not directly asserted in `TestReconcile` | Column presence confirmed in `test_required_columns_present`; value accuracy is implicit in the groupby logic tested via `payment_count` | Low |

---

## CI Integration

```yaml
# .github/workflows/tests.yml
name: Tests
on: [push, pull_request]
jobs:
  test:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: "3.11"
      - run: pip install -r requirements.txt
      - run: pytest tests/ -v
```

---

## Testing Philosophy

Tests are designed as colocated factory functions — `make_invoices()` and `make_payments()` construct minimal DataFrames inline in each test file. No pytest fixtures are shared across classes; each class is self-contained and readable without context.

All tests use real reconciliation logic — no mocking. The boundary cases in `TestClassifyRow` and `TestAgingBucket` use exact numeric inputs designed to sit at or just inside/outside the TOLERANCE boundary, ensuring the $0.01 threshold is correctly applied.

Reporter tests use a fixed `as_of=date(2026, 6, 12)` in `get_recon()`, making all aging assertions deterministic regardless of the date the suite is run.
