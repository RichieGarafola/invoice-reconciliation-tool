"""
Generate sample invoices and payments CSVs for demo/testing.
Run once: python scripts/generate_sample_data.py
"""

import csv
import random
from datetime import date, timedelta
from pathlib import Path

random.seed(7)

DATA_DIR = Path(__file__).parent.parent / "data"

CLIENTS = [
    "DoD Cyber Division",
    "VA Health Analytics",
    "DHS IT Modernization",
    "GSA Cloud Services",
    "Treasury FMS",
    "OPM HR Support",
    "DOE Budget Analytics",
    "USDA Data Platform",
    "HHS Interoperability",
    "NASA Systems Integration",
    "DoS Digital Services",
    "SBA Grants Management",
]

DESCRIPTIONS = [
    "Systems integration consulting",
    "Data analytics platform support",
    "Cybersecurity assessment",
    "Cloud migration services",
    "IT modernization advisory",
    "Program management support",
    "Software development services",
    "Training and documentation",
    "Network infrastructure review",
    "Compliance audit support",
]

PAYMENT_METHODS = ["ACH", "Check", "Wire Transfer", "EFT"]

TODAY = date(2026, 6, 12)


def random_date(start: date, end: date) -> date:
    delta = (end - start).days
    return start + timedelta(days=random.randint(0, delta))


# ── Build invoices ─────────────────────────────────────────────────────────────
invoices = []
for i in range(1, 36):
    issue = random_date(date(2025, 1, 1), date(2026, 3, 31))
    due   = issue + timedelta(days=random.choice([30, 45, 60, 90]))
    amt   = round(random.choice([
        random.uniform(12_000, 45_000),
        random.uniform(50_000, 150_000),
        random.uniform(180_000, 400_000),
    ]), 2)
    invoices.append({
        "invoice_id":  f"INV-2025-{i:04d}",
        "client":       random.choice(CLIENTS),
        "issue_date":   issue.isoformat(),
        "due_date":     due.isoformat(),
        "amount":       amt,
        "description":  random.choice(DESCRIPTIONS),
    })

invoices.sort(key=lambda r: r["issue_date"])

# ── Build payments keyed to invoices ──────────────────────────────────────────
payments = []
pid = 1

for inv in invoices:
    inv_id  = inv["invoice_id"]
    amount  = inv["amount"]
    due     = date.fromisoformat(inv["due_date"])
    issue   = date.fromisoformat(inv["issue_date"])

    fate = random.random()

    if fate < 0.40:
        # Fully paid (single payment)
        pay_date = random_date(issue, min(due + timedelta(days=10), TODAY))
        payments.append({
            "payment_id":     f"PMT-{pid:05d}",
            "invoice_id":     inv_id,
            "payment_date":   pay_date.isoformat(),
            "amount_paid":    amount,
            "payment_method": random.choice(PAYMENT_METHODS),
        })
        pid += 1

    elif fate < 0.55:
        # Split into 2 payments (both complete the invoice)
        split = round(amount * random.uniform(0.4, 0.65), 2)
        for part, amt_part in [(1, split), (2, round(amount - split, 2))]:
            pay_date = random_date(issue + timedelta(days=part * 15),
                                   min(due + timedelta(days=20), TODAY))
            payments.append({
                "payment_id":     f"PMT-{pid:05d}",
                "invoice_id":     inv_id,
                "payment_date":   pay_date.isoformat(),
                "amount_paid":    amt_part,
                "payment_method": random.choice(PAYMENT_METHODS),
            })
            pid += 1

    elif fate < 0.65:
        # Partial payment only
        paid = round(amount * random.uniform(0.25, 0.75), 2)
        pay_date = random_date(issue, min(due + timedelta(days=15), TODAY))
        payments.append({
            "payment_id":     f"PMT-{pid:05d}",
            "invoice_id":     inv_id,
            "payment_date":   pay_date.isoformat(),
            "amount_paid":    paid,
            "payment_method": random.choice(PAYMENT_METHODS),
        })
        pid += 1

    elif fate < 0.68:
        # Overpaid (client sent too much)
        overage = round(amount + random.uniform(50, 500), 2)
        pay_date = random_date(issue, min(due + timedelta(days=5), TODAY))
        payments.append({
            "payment_id":     f"PMT-{pid:05d}",
            "invoice_id":     inv_id,
            "payment_date":   pay_date.isoformat(),
            "amount_paid":    overage,
            "payment_method": random.choice(PAYMENT_METHODS),
        })
        pid += 1

    # else: UNPAID — no payment row added

# ── Write CSVs ─────────────────────────────────────────────────────────────────
inv_fields = ["invoice_id", "client", "issue_date", "due_date", "amount", "description"]
pay_fields = ["payment_id", "invoice_id", "payment_date", "amount_paid", "payment_method"]

with open(DATA_DIR / "sample_invoices.csv", "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=inv_fields)
    w.writeheader(); w.writerows(invoices)

with open(DATA_DIR / "sample_payments.csv", "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=pay_fields)
    w.writeheader(); w.writerows(payments)

statuses = {"PAID": 0, "PARTIAL": 0, "UNPAID": 0, "OVERPAID": 0}
pay_map = {}
for p in payments:
    pay_map.setdefault(p["invoice_id"], 0)
    pay_map[p["invoice_id"]] += p["amount_paid"]
for inv in invoices:
    paid = pay_map.get(inv["invoice_id"], 0)
    if paid == 0:
        statuses["UNPAID"] += 1
    elif paid > inv["amount"] + 0.01:
        statuses["OVERPAID"] += 1
    elif paid >= inv["amount"] - 0.01:
        statuses["PAID"] += 1
    else:
        statuses["PARTIAL"] += 1

print(f"Invoices: {len(invoices)} | Payments: {len(payments)}")
print("Status breakdown:", statuses)
