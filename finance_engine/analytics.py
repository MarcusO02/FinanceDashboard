"""SQL analytics and summary persistence."""

from __future__ import annotations

from typing import Any

import pandas as pd
from sqlalchemy import text
from sqlalchemy.engine import Engine

from finance_engine.database import get_engine, load_named_sql_queries, read_sql_df


def calculate_savings_rate(income: float, expenses: float) -> float:
    """Calculate savings rate as net savings divided by income."""
    if income <= 0:
        return 0.0
    return (income - expenses) / income


def generate_monthly_summaries(engine: Engine | None = None) -> pd.DataFrame:
    """Aggregate transactions into monthly_summaries."""
    engine = engine or get_engine()
    monthly = read_sql_df(
        """
        SELECT
            strftime('%Y-%m', transaction_date) AS month,
            SUM(CASE WHEN transaction_type = 'INCOME' THEN amount ELSE 0 END) AS income,
            SUM(CASE WHEN transaction_type = 'EXPENSE' THEN amount ELSE 0 END) AS expenses,
            COUNT(*) AS transaction_count
        FROM transactions
        GROUP BY strftime('%Y-%m', transaction_date)
        ORDER BY month
        """,
        engine,
    )

    if monthly.empty:
        with engine.begin() as connection:
            connection.execute(text("DELETE FROM monthly_summaries"))
        return monthly

    monthly["net_savings"] = monthly["income"] - monthly["expenses"]
    monthly["savings_rate"] = monthly.apply(
        lambda row: calculate_savings_rate(float(row["income"]), float(row["expenses"])), axis=1
    )

    with engine.begin() as connection:
        connection.execute(text("DELETE FROM monthly_summaries"))
        for record in monthly.to_dict(orient="records"):
            connection.execute(
                text(
                    """
                    INSERT INTO monthly_summaries (
                        month, income, expenses, net_savings, savings_rate, transaction_count
                    ) VALUES (
                        :month, :income, :expenses, :net_savings, :savings_rate, :transaction_count
                    )
                    """
                ),
                record,
            )

    return monthly


def run_sql_analytics(engine: Engine | None = None) -> dict[str, pd.DataFrame]:
    """Run named SQL queries from sql/analytics_queries.sql."""
    engine = engine or get_engine()
    queries = load_named_sql_queries()
    return {name: read_sql_df(query, engine) for name, query in queries.items()}


def run_analytics(engine: Engine | None = None) -> dict[str, Any]:
    """Generate persisted summaries and return all SQL query outputs."""
    engine = engine or get_engine()
    monthly = generate_monthly_summaries(engine)
    query_results = run_sql_analytics(engine)
    return {"monthly_summaries": monthly, "queries": query_results}
