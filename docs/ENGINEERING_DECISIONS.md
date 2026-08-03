# Engineering Decisions — Invoice Reconciliation Tool

Six design decisions that shaped the architecture and behavior of this tool. Each decision is stable and intentional; do not change the behavior without revisiting the rationale below.

---

## ED-1: Left Join Preserves Unpaid Invoices

**Decision:** `reconcile()` merges the payment aggregate to the invoice register using a left join — `invoices.merge(pay_agg, on="invoice_id", how="left")`.

**Alternative considered:** Inner join on `invoice_id`.

**Why:** An inner join would silently exclude every invoice with no matching payment record, making the tool blind to unpaid receivables — the exact problem it exists to surface. The left join guarantees all invoices appear in the output regardless of payment status; invoices with no payments receive `total_paid = 0.0` via `fillna` after the merge.

---

## ED-2: $0.01 Floating-Point Tolerance for Status Classification

**Decision:** `TOLERANCE = 0.01` is applied as a symmetric ±$0.01 boundary in `_classify_row()`. PAID requires `total_paid >= amount - 0.01`; OVERPAID requires `total_paid > amount + 0.01`.

**Alternative considered:** Exact equality (`total_paid == amount`).

**Why:** Invoice and payment amounts are stored as float. Three payments of $333.33 on a $999.99 invoice produce $999.9900000001 in IEEE 754 arithmetic. Without tolerance, that invoice is permanently misclassified as PARTIAL. The $0.01 boundary handles real-world cent-rounding without masking genuine underpayments.

---

## ED-3: Configurable `as_of` Date Defaults to `date.today()`

**Decision:** `reconcile(as_of: date = None)` accepts an explicit reference date for aging calculations; `None` resolves to `date.today()` inside the function.

**Alternative considered:** Hardcoding `date.today()` inside `_days_outstanding()` and `_aging_bucket()`.

**Why:** A hardcoded today makes deterministic testing impossible — aging assertions would break the next day. Accepting `as_of` as a parameter lets the test suite use a fixed date (`date(2026, 6, 12)`) without patching the system clock. It also preserves a clean extension point if a future date-picker control is added to the UI without changing the library API.

---

## ED-4: `clip(lower=0)` on Client Outstanding Balance

**Decision:** `client_summary()` computes outstanding per client as `df.groupby("client")["balance"].apply(lambda s: s.clip(lower=0).sum())`.

**Alternative considered:** Raw `df["balance"].sum()` per client.

**Why:** OVERPAID invoices carry a negative balance. Without clipping, a large overpayment at one client reduces that client's reported outstanding exposure, potentially hiding collection risk. Clipping ensures credit balances from overpayments do not offset genuinely unpaid invoices at the same client.

---

## ED-5: `reindex` Aging Buckets to Guarantee Five Rows

**Decision:** `aging_summary()` reindexes its result to the full five-label list (`["Current", "1-30 Days", "31-60 Days", "61-90 Days", "90+ Days"]`) then applies `fillna(0)`.

**Alternative considered:** Return only buckets that contain invoices.

**Why:** The aging bar chart renders against a fixed categorical axis. If the groupby returns only three buckets, pandas assigns arbitrary axis positions and the chart displays in the wrong order or with gaps. Reindexing guarantees exactly five rows in the defined display order regardless of the current invoice mix.

---

## ED-6: `@st.cache_data` Keyed on Raw File Bytes

**Decision:** The Streamlit app passes raw bytes (`inv_bytes, pay_bytes`) as the cache key for `@st.cache_data` on the reconciliation pipeline.

**Alternative considered:** Converting the DataFrames to JSON strings for the cache key.

**Why:** Streamlit's cache hashes bytes natively and cheaply. Caching on bytes prevents re-running the full reconciliation pipeline (load → merge → classify → age) on every UI widget interaction when the same files are uploaded. A JSON-string key would require serializing both DataFrames before every cache lookup, adding overhead proportional to dataset size.

---

*Engineering decisions document for Invoice Reconciliation Tool.*
