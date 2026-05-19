import pandas as pd

from finance_engine.recurring import detect_recurring_expenses


def test_detects_high_confidence_monthly_recurring_expense():
    transactions = pd.DataFrame(
        [
            {"transaction_date": "2024-01-01", "merchant": "Netflix", "category": "Streaming", "amount": 10.00, "transaction_type": "EXPENSE"},
            {"transaction_date": "2024-02-01", "merchant": "Netflix", "category": "Streaming", "amount": 10.20, "transaction_type": "EXPENSE"},
            {"transaction_date": "2024-03-01", "merchant": "Netflix", "category": "Streaming", "amount": 9.90, "transaction_type": "EXPENSE"},
        ]
    )

    result = detect_recurring_expenses(transactions)
    row = result[result["merchant"] == "Netflix"].iloc[0]

    assert row["frequency"] == "Monthly"
    assert row["confidence"] == "High"


def test_detects_weekly_recurring_expense():
    transactions = pd.DataFrame(
        [
            {"transaction_date": "2024-01-01", "merchant": "Transit", "category": "Transport", "amount": 20.00, "transaction_type": "EXPENSE"},
            {"transaction_date": "2024-01-08", "merchant": "Transit", "category": "Transport", "amount": 20.00, "transaction_type": "EXPENSE"},
            {"transaction_date": "2024-01-15", "merchant": "Transit", "category": "Transport", "amount": 20.00, "transaction_type": "EXPENSE"},
        ]
    )

    result = detect_recurring_expenses(transactions)

    assert result.iloc[0]["frequency"] == "Weekly"
    assert result.iloc[0]["confidence"] == "High"


def test_repeated_variable_merchant_is_low_confidence():
    transactions = pd.DataFrame(
        [
            {"transaction_date": "2024-01-01", "merchant": "Grocery", "category": "Groceries", "amount": 20.00, "transaction_type": "EXPENSE"},
            {"transaction_date": "2024-01-19", "merchant": "Grocery", "category": "Groceries", "amount": 90.00, "transaction_type": "EXPENSE"},
        ]
    )

    result = detect_recurring_expenses(transactions)

    assert result.iloc[0]["frequency"] == "Irregular"
    assert result.iloc[0]["confidence"] == "Low"
