"""random real-money days on the fake broker with random faults; invariants at the end of each day:
flat, no order working, every filled leg closed, each leg's result = its real cash flow less charges.
    python3 fuzz.py <seed>"""
import os
import random
import sys
from datetime import date, timedelta

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fakes as F                                    # noqa: E402
from fakes import SIM, T                             # noqa: E402
import scen as SC                                    # noqa: E402

seed = int(sys.argv[1])
rnd = random.Random(seed)


def walk(p0, vol):
    pts, p = [], p0
    t = T(9, 15, day=SC.MON)
    while t <= T(15, 30, day=SC.MON):
        pts.append((f"{t:%H:%M:%S}", round(p, 2)))
        p *= 1 + rnd.gauss(0, vol)
        if rnd.random() < 0.01:
            p *= 1 + rnd.choice([-1, 1]) * rnd.uniform(0.02, 0.05)      # a jump
        t += timedelta(seconds=rnd.choice([20, 40, 60]))
    return F.path(pts)


a_open, b_open = rnd.uniform(101, 106), rnd.uniform(201, 210)
mk = SC.market(walk(a_open, 0.0025), walk(b_open, 0.0025), a_open=round(a_open, 2), b_open=round(b_open, 2))
root, ds, api, kite, LT = SC.setup(f"fz{seed}", mk=mk, money="on", cash=30000.0)
faults = []


def at_rand(h0, h1):
    return T(9, 16) + timedelta(seconds=rnd.randint(h0 * 60, h1 * 60))


if rnd.random() < 0.3:
    t0 = at_rand(5, 250)
    d = rnd.randint(10, 600)
    both = rnd.random() < 0.4
    faults.append(f"book down {t0:%H:%M:%S} +{d}s" + (" + trade book" if both else ""))

    def dn(a_, both=both):
        a_.book_down = True
        a_.tb_down = both

    def up(a_):
        a_.book_down = a_.tb_down = False
    api.events += [(t0, dn), (t0 + timedelta(seconds=d), up)]
if rnd.random() < 0.2:
    faults.append("target refused")
    api.refuse = lambda p: ("refused (fuzz)" if p["variety"] == "NORMAL" and p["transactiontype"] == "BUY"
                            and SIM["t"] < T(9, 16) and SIM["t"] >= T(9, 15) else None)
if rnd.random() < 0.2:
    t0 = at_rand(5, 200)
    faults.append(f"target rejected {t0:%H:%M:%S}")

    def rej(a_):
        for o in a_.orders.values():
            if o["variety"] == "NORMAL" and o["transactiontype"] == "BUY" and o["status"] == "open":
                o["status"] = o["orderstatus"] = "rejected"
                break
    api.events.append((t0, rej))
if rnd.random() < 0.25:
    t0 = at_rand(1, 60)
    k = rnd.randint(1, 60)
    faults.append(f"part fills {k} {t0:%H:%M:%S}")

    def part(a_, k=k):
        for o in a_.orders.values():
            if o["variety"] == "NORMAL" and o["transactiontype"] == "BUY" and o["status"] == "open":
                o["_part"] = k
    api.events.append((t0, part))
if rnd.random() < 0.15:
    t0 = at_rand(5, 250)
    faults.append(f"both filled {t0:%H:%M:%S}")

    def both_f(a_):
        sym = None
        for o in a_.orders.values():
            if o["transactiontype"] == "BUY" and o["status"] in ("open", "trigger pending") and o["ordertag"]:
                s = o["tradingsymbol"]
                if sym in (None, s):
                    sym = s
                    a_.fill(o, int(o["quantity"]) - int(o["filledshares"]), a_.px(s[:-3]))
    api.events.append((t0, both_f))
crash = None
if rnd.random() < 0.25:
    crash = at_rand(2, 280)
    faults.append(f"crash {crash:%H:%M:%S}")
    realp = LT.st_prices

    def st_prices(B, legs, kite, _c={"n": 0}):
        if SIM["t"] >= crash and not _c["n"]:
            _c["n"] = 1
            raise RuntimeError("fuzz crash")
        return realp(B, legs, kite)
    LT.st_prices = st_prices
if rnd.random() < 0.1:
    t0 = at_rand(30, 250)
    faults.append(f"kill switch {t0:%H:%M:%S}")
    api.events.append((t0, lambda a_: open(f"{root}/data/live/STOP", "w").write("x")))

SC.run(LT, T(9, 1), "live")
for k in range(6):                                   # the watchdog every 5 minutes if anything is still open
    if not LT.steady_open(ds):
        break
    SC.run(LT, max(SIM["t"], T(14, 0)) + timedelta(minutes=5), "watchdog")
if LT.steady_open(ds):
    SC.run(LT, T(15, 12), "close")
api.tick()
S = SC.state(root, ds)
bad = []
work = SC.working(api)
if work:
    bad.append(f"working orders left: {[(o['tradingsymbol'], o['variety'], o['status']) for o in work]}")
pos = SC.net_pos(api)
if any(v for v in pos.values()):
    bad.append(f"not flat: {pos}")
for x in S["legs"]:
    if x.get("entry_avg") and x.get("phase") != "closed":
        bad.append(f"{x['sym']} not closed ({x.get('phase')})")
    if x.get("entry_avg") and x.get("phase") == "closed" and "outside" not in str(x.get("exit_reason")):
        tf = [t for t in api.trades if t["tradingsymbol"] == f"{x['sym']}-EQ"]
        cash = sum((1 if t["transactiontype"] == "SELL" else -1) * int(t["fillsize"]) * float(t["fillprice"]) for t in tf)
        ch = float(x["net"]) - cash
        turn = sum(int(t["fillsize"]) * float(t["fillprice"]) for t in tf)
        if not (-0.004 * turn - 25 < ch <= 0.5):
            bad.append(f"{x['sym']}: result {float(x['net']):.0f} vs cash flow {cash:.0f} (charges {ch:.0f} on {turn:,.0f})")
print(f"{'PASS' if not bad else 'FAIL'} fuzz {seed}: {', '.join(faults) or 'no faults'} | " +
      " ".join(f"{x['sym']}:{x.get('exit_reason')}" for x in S["legs"] if x.get("entry_avg")) +
      ("" if not bad else " || " + " | ".join(bad)))
