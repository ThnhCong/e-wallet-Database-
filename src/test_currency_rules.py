#!/usr/bin/env python3
"""Integration tests for the VND / USD / EUR rules: wallet limits, minimum deposit / withdraw /
transfer amounts, cross-currency conversion (rate, 1% fee) and the triggers that protect them.

Run on a DISPOSABLE MySQL 8 database that already has All_Migrations.sql, All_Triggers.sql and
All_Procedures.sql applied (the test overwrites currency_exchange_rates and restores it at the end):

    pip install PyMySQL
    python src/test_currency_rules.py --user root --password '...' [--host 127.0.0.1] [--database ewallet]

transactions / audit_logs cannot be deleted by design, so test rows (email 'fxtest_...') remain.
"""
import argparse
import sys
import time
import uuid
from decimal import Decimal as D, ROUND_HALF_UP

import pymysql
from pymysql import err as mysql_errors

RESULTS = []


def record(name, ok, detail=""):
    RESULTS.append((name, ok))
    print(f"[{'PASS' if ok else 'FAIL'}] {name}" + (f"  -> {detail}" if detail and not ok else ""))


def check(name, cond, detail=""):
    record(name, bool(cond), detail)


class DB:
    def __init__(self, args):
        self.conn = pymysql.connect(host=args.host, port=args.port, user=args.user, password=args.password,
                                    database=args.database, autocommit=False, cursorclass=pymysql.cursors.DictCursor)

    def q(self, sql, params=()):
        cur = self.conn.cursor()
        cur.execute(sql, params)
        return cur

    def one(self, sql, params=()):
        row = self.q(sql, params).fetchone()
        self.conn.commit()
        return row

    def call(self, proc, params=()):
        cur = self.conn.cursor()
        cur.callproc(proc, params)
        rows = cur.fetchall()
        while cur.nextset():
            pass
        self.conn.commit()
        return rows

    def reject(self, name, fn, msg_part):
        """fn() must be refused by a trigger / procedure (SQLSTATE 45000 -> errno 1644) with msg_part in the message."""
        try:
            fn()
            self.conn.rollback()
            record(name, False, "was accepted")
        except mysql_errors.Error as e:
            self.conn.rollback()
            errno, text = (e.args + ("",))[:2]
            record(name, errno == 1644 and msg_part.lower() in str(text).lower(), f"errno={errno} msg={text!r} expected {msg_part!r}")

    def balance(self, wid):
        return self.one("SELECT balance FROM wallets WHERE wallet_id=%s", (wid,))["balance"]

    def wallet(self, wid):
        return self.one("SELECT * FROM wallets WHERE wallet_id=%s", (wid,))


# ------------------------------------------------------------------ helpers
def new_wallet(db, user, cur):
    """Create an ordinary wallet without any bank link; transfers must still work."""
    wid = db.q("INSERT INTO wallets(user_id,currency) VALUES(%s,%s)", (user, cur)).lastrowid
    db.conn.commit()
    return wid


def settle(db, sender, receiver, typ, amount, final="SUCCESS", **extra):
    """INSERT PENDING then PENDING -> final, the way the application does it (one DB transaction)."""
    cols = ["sender_id", "receiver_id", "type", "amount"] + list(extra)
    vals = [sender, receiver, typ, amount] + list(extra.values())
    try:
        tid = db.q(f"INSERT INTO transactions({','.join(cols)}) VALUES({','.join(['%s'] * len(vals))})", vals).lastrowid
        db.q("UPDATE transactions SET status=%s WHERE transaction_id=%s", (final, tid))
        db.conn.commit()
        return tid
    except Exception:
        db.conn.rollback()
        raise


def accepted(db, name, fn):
    try:
        fn()
        record(name, True)
    except Exception as e:  # noqa: BLE001
        db.conn.rollback()
        record(name, False, str(e))


def money(x):
    return D(x).quantize(D("0.01"), rounding=ROUND_HALF_UP)


def expected_conversion(amount, rate):
    gross = money(D(amount) * D(rate))
    fee = money(gross * D("0.01"))
    return gross, fee, gross - fee


RATES = {("USD", "VND"): "25000", ("VND", "USD"): "0.00004000", ("EUR", "USD"): "1.08",
         ("USD", "EUR"): "0.92592593", ("EUR", "VND"): "27000", ("VND", "EUR"): "0.00003704"}


