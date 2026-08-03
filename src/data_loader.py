"""Load and validate invoices and payments CSVs."""

from pathlib import Path

import pandas as pd

DATA_DIR = Path(__file__).parent.parent / "data"

INVOICE_COLUMNS = {"invoice_id", "client", "issue_date", "due_date", "amount"}
PAYMENT_COLUMNS = {"payment_id", "invoice_id", "payment_date", "amount_paid"}


def load_invoices(path=None) -> pd.DataFrame:
    path = path or DATA_DIR / "sample_invoices.csv"
    df = pd.read_csv(path, parse_dates=["issue_date", "due_date"])
    _validate(df, INVOICE_COLUMNS, "invoices")
    return df.sort_values("issue_date").reset_index(drop=True)


def load_payments(path=None) -> pd.DataFrame:
    path = path or DATA_DIR / "sample_payments.csv"
    df = pd.read_csv(path, parse_dates=["payment_date"])
    _validate(df, PAYMENT_COLUMNS, "payments")
    return df.sort_values("payment_date").reset_index(drop=True)


def _validate(df: pd.DataFrame, required: set, label: str) -> None:
    missing = required - set(df.columns)
    if missing:
        raise ValueError(f"[{label}] Missing columns: {sorted(missing)}")
    if df.empty:
        raise ValueError(f"[{label}] File is empty.")
