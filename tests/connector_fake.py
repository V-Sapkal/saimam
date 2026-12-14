"""a fake /root/sai for the connector tests: a fake kite_auth (Kite quotes / candles / profile, every call logged),
bot files with secrets and addresses planted in them, lab reports, a recorder file, candles."""
import gzip
import json
import os
import shutil
import sys
from datetime import date

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import labsim_fake as FK  # noqa: E402

SECRET = "TESTSECRETa1b2c3d4e5f6g7h8i9j0"
KITE = '''import json, os, time
from datetime import datetime, timedelta, timezone
IST = timezone(timedelta(hours=5, minutes=30))
LOG = os.path.join(os.path.dirname(os.path.abspath(__file__)), "kite_calls.log")


def _log(what):
    with open(LOG, "a") as fh:
        fh.write(f"{time.time():.3f} {os.getpid()} {what}\\n")


class FakeKite:
    def profile(self):
        _log("profile")
        return {"user_id": "AB1234", "access_token": "SHOULD-NOT-LEAK"}

    def quote(self, keys):
        _log("quote " + ",".join(keys))
        out = {}
        for i, k in enumerate(keys):
            base = 24500.0 if "NIFTY 50" in k else (52000.0 if "BANK" in k else (13.5 if "VIX" in k else 800.0 + 10 * i))
            out[k] = {"instrument_token": 1000 + i, "last_price": base * 1.004, "average_price": base * 1.002,
                      "volume": 1234567, "buy_quantity": 150000, "sell_quantity": 100000,
                      "ohlc": {"open": base, "high": base * 1.01, "low": base * 0.99, "close": base},
                      "depth": {"buy": [{"quantity": 500}] * 5, "sell": [{"quantity": 400}] * 5},
                      "last_trade_time": datetime(2026, 12, 14, 10, 41, 58)}
        return out

    def historical_data(self, token, frm, to, interval):
        _log(f"historical {token} {frm} {to} {interval}")
        out = []
        t = datetime(2026, 12, 14, 9, 15, tzinfo=IST)
        end = datetime.strptime(to[:19], "%Y-%m-%d %H:%M:%S").replace(tzinfo=IST)
        p = 800.0 if token < 1100 else 24500.0
        while t < end:
            out.append({"date": t, "open": p, "high": p * 1.002, "low": p * 0.998, "close": p * 1.001, "volume": 20000})
            p *= 1.001
            t += timedelta(minutes=5)
        return out


def get_kite():
    print("kite_auth: using the saved login (this line must not reach Claude)")
    return FakeKite()
'''


def make(root, lab_sim_src, ml_src):
    shutil.rmtree(root, ignore_errors=True)
    for d in ("data/connector", "data/live", "data/money", "data/lab/sim/hist", "logs", "ml_data"):
        os.makedirs(f"{root}/{d}", exist_ok=True)
    open(f"{root}/data/connector/secret", "w").write(SECRET)
    os.chmod(f"{root}/data/connector/secret", 0o600)
    open(f"{root}/kite_auth.py", "w").write(KITE)
    open(f"{root}/live_trader.py", "w").write('HOLIDAYS = {"2026-12-25"}\n')
    json.dump({"bot": {"token": "123456789:AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA", "chat_id": "1"}},
              open(f"{root}/telegram.json", "w"))
    json.dump({"money": "dry", "capital": 30000, "api_key": "KEY123SECRET", "ip": "10.1.2.3", "pots": [1, 2]},
              open(f"{root}/data/live/live.json", "w"))
    json.dump({"list": [{"sym": "SBIN", "score": 0.81}, {"sym": "TCS", "score": 0.7}], "note": "2 shorts from 10.9.8.7"},
              open(f"{root}/data/money/picks_2026-12-14.json", "w"))
    json.dump({"legs": [{"sym": "SBIN", "phase": "sim", "entry": 801.5}], "jwt": "eyJabc.def.ghi"},
              open(f"{root}/data/live/money_2026-12-14.json", "w"))
    open(f"{root}/data/live/money_log.csv", "w").write("date,mode,pnl\n2026-12-11,dry,120\n2026-12-14,dry,-40\n")
    open(f"{root}/logs/live_trader.log", "w").write(
        "old day line\n===== LIVE TRADER v6.0 2026-12-14 (PRACTICE) =====\n09:06:01 picks: SBIN TCS\n"
        "09:06:02 access_token=abcdefghijklmnopqrstuvwxyz123456 (must be dropped)\n"
        "09:06:03 server 203.0.113.7 and 2a02:4780:63:7e3f::1 answered at 09:06:03\n"
        "09:15:00 SBIN would fill at 801.50\n")
    open(f"{root}/logs/open_paper.log", "w").write("17:51 READY for 2026-12-15\n")
    open(f"{root}/data/lab/pre_2026-12-14.txt", "w").write("PRE-OPEN 14 Dec: top gaps ...\n")
    open(f"{root}/data/lab/open_2026-12-14.txt", "w").write("OPENING 14 Dec: ...\n")
    open(f"{root}/data/lab/sim/day_2026-12-14.txt", "w").write("LAB REVIEW Mon 14 Dec ...\n")
    open(f"{root}/data/lab/sim/hist/summary.txt", "w").write("LAB 3-YEAR TEST ...\n")
    FK.make_rec(root, "2026-12-14", ["SBIN", "TCS", "INFY", "NIFTY 50"])
    shutil.copy(lab_sim_src, f"{root}/lab_sim.py")
    shutil.copy(f"{ml_src}/NIFTYBEES.csv", f"{root}/ml_data/NIFTYBEES.csv")
    shutil.copy(f"{ml_src}/S0001.csv", f"{root}/ml_data/SBIN.csv")
    return root
