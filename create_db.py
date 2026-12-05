"""
Builds a synthetic mobile-money database (fintech.db) for the analyst agent.

All data is fake. A few patterns are planted on purpose so the agent has
something real to find:
  - Steady growth plus December seasonality on most products
  - An October 2026 dip in Merchant Payments, concentrated in Bulawayo
    (a simulated 15-day POS outage, 8-22 Oct)
  - Airtime slowly losing share to Data Bundles
"""
import sqlite3
import random
from datetime import date, timedelta

random.seed(42)
DB = "fintech.db"

PRODUCTS = {
    # product: (base daily txns, avg value USD, fee rate)
    "Airtime":           (42000, 1.5, 0.020),
    "Data Bundles":      (18000, 3.0, 0.020),
    "Merchant Payments": (25000, 12.0, 0.015),
    "P2P Transfers":     (30000, 25.0, 0.010),
    "Bill Payments":     (6000, 30.0, 0.012),
    "Payroll":           (900, 180.0, 0.005),
}
REGIONS = {"Harare": 0.42, "Bulawayo": 0.20, "Manicaland": 0.12,
           "Midlands": 0.14, "Masvingo": 0.12}
CHANNELS = {"USSD": 0.55, "App": 0.35, "Agent": 0.10}


def daily_factor(product, d, start):
    days = (d - start).days
    growth = 1 + 0.0006 * days                      # ~22% a year
    season = 1.18 if d.month == 12 else 1.0         # festive spike
    weekend = 0.85 if d.weekday() >= 5 else 1.0
    if product == "Airtime":
        growth *= 1 - 0.0002 * days                 # slow decline
    if product == "Data Bundles":
        growth *= 1 + 0.0003 * days                 # faster growth
    return growth * season * weekend * random.uniform(0.93, 1.07)


def main():
    con = sqlite3.connect(DB)
    cur = con.cursor()
    cur.executescript("""
        DROP TABLE IF EXISTS daily_transactions;
        DROP TABLE IF EXISTS products;
        DROP TABLE IF EXISTS incidents;

        CREATE TABLE products (
            product TEXT PRIMARY KEY,
            fee_rate REAL,
            launched TEXT
        );
        CREATE TABLE daily_transactions (
            txn_date TEXT,       -- YYYY-MM-DD
            product TEXT,
            region TEXT,
            channel TEXT,
            txn_count INTEGER,
            value_usd REAL,      -- total value moved
            revenue_usd REAL     -- fees earned
        );
        CREATE TABLE incidents (
            start_date TEXT,
            end_date TEXT,
            region TEXT,
            system TEXT,
            description TEXT
        );
    """)

    for p, (_, _, fee) in PRODUCTS.items():
        cur.execute("INSERT INTO products VALUES (?,?,?)", (p, fee, "2018-01-01"))

    cur.execute("INSERT INTO incidents VALUES (?,?,?,?,?)",
                ("2026-10-08", "2026-10-22", "Bulawayo", "POS gateway",
                 "Merchant POS terminals intermittently offline"))

    start, end = date(2025, 1, 1), date(2026, 11, 30)
    rows, d = [], start
    while d <= end:
        for p, (base, avg_val, fee) in PRODUCTS.items():
            f = daily_factor(p, d, start)
            for r, rshare in REGIONS.items():
                for c, cshare in CHANNELS.items():
                    shock = 1.0
                    if (p == "Merchant Payments" and r == "Bulawayo"
                            and date(2026, 10, 8) <= d <= date(2026, 10, 22)):
                        shock = 0.10 if c != "Agent" else 0.8
                    n = int(base * f * rshare * cshare * shock)
                    val = n * avg_val * random.uniform(0.95, 1.05)
                    rows.append((d.isoformat(), p, r, c, n,
                                 round(val, 2), round(val * fee, 2)))
        d += timedelta(days=1)

    cur.executemany("INSERT INTO daily_transactions VALUES (?,?,?,?,?,?,?)", rows)
    cur.execute("CREATE INDEX idx_date ON daily_transactions(txn_date)")
    con.commit()
    con.close()
    print(f"Created {DB} with {len(rows):,} rows")


if __name__ == "__main__":
    main()
