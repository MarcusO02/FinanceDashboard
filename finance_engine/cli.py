"""Command line interface for the finance analytics engine."""

from __future__ import annotations

import argparse
import calendar
from datetime import datetime
from pathlib import Path

import pandas as pd

from finance_engine.analytics import run_analytics
from finance_engine.anomalies import detect_and_save_unusual_transactions
from finance_engine.config import DATA_FILE_PATH, DB_PATH, DEFAULT_DATA_DIR, REPORT_PATH
from finance_engine.database import get_engine, read_sql_df
from finance_engine.excel_dashboard import export_excel_dashboard
from finance_engine.extract import inspect_workbook, read_transaction_sheet
from finance_engine.load import create_database_tables, insert_transactions, reset_database_data
from finance_engine.recurring import detect_and_save_recurring_expenses
from finance_engine.transform import normalize_transactions


EXCEL_FILE_SUFFIXES = {".xlsx", ".xlsm", ".xls"}


def _resolve_path(path_value: str | Path) -> Path:
    return Path(path_value).expanduser().resolve()


def _is_excel_input_file(file_path: Path) -> bool:
    return file_path.suffix.lower() in EXCEL_FILE_SUFFIXES and not file_path.name.startswith("~$")


def _validate_date(value: str) -> str:
    try:
        return datetime.strptime(value, "%Y-%m-%d").date().isoformat()
    except ValueError as exc:
        raise argparse.ArgumentTypeError("Expected date format YYYY-MM-DD") from exc


def _validate_month(value: str) -> str:
    try:
        datetime.strptime(value, "%Y-%m")
    except ValueError as exc:
        raise argparse.ArgumentTypeError("Expected month format YYYY-MM") from exc
    return value


def _resolve_input_files(args: argparse.Namespace) -> list[Path]:
    files: list[Path] = []

    for data_file in getattr(args, "data_file", []) or []:
        files.append(_resolve_path(data_file))

    data_dir = getattr(args, "data_dir", None)
    if data_dir:
        pattern = getattr(args, "pattern", "*.xlsx")
        files.extend(sorted(_resolve_path(data_dir).glob(pattern)))

    if not files:
        default_files = sorted(DEFAULT_DATA_DIR.glob("*.xlsx")) if DEFAULT_DATA_DIR.exists() else []
        files = default_files or [_resolve_path(DATA_FILE_PATH)]

    unique_files = []
    seen = set()
    for file_path in files:
        if not _is_excel_input_file(file_path):
            continue
        if file_path not in seen:
            unique_files.append(file_path)
            seen.add(file_path)

    if not unique_files:
        raise FileNotFoundError("No Excel files matched the selected inputs.")

    missing = [file_path for file_path in unique_files if not file_path.exists()]
    if missing:
        raise FileNotFoundError(f"Missing input file(s): {', '.join(str(path) for path in missing)}")

    return unique_files


def _source_filter_from_args(args: argparse.Namespace, input_files: list[Path] | None = None) -> list[str] | None:
    if getattr(args, "data_file", None) or getattr(args, "data_dir", None):
        files = input_files or _resolve_input_files(args)
        return [str(path) for path in files]
    return None


def _source_file_where(source_files: list[str] | None) -> tuple[str, dict[str, object]]:
    if not source_files:
        return "1 = 1", {}

    placeholders = []
    params: dict[str, object] = {}
    for index, source_file in enumerate(source_files):
        key = f"source_file_{index}"
        placeholders.append(f":{key}")
        params[key] = source_file
    return f"source_file IN ({', '.join(placeholders)})", params


