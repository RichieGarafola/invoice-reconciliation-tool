"""
Summary reports built from the reconciled DataFrame.
"""

import pandas as pd

from src.reconciler import AGING_BUCKETS, STATUS_PAID, STATUS_PARTIAL, STATUS_UNPAID, STATUS_OVERPAID


def portfolio_summary(df: pd.DataFrame) -> dict:
    """Top-level KPIs for the entire invoice portfolio."""
    total_invoiced  = df["amount"].sum()
    total_collected = df["total_paid"].sum()
    total_outstanding = df.loc[df["balance"] > 0, "balance"].sum()
    collection_rate = total_collected / total_invoiced if total_invoiced else 0

    return {
        "total_invoices":    len(df),
        "total_invoiced":    total_invoiced,
        "total_collected":   total_collected,
        "total_outstanding": total_outstanding,
        "collection_rate":   collection_rate,
        "count_paid":        int((df["status"] == STATUS_PAID).sum()),
        "count_partial":     int((df["status"] == STATUS_PARTIAL).sum()),
        "count_unpaid":      int((df["status"] == STATUS_UNPAID).sum()),
        "count_overpaid":    int((df["status"] == STATUS_OVERPAID).sum()),
    }


def status_summary(df: pd.DataFrame) -> pd.DataFrame:
    """Count and dollar value by status."""
    return (
        df.groupby("status")
        .agg(
            count         =("invoice_id", "count"),
            total_invoiced=("amount",     "sum"),
            total_paid    =("total_paid", "sum"),
            balance       =("balance",    "sum"),
        )
        .reset_index()
        .sort_values("total_invoiced", ascending=False)
    )


def client_summary(df: pd.DataFrame) -> pd.DataFrame:
    """Per-client receivables breakdown."""
    agg = (
        df.groupby("client")
        .agg(
            invoices      =("invoice_id", "count"),
            total_invoiced=("amount",     "sum"),
            total_paid    =("total_paid", "sum"),
            outstanding   =("balance",    lambda s: s.clip(lower=0).sum()),
        )
        .reset_index()
    )
    agg["collection_rate"] = agg["total_paid"] / agg["total_invoiced"]
    return agg.sort_values("outstanding", ascending=False).reset_index(drop=True)


def aging_summary(df: pd.DataFrame) -> pd.DataFrame:
    """Outstanding balance grouped by aging bucket (excludes PAID invoices)."""
    open_df = df[df["status"] != STATUS_PAID].copy()
    bucket_order = ["Current", "1-30 Days", "31-60 Days", "61-90 Days", "90+ Days"]
    agg = (
        open_df.groupby("aging_bucket")
        .agg(
            invoices   =("invoice_id", "count"),
            outstanding=("balance",    lambda s: s.clip(lower=0).sum()),
        )
        .reindex(bucket_order)
        .fillna(0)
        .reset_index()
    )
    agg["invoices"] = agg["invoices"].astype(int)
    return agg


def discrepancy_report(df: pd.DataFrame) -> pd.DataFrame:
    """Return invoices that need attention: PARTIAL, UNPAID, or OVERPAID."""
    mask = df["status"].isin([STATUS_PARTIAL, STATUS_UNPAID, STATUS_OVERPAID])
    cols = ["invoice_id", "client", "due_date", "amount",
            "total_paid", "balance", "status", "days_outstanding", "aging_bucket"]
    return (
        df.loc[mask, [c for c in cols if c in df.columns]]
        .sort_values("days_outstanding", ascending=False)
        .reset_index(drop=True)
    )
