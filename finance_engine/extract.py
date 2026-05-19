"""Excel workbook inspection and extraction."""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from finance_engine.config import DATA_FILE_PATH
from finance_engine.transform import normalize_column_name


TRANSACTION_COLUMN_HINTS = {
    "date": {"date", "transaction_date", "posted_date", "created_date"},
    "amount": {"amount", "transaction_amount", "value", "debit", "credit"},
    "description": {"description", "memo", "details", "name", "payee", "merchant"},
    "category": {"category", "category_name", "type"},
}


def _require_workbook(path: Path) -> None:
    if not path.exists():
        raise FileNotFoundError(
            f"Excel dataset not found at {path}. Place a local Excel workbook there or pass --data-file/--data-dir."
        )


def inspect_workbook(file_path: Path = DATA_FILE_PATH) -> dict[str, dict[str, object]]:
    """Print and return workbook structure, sample rows, counts, and missing values."""
    _require_workbook(file_path)
    excel = pd.ExcelFile(file_path)
    summary: dict[str, dict[str, object]] = {}

    print(f"Workbook: {file_path}")
    print(f"Sheets: {', '.join(excel.sheet_names)}")

    for sheet_name in excel.sheet_names:
        df = pd.read_excel(file_path, sheet_name=sheet_name)
        missing = df.isna().sum().to_dict()
        summary[sheet_name] = {
            "columns": list(df.columns),
            "row_count": len(df),
            "missing_values": missing,
            "preview": df.head(5),
        }

        print(f"\nSheet: {sheet_name}")
        print(f"Rows: {len(df)}")
        print("Columns:")
        for column in df.columns:
            print(f"  - {column}")
        print("Missing values:")
        for column, count in missing.items():
            print(f"  - {column}: {count}")
        print("First 5 rows:")
        print(df.head(5).to_string(index=False))

    return summary


def read_workbook_sheets(file_path: Path = DATA_FILE_PATH) -> dict[str, pd.DataFrame]:
    """Read every worksheet into a dictionary of DataFrames."""
    _require_workbook(file_path)
    return pd.read_excel(file_path, sheet_name=None)


def choose_transaction_sheet(sheets: dict[str, pd.DataFrame]) -> str:
    """Pick the sheet that most resembles a transaction table."""
    if not sheets:
        raise ValueError("Workbook contains no sheets.")
    if len(sheets) == 1:
        return next(iter(sheets))

    scores: dict[str, int] = {}
    for sheet_name, df in sheets.items():
        normalized_columns = {normalize_column_name(column) for column in df.columns}
        score = 0
        for hints in TRANSACTION_COLUMN_HINTS.values():
            if normalized_columns.intersection(hints):
                score += 1
        score += min(len(df), 1000) // 100
        scores[sheet_name] = score

    return max(scores, key=scores.get)


def read_transaction_sheet(file_path: Path = DATA_FILE_PATH) -> tuple[str, pd.DataFrame]:
    """Read the most likely transaction sheet."""
    sheets = read_workbook_sheets(file_path)
    sheet_name = choose_transaction_sheet(sheets)
    return sheet_name, sheets[sheet_name]
