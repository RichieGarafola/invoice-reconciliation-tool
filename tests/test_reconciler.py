"""Tests for src/reconciler.py"""

from datetime import date

import pandas as pd
import pytest

from src.reconciler import (
    reconcile,
    filter_by_status,
    filter_by_client,
    _classify_row,
    _days_outstanding,
    _aging_bucket,
    STATUS_PAID,
    STATUS_PARTIAL,
    STATUS_UNPAID,
    STATUS_OVERPAID,
    TOLERANCE,
)


def make_invoices(**overrides) -> pd.DataFrame:
    data = {
        "invoice_id": ["INV-001", "INV-002", "INV-003", "INV-004"],
        "client":     ["ClientA", "ClientB", "ClientA", "ClientC"],
        "issue_date": pd.to_datetime(["2025-01-01", "2025-02-01",
                                      "2025-03-01", "2025-01-15"]),
        "due_date":   pd.to_datetime(["2025-01-31", "2025-03-02",
                                      "2025-03-31", "2025-02-14"]),
        "amount":     [1000.00, 2500.00, 500.00, 750.00],
        "description":["Consulting", "Support", "Audit", "Training"],
    }
    data.update(overrides)
    return pd.DataFrame(data)


def make_payments(**overrides) -> pd.DataFrame:
    data = {
        "payment_id":     ["PMT-001", "PMT-002", "PMT-003"],
        "invoice_id":     ["INV-001", "INV-001", "INV-002"],
        "payment_date":   pd.to_datetime(["2025-01-20", "2025-01-25", "2025-02-28"]),
        "amount_paid":    [600.00, 400.00, 2000.00],
        "payment_method": ["ACH", "ACH", "Wire Transfer"],
    }
    data.update(overrides)
    return pd.DataFrame(data)


# ── _classify_row ──────────────────────────────────────────────────────────────

class TestClassifyRow:
    def _row(self, total_paid, amount):
        return pd.Series({"total_paid": total_paid, "amount": amount})

    def test_unpaid(self):
        assert _classify_row(self._row(0, 1000)) == STATUS_UNPAID

    def test_paid_exact(self):
        assert _classify_row(self._row(1000, 1000)) == STATUS_PAID

    def test_paid_within_tolerance(self):
        assert _classify_row(self._row(999.995, 1000)) == STATUS_PAID

    def test_partial(self):
        assert _classify_row(self._row(500, 1000)) == STATUS_PARTIAL

    def test_overpaid(self):
        assert _classify_row(self._row(1001, 1000)) == STATUS_OVERPAID

    def test_overpaid_boundary(self):
        # exactly at tolerance → PAID; above → OVERPAID
        assert _classify_row(self._row(1000 + TOLERANCE * 2, 1000)) == STATUS_OVERPAID


# ── _days_outstanding ──────────────────────────────────────────────────────────

class TestDaysOutstanding:
    def _row(self, due_date_str):
        return pd.Series({"due_date": pd.Timestamp(due_date_str)})

    def test_past_due(self):
        row = self._row("2026-01-01")
        result = _days_outstanding(row, date(2026, 6, 12))
        assert result == 162

    def test_not_yet_due_returns_zero(self):
        row = self._row("2026-12-31")
        result = _days_outstanding(row, date(2026, 6, 12))
        assert result == 0

    def test_due_today_returns_zero(self):
        row = self._row("2026-06-12")
        result = _days_outstanding(row, date(2026, 6, 12))
        assert result == 0

    def test_nat_returns_zero(self):
        row = pd.Series({"due_date": pd.NaT})
        assert _days_outstanding(row, date(2026, 6, 12)) == 0


# ── _aging_bucket ──────────────────────────────────────────────────────────────

class TestAgingBucket:
    def _row(self, status, days):
        return pd.Series({"status": status, "days_outstanding": days})

    def test_paid_always_paid_bucket(self):
        assert _aging_bucket(self._row(STATUS_PAID, 100), date.today()) == "Paid"

    def test_current_zero_days(self):
        assert _aging_bucket(self._row(STATUS_UNPAID, 0), date.today()) == "Current"

    def test_1_to_30(self):
        assert _aging_bucket(self._row(STATUS_UNPAID, 15), date.today()) == "1-30 Days"

    def test_31_to_60(self):
        assert _aging_bucket(self._row(STATUS_UNPAID, 45), date.today()) == "31-60 Days"

    def test_61_to_90(self):
        assert _aging_bucket(self._row(STATUS_UNPAID, 75), date.today()) == "61-90 Days"

    def test_over_90(self):
        assert _aging_bucket(self._row(STATUS_UNPAID, 120), date.today()) == "90+ Days"


