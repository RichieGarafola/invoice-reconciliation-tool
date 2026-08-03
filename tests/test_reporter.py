"""Tests for src/reporter.py"""

from datetime import date

import pandas as pd
import pytest

from src.reconciler import reconcile
from src.reporter import (
    portfolio_summary,
    status_summary,
    client_summary,
    aging_summary,
    discrepancy_report,
)


def make_invoices() -> pd.DataFrame:
    return pd.DataFrame({
        "invoice_id": ["INV-001", "INV-002", "INV-003", "INV-004", "INV-005"],
        "client":     ["Alpha",   "Beta",    "Alpha",   "Gamma",   "Beta"],
        "issue_date": pd.to_datetime(["2025-01-01"] * 5),
        "due_date":   pd.to_datetime(["2025-01-31", "2025-01-31",
                                      "2025-01-31", "2025-01-31", "2025-01-31"]),
        "amount":     [1000.0, 2000.0, 500.0, 750.0, 300.0],
        "description":["A"] * 5,
    })


def make_payments() -> pd.DataFrame:
    return pd.DataFrame({
        "payment_id":     ["PMT-001", "PMT-002", "PMT-003"],
        "invoice_id":     ["INV-001", "INV-002", "INV-002"],
        "payment_date":   pd.to_datetime(["2025-01-20", "2025-01-25", "2025-01-28"]),
        "amount_paid":    [1000.0, 1500.0, 600.0],   # INV-002 overpaid (2100 > 2000)
        "payment_method": ["ACH", "ACH", "Check"],
    })


def get_recon() -> pd.DataFrame:
    return reconcile(make_invoices(), make_payments(), as_of=date(2026, 6, 12))


# ── portfolio_summary ──────────────────────────────────────────────────────────

class TestPortfolioSummary:
    def test_returns_dict(self):
        assert isinstance(portfolio_summary(get_recon()), dict)

    def test_total_invoices(self):
        assert portfolio_summary(get_recon())["total_invoices"] == 5

    def test_total_invoiced_correct(self):
        s = portfolio_summary(get_recon())
        assert s["total_invoiced"] == pytest.approx(4550.0)

    def test_total_collected_correct(self):
        s = portfolio_summary(get_recon())
        # 1000 + 1500 + 600 = 3100
        assert s["total_collected"] == pytest.approx(3100.0)

    def test_collection_rate_range(self):
        s = portfolio_summary(get_recon())
        assert 0 <= s["collection_rate"] <= 1

    def test_count_paid(self):
        s = portfolio_summary(get_recon())
        assert s["count_paid"] == 1     # INV-001

    def test_count_overpaid(self):
        s = portfolio_summary(get_recon())
        assert s["count_overpaid"] == 1  # INV-002 (2100 paid on 2000)

    def test_count_unpaid(self):
        s = portfolio_summary(get_recon())
        assert s["count_unpaid"] == 3   # INV-003, INV-004, INV-005


# ── status_summary ─────────────────────────────────────────────────────────────

class TestStatusSummary:
    def test_returns_dataframe(self):
        assert isinstance(status_summary(get_recon()), pd.DataFrame)

    def test_has_required_columns(self):
        df = status_summary(get_recon())
        for col in ["status", "count", "total_invoiced", "total_paid"]:
            assert col in df.columns

    def test_count_sums_to_total(self):
        df = status_summary(get_recon())
        assert df["count"].sum() == 5


# ── client_summary ─────────────────────────────────────────────────────────────

class TestClientSummary:
    def test_returns_dataframe(self):
        assert isinstance(client_summary(get_recon()), pd.DataFrame)

    def test_one_row_per_client(self):
        df = client_summary(get_recon())
        assert len(df) == 3   # Alpha, Beta, Gamma

    def test_alpha_invoices(self):
        df = client_summary(get_recon())
        alpha = df[df["client"] == "Alpha"].iloc[0]
        assert alpha["invoices"] == 2
        assert alpha["total_invoiced"] == pytest.approx(1500.0)

    def test_collection_rate_in_range(self):
        df = client_summary(get_recon())
        assert (df["collection_rate"] >= 0).all()

    def test_sorted_by_outstanding_descending(self):
        df = client_summary(get_recon())
        assert df["outstanding"].is_monotonic_decreasing or \
               df["outstanding"].tolist() == sorted(df["outstanding"].tolist(), reverse=True)


# ── aging_summary ──────────────────────────────────────────────────────────────

class TestAgingSummary:
    def test_returns_dataframe(self):
        assert isinstance(aging_summary(get_recon()), pd.DataFrame)

    def test_excludes_paid_invoices(self):
        # Paid invoices should not appear in aging
        df = aging_summary(get_recon())
        # All outstanding should be for non-PAID invoices
        total_aging = df["outstanding"].sum()
        recon = get_recon()
        expected = recon.loc[recon["balance"] > 0, "balance"].sum()
        assert total_aging == pytest.approx(expected)

    def test_bucket_columns_present(self):
        df = aging_summary(get_recon())
        assert "aging_bucket" in df.columns
        assert "outstanding"  in df.columns
        assert "invoices"     in df.columns

    def test_no_negative_outstanding(self):
        df = aging_summary(get_recon())
        assert (df["outstanding"] >= 0).all()


# ── discrepancy_report ─────────────────────────────────────────────────────────

class TestDiscrepancyReport:
    def test_returns_dataframe(self):
        assert isinstance(discrepancy_report(get_recon()), pd.DataFrame)

    def test_excludes_paid(self):
        df = discrepancy_report(get_recon())
        assert "PAID" not in df["status"].values

    def test_includes_unpaid(self):
        df = discrepancy_report(get_recon())
        assert "UNPAID" in df["status"].values

    def test_includes_overpaid(self):
        df = discrepancy_report(get_recon())
        assert "OVERPAID" in df["status"].values

    def test_sorted_by_days_outstanding_descending(self):
        df = discrepancy_report(get_recon())
        if len(df) > 1:
            assert df["days_outstanding"].is_monotonic_decreasing or \
                   df["days_outstanding"].tolist() == sorted(
                       df["days_outstanding"].tolist(), reverse=True)

    def test_empty_when_all_paid(self):
        inv = make_invoices().iloc[:1].copy()
        pay = pd.DataFrame({
            "payment_id":     ["PMT-X"],
            "invoice_id":     ["INV-001"],
            "payment_date":   pd.to_datetime(["2025-01-20"]),
            "amount_paid":    [1000.0],
            "payment_method": ["ACH"],
        })
        recon = reconcile(inv, pay, as_of=date(2025, 2, 1))
        assert discrepancy_report(recon).empty
