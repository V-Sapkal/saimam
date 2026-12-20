"""Lead 1 deep test: follow a fast move in a liquid stock (tick data). Real fills from the recorded book: a buy pays the
best ask, a sell gets the best bid (entry 2 s after the move is seen, exit after the hold) + Angel One charges 0.067%.
Grid: move 1.0-2.5% within 30 / 60 / 120 s, stock's median spread <= 0.05 / 0.10 / 0.15%, hold 5 / 10 / 15 / 30 min,
no stop or a 1% stop (checked every second, filled at the bid / ask then). One event per stock per 10 min, 9:20-14:30.
Also: concentration (direction, hour, stock, market-wide bursts) for the main rule (1.5% / 60 s / 0.10% / 15 min).
Usage: python3 e_momo.py MIRROR DATE [DATE ...]"""
import itertools
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import e_ticks as ET

CH = 0.067
THRS, WINS, SPRS, HOLDS = (1.0, 1.25, 1.5, 1.75, 2.0, 2.5), (30, 60, 120), (0.05, 0.10, 0.15), (300, 600, 900, 1800)


def day_trades(lab, ds):
    P = ET.day_panel(lab, ds)
    syms = list(P["syms"])
    ltp, b1, a1 = P["ltp"], P["b1"], P["a1"]
    b1q, a1q, bq5, aq5 = P["b1q"], P["a1q"], P["bq5"], P["aq5"]
    NS = ltp.shape[1]
    start, end = 300, min(NS - 1, (14 * 3600 + 30 * 60) - ET.T0)
    nifty = next((i for i, s in enumerate(syms) if s.startswith("NFO:NIFTY") and "BANK" not in s), None)
    nf = ltp[nifty].astype(np.float64) if nifty is not None else None
    out = []
    for i, s in enumerate(syms):
        if not s.startswith("NSE:") or any(x in s for x in ("NIFTY", "SENSEX", "VIX")):
            continue
        p = ltp[i].astype(np.float64)
        if not np.isfinite(p).sum() > 3600 or np.nanmedian(p) < 20:
            continue
        bb, aa = b1[i].astype(np.float64), a1[i].astype(np.float64)
        with np.errstate(all="ignore"):
            sp = (aa - bb) / ((aa + bb) / 2)
        ok = np.isfinite(sp) & (sp > 0) & (sp < 0.05)
        if ok.sum() < 3600:
            continue
        mspread = float(np.median(sp[ok])) * 100
        if mspread > max(SPRS):
            continue
        for W, thr in itertools.product(WINS, THRS):
            with np.errstate(all="ignore"):
                r = np.full(NS, np.nan)
                r[W:] = p[W:] / p[:-W] - 1
            cand = np.flatnonzero(np.abs(r) >= thr / 100)
            cand = cand[(cand >= start) & (cand < end)]
            last = -10 ** 9
            for t in cand:
                if t - last < 600:
                    continue
                last = t
                sgn = 1 if r[t] > 0 else -1
                e = t + 2
                ein = aa[e] if sgn > 0 else bb[e]
                if not (np.isfinite(ein) and ein > 0):
                    continue
                qin = a1q[i, e] if sgn > 0 else b1q[i, e]                 # shares at the best price we hit
                q5 = aq5[i, e] if sgn > 0 else bq5[i, e]
                row = dict(day=ds, sym=s[4:], t=t, W=W, thr=thr, sgn=sgn, spread=mspread,
                           depth1=float(qin) * ein if np.isfinite(qin) else np.nan, depth5=float(q5) * ein if np.isfinite(q5) else np.nan,
                           mkt=sgn * (nf[t] / nf[t - 60] - 1) * 100 if nf is not None and np.isfinite(nf[t]) and np.isfinite(nf[t - 60]) else np.nan)
                for H in HOLDS:
                    x = e + H
                    if x >= NS:
                        continue
                    eout = bb[x] if sgn > 0 else aa[x]
                    if np.isfinite(eout) and eout > 0:
                        row[f"n{H}"] = sgn * (eout / ein - 1) * 100 - CH
                    # 1% stop: first second the bid (long) / ask (short) is 1% against the entry
                    seg_b, seg_a = bb[e + 1:x + 1], aa[e + 1:x + 1]
                    adverse = (seg_b <= ein * 0.99) if sgn > 0 else (seg_a >= ein * 1.01)
                    hit = np.flatnonzero(adverse)
                    if len(hit):
                        k = e + 1 + hit[0]
                        fill = bb[k] if sgn > 0 else aa[k]
                        row[f"s{H}"] = sgn * (fill / ein - 1) * 100 - CH
                    elif f"n{H}" in row:
                        row[f"s{H}"] = row[f"n{H}"]
                out.append(row)
    del P
    return out


