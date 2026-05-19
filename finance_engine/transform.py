"""Transaction cleaning and normalization."""

from __future__ import annotations

import json
import math
import re
from datetime import date, datetime
from pathlib import Path
from typing import Any, Iterable

import pandas as pd


TRANSACTION_COLUMNS = [
    "transaction_date",
    "description",
    "merchant",
    "amount",
    "transaction_type",
    "category",
    "subcategory",
    "account_name",
    "payment_method",
    "notes",
    "source_file",
    "source_sheet",
    "original_row_json",
    "created_at",
]

DATE_ALIASES = ["transaction_date", "date", "posted_date", "post_date", "created_date"]
AMOUNT_ALIASES = ["amount", "transaction_amount", "value", "net_amount", "debit", "credit"]
DESCRIPTION_ALIASES = ["description", "memo", "details", "name", "transaction", "payee"]
MERCHANT_ALIASES = ["merchant", "vendor", "payee", "counterparty"]
TYPE_ALIASES = ["transaction_type", "type", "debit_credit", "income_expense", "direction"]
CATEGORY_ALIASES = ["category", "category_name", "primary_category"]
SUBCATEGORY_ALIASES = ["subcategory", "sub_category", "secondary_category"]
ACCOUNT_ALIASES = ["account_name", "account", "bank_account", "card", "wallet"]
PAYMENT_METHOD_ALIASES = ["payment_method", "method", "payment_type"]
NOTES_ALIASES = ["notes", "note", "comments", "comment"]

INCOME_TERMS = {
    "credit",
    "income",
    "deposit",
    "salary",
    "payroll",
    "refund",
    "reimbursement",
    "interest",
    "dividend",
}
EXPENSE_TERMS = {
    "debit",
    "expense",
    "withdrawal",
    "purchase",
    "payment",
    "charge",
    "fee",
}


def normalize_column_name(column: Any) -> str:
    """Convert a source column name to snake_case."""
    value = str(column).strip().lower()
    value = re.sub(r"[^a-z0-9]+", "_", value)
    return value.strip("_")


def normalize_columns(df: pd.DataFrame) -> pd.DataFrame:
    """Return a copy with normalized, unique column names."""
    seen: dict[str, int] = {}
    columns: list[str] = []
    for column in df.columns:
        normalized = normalize_column_name(column)
        if not normalized:
            normalized = "column"
        seen[normalized] = seen.get(normalized, 0) + 1
        if seen[normalized] > 1:
            normalized = f"{normalized}_{seen[normalized]}"
        columns.append(normalized)

    normalized_df = df.copy()
    normalized_df.columns = columns
    return normalized_df


def detect_column(columns: Iterable[str], aliases: list[str]) -> str | None:
    """Find the most likely source column from normalized names."""
    column_list = list(columns)
    for alias in aliases:
        if alias in column_list:
            return alias
    for column in column_list:
        if any(alias in column for alias in aliases):
            return column
    return None


def _is_missing(value: Any) -> bool:
    if value is None:
        return True
    try:
        if pd.isna(value):
            return True
    except TypeError:
        return False
    return isinstance(value, str) and not value.strip()


def clean_text(value: Any, default: str | None = None) -> str | None:
    """Normalize whitespace and apply a default for missing values."""
    if _is_missing(value):
        return default
    text_value = re.sub(r"\s+", " ", str(value)).strip()
    return text_value or default


def clean_amount_value(value: Any) -> float | None:
    """Parse a source amount while preserving its sign."""
    if _is_missing(value):
        return None
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        if math.isnan(float(value)):
            return None
        return float(value)

    text_value = str(value).strip()
    if not text_value:
        return None
    negative = text_value.startswith("(") and text_value.endswith(")")
    text_value = text_value.replace(",", "")
    text_value = re.sub(r"[^0-9.\-]", "", text_value)
    if text_value in {"", "-", "."}:
        return None
    amount = float(text_value)
    if negative and amount > 0:
        amount *= -1
    return amount


def normalize_amount(value: Any) -> float | None:
    """Return amount as a positive number."""
    amount = clean_amount_value(value)
    if amount is None:
        return None
    return abs(amount)


def derive_transaction_type(
    amount_value: Any,
    type_value: Any = None,
    description: Any = None,
    category: Any = None,
) -> str:
    """Derive INCOME or EXPENSE from explicit type, signed amount, and text hints."""
    type_text = clean_text(type_value, "") or ""
    normalized_type = normalize_column_name(type_text)
    type_tokens = set(normalized_type.split("_"))

    if normalized_type in INCOME_TERMS or type_tokens.intersection(INCOME_TERMS):
        return "INCOME"
    if normalized_type in EXPENSE_TERMS or type_tokens.intersection(EXPENSE_TERMS):
        return "EXPENSE"

    signed_amount = clean_amount_value(amount_value)
    if signed_amount is not None and signed_amount < 0:
        return "EXPENSE"

    text_hints = f"{clean_text(description, '')} {clean_text(category, '')}".lower()
    if any(term in text_hints for term in INCOME_TERMS):
        return "INCOME"

    return "EXPENSE"


def normalize_category_value(value: Any) -> str:
    """Normalize missing categories to Other."""
    return clean_text(value, "Other") or "Other"


def normalize_account_name(value: Any) -> str:
    """Normalize missing account names."""
    return clean_text(value, "Unknown Account") or "Unknown Account"


