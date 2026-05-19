# Generated Data

This folder contains static generated monthly Excel workbooks that mimic Swedish personal finance exports from one bank account.

These files use SEK amounts and Swedish merchants such as ICA, Coop, Willys, Hemköp, SL, Telia, Vattenfall, Apotea, Elgiganten, and Stockholm Bostäder.

Each workbook uses `Swedbank Privatkonto` as the source account and includes a `Payment Method` column with one of: Bank Transfer, Swish, Debit Card, or Credit Card.

The files cover December 2024 through November 2025. They are included so the project can be tested without private financial data. There is intentionally no CLI command for creating more generated data.

Use them like this:

```powershell
python main.py run-all --reset-db --data-dir generated_test_data --report-path reports\generated_12_month_dashboard.xlsx
```
