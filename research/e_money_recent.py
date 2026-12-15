"""How did the money AI's own picks do lately? (its replayed November lists + the dry-run lists from December)
For each day: the list's top 1 / top 2 (best first; the bot's 'forecast under -0.1% passed over' rule shown too),
shorted at the 9:15 open with the live bot's exit: a 5% stop; once the price is 1% in profit the stop is swapped for
a 3% target (no stop after that); out at 14:00. 5-min candles from the 3-year panel (to the last saved day).
After 0.17% costs (Angel One charges at Rs1.5 lakh + 0.10% slippage). Refusals by Angel One are not known here.
Usage: python3 e_money_recent.py MIRROR LISTDIR [LISTDIR ...]"""
import glob
import json
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import panel

COST = 0.17


def bot_exit(O, H, L, C, stop=5.0, arm=1.0, tgt=3.0, last=56):
    """-> (move % for the short before costs, how): the live bot's v5.9 money exit on 5-min candles. The 5% stop
    stays in force all the time (at the exchange, or watched by the bot while the target order waits, and swapped back
    at the entry price); the 3% target can only fill after the price has been 1% in profit - so in effect a 5% stop
    and a 3% target. Stop first when both are inside one 5-min candle."""
    e = O[0]
    if not e > 0:
        return np.nan, "no open"
    armed = False
    for k in range(last + 1):
        h, lo = H[k], L[k]
        if not (h == h):
            continue
        if h >= e * (1 + stop / 100):
            return -stop, "stop"
        if not armed and lo <= e * (1 - arm / 100):
            armed = True
        if armed and lo <= e * (1 - tgt / 100) * (1 - 0.0002):
            return tgt, "target"
    c = C[:last + 1]
    c = c[np.isfinite(c)]
    return ((1 - c[-1] / e) * 100, "14:00") if len(c) else (np.nan, "no data")


def main():
    P = panel.load(sys.argv[1])
    lists = {}
    for dr in sys.argv[2:]:
        for f in sorted(glob.glob(os.path.join(dr, "picks_*.json"))):
            try:
                J = json.load(open(f))
            except Exception:
                continue
            ds = J.get("date") or os.path.basename(f)[6:16]
            if J.get("list"):
                lists[ds] = J["list"]                 # a live list (later dir) replaces a replayed one
    rows = []
    for ds, L in sorted(lists.items()):
        d = np.searchsorted(P.dates, np.datetime64(ds))
        if d >= len(P.dates) or str(P.dates[d]) != ds:
            continue
        for x in L[:6]:
            i = P.idx.get(str(x.get("sym")))
            if i is None:
                continue
            O, H, L5, C = (np.asarray(A[i, d, :], dtype=float) for A in (P.O, P.H, P.L, P.C))
            mv, how = bot_exit(O, H, L5, C)
            rows.append(dict(day=ds, rank=int(x.get("rank") or 99), sym=x.get("sym"), pred=float(x.get("pred") or 0),
                             gap=float(x.get("gap906") or 0), net=mv - COST if mv == mv else np.nan, how=how))
    if not rows:
        print("no days with candles")
        return
    import pandas as pd
    D = pd.DataFrame(rows).dropna(subset=["net"])
    D.to_csv("/home/claude/results/money_recent.csv", index=False)
    print(f"{D.day.nunique()} days with a list and candles ({D.day.min()} .. {D.day.max()})")
    for lab, sub in (("every listed name", D), ("forecast -0.1% or better", D[D.pred >= -0.001])):
        for k in (1, 2):
            T = sub.sort_values(["day", "rank"]).groupby("day").head(k)
            per_day = T.groupby("day").net.mean()
            mix = T.how.value_counts().to_dict()
            print(f"  {lab}, top {k}: {T.net.mean():+.2f}% a trade (n {len(T)}, win {(T.net > 0).mean():.0%}), "
                  f"days green {int((per_day > 0).sum())}/{len(per_day)}; exits {mix}")
    T = D[D["rank"] == 1].copy()
    T["week"] = pd.to_datetime(T.day).dt.strftime("%G-W%V")
    print("  top 1 by week: " + ", ".join(f"{w} {g.net.mean():+.2f}% ({len(g)})" for w, g in T.groupby("week")))


if __name__ == "__main__":
    main()
