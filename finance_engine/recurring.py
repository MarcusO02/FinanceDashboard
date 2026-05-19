"""Recurring expense detection."""

from __future__ import annotations

import re

import pandas as pd
from sqlalchemy import text
from sqlalchemy.engine import Engine

from finance_engine.database import get_engine, read_sql_df


RECURRING_COLUMNS = [
    "merchant",
    "category",
    "average_amount",
    "frequency",
    "transaction_count",
    "last_seen_date",
    "confidence",
    "explanation",
]


def normalize_merchant_key(value: object) -> str:
    """Create a stable grouping key for merchant names."""
    text_value = "" if pd.isna(value) else str(value).lower().strip()
    text_value = re.sub(r"[^a-z0-9]+", " ", text_value)
    return re.sub(r"\s+", " ", text_value).strip()


def _amounts_are_similar(amounts: pd.Series) -> bool:
    average = float(amounts.mean())
    if average <= 0:
        return False
    max_deviation = float((amounts - average).abs().max())
    return max_deviation <= average * 0.10


def _frequency_from_gaps(dates: pd.Series) -> tuple[str, float | None]:
    sorted_dates = pd.to_datetime(dates).sort_values()
    gaps = sorted_dates.diff().dropna().dt.days
    if gaps.empty:
        return "Irregular", None
    average_gap = float(gaps.mean())
    if 25 <= average_gap <= 35:
        return "Monthly", average_gap
    if 6 <= average_gap <= 8:
        return "Weekly", average_gap
    return "Irregular", average_gap


def detect_recurring_expenses(transactions: pd.DataFrame) -> pd.DataFrame:
    """Detect repeated expense merchants and classify frequency/confidence."""
    if transactions.empty:
        return pd.DataFrame(columns=RECURRING_COLUMNS)

    expenses = transactions[transactions["transaction_type"].str.upper() == "EXPENSE"].copy()
    if expenses.empty:
        return pd.DataFrame(columns=RECURRING_COLUMNS)

    expenses["merchant_key"] = expenses["merchant"].apply(normalize_merchant_key)
    expenses = expenses[expenses["merchant_key"] != ""]
    records: list[dict[str, object]] = []

    for _, group in expenses.groupby("merchant_key"):
        group = group.sort_values("transaction_date")
        if len(group) < 2:
            continue

        amounts = pd.to_numeric(group["amount"], errors="coerce").dropna()
        if amounts.empty:
            continue

        similar_amounts = _amounts_are_similar(amounts)
        frequency, average_gap = _frequency_from_gaps(group["transaction_date"])
        transaction_count = int(len(group))

        if transaction_count >= 3 and similar_amounts and frequency in {"Monthly", "Weekly"}:
            confidence = "High"
        elif transaction_count >= 2 and similar_amounts:
            confidence = "Medium"
        else:
            confidence = "Low"

        merchant = group["merchant"].mode().iloc[0]
        category = group["category"].mode().iloc[0] if "category" in group else None
        explanation_parts = [f"{transaction_count} transactions"]
        if average_gap is not None:
            explanation_parts.append(f"average gap {average_gap:.1f} days")
        explanation_parts.append("similar amounts" if similar_amounts else "variable amounts")

        records.append(
            {
                "merchant": merchant,
                "category": category,
                "average_amount": round(float(amounts.mean()), 2),
                "frequency": frequency,
                "transaction_count": transaction_count,
                "last_seen_date": pd.to_datetime(group["transaction_date"]).max().date().isoformat(),
                "confidence": confidence,
                "explanation": "; ".join(explanation_parts),
            }
        )

    result = pd.DataFrame(records, columns=RECURRING_COLUMNS)
    if not result.empty:
        confidence_order = pd.CategoricalDtype(["High", "Medium", "Low"], ordered=True)
        result["confidence_sort"] = result["confidence"].astype(confidence_order)
        result = (
            result.sort_values(["confidence_sort", "average_amount"], ascending=[True, False])
            .drop(columns=["confidence_sort"])
            .reset_index(drop=True)
        )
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


def load_expense_transactions(
    engine: Engine | None = None,
    start_date: str | None = None,
    end_date: str | None = None,
    source_files: list[str] | None = None,
) -> pd.DataFrame:
    """Load transaction fields needed for recurring detection."""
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


def save_recurring_expenses(recurring_df: pd.DataFrame, engine: Engine | None = None) -> None:
    """Persist recurring expense candidates."""
    engine = engine or get_engine()
    with engine.begin() as connection:
        connection.execute(text("DELETE FROM recurring_expenses"))
        for record in recurring_df[RECURRING_COLUMNS].to_dict(orient="records"):
            connection.execute(
                text(
                    """
                    INSERT INTO recurring_expenses (
                        merchant, category, average_amount, frequency, transaction_count,
                        last_seen_date, confidence, explanation
                    ) VALUES (
                        :merchant, :category, :average_amount, :frequency, :transaction_count,
                        :last_seen_date, :confidence, :explanation
                    )
                    """
                ),
                record,
            )


def detect_and_save_recurring_expenses(
    engine: Engine | None = None,
    start_date: str | None = None,
    end_date: str | None = None,
    source_files: list[str] | None = None,
) -> pd.DataFrame:
    """Run recurring detection from SQLite and save results."""
    engine = engine or get_engine()
    recurring = detect_recurring_expenses(
        load_expense_transactions(engine, start_date, end_date, source_files)
    )
    save_recurring_expenses(recurring, engine)
    return recurring
