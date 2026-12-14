"""lab_rec.py on a fake server folder with a fake Kite and a simulated clock: python3 labrec_test.py <case>"""
import csv
import gzip
import json
import os
import random
import sys
import types
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

TOOLS = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "tools"))
IST = ZoneInfo("Asia/Kolkata")
ROOT = "/tmp/lr_sbx"
SIM = {"t": None}
CALLS = []
TG = []


def ok(c, what):
    if not c:
        raise AssertionError(what)


def T(h, m, s=0, d=14):
    return datetime(2026, 12, d, h, m, s, tzinfo=IST)


def make_root(n=210, days=10, stale=("S003",), noprice=("S004",)):
    os.system(f"rm -rf {ROOT}")
    os.makedirs(f"{ROOT}/ml_data")
    os.makedirs(f"{ROOT}/data/lab")
    open(f"{ROOT}/live_trader.py", "w").write('HOLIDAYS = {"2026-12-25"}\n')
    json.dump({"bot": {"token": "1:FAKE", "chat_id": "1"}}, open(f"{ROOT}/telegram.json", "w"))
    rnd = random.Random(1)
    with open(f"{ROOT}/data/lab/nifty200.csv", "w") as fh:
        fh.write("Company Name,Industry,Symbol,Series,ISIN Code\n")
        for i in range(n):
            fh.write(f"Co {i},{['IT', 'Banks', 'Auto', 'Pharma', 'Metal', 'FMCG', 'Energy'][i % 7]},S{i:03d},EQ,INE{i:07d}\n")
    info = {}
    d0 = datetime(2026, 11, 27, tzinfo=IST)
    for i in range(n):
        s, px = f"S{i:03d}", 100.0 + i
        rows, day, made = [], d0, 0
        while made < days:
            day += timedelta(days=1)
            if day.weekday() >= 5:
                continue
            made += 1
            o_day = px
            for b in range(75):
                t = day.replace(hour=9, minute=15) + timedelta(minutes=5 * b)
                o = px
                px = round(px * (1 + rnd.uniform(-0.004, 0.004)), 2)
                rows.append([int(t.timestamp()), o, max(o, px) * 1.001, min(o, px) * 0.999, px, 1000 + 10 * i])
            info[s] = dict(yo=o_day, yc=px, prev=px)
        with open(f"{ROOT}/ml_data/{s}.csv", "w") as fh:
            fh.write(",date,open,high,low,close,volume\n" if i % 2 else "date,open,high,low,close,volume\n")
            for k, r in enumerate(rows):
                fh.write((f"{k}," if i % 2 else "") + ",".join(str(x) for x in r) + "\n")
    return info, set(stale), set(noprice)


class FakeKite:
    def __init__(self, info, stale, noprice, fail_at=()):
        self.info, self.stale, self.noprice, self.fail_at = info, stale, noprice, set(fail_at)

    def profile(self):
        return {"user_id": "X"}

    def quote(self, keys):
        t = SIM["t"]
        CALLS.append((t, len(keys)))
        if f"{t:%H:%M:%S}" in self.fail_at:
            raise RuntimeError("Too many requests (test)")
        out = {}
        for k in keys:
            s = k.split(":", 1)[1]
            if s in ("NIFTY 50", "NIFTY BANK", "INDIA VIX", "NIFTY IT"):
                out[k] = {"last_price": 100.5 if t >= T(9, 15) else 100.0, "ohlc": {"open": 100.4, "high": 0, "low": 0,
                                                                                   "close": 100.0}}
                continue
            I = self.info.get(s)
            if I is None:
                continue
            i = int(s[1:])
            gap = (i % 21 - 10) * 0.004                       # -4% .. +4%
            op = round(I["prev"] * (1 + gap), 2)
            pre = t < T(9, 15)
            o = I["yo"] if s in self.stale else (0 if s in self.noprice else op)
            ltp = I["prev"] if pre else round(op * (1 + 0.002 * ((i % 3) - 1)), 2)
            out[k] = {"last_price": ltp, "ohlc": {"open": o, "high": 0 if pre else max(op, ltp) * 1.01,
                                                  "low": 0 if pre else min(op, ltp) * 0.99, "close": I["prev"]},
                      "volume": (500 + i) if pre else 20000 + 100 * i, "average_price": 0 if pre else op,
                      "buy_quantity": 3000 + i, "sell_quantity": 2000 + 2 * i,
                      "depth": {"buy": [{"price": ltp - 0.05, "quantity": 10 + j} for j in range(5)],
                                "sell": [{"price": ltp + 0.05, "quantity": 20 + j} for j in range(5)]},
                      "upper_circuit_limit": I["prev"] * 1.2, "lower_circuit_limit": I["prev"] * 0.8,
                      "last_trade_time": datetime(2026, 12, 11, 15, 29, 59) if pre else datetime(2026, 12, 14, 9, 30)}
        return out


def load(kite, start):
    os.environ["SAI"] = ROOT
    K = types.ModuleType("kite_auth")
    K.get_kite = lambda: kite["k"]
    sys.modules["kite_auth"] = K
    sys.path.insert(0, TOOLS)
    import lab_rec as LR
    LR.now = lambda: SIM["t"]

    def nap(sec):
        SIM["t"] = SIM["t"] + timedelta(seconds=max(float(sec), 0.01))
    LR.nap = nap
    LR.tg = lambda text: TG.append((SIM["t"], text))
    SIM["t"] = start
    return LR


