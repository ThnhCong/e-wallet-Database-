#!/usr/bin/env python3
"""Integration tests for Topic 5 (E-Wallet): transaction rollback, concurrent transfers,
balance audit trail (balance_before/balance_after), sp_SaoKe running balance, and fixed-rate FX.

Run against a disposable MySQL 8 database installed with All_Migrations.sql,
All_Triggers.sql, and All_Procedures.sql:

    python src/test_rollback_and_concurrency.py --user root --password '...' [--host 127.0.0.1] [--database ewallet]
"""
import argparse
import random
import sys
import threading
import uuid
from decimal import Decimal as D, ROUND_HALF_UP

import pymysql
from pymysql import err as mysql_errors

RESULTS = []


def check(name, cond, detail=""):
    RESULTS.append((name, bool(cond)))
    print(f"[{'PASS' if cond else 'FAIL'}] {name}" + (f" -> {detail}" if detail and not cond else ""))


def connect(args):
    return pymysql.connect(
        host=args.host, port=args.port, user=args.user, password=args.password,
        database=args.database, autocommit=False, cursorclass=pymysql.cursors.DictCursor,
    )


def new_wallet(conn, user_id, currency, bank_id):
    with conn.cursor() as cur:
        cur.execute("INSERT INTO wallets(user_id, currency) VALUES(%s, %s)", (user_id, currency))
        wid = cur.lastrowid
        cur.execute(
            "INSERT INTO bank_accounts(wallet_id, bank_id, account_number) VALUES(%s, %s, %s)",
            (wid, bank_id, str(random.randint(10**11, 10**12 - 1))),
        )
    conn.commit()
    return wid


def deposit(conn, wallet_id, amount):
    with conn.cursor() as cur:
        cur.execute("INSERT INTO transactions(sender_id, receiver_id, type, amount) VALUES(NULL, %s, 'DEPOSIT', %s)", (wallet_id, amount))
        tid = cur.lastrowid
        cur.execute("UPDATE transactions SET status='SUCCESS' WHERE transaction_id=%s", (tid,))
    conn.commit()
    return tid


def get_wallet(conn, wid):
    with conn.cursor() as cur:
        cur.execute("SELECT * FROM wallets WHERE wallet_id=%s", (wid,))
        row = cur.fetchone()
    conn.commit()
    return row