# ── reconcile ──────────────────────────────────────────────────────────────────

class TestReconcile:
    def test_returns_dataframe(self):
        result = reconcile(make_invoices(), make_payments())
        assert isinstance(result, pd.DataFrame)

    def test_row_count_equals_invoices(self):
        result = reconcile(make_invoices(), make_payments())
        assert len(result) == len(make_invoices())

    def test_fully_paid_invoice(self):
        # INV-001: 600 + 400 = 1000 (exact)
        result = reconcile(make_invoices(), make_payments())
        inv001 = result[result["invoice_id"] == "INV-001"].iloc[0]
        assert inv001["status"] == STATUS_PAID
        assert inv001["total_paid"] == pytest.approx(1000.0)
        assert inv001["balance"]    == pytest.approx(0.0)

    def test_partial_payment(self):
        # INV-002: paid 2000 of 2500
        result = reconcile(make_invoices(), make_payments())
        inv002 = result[result["invoice_id"] == "INV-002"].iloc[0]
        assert inv002["status"] == STATUS_PARTIAL
        assert inv002["balance"] == pytest.approx(500.0)

    def test_unpaid_invoice(self):
        # INV-003 and INV-004 have no payments
        result = reconcile(make_invoices(), make_payments())
        inv003 = result[result["invoice_id"] == "INV-003"].iloc[0]
        assert inv003["status"]     == STATUS_UNPAID
        assert inv003["total_paid"] == pytest.approx(0.0)

    def test_overpaid_invoice(self):
        pays = make_payments()
        pays.loc[pays["invoice_id"] == "INV-002", "amount_paid"] = 9999.0
        result = reconcile(make_invoices(), pays)
        inv002 = result[result["invoice_id"] == "INV-002"].iloc[0]
        assert inv002["status"] == STATUS_OVERPAID

    def test_payment_count_correct(self):
        result = reconcile(make_invoices(), make_payments())
        # INV-001 has 2 payments
        inv001 = result[result["invoice_id"] == "INV-001"].iloc[0]
        assert inv001["payment_count"] == 2

    def test_required_columns_present(self):
        result = reconcile(make_invoices(), make_payments())
        for col in ["total_paid", "balance", "status", "days_outstanding",
                    "aging_bucket", "payment_count"]:
            assert col in result.columns

    def test_no_payments_at_all(self):
        result = reconcile(make_invoices(), pd.DataFrame(
            columns=["payment_id", "invoice_id", "payment_date", "amount_paid", "payment_method"]
        ))
        assert (result["status"] == STATUS_UNPAID).all()

    def test_as_of_date_affects_days_outstanding(self):
        early  = reconcile(make_invoices(), make_payments(), as_of=date(2025, 4, 1))
        late   = reconcile(make_invoices(), make_payments(), as_of=date(2026, 6, 12))
        # INV-003 (due 2025-03-31) should have more days in the late run
        e_days = early[early["invoice_id"] == "INV-003"]["days_outstanding"].iloc[0]
        l_days = late [late ["invoice_id"] == "INV-003"]["days_outstanding"].iloc[0]
        assert l_days > e_days


# ── filter helpers ─────────────────────────────────────────────────────────────

class TestFilters:
    def setup_method(self):
        self.df = reconcile(make_invoices(), make_payments())

    def test_filter_by_status_keeps_matching(self):
        result = filter_by_status(self.df, [STATUS_PAID])
        assert (result["status"] == STATUS_PAID).all()

    def test_filter_by_status_empty_list_returns_all(self):
        result = filter_by_status(self.df, [])
        assert len(result) == len(self.df)

    def test_filter_by_client(self):
        result = filter_by_client(self.df, ["ClientA"])
        assert (result["client"] == "ClientA").all()

    def test_filter_by_client_empty_returns_all(self):
        result = filter_by_client(self.df, [])
        assert len(result) == len(self.df)
