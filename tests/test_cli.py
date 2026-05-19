from argparse import Namespace

from finance_engine.cli import _resolve_input_files


def test_resolve_input_files_ignores_excel_lock_files(tmp_path):
    workbook = tmp_path / "transactions.xlsx"
    workbook.write_text("placeholder")
    lock_file = tmp_path / "~$transactions.xlsx"
    lock_file.write_text("placeholder")

    result = _resolve_input_files(
        Namespace(data_file=[], data_dir=str(tmp_path), pattern="*.xlsx")
    )

    assert result == [workbook.resolve()]