def rows_of(ds="2026-12-14"):
    with gzip.open(f"{ROOT}/data/lab/rec_{ds}.csv.gz", "rt") as fh:
        return list(csv.DictReader(fh))


def case_day():
    info, stale, noprice = make_root()
    kite = {"k": FakeKite(info, stale, noprice, fail_at={"10:13:30"})}
    LR = load(kite, T(8, 35))
    LR.run()
    L = json.load(open(f"{ROOT}/data/lab/lists_2026-12-14.json"))
    ok(len(L["n200"]) == 210 and len(L["norm"]) == 210, f"lists {len(L['n200'])} {len(L['norm'])}")
    n = L["norm"]["S010"]
    ok(n["vol"] == 75 * 1100 and n["v15"] == 3 * 1100 and n["yo"] == info["S010"]["yo"] and n["last"] == "2026-12-11",
       f"normal day {n}")
    times = [c[0] for c in CALLS]
    ok(times[0] == T(9, 7, 30) and times[1] == T(9, 8, 30), f"pre-open calls {times[:2]}")
    ok(T(9, 30, 20) in times and times[-1] == T(15, 28, 30), "open + last snapshot")
    bad = [t for t in times if T(9, 5, 30) <= t <= T(9, 7, 0) or T(9, 11, 0) <= t <= T(9, 12, 0) or t.minute % 5 == 1]
    ok(not bad, f"calls in the bot's / fo_paper's seconds: {bad}")
    ok(len(times) == 78, f"78 Kite calls ({len(times)})")
    R = rows_of()
    snaps = sorted({r["t"] for r in R})
    ok(len(snaps) == 77 and "10:13:30" not in snaps, f"77 snapshots saved, the failed one missing ({len(snaps)})")
    ok(len(TG) == 2 and TG[0][0] < T(9, 9, 30) and TG[1][0] < T(9, 31), f"2 Telegram reports {[(f'{t:%H:%M:%S}') for t, _ in TG]}")
    pre = TG[0][1]
    ok("Gap-ups: S020 +4.0%" in pre and "S003" not in pre.split("Likeliest")[0] and "S004" not in pre, pre[:500])
    ok("bias FLAT" in pre and "Strong sectors:" in pre, pre[:400])
    ok("GUESS" in pre and "x its normal range" in pre, "the ranking is marked a guess")
    op = TG[1][1]
    ok(op.startswith("OPENING") and "S020" in op and "VWAP" in op and "buyers/sellers" in op, op[:400])
    ok(op.count("\n") == 10, f"10 watchlist lines ({op.count(chr(10))})")
    P = json.load(open(f"{ROOT}/data/lab/pre_2026-12-14.json"))
    ok("S020" in P["up"] and "S000" in P["dn"] and len(P["up"]) == 10, f"pre json {P['up'][:3]} {P['dn'][:3]}")
    r = next(x for x in R if x["sym"] == "S050" and x["t"] == "09:33:30")
    ok(float(r["vwap"]) > 0 and int(r["bidq5"]) == 60 and int(r["askq5"]) == 110, f"row {r}")


def case_late_start():
    """started at 9:05 (no lists yet): the list only, no file reading 9:03-9:12; normal days after 9:12"""
    info, stale, noprice = make_root()
    kite = {"k": FakeKite(info, stale, noprice)}
    LR = load(kite, T(9, 5))
    reads = []
    real = LR.tail_days
    LR.tail_days = lambda s, ndays=10: (reads.append(SIM["t"]), real(s, ndays))[1]
    LR.run()
    ok(reads and min(reads) >= T(9, 12), f"no candle file read before 9:12 ({min(reads) if reads else None})")
    ok("% of a day" not in TG[0][1] and "Gap-ups: S020" in TG[0][1], "pre-open report without normal days")
    ok("x normal" in TG[1][1], "the opening report has the normal volume")


def case_guards():
    info, stale, noprice = make_root(n=30, days=3)
    kite = {"k": FakeKite(info, stale, noprice)}
    LR = load(kite, T(9, 0, d=25))
    LR.run()
    ok(not CALLS, "holiday: nothing")
    SIM["t"] = T(15, 40)
    LR.run()
    ok(not CALLS, "after 15:30: nothing")
    import fcntl
    lk = open(f"{ROOT}/data/lab/.rec.lock", "w")
    fcntl.flock(lk, fcntl.LOCK_EX | fcntl.LOCK_NB)
    SIM["t"] = T(9, 0)
    LR.run()
    ok(not CALLS, "a second copy stops at once")
    lk.close()
    kite["k"] = None
    SIM["t"] = T(9, 0)
    LR.run()
    ok(not CALLS and not os.path.exists(f"{ROOT}/data/lab/rec_2026-12-14.csv.gz"), "no Kite login: nothing")


if __name__ == "__main__":
    name = sys.argv[1]
    try:
        globals()[f"case_{name}"]()
        print(f"PASS labrec {name}")
    except AssertionError as e:
        print(f"FAIL labrec {name}: {e}")
        sys.exit(1)
