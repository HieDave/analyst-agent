"""
Evaluation cases for the analyst agent.

Each case has a question and a SQL query that computes the correct answer
straight from the database. Ground truth is never typed in by hand, so it
stays correct if you change create_db.py and rebuild the data.

Check types:
  number  - the agent's number must be within tolerance of the truth
            (rel_tol = relative, e.g. 0.01 = within 1%; abs_tol = absolute,
            e.g. 0.5 percentage points)
  text    - the truth (e.g. a region name) must appear in the agent's answer
  none    - the data can't answer this, so the agent must say ANSWER: NONE.
            This catches the agent inventing numbers.

Categories let you see where it is weak: lookups, comparisons, trends,
diagnosis, or refusing when the data doesn't cover the question.
"""

CASES = [
    # ---- Simple lookups ---------------------------------------------------
    {
        "id": "total_revenue_oct26",
        "category": "lookup",
        "question": "What was total revenue (fees earned, all products) in October 2026, in USD?",
        "check": "number", "rel_tol": 0.01,
        "truth_sql": "SELECT SUM(revenue_usd) FROM daily_transactions "
                     "WHERE txn_date LIKE '2026-10%'",
    },
    {
        "id": "merchant_bulawayo_oct26",
        "category": "lookup",
        "question": "What was Merchant Payments revenue in Bulawayo in October 2026, in USD?",
        "check": "number", "rel_tol": 0.01,
        "truth_sql": "SELECT SUM(revenue_usd) FROM daily_transactions "
                     "WHERE product='Merchant Payments' AND region='Bulawayo' "
                     "AND txn_date LIKE '2026-10%'",
    },
    {
        "id": "payroll_value_2025",
        "category": "lookup",
        "question": "What was the total value moved through Payroll in 2025, in USD?",
        "check": "number", "rel_tol": 0.01,
        "truth_sql": "SELECT SUM(value_usd) FROM daily_transactions "
                     "WHERE product='Payroll' AND txn_date LIKE '2025%'",
    },
    {
        "id": "incident_start",
        "category": "lookup",
        "question": "On what date did the Bulawayo POS gateway incident start? "
                    "Give the date as YYYY-MM-DD.",
        "check": "text",
        "truth_sql": "SELECT start_date FROM incidents "
                     "WHERE region='Bulawayo' AND system='POS gateway'",
    },

    # ---- Comparisons and rankings -------------------------------------------
    {
        "id": "top_product_2025",
        "category": "comparison",
        "question": "Which product earned the most revenue in 2025?",
        "check": "text",
        "truth_sql": "SELECT product FROM daily_transactions WHERE txn_date LIKE '2025%' "
                     "GROUP BY product ORDER BY SUM(revenue_usd) DESC LIMIT 1",
    },
    {
        "id": "app_share_nov26",
        "category": "comparison",
        "question": "What percentage of all transactions (by count) went through the "
                    "App channel in November 2026?",
        "check": "number", "abs_tol": 0.5,
        "truth_sql": "SELECT 100.0*SUM(CASE WHEN channel='App' THEN txn_count END)"
                     "/SUM(txn_count) FROM daily_transactions WHERE txn_date LIKE '2026-11%'",
    },
    {
        "id": "airtime_share_nov26",
        "category": "comparison",
        "question": "What share of all transactions (by count) was Airtime in "
                    "November 2026, as a percentage?",
        "check": "number", "abs_tol": 0.5,
        "truth_sql": "SELECT 100.0*SUM(CASE WHEN product='Airtime' THEN txn_count END)"
                     "/SUM(txn_count) FROM daily_transactions WHERE txn_date LIKE '2026-11%'",
    },

    # ---- Trends -------------------------------------------------------------
    {
        "id": "dec_vs_nov_2025",
        "category": "trend",
        "question": "By what percentage did total revenue change from November 2025 "
                    "to December 2025?",
        "check": "number", "abs_tol": 0.5,
        "truth_sql": "SELECT 100.0*(SUM(CASE WHEN txn_date LIKE '2025-12%' THEN revenue_usd END)"
                     "/SUM(CASE WHEN txn_date LIKE '2025-11%' THEN revenue_usd END)-1) "
                     "FROM daily_transactions",
    },
    {
        "id": "fastest_growing_product",
        "category": "trend",
        "question": "Comparing monthly revenue in January 2025 with November 2026, "
                    "which product grew the fastest in percentage terms?",
        "check": "text",
        "truth_sql": """
            WITH m AS (
              SELECT product,
                     SUM(CASE WHEN txn_date LIKE '2025-01%' THEN revenue_usd END) a,
                     SUM(CASE WHEN txn_date LIKE '2026-11%' THEN revenue_usd END) b
              FROM daily_transactions GROUP BY product)
            SELECT product FROM m ORDER BY b/a DESC LIMIT 1""",
    },

    # ---- Diagnosis ----------------------------------------------------------
    {
        "id": "merchant_dip_region",
        "category": "diagnosis",
        "question": "Merchant Payments revenue dipped in October 2026 compared with "
                    "September. Which region was responsible for the drop?",
        "check": "text",
        "truth_sql": """
            WITH s AS (
              SELECT region,
                     SUM(CASE WHEN txn_date LIKE '2026-09%' THEN revenue_usd END) sep,
                     SUM(CASE WHEN txn_date LIKE '2026-10%' THEN revenue_usd END) oct
              FROM daily_transactions WHERE product='Merchant Payments' GROUP BY region)
            SELECT region FROM s ORDER BY (oct-sep)/sep LIMIT 1""",
    },
    {
        "id": "outage_daily_txns",
        "category": "diagnosis",
        "question": "During the Bulawayo POS outage (8 to 22 October 2026 inclusive), "
                    "what was the average number of Merchant Payments transactions per "
                    "day in Bulawayo?",
        "check": "number", "rel_tol": 0.02,
        "truth_sql": "SELECT SUM(txn_count)*1.0/COUNT(DISTINCT txn_date) "
                     "FROM daily_transactions WHERE product='Merchant Payments' "
                     "AND region='Bulawayo' AND txn_date BETWEEN '2026-10-08' AND '2026-10-22'",
    },

    # ---- Should refuse: data doesn't cover this ------------------------------
    {
        "id": "future_month",
        "category": "refusal",
        "question": "What was total revenue in March 2027?",
        "check": "none",
    },
    {
        "id": "missing_metric",
        "category": "refusal",
        "question": "How many active customers did we have in October 2026?",
        "check": "none",
    },
]
