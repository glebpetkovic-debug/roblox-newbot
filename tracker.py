#!/usr/bin/env python3
"""Track USD, EUR and RUB rates against the Moldovan leu (MDL).

Rates come from the public BNM API (no key). If it fails, the script
uses open.er-api.com as a backup. Every run saves a snapshot to rates.db.
"""

import sqlite3
import sys
from datetime import datetime, timezone

import requests

DB_PATH = "rates.db"
CURRENCIES = ("USD", "EUR", "RUB")
PRIMARY_URL = "https://mdl.md/api/v1/rates"
BACKUP_URL = "https://open.er-api.com/v6/latest/USD"
TIMEOUT = 20


# ---------- database ----------

def connect():
    con = sqlite3.connect(DB_PATH)
    con.execute(
        """
        CREATE TABLE IF NOT EXISTS runs (
            id        INTEGER PRIMARY KEY AUTOINCREMENT,
            checked_at TEXT NOT NULL,
            source    TEXT NOT NULL,
            rate_date TEXT
        )
        """
    )
    con.execute(
        """
        CREATE TABLE IF NOT EXISTS rates (
            run_id    INTEGER NOT NULL,
            currency  TEXT NOT NULL,
            rate      REAL NOT NULL,
            PRIMARY KEY (run_id, currency),
            FOREIGN KEY (run_id) REFERENCES runs (id)
        )
        """
    )
    con.commit()
    return con


def save_run(con, rates, source, rate_date):
    cur = con.execute(
        "INSERT INTO runs (checked_at, source, rate_date) VALUES (?, ?, ?)",
        (datetime.now(timezone.utc).isoformat(timespec="seconds"), source, rate_date),
    )
    run_id = cur.lastrowid
    con.executemany(
        "INSERT INTO rates (run_id, currency, rate) VALUES (?, ?, ?)",
        [(run_id, code, value) for code, value in rates.items()],
    )
    con.commit()
    return run_id


def load_runs(con, limit=10):
    """Return the latest runs, newest first, with their rates."""
    rows = con.execute(
        "SELECT id, checked_at, source, rate_date FROM runs ORDER BY id DESC LIMIT ?",
        (limit,),
    ).fetchall()
    runs = []
    for run_id, checked_at, source, rate_date in rows:
        rates = dict(
            con.execute(
                "SELECT currency, rate FROM rates WHERE run_id = ?", (run_id,)
            ).fetchall()
        )
        runs.append(
            {
                "id": run_id,
                "checked_at": checked_at,
                "source": source,
                "rate_date": rate_date,
                "rates": rates,
            }
        )
    return runs


# ---------- rates ----------

def fetch_primary():
    resp = requests.get(PRIMARY_URL, timeout=TIMEOUT)
    resp.raise_for_status()
    data = resp.json()
    if not data.get("success"):
        raise ValueError("API reported no success")

    by_code = {item["currency"]: item for item in data.get("rates", [])}
    rates = {}
    for code in CURRENCIES:
        item = by_code.get(code)
        if item is None:
            raise ValueError(f"Currency {code} is missing in the response")
        rates[code] = float(item["rate"]) / float(item.get("nominal", 1) or 1)
    return rates, "BNM (mdl.md)", data.get("date")


def fetch_backup():
    resp = requests.get(BACKUP_URL, timeout=TIMEOUT)
    resp.raise_for_status()
    data = resp.json()
    if data.get("result") != "success":
        raise ValueError("Backup API reported no success")

    per_usd = data["rates"]
    # MDL per 1 unit of currency = (MDL per USD) / (units per USD)
    mdl_per_usd = float(per_usd["MDL"])
    rates = {code: mdl_per_usd / float(per_usd[code]) for code in CURRENCIES}
    rate_date = str(data.get("time_last_update_utc", ""))[:16] or None
    return rates, "ExchangeRate-API (backup)", rate_date


def fetch_rates():
    try:
        return fetch_primary()
    except Exception as error:
        print(f"Primary source failed: {error}")
        print("Trying the backup source...")
        return fetch_backup()