def _resolve_report_window(
    args: argparse.Namespace,
    source_files: list[str] | None,
) -> tuple[str | None, str | None]:
    explicit_filters = [
        bool(getattr(args, "month", None)),
        bool(getattr(args, "last_months", None)),
        bool(getattr(args, "from_date", None) or getattr(args, "to_date", None)),
    ]
    if sum(explicit_filters) > 1:
        raise ValueError("Use only one report window option: --month, --last-months, or --from-date/--to-date.")

    if getattr(args, "month", None):
        year, month = [int(part) for part in args.month.split("-")]
        last_day = calendar.monthrange(year, month)[1]
        return f"{year}-{month:02d}-01", f"{year}-{month:02d}-{last_day:02d}"

    if getattr(args, "last_months", None):
        if args.last_months < 1:
            raise ValueError("--last-months must be at least 1.")
        source_where, params = _source_file_where(source_files)
        max_date_df = read_sql_df(
            f"SELECT MAX(transaction_date) AS max_date FROM transactions WHERE {source_where}",
            params=params,
        )
        max_date = max_date_df.iloc[0]["max_date"] if not max_date_df.empty else None
        if not max_date:
            raise ValueError("Cannot calculate --last-months because no matching transactions exist.")
        end_date = pd.Timestamp(max_date).date().isoformat()
        start_month = pd.Timestamp(max_date).to_period("M") - (args.last_months - 1)
        start_date = start_month.start_time.date().isoformat()
        return start_date, end_date

    return getattr(args, "from_date", None), getattr(args, "to_date", None)


def _import_transactions(data_file: Path, engine) -> dict[str, int]:
    sheet_name, raw_df = read_transaction_sheet(data_file)
    clean_df = normalize_transactions(raw_df, source_file=data_file, source_sheet=sheet_name)
    result = insert_transactions(
        clean_df,
        source_file=data_file,
        source_sheet=sheet_name,
        total_rows=len(raw_df),
        engine=engine,
    )
    print(
        "Import complete: "
        f"{result['imported_rows']} imported, {result['skipped_rows']} skipped, "
        f"{result['total_rows']} total source rows."
    )
    return result


def _import_files(input_files: list[Path], engine) -> dict[str, int]:
    totals = {"total_rows": 0, "imported_rows": 0, "skipped_rows": 0}
    for data_file in input_files:
        result = _import_transactions(data_file, engine)
        for key in totals:
            totals[key] += result[key]
    print(
        "Selected import summary: "
        f"{len(input_files)} file(s), {totals['imported_rows']} imported, "
        f"{totals['skipped_rows']} skipped, {totals['total_rows']} total source rows."
    )
    return totals


def cmd_inspect(args: argparse.Namespace) -> int:
    for data_file in _resolve_input_files(args):
        inspect_workbook(data_file)
    return 0


def cmd_init_db(_: argparse.Namespace) -> int:
    create_database_tables(get_engine(DB_PATH))
    print(f"SQLite database initialized at {DB_PATH}")
    return 0


def cmd_import(args: argparse.Namespace) -> int:
    engine = get_engine(DB_PATH)
    create_database_tables(engine)
    if args.reset_db:
        reset_database_data(engine)
        print("Existing database rows cleared.")
    _import_files(_resolve_input_files(args), engine)
    return 0


def cmd_analyze(_: argparse.Namespace) -> int:
    result = run_analytics(get_engine(DB_PATH))
    monthly_rows = len(result["monthly_summaries"])
    print(f"Analytics complete: {monthly_rows} monthly summary rows generated.")
    return 0


def cmd_detect_recurring(args: argparse.Namespace) -> int:
    source_files = _source_filter_from_args(args)
    start_date, end_date = _resolve_report_window(args, source_files)
    recurring = detect_and_save_recurring_expenses(get_engine(DB_PATH), start_date, end_date, source_files)
    print(f"Recurring expense detection complete: {len(recurring)} candidates saved.")
    return 0


def cmd_detect_anomalies(args: argparse.Namespace) -> int:
    source_files = _source_filter_from_args(args)
    start_date, end_date = _resolve_report_window(args, source_files)
    anomalies = detect_and_save_unusual_transactions(get_engine(DB_PATH), start_date, end_date, source_files)
    print(f"Unusual spending detection complete: {len(anomalies)} transactions saved.")
    return 0


