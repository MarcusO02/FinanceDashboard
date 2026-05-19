"""Unusual spending detection."""

from __future__ import annotations

import pandas as pd
from sqlalchemy import text
from sqlalchemy.engine import Engine

from finance_engine.database import get_engine, read_sql_df


ANOMALY_COLUMNS = [
    "transaction_id",
    "transaction_date",
    "merchant",
    "category",
    "amount",
    "category_average",
    "difference_amount",
    "reason",
]

MIN_STANDARD_DEVIATION_LIFT = 0.25


def detect_unusual_transactions(transactions: pd.DataFrame) -> pd.DataFrame:
    """Flag unusually large expenses by category."""
    if transactions.empty:
        return pd.DataFrame(columns=ANOMALY_COLUMNS)

    expenses = transactions[transactions["transaction_type"].str.upper() == "EXPENSE"].copy()
    if expenses.empty:
        return pd.DataFrame(columns=ANOMALY_COLUMNS)

    expenses["amount"] = pd.to_numeric(expenses["amount"], errors="coerce")
    expenses = expenses.dropna(subset=["amount"])

    records: list[dict[str, object]] = []
    for category, group in expenses.groupby("category", dropna=False):
        category_average = float(group["amount"].mean())
        category_std = float(group["amount"].std(ddof=0)) if len(group) > 1 else 0.0

        if len(group) < 4 or category_std == 0:
            threshold = category_average * 2
            flagged = group[group["amount"] > threshold]
            reason = f"Amount is more than 2x category average ({category_average:.2f} SEK)"
        else:
            threshold = category_average + (2 * category_std)
            material_threshold = category_average * (1 + MIN_STANDARD_DEVIATION_LIFT)
            flagged = group[(group["amount"] > threshold) & (group["amount"] >= material_threshold)]
            reason = (
                f"Amount is more than 2 standard deviations above "
                f"category average ({category_average:.2f} SEK) and at least "
                f"{MIN_STANDARD_DEVIATION_LIFT:.0%} above average"
            )

        for _, row in flagged.iterrows():
            transaction_id = row.get("id", row.get("transaction_id"))
            if pd.isna(transaction_id):
                transaction_id = None
            elif transaction_id is not None:
                transaction_id = int(transaction_id)

            records.append(
                {
                    "transaction_id": transaction_id,
                    "transaction_date": row["transaction_date"],
                    "merchant": row.get("merchant"),
                    "category": category,
                    "amount": round(float(row["amount"]), 2),
                    "category_average": round(category_average, 2),
                    "difference_amount": round(float(row["amount"]) - category_average, 2),
                    "reason": reason,
                }
            )

    result = pd.DataFrame(records, columns=ANOMALY_COLUMNS)
    if not result.empty:
        result = result.sort_values("difference_amount", ascending=False).reset_index(drop=True)
    return result


def _build_transaction_filters(
    start_date: str | None = None,
    end_date: str | None = None,
    source_files: list[str] | None = None,
) -> tuple[str, dict[str, object]]:
    conditions = ["transaction_type = 'EXPENSE'"]
    params: dict[str, object] = {}
    if start_date:
        conditions.append("transaction_date >= :start_date")
        params["start_date"] = start_date
    if end_date:
        conditions.append("transaction_date <= :end_date")
        params["end_date"] = end_date
    if source_files:
        placeholders = []
        for index, source_file in enumerate(source_files):
            key = f"source_file_{index}"
            placeholders.append(f":{key}")
            params[key] = source_file
        conditions.append(f"source_file IN ({', '.join(placeholders)})")
    return " AND ".join(conditions), params


def load_transactions_for_anomalies(
    engine: Engine | None = None,
    start_date: str | None = None,
    end_date: str | None = None,
    source_files: list[str] | None = None,
) -> pd.DataFrame:
    """Load transaction fields needed for anomaly detection."""
    where_clause, params = _build_transaction_filters(start_date, end_date, source_files)
    return read_sql_df(
        f"""
        SELECT id, transaction_date, merchant, category, amount, transaction_type
        FROM transactions
        WHERE {where_clause}
        """,
        engine or get_engine(),
        params,
    )


def save_unusual_transactions(anomalies_df: pd.DataFrame, engine: Engine | None = None) -> None:
    """Persist unusual transaction rows."""
    engine = engine or get_engine()
    with engine.begin() as connection:
        connection.execute(text("DELETE FROM unusual_transactions"))
        for record in anomalies_df[ANOMALY_COLUMNS].to_dict(orient="records"):
            connection.execute(
                text(
                    """
                    INSERT INTO unusual_transactions (
                        transaction_id, transaction_date, merchant, category, amount,
                        category_average, difference_amount, reason
                    ) VALUES (
                        :transaction_id, :transaction_date, :merchant, :category, :amount,
                        :category_average, :difference_amount, :reason
                    )
                    """
                ),
                record,
            )


def detect_and_save_unusual_transactions(
    engine: Engine | None = None,
    start_date: str | None = None,
    end_date: str | None = None,
    source_files: list[str] | None = None,
) -> pd.DataFrame:
    """Run anomaly detection from SQLite and save results."""
    engine = engine or get_engine()
    anomalies = detect_unusual_transactions(
        load_transactions_for_anomalies(engine, start_date, end_date, source_files)
    )
    save_unusual_transactions(anomalies, engine)
    return anomalies
