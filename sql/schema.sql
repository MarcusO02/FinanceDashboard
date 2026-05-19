PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS import_batches (
    id INTEGER PRIMARY KEY,
    source_file TEXT NOT NULL,
    source_sheet TEXT,
    total_rows INTEGER,
    imported_rows INTEGER,
    skipped_rows INTEGER,
    imported_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS transactions (
    id INTEGER PRIMARY KEY,
    transaction_date TEXT NOT NULL,
    description TEXT NOT NULL,
    merchant TEXT,
    amount REAL NOT NULL,
    transaction_type TEXT NOT NULL CHECK(transaction_type IN ('INCOME', 'EXPENSE')),
    category TEXT NOT NULL,
    subcategory TEXT,
    account_name TEXT,
    payment_method TEXT,
    notes TEXT,
    source_file TEXT,
    source_sheet TEXT,
    original_row_json TEXT,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS categories (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL UNIQUE,
    transaction_type TEXT,
    total_transactions INTEGER DEFAULT 0
);

CREATE TABLE IF NOT EXISTS accounts (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL UNIQUE,
    total_transactions INTEGER DEFAULT 0
);

CREATE TABLE IF NOT EXISTS monthly_summaries (
    id INTEGER PRIMARY KEY,
    month TEXT NOT NULL,
    income REAL NOT NULL,
    expenses REAL NOT NULL,
    net_savings REAL NOT NULL,
    savings_rate REAL,
    transaction_count INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS recurring_expenses (
    id INTEGER PRIMARY KEY,
    merchant TEXT NOT NULL,
    category TEXT,
    average_amount REAL,
    frequency TEXT,
    transaction_count INTEGER,
    last_seen_date TEXT,
    confidence TEXT,
    explanation TEXT
);

CREATE TABLE IF NOT EXISTS unusual_transactions (
    id INTEGER PRIMARY KEY,
    transaction_id INTEGER,
    transaction_date TEXT,
    merchant TEXT,
    category TEXT,
    amount REAL,
    category_average REAL,
    difference_amount REAL,
    reason TEXT
);

CREATE INDEX IF NOT EXISTS idx_transactions_date ON transactions(transaction_date);
CREATE INDEX IF NOT EXISTS idx_transactions_type ON transactions(transaction_type);
CREATE INDEX IF NOT EXISTS idx_transactions_category ON transactions(category);
CREATE INDEX IF NOT EXISTS idx_transactions_merchant ON transactions(merchant);
