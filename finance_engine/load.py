"""Load normalized transactions into SQLite."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pandas as pd
from sqlalchemy import text
from sqlalchemy.engine import Engine

from finance_engine.database import get_engine, initialize_database
from finance_engine.transform import TRANSACTION_COLUMNS


INSERT_TRANSACTION_SQL = """
INSERT INTO transactions (
    transaction_date, description, merchant, amount, transaction_type, category,
    subcategory, account_name, payment_method, notes, source_file, source_sheet,
    original_row_json, created_at
) VALUES (
    :transaction_date, :description, :merchant, :amount, :transaction_type, :category,
    :subcategory, :account_name, :payment_method, :notes, :source_file, :source_sheet,
    :original_row_json, :created_at
)
"""

DUPLICATE_CHECK_SQL = """
SELECT id
FROM transactions
WHERE transaction_date = :transaction_date
  AND description = :description
  AND amount = :amount
  AND transaction_type = :transaction_type
  AND category = :category
  AND COALESCE(account_name, '') = COALESCE(:account_name, '')
  AND COALESCE(source_file, '') = COALESCE(:source_file, '')
  AND COALESCE(source_sheet, '') = COALESCE(:source_sheet, '')
  AND COALESCE(original_row_json, '') = COALESCE(:original_row_json, '')
LIMIT 1
"""


def _db_value(value: Any) -> Any:
    if pd.isna(value):
        return None
    return value


def create_database_tables(engine: Engine | None = None) -> Engine:
    """Initialize tables and views."""
    return initialize_database(engine)


def refresh_dimension_tables(engine: Engine | None = None) -> None:
    """Rebuild category and account dimension counts from transactions."""
    engine = engine or get_engine()
    with engine.begin() as connection:
        connection.execute(text("DELETE FROM categories"))
        connection.execute(
            text(
                """
                INSERT INTO categories (name, transaction_type, total_transactions)
                SELECT
                    category,
                    CASE WHEN COUNT(DISTINCT transaction_type) = 1
                         THEN MAX(transaction_type)
                         ELSE NULL
                    END AS transaction_type,
                    COUNT(*) AS total_transactions
                FROM transactions
                GROUP BY category
                """
            )
        )

        connection.execute(text("DELETE FROM accounts"))
        connection.execute(
            text(
                """
                INSERT INTO accounts (name, total_transactions)
                SELECT account_name, COUNT(*) AS total_transactions
                FROM transactions
                GROUP BY account_name
                """
            )
        )


def reset_database_data(engine: Engine | None = None) -> None:
    """Clear pipeline data while keeping the schema and views in place."""
    engine = engine or get_engine()
    create_database_tables(engine)
    with engine.begin() as connection:
        for table in [
            "unusual_transactions",
            "recurring_expenses",
            "monthly_summaries",
            "categories",
            "accounts",
            "transactions",
            "import_batches",
        ]:
            connection.execute(text(f"DELETE FROM {table}"))


def insert_transactions(
    transactions_df: pd.DataFrame,
    source_file: str | Path | None = None,
    source_sheet: str | None = None,
    total_rows: int | None = None,
    engine: Engine | None = None,
) -> dict[str, int]:
    """Insert transactions, skip exact source duplicates, and record an import batch."""
    engine = engine or get_engine()
    create_database_tables(engine)

    if transactions_df.empty:
        imported_rows = 0
        skipped_rows = total_rows or 0
    else:
        missing_columns = [column for column in TRANSACTION_COLUMNS if column not in transactions_df.columns]
        if missing_columns:
            raise ValueError(f"Normalized transactions missing columns: {missing_columns}")

        imported_rows = 0
        with engine.begin() as connection:
            for record in transactions_df[TRANSACTION_COLUMNS].to_dict(orient="records"):
                params = {key: _db_value(value) for key, value in record.items()}
                duplicate = connection.execute(text(DUPLICATE_CHECK_SQL), params).first()
                if duplicate:
                    continue
                connection.execute(text(INSERT_TRANSACTION_SQL), params)
                imported_rows += 1

        skipped_rows = (total_rows or len(transactions_df)) - imported_rows

    imported_at = pd.Timestamp.utcnow().replace(microsecond=0).isoformat()
    with engine.begin() as connection:
        connection.execute(
            text(
                """
                INSERT INTO import_batches (
                    source_file, source_sheet, total_rows, imported_rows, skipped_rows, imported_at
                ) VALUES (
                    :source_file, :source_sheet, :total_rows, :imported_rows, :skipped_rows, :imported_at
                )
                """
            ),
            {
                "source_file": str(source_file) if source_file else "Unknown Source",
                "source_sheet": source_sheet,
                "total_rows": total_rows,
                "imported_rows": imported_rows,
                "skipped_rows": max(skipped_rows, 0),
                "imported_at": imported_at,
            },
        )

    refresh_dimension_tables(engine)
    return {
        "total_rows": total_rows or len(transactions_df),
        "imported_rows": imported_rows,
        "skipped_rows": max(skipped_rows, 0),
    }
