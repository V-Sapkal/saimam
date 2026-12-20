"""Jumps and drops during the day on the tick recorder's wider list (tick_rec 1.2: ~1,200 stocks a day from 17 Dec).
Event: a stock's last traded price moves 1%+ within 60 s (with trades in that minute), 9:20-14:30, at most one event per
stock per 10 minutes. After the event (entry 2 s later, at the last traded price): does the move continue or reverse over
30 s / 1 / 5 / 15 / 30 min? Features at the event, all known at that moment:
  size      the 60 s move (%)               ext       the stock's move from the 9:15 open, in the jump's direction (%)
  burst     shares traded in that minute vs the stock's average minute over the 30 min before
  imb       (waiting buyers - sellers) / (both), signed in the jump's direction       imb_chg   its change over 60 s
  mkt       the NIFTY future's 60 s move, in the jump's direction (%)                  tod       hours after 9:15
Costs: Angel One charges at Rs1.5 lakh (0.067%) + the stock's median bid-ask spread on the day (from full-mode seconds;
0.30% when unknown) - a market order in and out pays about one full spread.
Judged day by day: a rule only counts if it holds on each day separately.
Usage: python3 e_jumps.py MIRROR DATE [DATE ...]"""
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import e_ticks as ET

HOR = (30, 60, 300, 900, 1800)


def day_events(lab, ds, thr=0.01):
    P = ET.day_panel(lab, ds)
    syms = list(P["syms"])
    ltp = P["ltp"]
    vol = P["vol"]
    tbq, tsq, b1, a1 = P["tbq"], P["tsq"], P["b1"], P["a1"]
    nifty = next((i for i, s in enumerate(syms) if s.startswith("NFO:NIFTY") and "BANK" not in s), None)
    nf = ltp[nifty].astype(np.float64) if nifty is not None else None
    NS = ltp.shape[1]
    start, end = 300, min(NS - 1, (14 * 3600 + 30 * 60) - ET.T0)
    rows = []
    for i, s in enumerate(syms):
        if not s.startswith("NSE:") or any(x in s for x in ("NIFTY", "SENSEX", "VIX")):
            continue
        p = ltp[i].astype(np.float64)
        if not np.isfinite(p).sum() > 3600 or np.nanmedian(p) < 20:
            continue
        v = vol[i].astype(np.float64)
        sp = (a1[i] - b1[i]) / ((a1[i] + b1[i]) / 2)
        sp = sp[np.isfinite(sp) & (sp > 0) & (sp < 0.05)]
        spread = float(np.median(sp)) if len(sp) > 300 else np.nan
        with np.errstate(all="ignore"):
            r60 = np.full(NS, np.nan)
            r60[60:] = p[60:] / p[:-60] - 1
            dv = np.full(NS, np.nan)
            dv[60:] = v[60:] - v[:-60]
        cand = np.flatnonzero((np.abs(r60) >= thr) & (dv > 0))
        cand = cand[(cand >= start) & (cand < end)]
        last_ev = -10 ** 9
        op = p[np.isfinite(p)][0]
        for t in cand:
            if t - last_ev < 600:
                continue
            last_ev = t
            sgn = 1.0 if r60[t] > 0 else -1.0
            e = t + 2
            if t + 10 + HOR[-1] >= NS or not np.isfinite(p[e]):
                continue
            base = v[max(0, t - 1800 - 60):t - 60]
            avg_min = (base[-1] - base[0]) / max(len(base) / 60, 1) if len(base) > 600 and np.isfinite(base).all() else np.nan
            ib = (tbq[i, t] - tsq[i, t]) / (tbq[i, t] + tsq[i, t]) if (tbq[i, t] + tsq[i, t]) > 0 else np.nan
            ib0 = (tbq[i, t - 60] - tsq[i, t - 60]) / (tbq[i, t - 60] + tsq[i, t - 60]) if (tbq[i, t - 60] + tsq[i, t - 60]) > 0 else np.nan
            row = dict(day=ds, sym=s[4:], t=t, sgn=sgn, size=abs(r60[t]) * 100, ext=sgn * (p[t] / op - 1) * 100,
                       burst=dv[t] / avg_min if avg_min and avg_min > 0 else np.nan,
                       imb=sgn * ib, imb_chg=sgn * (ib - ib0) if (ib == ib and ib0 == ib0) else np.nan,
                       mkt=sgn * (nf[t] / nf[t - 60] - 1) * 100 if nf is not None and np.isfinite(nf[t]) and np.isfinite(nf[t - 60]) else np.nan,
                       tod=(t + ET.T0 - 9 * 3600 - 900) / 3600, spread=spread * 100 if spread == spread else np.nan)
            for h in HOR:
                row[f"c{h}"] = sgn * (p[e + h] / p[e] - 1) * 100
            for dl in (5, 10):                                          # slower entries: 5 s / 10 s after the event
                ee = t + dl
                row[f"c900_d{dl}"] = sgn * (p[ee + 900] / p[ee] - 1) * 100 if np.isfinite(p[ee]) else np.nan
            rows.append(row)
    del P
    return rows


