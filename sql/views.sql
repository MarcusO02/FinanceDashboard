DROP VIEW IF EXISTS v_monthly_summary;
CREATE VIEW v_monthly_summary AS
SELECT
    strftime('%Y-%m', transaction_date) AS month,
    SUM(CASE WHEN transaction_type = 'INCOME' THEN amount ELSE 0 END) AS income,
    SUM(CASE WHEN transaction_type = 'EXPENSE' THEN amount ELSE 0 END) AS expenses,
    SUM(CASE WHEN transaction_type = 'INCOME' THEN amount ELSE 0 END)
        - SUM(CASE WHEN transaction_type = 'EXPENSE' THEN amount ELSE 0 END) AS net_savings,
    CASE
        WHEN SUM(CASE WHEN transaction_type = 'INCOME' THEN amount ELSE 0 END) > 0
        THEN (
            SUM(CASE WHEN transaction_type = 'INCOME' THEN amount ELSE 0 END)
            - SUM(CASE WHEN transaction_type = 'EXPENSE' THEN amount ELSE 0 END)
        ) / SUM(CASE WHEN transaction_type = 'INCOME' THEN amount ELSE 0 END)
        ELSE 0
    END AS savings_rate,
    COUNT(*) AS transaction_count
FROM transactions
GROUP BY strftime('%Y-%m', transaction_date);

DROP VIEW IF EXISTS v_category_spending;
CREATE VIEW v_category_spending AS
SELECT
    category,
    SUM(amount) AS total_spent,
    COUNT(*) AS transaction_count,
    AVG(amount) AS average_transaction
FROM transactions
WHERE transaction_type = 'EXPENSE'
GROUP BY category;

DROP VIEW IF EXISTS v_top_merchants;
CREATE VIEW v_top_merchants AS
SELECT
    merchant,
    SUM(amount) AS total_spent,
    COUNT(*) AS transaction_count,
    AVG(amount) AS average_transaction,
    MAX(transaction_date) AS last_transaction_date
FROM transactions
WHERE transaction_type = 'EXPENSE'
GROUP BY merchant;

DROP VIEW IF EXISTS v_account_summary;
CREATE VIEW v_account_summary AS
SELECT
    account_name,
    SUM(CASE WHEN transaction_type = 'INCOME' THEN amount ELSE 0 END) AS income,
    SUM(CASE WHEN transaction_type = 'EXPENSE' THEN amount ELSE 0 END) AS expenses,
    COUNT(*) AS transaction_count
FROM transactions
GROUP BY account_name;
