"""
Core reconciliation logic.

Matches invoices to payments, classifies each invoice status,
and computes balance and aging.
"""

from datetime import date

import pandas as pd

TOLERANCE = 0.01   # cents tolerance for "fully paid"

STATUS_PAID      = "PAID"
STATUS_PARTIAL   = "PARTIAL"
STATUS_UNPAID    = "UNPAID"
STATUS_OVERPAID  = "OVERPAID"

# Aging bucket labels (in display order)
AGING_BUCKETS = ["Current", "1-30 Days", "31-60 Days", "61-90 Days", "90+ Days"]

STATUS_COLOR = {
    STATUS_PAID:     "#2ECC71",
    STATUS_PARTIAL:  "#F39C12",
    STATUS_UNPAID:   "#E74C3C",
    STATUS_OVERPAID: "#9B59B6",
}


def reconcile(
    invoices: pd.DataFrame,
    payments: pd.DataFrame,
    as_of: date | None = None,
) -> pd.DataFrame:
    """
    Join invoices with aggregated payments and classify each invoice.

    Returns an enriched DataFrame with columns:
      invoice_id, client, issue_date, due_date, amount, description,
      total_paid, balance, status, days_outstanding, aging_bucket,
      payment_count, last_payment_date
    """
    as_of = as_of or date.today()

    # Aggregate payments per invoice
    pay_agg = (
        payments.groupby("invoice_id")
        .agg(
            total_paid      =("amount_paid",    "sum"),
            payment_count   =("payment_id",     "count"),
            last_payment_date=("payment_date",  "max"),
        )
        .reset_index()
    )

    df = invoices.merge(pay_agg, on="invoice_id", how="left")
    df["total_paid"]       = df["total_paid"].fillna(0.0)
    df["payment_count"]    = df["payment_count"].fillna(0).astype(int)

    df["balance"]          = df["amount"] - df["total_paid"]
    df["status"]           = df.apply(_classify_row, axis=1)
    df["days_outstanding"] = df.apply(lambda r: _days_outstanding(r, as_of), axis=1)
    df["aging_bucket"]     = df.apply(lambda r: _aging_bucket(r, as_of), axis=1)

    return df.reset_index(drop=True)


def _classify_row(row: pd.Series) -> str:
    paid   = row["total_paid"]
    amount = row["amount"]
    if paid == 0:
        return STATUS_UNPAID
    if paid > amount + TOLERANCE:
        return STATUS_OVERPAID
    if paid >= amount - TOLERANCE:
        return STATUS_PAID
    return STATUS_PARTIAL


def _days_outstanding(row: pd.Series, as_of: date) -> int:
    """Days past due date (0 for current/paid on time, negative = still current)."""
    due = row["due_date"]
    if pd.isna(due):
        return 0
    due_date = due.date() if hasattr(due, "date") else due
    return max(0, (as_of - due_date).days)


def _aging_bucket(row: pd.Series, as_of: date) -> str:
    if row["status"] == STATUS_PAID:
        return "Paid"
    days = row["days_outstanding"]
    if days == 0:
        return "Current"
    if days <= 30:
        return "1-30 Days"
    if days <= 60:
        return "31-60 Days"
    if days <= 90:
        return "61-90 Days"
    return "90+ Days"


def filter_by_status(df: pd.DataFrame, statuses: list[str]) -> pd.DataFrame:
    if not statuses:
        return df
    return df[df["status"].isin(statuses)].reset_index(drop=True)


def filter_by_client(df: pd.DataFrame, clients: list[str]) -> pd.DataFrame:
    if not clients:
        return df
    return df[df["client"].isin(clients)].reset_index(drop=True)
