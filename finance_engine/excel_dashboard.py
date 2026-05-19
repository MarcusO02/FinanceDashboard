"""Excel dashboard export using XlsxWriter."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pandas as pd

from finance_engine.analytics import generate_monthly_summaries
from finance_engine.config import REPORT_PATH, REPORT_SOURCE_NOTE
from finance_engine.database import get_engine, read_sql_df

SEK_FORMAT = '#,##0.00 "kr"'
SEK_AXIS_FORMAT = '#,##0 "kr"'
SEK_AXIS_THOUSANDS_FORMAT = "#,##0,"


def _read_or_empty(
    sql: str,
    columns: list[str],
    params: dict[str, object] | None = None,
) -> pd.DataFrame:
    df = read_sql_df(sql, params=params)
    if df.empty:
        return pd.DataFrame(columns=columns)
    return df


def _build_transaction_filter(
    start_date: str | None = None,
    end_date: str | None = None,
    source_files: list[str] | None = None,
) -> tuple[str, dict[str, object]]:
    conditions = ["1 = 1"]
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


def _period_label(start_date: str | None = None, end_date: str | None = None) -> str:
    if start_date and end_date:
        return f"{start_date} to {end_date}"
    if start_date:
        return f"from {start_date}"
    if end_date:
        return f"through {end_date}"
    return "all imported transactions"


def load_report_data(
    start_date: str | None = None,
    end_date: str | None = None,
    source_files: list[str] | None = None,
) -> dict[str, pd.DataFrame]:
    """Load all datasets needed by the report workbook."""
    generate_monthly_summaries(get_engine())
    where_clause, params = _build_transaction_filter(start_date, end_date, source_files)

    monthly = _read_or_empty(
        f"""
        WITH filtered_transactions AS (
            SELECT *
            FROM transactions
            WHERE {where_clause}
        )
        SELECT
            strftime('%Y-%m', transaction_date) AS Month,
            SUM(CASE WHEN transaction_type = 'INCOME' THEN amount ELSE 0 END) AS Income,
            SUM(CASE WHEN transaction_type = 'EXPENSE' THEN amount ELSE 0 END) AS Expenses,
            SUM(CASE WHEN transaction_type = 'INCOME' THEN amount ELSE 0 END)
                - SUM(CASE WHEN transaction_type = 'EXPENSE' THEN amount ELSE 0 END) AS "Net Savings",
            CASE
                WHEN SUM(CASE WHEN transaction_type = 'INCOME' THEN amount ELSE 0 END) > 0
                THEN (
                    SUM(CASE WHEN transaction_type = 'INCOME' THEN amount ELSE 0 END)
                    - SUM(CASE WHEN transaction_type = 'EXPENSE' THEN amount ELSE 0 END)
                ) / SUM(CASE WHEN transaction_type = 'INCOME' THEN amount ELSE 0 END)
                ELSE 0
            END AS "Savings Rate",
            COUNT(*) AS "Transaction Count"
        FROM filtered_transactions
        GROUP BY strftime('%Y-%m', transaction_date)
        ORDER BY Month
        """,
        ["Month", "Income", "Expenses", "Net Savings", "Savings Rate", "Transaction Count"],
        params,
    )

    category = _read_or_empty(
        f"""
        WITH filtered_transactions AS (
            SELECT *
            FROM transactions
            WHERE {where_clause}
        ),
        totals AS (
            SELECT SUM(amount) AS total_expenses
            FROM filtered_transactions
            WHERE transaction_type = 'EXPENSE'
        )
        SELECT
            t.category AS Category,
            SUM(t.amount) AS "Total Spent",
            COUNT(*) AS "Transaction Count",
            AVG(t.amount) AS "Average Transaction",
            CASE WHEN totals.total_expenses > 0
                 THEN SUM(t.amount) / totals.total_expenses
                 ELSE 0
            END AS "Percentage of Total Expenses"
        FROM filtered_transactions t
        CROSS JOIN totals
        WHERE t.transaction_type = 'EXPENSE'
        GROUP BY t.category
        ORDER BY "Total Spent" DESC
        """,
        [
            "Category",
            "Total Spent",
            "Transaction Count",
            "Average Transaction",
            "Percentage of Total Expenses",
        ],
        params,
    )

    transactions = _read_or_empty(
        f"""
        SELECT
            transaction_date AS Date,
            description AS Description,
            merchant AS Merchant,
            category AS Category,
            account_name AS Account,
            transaction_type AS Type,
            amount AS Amount,
            payment_method AS "Payment Method"
        FROM transactions
        WHERE {where_clause}
        ORDER BY transaction_date, id
        """,
        ["Date", "Description", "Merchant", "Category", "Account", "Type", "Amount", "Payment Method"],
        params,
    )

    recurring = _read_or_empty(
        f"""
        SELECT
            merchant AS Merchant,
            category AS Category,
            average_amount AS "Average Amount",
            frequency AS Frequency,
            transaction_count AS "Transaction Count",
            last_seen_date AS "Last Seen Date",
            confidence AS Confidence,
            explanation AS Explanation
        FROM recurring_expenses
        WHERE (:start_date IS NULL OR last_seen_date >= :start_date)
          AND (:end_date IS NULL OR last_seen_date <= :end_date)
        ORDER BY average_amount DESC
        """,
        [
            "Merchant",
            "Category",
            "Average Amount",
            "Frequency",
            "Transaction Count",
            "Last Seen Date",
            "Confidence",
            "Explanation",
        ],
        {"start_date": start_date, "end_date": end_date},
    )

    unusual = _read_or_empty(
        """
        SELECT
            transaction_date AS Date,
            merchant AS Merchant,
            category AS Category,
            amount AS Amount,
            category_average AS "Category Average",
            difference_amount AS Difference
        FROM unusual_transactions
        WHERE (:start_date IS NULL OR transaction_date >= :start_date)
          AND (:end_date IS NULL OR transaction_date <= :end_date)
        ORDER BY difference_amount DESC
        """,
        ["Date", "Merchant", "Category", "Amount", "Category Average", "Difference"],
        {"start_date": start_date, "end_date": end_date},
    )

    top_merchants = _read_or_empty(
        f"""
        SELECT
            merchant AS Merchant,
            SUM(amount) AS "Total Spent",
            COUNT(*) AS "Transaction Count",
            AVG(amount) AS "Average Transaction",
            MAX(transaction_date) AS "Last Transaction Date"
        FROM transactions
        WHERE transaction_type = 'EXPENSE'
          AND {where_clause}
        GROUP BY merchant
        ORDER BY "Total Spent" DESC
        LIMIT 20
        """,
        ["Merchant", "Total Spent", "Transaction Count", "Average Transaction", "Last Transaction Date"],
        params,
    )

    return {
        "Monthly Summary": monthly,
        "Category Breakdown": category,
        "Transactions": transactions,
        "Recurring Expenses": recurring,
        "Unusual Spending": unusual,
        "Top Merchants": top_merchants,
    }


def _make_formats(workbook: Any) -> dict[str, Any]:
    return {
        "title": workbook.add_format(
            {"bold": True, "font_size": 24, "font_color": "#17324D", "align": "left"}
        ),
        "subtitle": workbook.add_format({"font_size": 11, "font_color": "#52616B"}),
        "note": workbook.add_format({"font_size": 10, "font_color": "#6B7280", "italic": True}),
        "kpi_label": workbook.add_format(
            {
                "bold": True,
                "font_color": "#17324D",
                "align": "center",
                "valign": "vcenter",
                "border": 1,
                "border_color": "#B7C3D0",
                "bg_color": "#EEF5F9",
            }
        ),
        "kpi_value": workbook.add_format(
            {
                "bold": True,
                "font_size": 14,
                "font_color": "#0F172A",
                "align": "center",
                "valign": "vcenter",
                "num_format": SEK_FORMAT,
                "border": 1,
                "border_color": "#B7C3D0",
                "bg_color": "#EEF5F9",
            }
        ),
        "kpi_text": workbook.add_format(
            {
                "bold": True,
                "font_size": 14,
                "font_color": "#0F172A",
                "align": "center",
                "valign": "vcenter",
                "border": 1,
                "border_color": "#B7C3D0",
                "bg_color": "#EEF5F9",
            }
        ),
        "kpi_pct": workbook.add_format(
            {
                "bold": True,
                "font_size": 14,
                "font_color": "#0F172A",
                "align": "center",
                "valign": "vcenter",
                "num_format": "0.0%",
                "border": 1,
                "border_color": "#B7C3D0",
                "bg_color": "#EEF5F9",
            }
        ),
        "card": workbook.add_format({"border": 1, "border_color": "#B7C3D0", "bg_color": "#EEF5F9"}),
        "currency": workbook.add_format({"num_format": SEK_FORMAT}),
        "percent": workbook.add_format({"num_format": "0.0%"}),
        "integer": workbook.add_format({"num_format": "#,##0"}),
    }


def _autofit_columns(worksheet: Any, df: pd.DataFrame, formats: dict[str, Any]) -> None:
    for index, column in enumerate(df.columns):
        values = df[column].astype(str).head(200).tolist() if not df.empty else []
        width = min(max([len(str(column)), *[len(value) for value in values], 12]) + 2, 45)
        format_key = _column_format_key(column)
        cell_format = formats[format_key] if format_key else None
        worksheet.set_column(index, index, width, cell_format)


def _column_format_key(column: object) -> str | None:
    column_lower = str(column).lower()
    if "rate" in column_lower or "percentage" in column_lower:
        return "percent"
    if any(
        token in column_lower
        for token in ["amount", "income", "expense", "spent", "savings", "average", "difference"]
    ):
        return "currency"
    if "count" in column_lower or column_lower == "total rows":
        return "integer"
    return None


def _write_table_sheet(writer: pd.ExcelWriter, sheet_name: str, df: pd.DataFrame, formats: dict[str, Any]) -> None:
    df.to_excel(writer, sheet_name=sheet_name, index=False)
    worksheet = writer.sheets[sheet_name]
    worksheet.freeze_panes(1, 0)
    _autofit_columns(worksheet, df, formats)
    if len(df.columns) > 0:
        last_row = max(len(df), 1)
        worksheet.add_table(
            0,
            0,
            last_row,
            len(df.columns) - 1,
            {
                "style": "Table Style Medium 2",
                "columns": [{"header": str(column)} for column in df.columns],
            },
        )


def _dashboard_kpis(data: dict[str, pd.DataFrame]) -> list[tuple[str, object, str]]:
    monthly = data["Monthly Summary"]
    category = data["Category Breakdown"]
    transactions = data["Transactions"]
    recurring = data["Recurring Expenses"]

    total_income = float(monthly["Income"].sum()) if not monthly.empty else 0.0
    total_expenses = float(monthly["Expenses"].sum()) if not monthly.empty else 0.0
    net_savings = total_income - total_expenses
    savings_rate = net_savings / total_income if total_income else 0.0
    largest_expense = (
        float(transactions.loc[transactions["Type"] == "EXPENSE", "Amount"].max())
        if not transactions.empty and (transactions["Type"] == "EXPENSE").any()
        else 0.0
    )
    top_category = category.iloc[0]["Category"] if not category.empty else "N/A"

    monthly_recurring = 0.0
    if not recurring.empty:
        for _, row in recurring.iterrows():
            amount = float(row["Average Amount"])
            frequency = str(row["Frequency"])
            if frequency == "Weekly":
                monthly_recurring += amount * 4.345
            elif frequency == "Monthly":
                monthly_recurring += amount

    return [
        ("Total Income", total_income, "currency"),
        ("Total Expenses", total_expenses, "currency"),
        ("Net Savings", net_savings, "currency"),
        ("Savings Rate", savings_rate, "percent"),
        ("Number of Transactions", len(transactions), "text"),
        ("Largest Expense", largest_expense, "currency"),
        ("Top Spending Category", top_category, "text"),
        ("Estimated Monthly Recurring Expenses", monthly_recurring, "currency"),
    ]


def _write_kpi_card(
    worksheet: Any,
    row: int,
    col: int,
    label: str,
    value: object,
    value_type: str,
    formats: dict[str, Any],
) -> None:
    worksheet.merge_range(row, col, row, col + 1, label, formats["kpi_label"])
    value_format = formats["kpi_value"]
    if value_type == "percent":
        value_format = formats["kpi_pct"]
    elif value_type == "text":
        value_format = formats["kpi_text"]
    worksheet.merge_range(row + 1, col, row + 2, col + 1, value, value_format)


def _add_dashboard_charts(workbook: Any, worksheet: Any, data: dict[str, pd.DataFrame]) -> None:
    monthly = data["Monthly Summary"]
    category = data["Category Breakdown"]
    top_merchants = data["Top Merchants"]

    if not monthly.empty:
        last_row = len(monthly)
        chart = workbook.add_chart({"type": "column"})
        chart.add_series(
            {
                "name": "Income",
                "categories": ["Monthly Summary", 1, 0, last_row, 0],
                "values": ["Monthly Summary", 1, 1, last_row, 1],
            }
        )
        chart.add_series(
            {
                "name": "Expenses",
                "categories": ["Monthly Summary", 1, 0, last_row, 0],
                "values": ["Monthly Summary", 1, 2, last_row, 2],
            }
        )
        chart.set_title({"name": "Monthly Income vs Expenses"})
        chart.set_x_axis({"interval_unit": 2, "num_font": {"rotation": -45, "size": 9}})
        chart.set_y_axis({"num_format": SEK_AXIS_FORMAT})
        chart.set_legend({"position": "bottom"})
        worksheet.insert_chart("A13", chart, {"x_scale": 1.25, "y_scale": 1.15})

        savings_chart = workbook.add_chart({"type": "line"})
        savings_chart.add_series(
            {
                "name": "Savings Rate",
                "categories": ["Monthly Summary", 1, 0, last_row, 0],
                "values": ["Monthly Summary", 1, 4, last_row, 4],
            }
        )
        savings_chart.set_title({"name": "Savings Rate Trend"})
        savings_chart.set_x_axis({"interval_unit": 2, "num_font": {"rotation": -45, "size": 9}})
        savings_chart.set_y_axis({"num_format": "0%"})
        savings_chart.set_legend({"none": True})
        worksheet.insert_chart("A30", savings_chart, {"x_scale": 1.25, "y_scale": 1.05})

    if not category.empty:
        last_row = min(len(category), 12)
        chart = workbook.add_chart({"type": "doughnut"})
        chart.add_series(
            {
                "name": "Spending by Category",
                "categories": ["Category Breakdown", 1, 0, last_row, 0],
                "values": ["Category Breakdown", 1, 1, last_row, 1],
            }
        )
        chart.set_title({"name": "Spending by Category"})
        chart.set_legend({"position": "right"})
        worksheet.insert_chart("I13", chart, {"x_scale": 1.15, "y_scale": 1.15})

    if not top_merchants.empty:
        last_row = min(len(top_merchants), 10)
        chart = workbook.add_chart({"type": "bar"})
        chart.add_series(
            {
                "name": "Total Spent",
                "categories": ["Top Merchants", 1, 0, last_row, 0],
                "values": ["Top Merchants", 1, 1, last_row, 1],
            }
        )
        chart.set_title({"name": "Top Merchants"})
        chart.set_x_axis(
            {
                "name": "Total spent (1,000 kr)",
                "num_format": SEK_AXIS_THOUSANDS_FORMAT,
                "major_unit": 10000,
                "min": 0,
            }
        )
        chart.set_legend({"none": True})
        worksheet.insert_chart("I30", chart, {"x_scale": 1.15, "y_scale": 1.05})


def _build_dashboard(
    workbook: Any,
    worksheet: Any,
    data: dict[str, pd.DataFrame],
    formats: dict[str, Any],
    start_date: str | None = None,
    end_date: str | None = None,
) -> None:
    worksheet.hide_gridlines(2)
    worksheet.set_column("A:H", 15)
    worksheet.set_column("I:P", 14)
    worksheet.merge_range("A1:H1", "Personal Finance Analytics Dashboard", formats["title"])
    worksheet.merge_range(
        "A2:H2",
        (
            f"Generated {pd.Timestamp.now().replace(microsecond=0).isoformat()} | "
            f"Report period: {_period_label(start_date, end_date)}"
        ),
        formats["subtitle"],
    )
    worksheet.merge_range("A3:H3", REPORT_SOURCE_NOTE, formats["note"])

    positions = [("A5", 4, 0), ("C5", 4, 2), ("E5", 4, 4), ("G5", 4, 6), ("A9", 8, 0), ("C9", 8, 2), ("E9", 8, 4), ("G9", 8, 6)]
    for (_, row, col), (label, value, value_type) in zip(positions, _dashboard_kpis(data), strict=False):
        _write_kpi_card(worksheet, row, col, label, value, value_type, formats)

    _add_dashboard_charts(workbook, worksheet, data)


def export_excel_dashboard(
    report_path: Path = REPORT_PATH,
    start_date: str | None = None,
    end_date: str | None = None,
    source_files: list[str] | None = None,
) -> Path:
    """Generate the multi-sheet Excel dashboard."""
    report_path.parent.mkdir(parents=True, exist_ok=True)
    data = load_report_data(start_date, end_date, source_files)

    try:
        with pd.ExcelWriter(report_path, engine="xlsxwriter") as writer:
            workbook = writer.book
            dashboard = workbook.add_worksheet("Dashboard")
            writer.sheets["Dashboard"] = dashboard
            formats = _make_formats(workbook)

            for sheet_name, df in data.items():
                _write_table_sheet(writer, sheet_name, df, formats)

            _build_dashboard(workbook, dashboard, data, formats, start_date, end_date)
    except PermissionError as exc:
        raise PermissionError(
            f"Cannot write Excel report to {report_path}. Close the workbook if it is open "
            "in Excel, pause OneDrive sync if it is locking the file, or pass a different "
            "path with --report-path."
        ) from exc

    return report_path
