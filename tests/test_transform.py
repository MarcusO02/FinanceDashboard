import pandas as pd

from finance_engine.analytics import calculate_savings_rate
from finance_engine.transform import (
    derive_payment_method,
    derive_transaction_type,
    normalize_amount,
    normalize_category_value,
    normalize_transactions,
)


def test_amount_normalization_converts_negative_expense_to_positive():
    assert normalize_amount("-42.50") == 42.50
    assert normalize_amount("($12.30)") == 12.30


def test_transaction_type_uses_explicit_debit_credit_values():
    assert derive_transaction_type(25, "debit") == "EXPENSE"
    assert derive_transaction_type(25, "credit") == "INCOME"


def test_category_normalization_defaults_to_other():
    assert normalize_category_value(None) == "Other"
    assert normalize_category_value("") == "Other"


def test_payment_method_uses_explicit_source_value():
    assert derive_payment_method("SEB Mastercard", "Swish") == "Swish"


def test_payment_method_can_be_inferred_from_account_name():
    assert derive_payment_method("Nordea Debit") == "Debit Card"
    assert derive_payment_method("SEB Mastercard") == "Credit Card"
    assert derive_payment_method("Swedbank Privatkonto") == "Bank Account"


def test_normalize_transactions_defaults_description_merchant_and_account():
    raw = pd.DataFrame(
        [
            {
                "Date": "2024-01-01",
                "Amount": -19.99,
                "Category": None,
            }
        ]
    )

    clean = normalize_transactions(raw, source_file="source.xlsx", source_sheet="Sheet1")

    assert clean.iloc[0]["description"] == "Transaction"
    assert clean.iloc[0]["merchant"] == "Transaction"
    assert clean.iloc[0]["amount"] == 19.99
    assert clean.iloc[0]["transaction_type"] == "EXPENSE"
    assert clean.iloc[0]["category"] == "Other"
    assert clean.iloc[0]["account_name"] == "Unknown Account"


def test_normalize_transactions_preserves_payment_method_column():
    raw = pd.DataFrame(
        [
            {
                "Date": "2024-01-01",
                "Description": "Cafe",
                "Amount": -89.50,
                "Category": "Restaurants",
                "Account Name": "Swedbank Privatkonto",
                "Payment Method": "Swish",
            }
        ]
    )

    clean = normalize_transactions(raw, source_file="source.xlsx", source_sheet="Sheet1")

    assert clean.iloc[0]["payment_method"] == "Swish"


def test_savings_rate_calculation_handles_zero_income():
    assert calculate_savings_rate(1000, 250) == 0.75
    assert calculate_savings_rate(0, 250) == 0.0
