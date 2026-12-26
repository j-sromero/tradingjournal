#!/usr/bin/env python3
"""
Capital-impact and position-sizing analysis for journal_v3.db.

Usage:
    python script.py [--db journal_v3.db] [--top 10] [--year 2026]
"""

import argparse
import os
import sqlite3
import pandas as pd


def load_closed_trades(db_path: str, year: str | None = None) -> pd.DataFrame:
    if not os.path.exists(db_path):
        raise FileNotFoundError(f"Database not found: {db_path}")

    query = """
        SELECT
            id,
            symbol,
            COALESCE(direction, 'long') AS direction,
            entry_datetime,
            exit_datetime,
            entry_price,
            exit_price,
            quantity,
            ib_commission
        FROM trades
        WHERE exit_datetime IS NOT NULL
          AND exit_price IS NOT NULL
          AND entry_price IS NOT NULL
          AND quantity IS NOT NULL
    """
    params = []
    if year:
        query += " AND (substr(entry_datetime, 1, 4) = ? OR substr(exit_datetime, 1, 4) = ?)"
        params.extend([year, year])

    with sqlite3.connect(db_path) as conn:
        df = pd.read_sql_query(query, conn, params=params)

    if df.empty:
        return df

    direction_sign = df["direction"].str.lower().map(lambda d: -1.0 if d == "short" else 1.0)
    df["position_value"] = (df["quantity"] * df["entry_price"]).abs()
    df["fees"] = df["ib_commission"].fillna(0.0)
    df["pnl"] = (df["exit_price"] - df["entry_price"]) * df["quantity"] * direction_sign - df["fees"]
    df["return"] = ((df["exit_price"] - df["entry_price"]) * direction_sign) / df["entry_price"]
    df["impact"] = df["position_value"] * df["return"]
    return df


def main(argv=None):
    parser = argparse.ArgumentParser(description="Analyze worst trades by capital impact.")
    parser.add_argument(
        "--db",
        default=os.path.join(os.path.dirname(os.path.abspath(__file__)), "journal_v3.db"),
        help="Path to SQLite database (default: journal_v3.db)",
    )
    parser.add_argument("--top", type=int, default=10, help="Number of worst trades to print")
    parser.add_argument("--year", help="Optional 4-digit year filter")
    args = parser.parse_args(argv)

    trades = load_closed_trades(args.db, year=args.year)
    if trades.empty:
        print("No closed trades found.")
        return

    worst_trades = trades.nsmallest(args.top, "impact")
    median_size = trades["position_value"].median()

    print(f"Worst {len(worst_trades)} trades by capital impact:")
    cols = ["id", "symbol", "direction", "entry_datetime", "exit_datetime", "position_value", "pnl", "return", "impact"]
    print(worst_trades[cols].to_string(index=False))
    print(f"\nSuggested sizing rule: Cap position size at median = ${median_size:.2f}")


if __name__ == "__main__":
    main()