def cmd_export_excel(args: argparse.Namespace) -> int:
    source_files = _source_filter_from_args(args)
    start_date, end_date = _resolve_report_window(args, source_files)
    report_path = export_excel_dashboard(
        _resolve_path(args.report_path) if args.report_path else REPORT_PATH,
        start_date,
        end_date,
        source_files,
    )
    print(f"Excel dashboard exported to {report_path}")
    return 0


def cmd_run_all(args: argparse.Namespace) -> int:
    engine = get_engine(DB_PATH)
    create_database_tables(engine)
    print(f"SQLite database initialized at {DB_PATH}")
    input_files = _resolve_input_files(args)
    if args.reset_db:
        reset_database_data(engine)
        print("Existing database rows cleared.")
    _import_files(input_files, engine)
    source_files = [str(path) for path in input_files]
    start_date, end_date = _resolve_report_window(args, source_files)
    result = run_analytics(engine)
    print(f"Analytics complete: {len(result['monthly_summaries'])} monthly summary rows generated.")
    recurring = detect_and_save_recurring_expenses(engine, start_date, end_date, source_files)
    print(f"Recurring expense detection complete: {len(recurring)} candidates saved.")
    anomalies = detect_and_save_unusual_transactions(engine, start_date, end_date, source_files)
    print(f"Unusual spending detection complete: {len(anomalies)} transactions saved.")
    report_path = export_excel_dashboard(
        _resolve_path(args.report_path) if args.report_path else REPORT_PATH,
        start_date,
        end_date,
        source_files,
    )
    print(f"Excel dashboard exported to {report_path}")
    return 0


def _add_input_options(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--data-file",
        action="append",
        help="Excel file to include. Can be repeated.",
    )
    parser.add_argument("--data-dir", help="Directory of Excel files to include.")
    parser.add_argument("--pattern", default="*.xlsx", help="Glob pattern used with --data-dir.")


def _add_report_window_options(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--from-date", type=_validate_date, help="Report start date, YYYY-MM-DD.")
    parser.add_argument("--to-date", type=_validate_date, help="Report end date, YYYY-MM-DD.")
    parser.add_argument("--month", type=_validate_month, help="Single report month, YYYY-MM.")
    parser.add_argument("--last-months", type=int, help="Report on the latest N months in the selected data.")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Personal Finance Analytics Engine")
    subparsers = parser.add_subparsers(dest="command", required=True)

    inspect_parser = subparsers.add_parser("inspect")
    _add_input_options(inspect_parser)
    inspect_parser.set_defaults(handler=cmd_inspect)

    init_parser = subparsers.add_parser("init-db")
    init_parser.set_defaults(handler=cmd_init_db)

    import_parser = subparsers.add_parser("import")
    _add_input_options(import_parser)
    import_parser.add_argument("--reset-db", action="store_true", help="Clear existing rows before importing.")
    import_parser.set_defaults(handler=cmd_import)

    analyze_parser = subparsers.add_parser("analyze")
    analyze_parser.set_defaults(handler=cmd_analyze)

    recurring_parser = subparsers.add_parser("detect-recurring")
    _add_input_options(recurring_parser)
    _add_report_window_options(recurring_parser)
    recurring_parser.set_defaults(handler=cmd_detect_recurring)

    anomalies_parser = subparsers.add_parser("detect-anomalies")
    _add_input_options(anomalies_parser)
    _add_report_window_options(anomalies_parser)
    anomalies_parser.set_defaults(handler=cmd_detect_anomalies)

    export_parser = subparsers.add_parser("export-excel")
    _add_input_options(export_parser)
    _add_report_window_options(export_parser)
    export_parser.add_argument("--report-path", help="Custom Excel report output path.")
    export_parser.set_defaults(handler=cmd_export_excel)

    run_all_parser = subparsers.add_parser("run-all")
    _add_input_options(run_all_parser)
    _add_report_window_options(run_all_parser)
    run_all_parser.add_argument("--report-path", help="Custom Excel report output path.")
    run_all_parser.add_argument("--reset-db", action="store_true", help="Clear existing rows before importing.")
    run_all_parser.set_defaults(handler=cmd_run_all)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return args.handler(args)