def run(db):
    tag = uuid.uuid4().hex[:8]
    # ---------------------------------------------------------------- 0. fixtures
    users = []
    for i in (1, 2):
        users.append(db.q("INSERT INTO users(user_name,password_hash,email,phone) VALUES(%s,'x',%s,%s)",
                          (f"fxtest_{tag}_{i}", f"fxtest_{tag}_{i}@t.com", f"8{int(tag, 16) % 10**8:08d}{i}")).lastrowid)
    db.conn.commit()
    ua, ub = users

    saved = db.q("SELECT * FROM currency_exchange_rates").fetchall()
    db.conn.commit()
    for (b, q_), r in RATES.items():
        db.q("CALL sp_fx_rate_upsert(%s,%s,%s,'test',UTC_TIMESTAMP())", (b, q_, r))
    db.conn.commit()

    try:
        # ------------------------------------------------------------ 1. currencies, limits, rules table
        rules = {r["currency"]: r for r in db.q("SELECT * FROM currency_rules").fetchall()}
        db.conn.commit()
        check("currency_rules has exactly VND, USD, EUR", set(rules) == {"VND", "USD", "EUR"}, str(set(rules)))
        exp = {"VND": (D(10_000_000), D(50_000)), "USD": (D(500), D(5)), "EUR": (D(500), D(5))}
        for c, (lim, mn) in exp.items():
            r = rules.get(c, {})
            check(f"{c}: weekly limit {lim}, min deposit/withdraw/transfer {mn}",
                  r.get("weekly_transfer_limit") == lim and r.get("min_deposit") == mn
                  and r.get("min_withdraw") == mn and r.get("min_transfer") == mn, str(r))

        W = {}
        for c in ("VND", "USD", "EUR"):
            W[("A", c)] = new_wallet(db, ua, c)
            W[("B", c)] = new_wallet(db, ub, c)
            w = db.wallet(W[("A", c)])
            check(f"{c} wallet gets limit_week={exp[c][0]} and remain_limit_week=limit, balance 0, ACTIVE",
                  w["limit_week"] == exp[c][0] and w["remain_limit_week"] == exp[c][0]
                  and w["balance"] == 0 and w["status"] == "ACTIVE", str(w))
        lower = db.q("INSERT INTO wallets(user_id,currency,limit_week) VALUES(%s,'eur',1)", (ua,)).lastrowid
        db.conn.commit()
        w = db.wallet(lower)
        check("'eur' (lower case) is normalised to EUR and a caller-supplied limit_week is overwritten",
              w["currency"] == "EUR" and w["limit_week"] == D(500), str(w))
        db.reject("GBP wallet is rejected", lambda: db.q("INSERT INTO wallets(user_id,currency) VALUES(%s,'GBP')", (ua,)),
                  "Unsupported currency")

        # currencies are fixed: nobody can add, rename or delete a rule row
        db.reject("adding a new currency (GBP) to currency_rules is rejected",
                  lambda: db.q("INSERT INTO currency_rules VALUES('GBP',100,1,1,1)"), "")
        db.reject("renaming a currency in currency_rules is rejected",
                  lambda: db.q("UPDATE currency_rules SET currency='EUR' WHERE currency='USD'"), "")
        db.reject("deleting a currency from currency_rules is rejected",
                  lambda: db.q("DELETE FROM currency_rules WHERE currency='EUR'"), "currencies cannot be removed")

        # ------------------------------------------------------------ 2. minimum deposit
        below = {"VND": D("49999"), "USD": D("4.99"), "EUR": D("4.99")}
        for c in ("VND", "USD", "EUR"):
            wid = W[("A", c)]
            db.reject(f"DEPOSIT {below[c]} {c} (below minimum) is rejected",
                      lambda wid=wid, c=c: settle(db, None, wid, "DEPOSIT", below[c]), "Deposit amount is below the minimum")
            accepted(db, f"DEPOSIT exactly {exp[c][1]} {c} (the minimum) is accepted",
                     lambda wid=wid, c=c: settle(db, None, wid, "DEPOSIT", exp[c][1]))
        for c, amt in (("VND", 5_000_000), ("USD", 1000), ("EUR", 1000)):
            settle(db, None, W[("A", c)], "DEPOSIT", amt)       # working capital for the tests below
            settle(db, None, W[("B", c)], "DEPOSIT", amt)

        # ------------------------------------------------------------ 3. minimum withdraw
        for c in ("VND", "USD", "EUR"):
            wid = W[("A", c)]
            db.reject(f"WITHDRAW {below[c]} {c} (below minimum) is rejected",
                      lambda wid=wid, c=c: settle(db, wid, None, "WITHDRAW", below[c]), "Withdrawal amount is below the minimum")
            accepted(db, f"WITHDRAW exactly {exp[c][1]} {c} (the minimum) is accepted",
                     lambda wid=wid, c=c: settle(db, wid, None, "WITHDRAW", exp[c][1]))

        # ------------------------------------------------------------ 4. minimum transfer (same currency)
        for c in ("VND", "USD", "EUR"):
            a, b = W[("A", c)], W[("B", c)]
            db.reject(f"TRANSFER {below[c]} {c} (below minimum) is rejected",
                      lambda a=a, b=b, c=c: settle(db, a, b, "TRANSFER", below[c]), "below the minimum for the source currency")
            a0, b0 = db.balance(a), db.balance(b)
            settle(db, a, b, "TRANSFER", exp[c][1])
            check(f"TRANSFER exactly {exp[c][1]} {c}: sender -amount, receiver +amount, no fee",
                  db.balance(a) == a0 - exp[c][1] and db.balance(b) == b0 + exp[c][1])

        # ------------------------------------------------------------ 5. cross-currency via sp_ChuyenTien, all 6 pairs
        amounts = {("VND", "USD"): 1_000_000, ("VND", "EUR"): 1_000_000, ("USD", "VND"): 100,
                   ("USD", "EUR"): 100, ("EUR", "USD"): 100, ("EUR", "VND"): 100}
        for (src, dst), amt in amounts.items():
            a, b = W[("A", src)], W[("B", dst)]
            gross, fee, recv = expected_conversion(amt, RATES[(src, dst)])
            a0, b0, rem0 = db.balance(a), db.balance(b), db.wallet(a)["remain_limit_week"]
            rows = db.call("sp_ChuyenTien", (a, b, amt))
            row = rows[0]
            check(f"{src}->{dst} {amt}: received {recv} {dst}, fee {fee} (1% of converted {gross}), stored rate/currencies",
                  row["received_amount"] == recv and row["conversion_fee"] == fee
                  and row["source_currency"] == src and row["target_currency"] == dst
                  and row["exchange_rate"] == D(RATES[(src, dst)]), str(row))
            check(f"{src}->{dst}: sender debited exactly {amt}, receiver credited {recv}, weekly limit used {amt} {src}",
                  db.balance(a) == a0 - amt and db.balance(b) == b0 + recv
                  and db.wallet(a)["remain_limit_week"] == rem0 - amt)
            t = db.one("SELECT * FROM transactions WHERE transaction_id=%s", (row["transaction_id"],))
            check(f"{src}->{dst}: transaction row persists rate, fee, received_amount and SUCCESS",
                  t["status"] == "SUCCESS" and t["received_amount"] == recv and t["conversion_fee"] == fee
                  and t["exchange_rate"] == D(RATES[(src, dst)]))

        a, b = W[("A", "VND")], W[("B", "USD")]
        db.reject("cross-currency below the SOURCE-currency minimum (49,999 VND -> USD) is rejected",
                  lambda: db.call("sp_ChuyenTien", (a, b, 49999)), "below the minimum for the source currency")

        # ------------------------------------------------------------ 6. triggers: cross-currency tampering
        ve, vu = W[("A", "VND")], W[("B", "USD")]
        rate = D(RATES[("VND", "USD")])
        gross, fee, recv = expected_conversion(1_000_000, rate)
        good = dict(received_amount=recv, exchange_rate=rate, conversion_fee=fee, source_currency="VND", target_currency="USD")
        db.reject("direct INSERT of a cross-currency TRANSFER without FX data is rejected",
                  lambda: settle(db, ve, vu, "TRANSFER", 1_000_000), "different currencies")
        fake_rate = D("0.5")
        fg, ff, fr = expected_conversion(1_000_000, fake_rate)
        db.reject("cross-currency TRANSFER with an internally consistent but FAKE rate is rejected",
                  lambda: settle(db, ve, vu, "TRANSFER", 1_000_000, received_amount=fr, exchange_rate=fake_rate,
                                 conversion_fee=ff, source_currency="VND", target_currency="USD"), "FX quote metadata")
        db.reject("cross-currency TRANSFER with the right rate but a wrong fee is rejected",
                  lambda: settle(db, ve, vu, "TRANSFER", 1_000_000, **{**good, "conversion_fee": fee - D("0.30"),
                                                                       "received_amount": recv + D("0.30")}), "FX quote metadata")
        db.reject("cross-currency TRANSFER with the right rate but inflated received_amount is rejected",
                  lambda: settle(db, ve, vu, "TRANSFER", 1_000_000, **{**good, "received_amount": recv + 1}), "FX quote metadata")
        db.reject("cross-currency TRANSFER with swapped currency labels is rejected",
                  lambda: settle(db, ve, vu, "TRANSFER", 1_000_000, **{**good, "source_currency": "USD", "target_currency": "VND"}),
                  "FX quote metadata")
        db.reject("same-currency TRANSFER carrying a fee / rate is rejected",
                  lambda: settle(db, W[("A", "USD")], W[("B", "USD")], "TRANSFER", 10, conversion_fee=D("1")),
                  "Same-currency transfer must not apply")
        db.reject("DEPOSIT with a fake received_amount (credit more than amount) is rejected",
                  lambda: settle(db, None, W[("A", "VND")], "DEPOSIT", 100_000, received_amount=D("999999999")),
                  "cannot carry FX")
        db.reject("WITHDRAW with a fee is rejected",
                  lambda: settle(db, W[("A", "VND")], None, "WITHDRAW", 100_000, conversion_fee=D("5")), "cannot carry FX")

        # a correct hand-built cross-currency row is accepted and settles with received_amount
        a0, b0 = db.balance(ve), db.balance(vu)
        tid = settle(db, ve, vu, "TRANSFER", 1_000_000, **good)
        check("valid hand-built cross-currency TRANSFER settles: sender -amount, receiver +received_amount",
              db.balance(ve) == a0 - 1_000_000 and db.balance(vu) == b0 + recv)

        # PENDING row: FX columns are immutable when it is settled
        tid = db.q("INSERT INTO transactions(sender_id,receiver_id,type,amount,received_amount,exchange_rate,conversion_fee,"
                   "source_currency,target_currency) VALUES(%s,%s,'TRANSFER',1000000,%s,%s,%s,'VND','USD')",
                   (ve, vu, recv, rate, fee)).lastrowid
        db.conn.commit()
        db.reject("changing received_amount while settling a PENDING cross-currency row is rejected",
                  lambda: db.q("UPDATE transactions SET received_amount=%s, status='SUCCESS' WHERE transaction_id=%s", (recv + 1000, tid)),
                  "Only transaction status")
        db.reject("changing exchange_rate while settling a PENDING row is rejected",
                  lambda: db.q("UPDATE transactions SET exchange_rate=1, status='SUCCESS' WHERE transaction_id=%s", (tid,)),
                  "Only transaction status")
        db.reject("changing conversion_fee while settling a PENDING row is rejected",
                  lambda: db.q("UPDATE transactions SET conversion_fee=0, status='SUCCESS' WHERE transaction_id=%s", (tid,)),
                  "Only transaction status")
        accepted(db, "the untouched PENDING row can still be settled",
                 lambda: (db.q("UPDATE transactions SET status='SUCCESS' WHERE transaction_id=%s", (tid,)), db.conn.commit()))

        # ------------------------------------------------------------ 7. stale / missing rate
        db.q("CALL sp_fx_rate_upsert('EUR','USD',1.08,'test',UTC_TIMESTAMP() - INTERVAL 25 HOUR)")
        db.conn.commit()
        db.reject("rate older than 24h: cross-currency transfer is refused",
                  lambda: db.call("sp_ChuyenTien", (W[("A", "EUR")], W[("B", "USD")], 10)), "exchange rate is unavailable")
        db.q("CALL sp_fx_rate_upsert('EUR','USD',1.08,'test',UTC_TIMESTAMP())")
        db.conn.commit()
        accepted(db, "fresh rate again: the same transfer works",
                 lambda: db.call("sp_ChuyenTien", (W[("A", "EUR")], W[("B", "USD")], 10)))

        # ------------------------------------------------------------ 8. withdraw the whole (sub-minimum) balance
        small = new_wallet(db, ua, "USD")
        settle(db, None, small, "DEPOSIT", 5)
        db.call("sp_ChuyenTien", (W[("A", "VND")], small, 50_000))  # 50,000 VND -> 1.98 USD (below the 5 USD minimum)
        settle(db, small, None, "WITHDRAW", 5)
        bal = db.balance(small)
        check("wallet holds a sub-minimum balance after a conversion", 0 < bal < 5, str(bal))
        db.reject("WITHDRAW of part of a sub-minimum balance is rejected",
                  lambda: settle(db, small, None, "WITHDRAW", bal - D("0.01")), "Withdrawal amount is below the minimum")
        accepted(db, "WITHDRAW of the WHOLE sub-minimum balance is accepted", lambda: settle(db, small, None, "WITHDRAW", bal))
        check("balance is 0 afterwards", db.balance(small) == 0)

        # ------------------------------------------------------------ 9. weekly limit + weekly reset event
        lim = new_wallet(db, ua, "USD")
        peer = new_wallet(db, ub, "USD")
        settle(db, None, lim, "DEPOSIT", 1000)
        settle(db, lim, peer, "TRANSFER", 400)
        check("USD wallet: remain_limit_week 500 -> 100 after a 400 transfer", db.wallet(lim)["remain_limit_week"] == D(100))
        db.reject("USD transfer above the remaining weekly limit (101 > 100) is rejected",
                  lambda: settle(db, lim, peer, "TRANSFER", 101), "Weekly transfer limit exceeded")
        settle(db, lim, peer, "TRANSFER", 100)
        check("limit fully used: remain_limit_week = 0", db.wallet(lim)["remain_limit_week"] == 0)
        db.reject("TRANSFER with zero remaining limit is rejected",
                  lambda: settle(db, lim, peer, "TRANSFER", 5), "Weekly transfer limit exceeded")
        accepted(db, "DEPOSIT / WITHDRAW are not limited by the weekly TRANSFER limit",
                 lambda: (settle(db, None, lim, "DEPOSIT", 700), settle(db, lim, None, "WITHDRAW", 600)))

        sched = db.one("SHOW VARIABLES LIKE 'event_scheduler'")
        ev = db.one("SELECT event_definition AS d, status AS st FROM information_schema.events WHERE event_schema=DATABASE() AND event_name='ev_reset_weekly_limit'")
        check("event ev_reset_weekly_limit exists and is ENABLED", ev and ev["st"] == "ENABLED", str(ev))
        if ev and sched and sched["Value"].upper() == "ON":
            bal_before = db.balance(lim)
            db.q(f"CREATE EVENT tmp_reset_test_{tag} ON SCHEDULE AT CURRENT_TIMESTAMP + INTERVAL 2 SECOND "
                 f"ON COMPLETION NOT PRESERVE DO {ev['d']}")
            db.conn.commit()
            time.sleep(5)
            w = db.wallet(lim)
            check("weekly reset event body (run by the scheduler) restores remain_limit_week = limit_week",
                  w["remain_limit_week"] == w["limit_week"], f"remain={w['remain_limit_week']} limit={w['limit_week']}")
            check("weekly reset does not touch the balance", w["balance"] == bal_before)
            accepted(db, "after the reset the wallet can TRANSFER again", lambda: settle(db, lim, peer, "TRANSFER", 50))
        else:
            print("[SKIP] event_scheduler is not ON: weekly reset not tested")
    finally:
        for r in saved:   # restore the original FX rates (the table is global)
            db.q("CALL sp_fx_rate_upsert(%s,%s,%s,%s,%s)", (r["base_currency"], r["quote_currency"], r["rate"], r["provider"], r["fetched_at"]))
        db.conn.commit()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=3306)
    ap.add_argument("--user", default="root")
    ap.add_argument("--password", default="")
    ap.add_argument("--database", default="ewallet")
    args = ap.parse_args()
    db = DB(args)
    run(db)
    failed = [n for n, ok in RESULTS if not ok]
    print(f"\n{len(RESULTS) - len(failed)}/{len(RESULTS)} passed")
    for n in failed:
        print("  FAILED:", n)
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
