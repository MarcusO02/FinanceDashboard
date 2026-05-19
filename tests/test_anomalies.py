import pandas as pd

from finance_engine.anomalies import detect_unusual_transactions


def test_detects_standard_deviation_category_anomaly():
    amounts = [10, 11, 10, 12, 11, 10, 12, 11, 10, 80]
    transactions = pd.DataFrame(
        [
            {
                "id": index + 1,
                "transaction_date": f"2024-01-{index + 1:02d}",
                "merchant": "Cafe",
                "category": "Dining",
                "amount": amount,
                "transaction_type": "EXPENSE",
            }
            for index, amount in enumerate(amounts)
        ]
    )

    result = detect_unusual_transactions(transactions)

    assert len(result) == 1
    assert result.iloc[0]["amount"] == 80
    assert "standard deviations" in result.iloc[0]["reason"]


def test_detects_sparse_category_anomaly_with_simple_rule():
    transactions = pd.DataFrame(
        [
            {"id": 1, "transaction_date": "2024-01-01", "merchant": "Store", "category": "Shopping", "amount": 10, "transaction_type": "EXPENSE"},
            {"id": 2, "transaction_date": "2024-01-02", "merchant": "Store", "category": "Shopping", "amount": 10, "transaction_type": "EXPENSE"},
            {"id": 3, "transaction_date": "2024-01-03", "merchant": "Store", "category": "Shopping", "amount": 45, "transaction_type": "EXPENSE"},
        ]
    )

    result = detect_unusual_transactions(transactions)

    assert len(result) == 1
    assert result.iloc[0]["amount"] == 45
    assert "2x category average" in result.iloc[0]["reason"]


def test_ignores_tiny_variance_in_stable_recurring_expenses():
    amounts = [12800, 12800, 12800, 12800, 12800, 12800, 12800, 12800, 12800, 12800, 12800, 12860]
    transactions = pd.DataFrame(
        [
            {
                "id": index + 1,
                "transaction_date": f"2024-{index + 1:02d}-27",
                "merchant": "Rent",
                "category": "Rent",
                "amount": amount,
                "transaction_type": "EXPENSE",
            }
            for index, amount in enumerate(amounts)
        ]
    )

    result = detect_unusual_transactions(transactions)

    assert result.empty