def run(args):
    tag = uuid.uuid4().hex[:8]
    conn = connect(args)
    try:
        with conn.cursor() as cur:
            cur.execute("INSERT INTO banks(name) VALUES(%s)", (f"RbBank_{tag}",))
            bank_id = cur.lastrowid
            cur.execute("INSERT INTO users(user_name, password_hash, email, phone) VALUES(%s,'x',%s,%s)",
                        (f"rb_a_{tag}", f"rb_a_{tag}@t.com", f"7{int(tag,16)%10**8:08d}1"))
            ua = cur.lastrowid
            cur.execute("INSERT INTO users(user_name, password_hash, email, phone) VALUES(%s,'x',%s,%s)",
                        (f"rb_b_{tag}", f"rb_b_{tag}@t.com", f"7{int(tag,16)%10**8:08d}2"))
            ub = cur.lastrowid
        conn.commit()

        wa = new_wallet(conn, ua, "USD", bank_id)
        wb = new_wallet(conn, ub, "USD", bank_id)
        w_eur = new_wallet(conn, ub, "EUR", bank_id)
        deposit(conn, wa, D("200.00"))

        # 1. Insufficient balance rollback
        with conn.cursor() as cur:
            cur.execute("SELECT COUNT(*) AS c FROM audit_logs WHERE wallet_id IN (%s,%s) AND action='BALANCE_CHANGE'", (wa, wb))
            logs_before = cur.fetchone()["c"]
        conn.commit()
        failed_msg = ""
        try:
            with conn.cursor() as cur:
                cur.callproc("sp_ChuyenTien", (wa, wb, D("250.00")))
                while cur.nextset():
                    pass
            conn.commit()
        except mysql_errors.Error as e:
            conn.rollback()
            failed_msg = str(e)
        with conn.cursor() as cur:
            cur.execute("SELECT COUNT(*) AS c FROM audit_logs WHERE wallet_id IN (%s,%s) AND action='BALANCE_CHANGE'", (wa, wb))
            logs_after = cur.fetchone()["c"]
        conn.commit()
        check("Insufficient balance transfer is rejected", "insufficient balance" in failed_msg.lower(), failed_msg)
        check("Rollback preserves sender/receiver balances",
              get_wallet(conn, wa)["balance"] == D("200.00") and get_wallet(conn, wb)["balance"] == D("0.00"))
        check("Rollback does not emit BALANCE_CHANGE audit rows", logs_after == logs_before, f"{logs_before} -> {logs_after}")

        # 2. Same-wallet & weekly-limit rollback
        deposit(conn, wa, D("600.00"))  # balance = 800, weekly limit = 500
        try:
            with conn.cursor() as cur:
                cur.callproc("sp_ChuyenTien", (wa, wb, D("501.00")))
            conn.commit()
            over_ok = True
        except mysql_errors.Error as e:
            conn.rollback()
            over_ok = False
        check("Transfer exceeding weekly limit (501 > 500) rolls back",
              not over_ok and get_wallet(conn, wa)["balance"] == D("800.00") and get_wallet(conn, wa)["remain_limit_week"] == D("500.00"))

        # 3. Concurrent transfers: 5 threads each try to transfer 200 USD from wa (limit=500 -> max 2 succeed!)
        results_lock = threading.Lock()
        outcomes = []
        barrier = threading.Barrier(5)

        def worker():
            wconn = connect(args)
            try:
                barrier.wait(timeout=10)
                with wconn.cursor() as cur:
                    cur.callproc("sp_ChuyenTien", (wa, wb, D("200.00")))
                    while cur.nextset():
                        pass
                wconn.commit()
                with results_lock:
                    outcomes.append("OK")
            except mysql_errors.Error as e:
                wconn.rollback()
                with results_lock:
                    outcomes.append(f"ERR:{e.args[0]}")
            finally:
                wconn.close()

        threads = [threading.Thread(target=worker) for _ in range(5)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        ok_count = outcomes.count("OK")
        wa_after = get_wallet(conn, wa)
        wb_after = get_wallet(conn, wb)
        check("Concurrent transfers: exactly 2 of 5 succeed within 500 USD limit", ok_count == 2, str(outcomes))
        check("Concurrent transfers: balance never negative & sum strictly conserved (800.00)",
              wa_after["balance"] == D("400.00") and wb_after["balance"] == D("400.00")
              and wa_after["balance"] + wb_after["balance"] == D("800.00"),
              f"wa={wa_after['balance']} wb={wb_after['balance']}")
        check("Concurrent transfers: remain_limit_week = 100.00", wa_after["remain_limit_week"] == D("100.00"),
              str(wa_after["remain_limit_week"]))

        # 4. Cross-currency transfer using fixed-rate (USD -> EUR) + 1% fee
        with conn.cursor() as cur:
            cur.callproc("sp_ChuyenTien", (wa, w_eur, D("100.00")))
            fx_row = cur.fetchone()
            while cur.nextset():
                pass
        conn.commit()
        expected_gross = (D("100.00") * D("0.92592593")).quantize(D("0.01"), rounding=ROUND_HALF_UP)
        expected_fee = (expected_gross * D("0.01")).quantize(D("0.01"), rounding=ROUND_HALF_UP)
        expected_recv = expected_gross - expected_fee
        check("Cross-currency USD->EUR uses fixed-rate with 1% fee",
              fx_row["received_amount"] == expected_recv and fx_row["conversion_fee"] == expected_fee
              and get_wallet(conn, w_eur)["balance"] == expected_recv, str(fx_row))

        # 5. Balance audit log chain matches actual deltas
        with conn.cursor() as cur:
            cur.execute("SELECT balance_before, balance_after FROM audit_logs WHERE wallet_id=%s AND action='BALANCE_CHANGE' ORDER BY audit_log_id", (wa,))
            chain = cur.fetchall()
        conn.commit()
        chain_ok = len(chain) >= 4 and chain[0]["balance_before"] == D("0.00") and chain[-1]["balance_after"] == D("300.00")
        for i in range(1, len(chain)):
            chain_ok = chain_ok and (chain[i]["balance_before"] == chain[i - 1]["balance_after"])
        check("audit_logs BALANCE_CHANGE forms an unbroken balance_before -> balance_after chain", chain_ok, str(chain))

        # 6. sp_SaoKe running balance equals wallets.balance
        with conn.cursor() as cur:
            cur.callproc("sp_SaoKe", (wa, None, None))
            stmt = cur.fetchall()
            while cur.nextset():
                pass
        conn.commit()
        check("sp_SaoKe running_balance matches final wallet balance (300.00)",
              bool(stmt) and stmt[-1]["running_balance"] == D("300.00"),
              str(stmt[-1] if stmt else None))
    finally:
        conn.close()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=3306)
    ap.add_argument("--user", default="root")
    ap.add_argument("--password", default="")
    ap.add_argument("--database", default="ewallet")
    args = ap.parse_args()
    run(args)
    failed = [n for n, ok in RESULTS if not ok]
    print(f"\n{len(RESULTS) - len(failed)}/{len(RESULTS)} passed")
    for n in failed:
        print("  FAILED:", n)
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
