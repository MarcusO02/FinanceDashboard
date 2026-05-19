from finance_engine.excel_dashboard import _column_format_key


def test_savings_rate_uses_percent_format():
    assert _column_format_key("Savings Rate") == "percent"


def test_net_savings_still_uses_currency_format():
    assert _column_format_key("Net Savings") == "currency"
