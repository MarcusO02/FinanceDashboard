"""Database helpers for SQLite and SQL-backed analytics."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pandas as pd
from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine

from finance_engine.config import ANALYTICS_SQL_PATH, DB_PATH, SCHEMA_SQL_PATH, VIEWS_SQL_PATH


def get_engine(db_path: Path = DB_PATH) -> Engine:
    """Create a SQLAlchemy engine for the SQLite database."""
    db_path.parent.mkdir(parents=True, exist_ok=True)
    return create_engine(f"sqlite:///{db_path.as_posix()}", future=True)


def execute_sql_file(engine: Engine, sql_path: Path) -> None:
    """Execute a SQL file that may contain multiple SQLite statements."""
    sql = sql_path.read_text(encoding="utf-8")
    raw_connection = engine.raw_connection()
    try:
        raw_connection.executescript(sql)
        raw_connection.commit()
    finally:
        raw_connection.close()


def initialize_database(engine: Engine | None = None) -> Engine:
    """Create tables and views from SQL files."""
    engine = engine or get_engine()
    execute_sql_file(engine, SCHEMA_SQL_PATH)
    execute_sql_file(engine, VIEWS_SQL_PATH)
    return engine


def read_sql_df(sql: str, engine: Engine | None = None, params: dict[str, Any] | None = None) -> pd.DataFrame:
    """Read a SQL query into a pandas DataFrame."""
    engine = engine or get_engine()
    with engine.connect() as connection:
        return pd.read_sql_query(text(sql), connection, params=params)


def execute_statement(
    sql: str, engine: Engine | None = None, params: dict[str, Any] | None = None
) -> None:
    """Execute one SQL statement inside a transaction."""
    engine = engine or get_engine()
    with engine.begin() as connection:
        connection.execute(text(sql), params or {})


def load_named_sql_queries(sql_path: Path = ANALYTICS_SQL_PATH) -> dict[str, str]:
    """Parse SQL snippets declared as '-- name: query_name' blocks."""
    queries: dict[str, list[str]] = {}
    current_name: str | None = None

    for line in sql_path.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if stripped.lower().startswith("-- name:"):
            current_name = stripped.split(":", 1)[1].strip()
            queries[current_name] = []
            continue
        if current_name:
            queries[current_name].append(line)

    return {
        name: "\n".join(lines).strip().rstrip(";")
        for name, lines in queries.items()
        if "\n".join(lines).strip()
    }