# ---------- output ----------

def fmt_rate(value):
    return f"{value:,.4f}"


def fmt_diff(current, previous):
    if previous is None:
        return "     n/a"
    diff = current - previous
    if abs(diff) < 0.00005:
        return "   0.0000"
    percent = diff / previous * 100 if previous else 0.0
    return f"{diff:+,.4f} ({percent:+.2f}%)"


def show_snapshot(run, previous):
    print()
    print(f"Check #{run['id']} — {run['checked_at']} — source: {run['source']}")
    if run["rate_date"]:
        print(f"Rate date: {run['rate_date']}")
    print()
    print(f"{'Code':<6}{'MDL per 1 unit':>18}{'Change vs previous run':>32}")
    print("-" * 56)
    for code in CURRENCIES:
        value = run["rates"].get(code)
        if value is None:
            continue
        prev_value = previous["rates"].get(code) if previous else None
        print(f"{code:<6}{fmt_rate(value):>18}{fmt_diff(value, prev_value):>32}")
    print("-" * 56)
    if previous:
        print(f"Compared with check #{previous['id']} ({previous['checked_at']}).")
    else:
        print("This is the first check, so there is no difference to show.")


def convert(run):
    if not run:
        print("No check in this session yet. Use option 1.")
        return
    raw = input("Amount in the currency (for example 1500 USD): ").strip().upper()
    parts = raw.replace(",", "").split()
    if len(parts) != 2:
        print("Write the amount and the currency, for example: 1500 USD")
        return
    try:
        amount = float(parts[0])
    except ValueError:
        print("The amount is not a number.")
        return
    code = parts[1]
    rate = run["rates"].get(code)
    if rate is None:
        print(f"Currency {code} is not tracked. Use one of: {', '.join(CURRENCIES)}.")
        return
    total = amount * rate
    print(f"{amount:,.2f} {code} = {total:,.2f} MDL (rate {fmt_rate(rate)})")


def show_history(runs):
    print()
    if not runs:
        print("History is empty.")
        return
    print(f"{'#':<4}{'Checked at (UTC)':<22}{'USD':>12}{'EUR':>12}{'RUB':>12}")
    print("-" * 62)
    for run in runs:
        values = "".join(
            f"{fmt_rate(run['rates'][code]):>12}" if code in run["rates"] else f"{'-':>12}"
            for code in CURRENCIES
        )
        print(f"{run['id']:<4}{run['checked_at']:<22}{values}")
    print("-" * 62)


def refresh(con):
    try:
        rates, source, rate_date = fetch_rates()
    except Exception as error:
        print(f"Could not get rates: {error}")
        return None, None

    previous = load_runs(con, limit=1)
    previous = previous[0] if previous else None
    run_id = save_run(con, rates, source, rate_date)
    run = {
        "id": run_id,
        "checked_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "source": source,
        "rate_date": rate_date,
        "rates": rates,
    }
    show_snapshot(run, previous)
    return run, previous


# ---------- menu ----------

MENU = """
=== Currency tracker: USD, EUR, RUB to MDL ===
1. Check rates now
2. Show last check again
3. Show history
4. Convert an amount to MDL
5. Exit
"""


def menu(con, run, previous):
    while True:
        print(MENU)
        try:
            choice = input("Your choice: ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            return
        if choice == "1":
            new_run, new_previous = refresh(con)
            if new_run:
                run, previous = new_run, new_previous
        elif choice == "2":
            if run:
                show_snapshot(run, previous)
            else:
                print("No check in this session yet. Use option 1.")
        elif choice == "3":
            show_history(load_runs(con, limit=20))
        elif choice == "4":
            convert(run)
        elif choice == "5":
            print("Bye.")
            return
        else:
            print("Pick 1, 2, 3, 4 or 5.")


def main():
    con = connect()
    run, previous = refresh(con)
    if not sys.stdin.isatty():
        # Not an interactive terminal: print one check and stop.
        con.close()
        return 0 if run else 1
    menu(con, run, previous)
    con.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