def main():
    mirror = sys.argv[1]
    import pandas as pd
    R = []
    for ds in sys.argv[2:]:
        r = day_trades(f"{mirror}/data/lab", ds)
        print(f"{ds}: {len(r)} event rows (all grid cells)", flush=True)
        R += r
    D = pd.DataFrame(R)
    D.to_csv("/home/claude/results/momo_rows.csv", index=False)
    days = sorted(D.day.unique())
    print("\nnet % a trade with real bid/ask fills (hold 15 min, no stop), by move size (rows) and window (columns); "
          "spread <= 0.10%; n in brackets; ALL 4 days:")
    print("  move   " + "".join(f"{w:>6d} s          " for w in WINS))
    for thr in THRS:
        line = f"  {thr:4.2f}%  "
        for W in WINS:
            g = D[(D.thr == thr) & (D.W == W) & (D.spread <= 0.10)]["n900"].dropna()
            line += f"{g.mean():+6.2f} (n {len(g):4d})  " if len(g) else "   -              "
        print(line)
    print("\nthe main rule (1.5% / 60 s / spread <= 0.10%) by hold and stop, per day:")
    M = D[(D.thr == 1.5) & (D.W == 60) & (D.spread <= 0.10)]
    for H in HOLDS:
        for k, lab in (("n", "no stop"), ("s", "1% stop")):
            col = f"{k}{H}"
            g = M[col].dropna()
            per = " | ".join(f"{d[5:]} {M[M.day == d][col].mean():+.2f} ({M[M.day == d][col].notna().sum()})" for d in days)
            t = g.mean() / (g.std(ddof=1) / np.sqrt(len(g))) if len(g) > 2 else np.nan
            print(f"  hold {H // 60:2d} min, {lab:7s}: all {g.mean():+.2f}% (n {len(g)}, win {(g > 0).mean():.0%}, t {t:+.1f}) | {per}")
    print("\nby spread cap (1.5% / 60 s / 15 min, no stop):")
    for sp in SPRS:
        g = D[(D.thr == 1.5) & (D.W == 60) & (D.spread <= sp)]["n900"].dropna()
        print(f"  spread <= {sp:.2f}%: {g.mean():+.2f}% (n {len(g)})")
    g = M.dropna(subset=["n900"]).copy()
    g["hour"] = (g.t + ET.T0) // 3600
    print("\nconcentration of the main rule (15 min, no stop):")
    print("  up moves " + f"{g[g.sgn > 0].n900.mean():+.2f}% (n {(g.sgn > 0).sum()}), down moves {g[g.sgn < 0].n900.mean():+.2f}% (n {(g.sgn < 0).sum()})")
    print("  by hour: " + ", ".join(f"{int(h)}:00 {x.n900.mean():+.2f} ({len(x)})" for h, x in g.groupby("hour")))
    print("  NIFTY future moving the same way in that minute (mkt > 0): " +
          f"{g[g.mkt > 0].n900.mean():+.2f}% (n {(g.mkt > 0).sum()}), not: {g[~(g.mkt > 0)].n900.mean():+.2f}% (n {(~(g.mkt > 0)).sum()})")
    top = g.groupby("sym").n900.agg(["sum", "count"]).sort_values("sum", ascending=False)
    best3 = ", ".join("%s %+.1f (%d)" % (sname, top.loc[sname, "sum"], top.loc[sname, "count"]) for sname in top.index[:3])
    rest = g[~g.sym.isin(top.index[:3])].n900.mean()
    print(f"  {g.sym.nunique()} stocks; without the 3 best stocks: {rest:+.2f}% (best 3: {best3})")
    # market-wide bursts: other events (any liquid stock) within +-60 s in the same direction
    allev = D[(D.thr == 1.5) & (D.W == 60)][["day", "t", "sgn"]].values
    crowd = []
    for _, row in g.iterrows():
        same = sum(1 for d, t, s in allev if d == row.day and abs(t - row.t) <= 60 and s == row.sgn) - 1
        crowd.append(same)
    g["crowd"] = crowd
    print("  alone (no other liquid stock moving 1.5% the same way within 60 s): "
          f"{g[g.crowd == 0].n900.mean():+.2f}% (n {(g.crowd == 0).sum()}); with others: {g[g.crowd > 0].n900.mean():+.2f}% (n {(g.crowd > 0).sum()})")


if __name__ == "__main__":
    main()
