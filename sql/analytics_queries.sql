-- name: monthly_income
SELECT month, income
FROM v_monthly_summary
ORDER BY month;

-- name: monthly_expenses
SELECT month, expenses
FROM v_monthly_summary
ORDER BY month;

-- name: monthly_net_savings
SELECT month, net_savings
FROM v_monthly_summary
ORDER BY month;

-- name: savings_rate
SELECT month, savings_rate
FROM v_monthly_summary
ORDER BY month;

-- name: monthly_summary
SELECT
    month,
    income,
    expenses,
    net_savings,
    savings_rate,
    transaction_count
FROM v_monthly_summary
ORDER BY month;

-- name: spending_by_category
SELECT
    category,
    total_spent,
    transaction_count,
    average_transaction
FROM v_category_spending
ORDER BY total_spent DESC;

-- name: top_merchants
SELECT
    merchant,
    total_spent,
    transaction_count,
    average_transaction,
    last_transaction_date
FROM v_top_merchants
ORDER BY total_spent DESC
LIMIT 20;

-- name: largest_expenses
SELECT
    transaction_date,
    description,
    merchant,
    category,
    amount,
    account_name
FROM transactions
WHERE transaction_type = 'EXPENSE'
ORDER BY amount DESC
LIMIT 20;

-- name: account_summary
SELECT
    account_name,
    income,
    expenses,
    transaction_count
FROM v_account_summary
ORDER BY transaction_count DESC;

-- name: transaction_count_by_month
SELECT
    month,
    transaction_count
FROM v_monthly_summary
ORDER BY month;

-- name: average_transaction_amount_by_category
SELECT
    category,
    AVG(amount) AS average_transaction_amount
FROM transactions
WHERE transaction_type = 'EXPENSE'
GROUP BY category
ORDER BY average_transaction_amount DESC;
