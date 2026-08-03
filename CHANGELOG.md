# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/).

## [1.0.0] - 2026-07-02

### Added

- Invoice-to-payment reconciliation with four-status classification: PAID, PARTIAL, UNPAID, OVERPAID
- $0.01 payment tolerance boundary to handle float rounding in payment records
- Accounts receivable aging schedule with five standard buckets: Current, 1–30, 31–60, 61–90, 90+ Days
- Configurable `as_of` date parameter for reproducible aging calculations
- Portfolio-level KPI summary: total invoiced, collected, outstanding, collection rate, status counts
- Per-client receivables breakdown with collection rate, sorted by outstanding balance descending
- Discrepancy report isolating PARTIAL, UNPAID, and OVERPAID invoices, sorted by days past due
- Interactive status and client sidebar filters applied across all five tabs simultaneously
- Five-tab Streamlit dashboard: Reconciliation Table, Discrepancies, Aging Report, Client Summary, Charts
- Four Plotly chart types: status donut (by invoice value), top clients by outstanding (horizontal bar), monthly invoiced vs collected trend (Bar + Scatter overlay), aging bar chart
- CSV export on Reconciliation Table, Discrepancies, and Client Summary tabs
- Toggle between bundled sample data and user-uploaded CSV files
- Required-column validation with descriptive error messages on invalid input files
- Sample data: 35 federal contractor invoices across 12 government agency clients; 33 payment records
- GitHub Actions CI workflow (Python 3.11, ubuntu-latest, pytest)
- MIT License
- Public API via `src/__init__.py`: 16 exports (10 functions, 6 constants)
- Architecture, testing, and data dictionary documentation in `docs/`