def derive_payment_method(account_name: Any, payment_method: Any = None) -> str | None:
    """Use explicit payment method when present, otherwise infer it from account text."""
    explicit_method = clean_text(payment_method)
    if explicit_method:
        return explicit_method

    account_text = clean_text(account_name, "") or ""
    normalized_account = normalize_column_name(account_text)
    account_tokens = set(normalized_account.split("_"))
    if not normalized_account or normalized_account == "unknown_account":
        return None

    if "cash" in account_tokens:
        return "Cash"
    if "swish" in account_tokens or "mobile" in account_tokens:
        return "Mobile Payment"
    if "paypal" in account_tokens or "wallet" in account_tokens:
        return "Digital Wallet"
    if "debit" in account_tokens:
        return "Debit Card"
    if (
        "credit" in account_tokens
        or "card" in account_tokens
        or "mastercard" in account_tokens
        or "visa" in account_tokens
        or "amex" in account_tokens
    ):
        return "Credit Card"
    if any(
        term in account_tokens
        for term in ["account", "checking", "savings", "privatkonto", "bankkonto"]
    ):
        return "Bank Account"

    return None


def clean_date_value(value: Any) -> str | None:
    """Parse strings, datetimes, and Excel serial dates to ISO date text."""
    if _is_missing(value):
        return None
    if isinstance(value, pd.Timestamp):
        return value.date().isoformat()
    if isinstance(value, datetime):
        return value.date().isoformat()
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        if math.isnan(float(value)):
            return None
        if 20000 <= float(value) <= 80000:
            parsed = pd.to_datetime(value, unit="D", origin="1899-12-30", errors="coerce")
        else:
            parsed = pd.to_datetime(value, errors="coerce")
    else:
        parsed = pd.to_datetime(value, errors="coerce")

    if pd.isna(parsed):
        return None
    return pd.Timestamp(parsed).date().isoformat()


def derive_merchant(description: Any, merchant: Any = None) -> str:
    """Use merchant when available, otherwise derive it from the description."""
    merchant_text = clean_text(merchant)
    if merchant_text:
        return merchant_text
    description_text = clean_text(description)
    if description_text:
        return description_text
    return "Transaction"


def original_row_to_json(row: pd.Series) -> str:
    """Serialize the untouched source row for traceability."""
    cleaned: dict[str, Any] = {}
    for key, value in row.items():
        if _is_missing(value):
            cleaned[str(key)] = None
        elif isinstance(value, (pd.Timestamp, datetime)):
            cleaned[str(key)] = value.isoformat()
        elif isinstance(value, date):
            cleaned[str(key)] = value.isoformat()
        else:
            cleaned[str(key)] = value
    return json.dumps(cleaned, default=str, sort_keys=True)


def normalize_transactions(
    raw_df: pd.DataFrame,
    source_file: str | Path | None = None,
    source_sheet: str | None = None,
) -> pd.DataFrame:
    """Normalize a raw transaction DataFrame to the canonical transaction structure."""
    normalized_df = normalize_columns(raw_df)
    columns = normalized_df.columns

    date_col = detect_column(columns, DATE_ALIASES)
    amount_col = detect_column(columns, AMOUNT_ALIASES)
    description_col = detect_column(columns, DESCRIPTION_ALIASES)
    merchant_col = detect_column(columns, MERCHANT_ALIASES)
    type_col = detect_column(columns, TYPE_ALIASES)
    category_col = detect_column(columns, CATEGORY_ALIASES)
    subcategory_col = detect_column(columns, SUBCATEGORY_ALIASES)
    account_col = detect_column(columns, ACCOUNT_ALIASES)
    payment_method_col = detect_column(columns, PAYMENT_METHOD_ALIASES)
    notes_col = detect_column(columns, NOTES_ALIASES)

    if not date_col:
        raise ValueError("Could not detect a transaction date column.")
    if not amount_col:
        raise ValueError("Could not detect an amount column.")

    created_at = pd.Timestamp.utcnow().replace(microsecond=0).isoformat()
    records: list[dict[str, Any]] = []

    for position, (_, row) in enumerate(normalized_df.iterrows()):
        signed_amount = clean_amount_value(row.get(amount_col))
        amount = normalize_amount(row.get(amount_col))
        transaction_date = clean_date_value(row.get(date_col))
        if amount is None or transaction_date is None:
            continue

        raw_description = row.get(description_col) if description_col else None
        raw_merchant = row.get(merchant_col) if merchant_col else None
        description = clean_text(raw_description) or clean_text(raw_merchant) or "Transaction"
        merchant = derive_merchant(description, raw_merchant)
        category = normalize_category_value(row.get(category_col) if category_col else None)
        account_name = normalize_account_name(row.get(account_col) if account_col else None)
        payment_method = derive_payment_method(
            account_name,
            row.get(payment_method_col) if payment_method_col else None,
        )
        transaction_type = derive_transaction_type(
            signed_amount,
            row.get(type_col) if type_col else None,
            description,
            category,
        )

        records.append(
            {
                "transaction_date": transaction_date,
                "description": description,
                "merchant": merchant,
                "amount": round(amount, 2),
                "transaction_type": transaction_type,
                "category": category,
                "subcategory": clean_text(row.get(subcategory_col)) if subcategory_col else None,
                "account_name": account_name,
                "payment_method": payment_method,
                "notes": clean_text(row.get(notes_col)) if notes_col else None,
                "source_file": str(source_file) if source_file else None,
                "source_sheet": source_sheet,
                "original_row_json": original_row_to_json(raw_df.iloc[position]),
                "created_at": created_at,
            }
        )

    return pd.DataFrame(records, columns=TRANSACTION_COLUMNS)
