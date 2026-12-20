"""Lead 2 with more days: does the pre-open price change 9:05 -> 9:06 tell which gap-up shorts work?
November (no tick recorder yet): the open_watch snapshots (indicative auction price of every stock at 9:05) and the
paper bot's 9:06 rows (the indicative price at 9:06 for its candidates; on 4-5 Nov they hold yesterday's close instead,
so those days are skipped, and so is any stock whose 9:06 price equals yesterday's close). December: the tick recorder (e_cancel's rows).
Outcome: the short at the 9:15 open with the live bot's exit, from e_real906's rows (5-min candles, 0.17% costs;
candidates = early gap 1-8%, Rs20+).
Usage: python3 e_lead2_more.py MIRROR"""
import glob
import gzip
import json
import os
import sys

import numpy as np

RES = "/home/claude/results"


def nov_changes(mirror):
    import pandas as pd
    out = []
    for f in sorted(glob.glob(f"{mirror}/data/lab/copies/openwatch/ow_*.jsonl.gz")):
        day = os.path.basename(f)[3:13]
        p906 = f"{mirror}/data/lab/copies/openpaper/morning_{day}_early.csv.gz"
        if not os.path.exists(p906):
            continue
        snap = None
        for line in gzip.open(f, "rt"):
            d = json.loads(line)
            if d["t"].startswith("09:05"):
                snap = d["rows"]
                break
        if snap is None:
            continue
        E = pd.read_csv(p906)
        rows, stale = [], 0
        for sym, e906 in zip(E.sym, E.entry):
            r = snap.get(sym)
            if not r or not r[1] or not e906:
                continue
            if abs(e906 - r[2]) < 0.005:          # the 9:06 price is yesterday's close (Kite's ltp before the open): no 9:06 price
                stale += 1
                continue
            rows.append(dict(day=day, sym=sym, iep905=float(r[1]), iep906=float(e906)))
        if stale > 0.5 * (stale + len(rows)):     # 4-5 Nov: the paper bot saved yesterday's close for every stock
            print(f"  {day}: skipped - the 9:06 file holds yesterday's close, not the 9:06 price")
            continue
        out += rows
    return pd.DataFrame(out)


def main():
    import pandas as pd
    from scipy.stats import spearmanr
    mirror = sys.argv[1]
    N = nov_changes(mirror)
    C = pd.read_csv(f"{RES}/cancel_rows.csv")[["day", "sym", "iep905", "iep906"]]
    X = pd.concat([N, C], ignore_index=True)
    X["chg"] = (X.iep906 / X.iep905 - 1) * 100
    R = pd.read_csv(f"{RES}/real906_rows.csv")
    M = R.merge(X[["day", "sym", "chg"]], on=["day", "sym"], how="inner").dropna(subset=["chg", "trade"])
    M["month"] = M.day.str[:7]
    print(f"{len(M)} gap-up candidates with a 9:05 and a 9:06 price on {M.day.nunique()} days "
          f"({M[M.month == '2026-11'].day.nunique()} in November, {M[M.month == '2026-12'].day.nunique()} in December)")
    print(f"share with no change 9:05 -> 9:06: {100 * (M.chg.abs() < 1e-9).mean():.0f}%")
    rho = []
    for day, g in M.groupby("day"):
        if len(g) >= 8 and g.chg.std() > 0:
            rho.append((day, spearmanr(g.chg, g.trade).statistic, len(g)))
    r = np.array([x[1] for x in rho])
    print(f"\nrank link chg -> short result, per day: mean {r.mean():+.3f}, t {r.mean() / (r.std(ddof=1) / np.sqrt(len(r))):+.1f}, "
          f"{(r < 0).sum()} of {len(r)} days negative (negative = price rising 9:05 -> 9:06 makes a better short? no: WORSE short)")
    for mo in ("2026-11", "2026-12"):
        rr = np.array([x[1] for x in rho if x[0].startswith(mo)])
        if len(rr) > 1:
            print(f"  {mo}: mean {rr.mean():+.3f} over {len(rr)} days")

    def thirds(df, lab):
        df = df.copy()
        df["third"] = df.groupby("day").chg.transform(lambda s: pd.qcut(s.rank(method="first"), 3, labels=False))
        g = df.groupby("third").trade.agg(["mean", "size"])
        print(f"  {lab}: fell {g.loc[0, 'mean']:+.2f}% (n {g.loc[0, 'size']}) | middle {g.loc[1, 'mean']:+.2f}% | "
              f"rose {g.loc[2, 'mean']:+.2f}% (n {g.loc[2, 'size']})")
    print("\nshort result by the day's thirds of the 9:05 -> 9:06 change:")
    thirds(M, "all days")
    thirds(M[M.month == "2026-11"], "November")
    thirds(M[M.month == "2026-12"], "December")
    A = M[M.mrank.notna()]
    print(f"\nmoney AI list only ({len(A)} stocks): rose 9:05 -> 9:06 {A[A.chg > 0].trade.mean():+.2f}% (n {(A.chg > 0).sum()}) | "
          f"flat {A[A.chg == 0].trade.mean():+.2f}% (n {(A.chg == 0).sum()}) | fell {A[A.chg < 0].trade.mean():+.2f}% (n {(A.chg < 0).sum()})")
    top = A.sort_values("mrank").groupby("day").head(2)
    print(f"money AI top 2: rose {top[top.chg > 0].trade.mean():+.2f}% (n {(top.chg > 0).sum()}) | not rose {top[top.chg <= 0].trade.mean():+.2f}% "
          f"(n {(top.chg <= 0).sum()})")


if __name__ == "__main__":
    main()
