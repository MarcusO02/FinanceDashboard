"""Project configuration and path handling."""

from __future__ import annotations

from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]


def resolve_project_path(value: str | Path) -> Path:
    """Resolve relative config values from the project root."""
    path = Path(value)
    if path.is_absolute():
        return path
    return PROJECT_ROOT / path


DEFAULT_DATA_DIR = resolve_project_path("generated_test_data")
DATA_FILE_PATH = resolve_project_path("generated_test_data/personal_transactions_2025-11.xlsx")
DB_PATH = resolve_project_path("personal_finance.db")
REPORT_PATH = resolve_project_path("reports/personal_finance_analytics_dashboard.xlsx")

SQL_DIR = PROJECT_ROOT / "sql"
SCHEMA_SQL_PATH = SQL_DIR / "schema.sql"
VIEWS_SQL_PATH = SQL_DIR / "views.sql"
ANALYTICS_SQL_PATH = SQL_DIR / "analytics_queries.sql"

REPORT_SOURCE_NOTE = "Source: selected local Excel transaction files"