def main():
    mirror = sys.argv[1]
    lab = f"{mirror}/data/lab"
    import pandas as pd
    R = []
    for ds in sys.argv[2:]:
        r = day_events(lab, ds)
        print(f"{ds}: {len(r)} jumps / drops of 1%+ in 60 s (9:20-14:30)", flush=True)
        R += r
    D = pd.DataFrame(R)
    D.to_csv(os.environ.get("JUMPS_OUT", "/home/claude/results/jumps_rows.csv"), index=False)
    D["cost"] = 0.067 + D.spread.fillna(0.30)
    print(f"\n{len(D)} events, {D.sym.nunique()} stocks; median spread where known {D.spread.median():.2f}% "
          f"(known for {D.spread.notna().mean():.0%}); median cost a round trip {D.cost.median():.2f}%")
    print("\nafter the event, the move in the jump's direction (positive = it kept going), average %:")
    for d, g in D.groupby("day"):
        print(f"  {d}: n {len(g)} | " + " ".join(f"{h}s {g[f'c{h}'].mean():+.3f}" for h in HOR) + f" | cost {g.cost.mean():.2f}")
    up, dn = D[D.sgn > 0], D[D.sgn < 0]
    print("  jumps (up): " + " ".join(f"{h}s {up[f'c{h}'].mean():+.3f}" for h in HOR) + f" (n {len(up)})")
    print("  drops (down): " + " ".join(f"{h}s {dn[f'c{h}'].mean():+.3f}" for h in HOR) + f" (n {len(dn)})")
    print("\nthirds of each feature (within each day): the 5-min and 15-min move in the jump's direction, low / mid / high:")
    for f in ("size", "ext", "burst", "imb", "imb_chg", "mkt", "tod", "spread"):
        D["_q"] = D.groupby("day")[f].transform(lambda x: pd.qcut(x.rank(method="first"), 3, labels=False) if x.notna().sum() >= 30 else np.nan)
        parts = []
        for h in (300, 900):
            per_day = []
            for d, g in D.groupby("day"):
                per_day.append("/".join(f"{g[g._q == q][f'c{h}'].mean():+.2f}" for q in (0, 1, 2)))
            parts.append(f"{h // 60}min " + " | ".join(per_day))
        print(f"  {f:8s} " + "   ".join(parts))
    print("\nsimple rules, net of costs, % a trade (each day separately):")
    rules = {
        "follow every event, 5 min": (lambda g: g.c300 - g.cost),
        "fade every event, 5 min": (lambda g: -g.c300 - g.cost),
        "follow every event, 30 min": (lambda g: g.c1800 - g.cost),
        "fade every event, 30 min": (lambda g: -g.c1800 - g.cost),
    }
    for name, fn in rules.items():
        print(f"  {name:32s} " + " | ".join(f"{d} {fn(g).mean():+.2f}% (n {len(g)})" for d, g in D.groupby("day")))


if __name__ == "__main__":
    main()
