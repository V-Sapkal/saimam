"""fake /root/sai for lab_sim tests: ml_data (some files with an index column, some without), NIFTYBEES, a Nifty 500
list, holidays, telegram.json, a recorder file. edge=True plants a real follow-through after volume spikes."""
import gzip
import json
import os
from datetime import date, timedelta

import numpy as np


def weekdays(d0, d1, hol=()):
    d, out = d0, []
    while d <= d1:
        if d.weekday() < 5 and f"{d}" not in hol:
            out.append(d)
        d += timedelta(days=1)
    return out


def make_sai(root, n=60, d0=date(2026, 6, 1), d1=date(2026, 12, 18), edge=False, seed=1, illiquid=8):
    rng = np.random.default_rng(seed)
    ml = f"{root}/ml_data"
    os.makedirs(ml, exist_ok=True)
    os.makedirs(f"{root}/data/lab", exist_ok=True)
    hol = ("2026-10-02", "2026-11-09")
    open(f"{root}/live_trader.py", "w").write('HOLIDAYS = {"2026-10-02", "2026-11-09", "2026-12-25"}\n')
    json.dump({"token": "123456:FAKE", "chat_id": "42"}, open(f"{root}/telegram.json", "w"))
    days = weekdays(d0, d1, hol)
    nd = len(days)
    mkt = rng.normal(0, 0.0007, (nd, 75))
    shape = 1 + 1.5 * np.exp(-np.arange(75) / 6) + 0.8 * np.exp(-(74 - np.arange(75)) / 6)

    def write(sym, price0, beta, vol, base_v, idx, planted):
        r = beta * mkt + rng.normal(0, vol, (nd, 75))
        V = base_v * shape[None, :] * rng.lognormal(0, 0.3, (nd, 75))
        spikes = rng.random((nd, 75)) < 0.004
        spikes[:, :4] = False
        spikes[:, 60:] = False
        sgn = np.where(rng.random((nd, 75)) < 0.5, 1.0, -1.0)
        for d, b in zip(*np.nonzero(spikes)):
            V[d, b] *= rng.uniform(5, 9)
            r[d, b] += sgn[d, b] * rng.uniform(0.005, 0.009)
            if planted:
                r[d, b + 1:b + 7] += sgn[d, b] * 0.004
        gap = rng.normal(0, 0.005, nd)
        lines = []
        c = price0
        k = 0
        for d in range(nd):
            dn = (days[d] - date(1970, 1, 1)).days
            for b in range(75):
                o = c * (1 + gap[d]) if b == 0 else c * (1 + rng.normal(0, 0.0002))
                c = max(1.0, o * (1 + r[d, b]))
                h = max(o, c) * (1 + abs(rng.normal(0, 0.001)))
                l = min(o, c) * (1 - abs(rng.normal(0, 0.001)))
                ts = dn * 86400 + (555 + 5 * b) * 60 - 19800
                row = f"{ts},{o:.2f},{h:.2f},{l:.2f},{c:.2f},{int(V[d, b])}"
                lines.append((f"{k}," if idx else "") + row)
                k += 1
        with open(f"{ml}/{sym}.csv", "w") as fh:
            fh.write((",ts,o,h,l,c,v" if idx else "ts,o,h,l,c,v") + "\n" + "\n".join(lines) + "\n")

    write("NIFTYBEES", 280.0, 1.0, 0.0001, 4e5, True, False)
    syms = []
    for i in range(n):
        s = f"STK{i:03d}"
        price = float(rng.uniform(80, 3000))
        liquid = i >= illiquid
        base_v = (3e8 if liquid else 1e6) / (75 * price)
        write(s, price, float(rng.uniform(0.5, 1.5)), float(rng.uniform(0.0015, 0.004)), base_v, i % 2 == 0, edge)
        syms.append(s)
    late = (d1 - date(1970, 1, 1)).days * 86400 + 18 * 3600          # files written after the last day's close
    for f in os.listdir(ml):
        os.utime(f"{ml}/{f}", (late, late))
    inds = ["Financial Services", "Information Technology", "Capital Goods"]
    with open(f"{root}/data/lab/nifty500.csv", "w") as fh:
        fh.write("Company Name,Industry,Symbol,Series,ISIN Code\n")
        for i, s in enumerate(syms[:45]):
            fh.write(f"{s} Ltd,{inds[i % 3]},{s},EQ,INE{i:06d}\n")
    return syms, days


def make_rec(root, ds, syms, seed=3):
    rng = np.random.default_rng(seed)
    rows = ["t,sym,ltp,open,high,low,prev,volume,vwap,buy_qty,sell_qty,bid1,bidq1,ask1,askq1,bidq5,askq5,uc,lc,ltt"]
    m = 9 * 60 + 18
    while m <= 15 * 60 + 28:
        for s in syms:
            b, a = int(rng.integers(1000, 90000)), int(rng.integers(1000, 90000))
            rows.append(f"{m // 60:02d}:{m % 60:02d}:30,{s},{100 + rng.normal():.2f},100,101,99,100,5000,100,{b},{a},"
                        f"99.9,10,100.1,10,500,500,110,90,{ds} {m // 60:02d}:{m % 60:02d}:29")
        m += 5
    with gzip.open(f"{root}/data/lab/rec_{ds}.csv.gz", "wt") as fh:
        fh.write("\n".join(rows) + "\n")
