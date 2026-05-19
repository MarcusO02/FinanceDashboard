# Personal Finance Analytics Engine

A Python and SQL project that imports one or many local Excel workbooks, normalizes personal finance transactions, stores them in SQLite, runs analytics queries, detects recurring and unusual expenses, and exports multi-sheet Excel dashboards.

## Demo Data

The project includes 12 generated monthly Excel workbooks for local testing. They use SEK amounts, Swedish merchants, one source account, and explicit payment methods: Bank Transfer, Swish, Debit Card, and Credit Card. They are stored in:

```text
generated_test_data/
```

The files cover December 2024 through November 2025. The project does not require any external dataset download.

## Tech Stack

- Python 3.11+
- SQLite
- SQLAlchemy
- Pandas
- OpenPyXL
- XlsxWriter
- Pytest

## Features

- Inspect Excel workbook sheets, columns, first rows, row counts, and missing values.
- Import one Excel workbook, repeated `--data-file` inputs, or every workbook in a folder.
- Normalize inconsistent transaction data into a clean SQL schema.
- Store source file, source sheet, and original row JSON for auditability.
- Run SQL schema, views, and analytics query files.
- Generate monthly income, expenses, net savings, savings rate, category, account, and merchant analytics.
- Export reports for all selected data, one month, an explicit date range, or the latest N months.
- Detect recurring expenses by merchant, amount similarity, and timing pattern.
- Detect unusual spending by category using standard deviation and sparse-category fallback rules.
- Export formatted Excel dashboards with KPI cards, tables, filters, frozen panes, and charts.
- Includes realistic SEK-based generated monthly Excel files with Swedish merchants, one source account, and explicit payment methods for local testing.

## Project Architecture

```text
FinanceDashboard/
|-- finance_engine/          # Python package for ETL, analytics, detection, and export
|-- generated_test_data/     # Static generated SEK transaction workbooks
|-- sql/                     # SQLite schema, views, and analytics queries
|-- reports/                 # Generated Excel dashboards
|-- tests/                   # Pytest business logic tests
|-- main.py                  # CLI entrypoint
`-- requirements.txt
```

## Setup

```bash
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

The included generated data works immediately after dependency installation.

## Demo Report

A ready-made demo dashboard is included here:

```text
reports/demo_personal_finance_dashboard.xlsx
```

It was generated from all 12 bundled Swedish SEK workbooks in `generated_test_data/`.

## Dashboard Commands

The generated monthly workbooks are stored in:

```text
generated_test_data/
```

The files cover December 2024 through November 2025 and are committed as static demo data. Each workbook includes a `Payment Method` column using Bank Transfer, Swish, Debit Card, or Credit Card.

All dashboard commands use the same basic pattern:

```powershell
python main.py run-all --reset-db --data-dir <folder-with-excel-files> --report-path reports\<your_report_name>.xlsx
```

Use `--reset-db` when creating dashboards so each report starts from a clean SQLite database. This prevents previously imported files from affecting the current report.

`--report-path` is where you choose the report filename. For example, this:

```powershell
--report-path reports\my_april_dashboard.xlsx
```

creates:

```text
reports\my_april_dashboard.xlsx
```

Use clear filenames like `april_2026_dashboard.xlsx`, `last_3_months_dashboard.xlsx`, or `real_data_dashboard.xlsx`.

Create a dashboard for all generated months:

```powershell
python main.py run-all --reset-db --data-dir generated_test_data --report-path reports/generated_12_month_dashboard.xlsx
```

This imports every Excel file in `generated_test_data/` and writes one dashboard for the full December 2024 through November 2025 period. `--reset-db` clears previously imported rows first, which is useful when switching datasets.

Create a dashboard for one month:

```powershell
python main.py run-all --reset-db --data-dir generated_test_data --month 2025-11 --report-path reports/generated_2025_11_dashboard.xlsx
```

This imports the selected folder, filters the analysis to November 2025, and writes the dashboard to the filename after `--report-path`.

Create a dashboard for a selected date span:

```powershell
python main.py run-all --reset-db --data-dir generated_test_data --from-date 2025-09-01 --to-date 2025-11-30 --report-path reports/generated_2025_09_to_2025_11_dashboard.xlsx
```

This creates a dashboard for transactions between the two dates, inclusive.

Create a dashboard for the latest 3 months in the generated data:

```powershell
python main.py run-all --reset-db --data-dir generated_test_data --last-months 3 --report-path reports/generated_last_3_months_dashboard.xlsx
```

This finds the latest transaction date in the selected data and includes the latest 3 calendar months.

Create a dashboard from specific selected monthly files:

```powershell
python main.py run-all --reset-db --data-file "generated_test_data/personal_transactions_2025-09.xlsx" --data-file "generated_test_data/personal_transactions_2025-10.xlsx" --data-file "generated_test_data/personal_transactions_2025-11.xlsx" --report-path reports/selected_months_dashboard.xlsx
```

This includes only the files named with `--data-file`. Use this when you want exact control over which monthly workbooks are included.

## Real Data Folder

Use `real_data/` for private bank exports or real transaction workbooks. The folder is included as a placeholder, but its contents are ignored by git so private files are not committed.

```powershell
python main.py run-all --reset-db --data-dir real_data --report-path reports/real_data_dashboard.xlsx
```

## How Selection Works

- `--data-file` can be repeated and includes only those workbooks.
- `--data-dir` imports matching Excel files from a folder.
- `--pattern` changes the folder glob, defaulting to `*.xlsx`.
- `--month YYYY-MM` filters the report and detections to one calendar month.
- `--last-months N` uses the latest transaction date in the selected files and includes the latest N calendar months.
- `--from-date` and `--to-date` define an explicit report window.
- `--report-path` writes a separate Excel report instead of overwriting the default report.
- `--reset-db` clears existing imported rows before importing the selected files. Use it for normal dashboard runs so each report is reproducible.

## SQL Schema

The SQLite database contains:

- `import_batches`: file-level import metadata.
- `transactions`: normalized transaction facts with source row JSON.
- `categories`: category dimension and transaction counts.
- `accounts`: account dimension and transaction counts.
- `monthly_summaries`: persisted monthly income, expenses, savings, and count metrics.
- `recurring_expenses`: recurring expense detection output.
- `unusual_transactions`: unusual spending detection output.

The `sql/views.sql` file defines reusable SQL views for monthly summaries, category spending, top merchants, and account summaries. The `sql/analytics_queries.sql` file stores named analytics queries for reproducibility.

## Recurring Expense Detection

Recurring detection uses expense transactions from the selected files and selected report window. It groups by normalized merchant and requires at least two transactions. Amounts are considered similar when they are within 10 percent of the merchant average.

- Monthly: average gap between 25 and 35 days.
- Weekly: average gap between 6 and 8 days.
- Irregular: repeated merchant without a regular monthly or weekly gap.

Confidence is high for at least three similar transactions with monthly or weekly timing, medium for repeated similar amounts, and low for repeated merchants with weak timing or amount consistency.

## Unusual Spending Detection

Unusual spending detection uses expense transactions from the selected files and selected report window. For each category, the engine calculates average amount and standard deviation. It flags transactions more than two standard deviations above the category average and at least 25 percent above the category average. This avoids flagging small changes in stable recurring expenses such as rent. If a category has too few transactions, it uses a simpler rule: amount greater than two times the category average.

## Testing

```bash
python -m pytest
```

Tests cover amount normalization, transaction type derivation, category defaults, savings rate calculation, recurring expense detection, and anomaly detection.
