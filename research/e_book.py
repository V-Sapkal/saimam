"""research/e_book.py - does the order book (the recorder's waiting buyers / sellers, top-5 depth) tell the next
5-30 minutes? The earlier labs could never test this: the recorder only started saving the book on 14 Dec 2026.
  python3 research/e_book.py /home/claude/mirror [YYYY-MM-DD ...]
For each recorder day: per-snapshot features for every Nifty 200 stock, forward returns over the next 1/3/6 snapshots
(5/15/30 min), the cross-sectional rank IC of each feature (averaged over the day's snapshots), and a paper long/short of
the top/bottom 3 by the best feature after charges + each stock's measured half-spread. One day = a GUESS; the point
is to collect days: every new recorder day is a day the idea was not built on."""
import glob
import os
import sys

import numpy as np
import pandas as pd

import warnings

import panel as PN

warnings.filterwarnings("ignore")

SIZE = 150_000


def load_day(f):
    df = pd.read_csv(f)
    df["t"] = pd.to_datetime(df["t"].astype(str), errors="coerce") if df["t"].dtype == object else df["t"]
    df = df[(df.ltp > 0)].copy()
    return df


def feats(df):
    df = df.sort_values(["sym", "t"]).copy()
    g = df.groupby("sym", sort=False)
    eps = 1.0
    df["imb"] = np.log((df.buy_qty + eps) / (df.sell_qty + eps))
    df["imb5"] = np.log((df.bidq5 + eps) / (df.askq5 + eps))
    df["d_imb"] = g.imb.diff()
    df["vwap_gap"] = np.where(df.vwap > 0, df.ltp / df.vwap - 1, np.nan)
    df["r5"] = g.ltp.pct_change()
    df["r15"] = g.ltp.pct_change(3)
    df["dvol"] = g.volume.diff()
    df["vol_x"] = df.dvol / g.dvol.transform(lambda s: s.rolling(12, min_periods=3).median().shift(1))
    df["day_ret"] = np.where(df.prev > 0, df.ltp / df.prev - 1, np.nan)
    for k, nm in ((1, "f5"), (3, "f15"), (6, "f30")):
        df[nm] = g.ltp.shift(-k) / df.ltp - 1
    df["hs"] = np.where((df.bid1 > 0) & (df.ask1 > df.bid1), (df.ask1 - df.bid1) / (df.ask1 + df.bid1), np.nan)
    return df


def ic_table(df, fcols, ycol):
    out = {}
    for f in fcols:
        ics = []
        for t, x in df.groupby("t"):
            x = x[[f, ycol]].dropna()
            if len(x) >= 30:
                ics.append(x[f].rank().corr(x[ycol].rank()))
        ics = np.array(ics)
        out[f] = (np.nanmean(ics), PN.tstat(ics), len(ics))
    return out


def paper(df, f, ycol, k=3, sign=1):
    """at each snapshot (from 9:35 to 14:45) long the top k by sign*f and short the bottom k; net Rs per trade"""
    rs = []
    for t, x in df.groupby("t"):
        tt = pd.Timestamp(t)
        if not (9 * 60 + 35 <= tt.hour * 60 + tt.minute <= 14 * 60 + 45):
            continue
        x = x[[f, ycol, "hs"]].dropna()
        if len(x) < 30:
            continue
        x = x.sort_values(f)
        legs = [(x.iloc[-k:], sign), (x.iloc[:k], -sign)]
        for part, side in legs:
            for _, r in part.iterrows():
                cost = PN.charges(SIZE, SIZE) / SIZE + 2 * r.hs
                rs.append((side * r[ycol] - cost) * SIZE)
    rs = np.array(rs)
    return rs


def morning(df):
    """the book at the 9:30 snapshot -> the price from the next snapshot (entry) to the last one up to 15:10 (exit)"""
    tt = pd.to_datetime(df["t"].astype(str))
    mins = tt.dt.hour * 60 + tt.dt.minute
    d930 = df[(mins >= 9 * 60 + 30) & (mins < 9 * 60 + 32)].set_index("sym")
    ent = df[(mins >= 9 * 60 + 33) & (mins < 9 * 60 + 35)].set_index("sym").ltp
    ex = df[mins <= 15 * 60 + 10].sort_values("t").groupby("sym").ltp.last()
    x = pd.DataFrame({"imb": d930.imb, "imb5": d930.imb5, "vg": d930.vwap_gap, "hs": d930.hs,
                      "fwd": ex / ent - 1}).dropna(subset=["imb", "fwd"])
    if len(x) < 30:
        return
    ic = x.imb.rank().corr(x.fwd.rank())
    q = pd.qcut(x.imb.rank(method="first"), 5, labels=False)
    by = x.groupby(q).fwd.mean() * 100
    cost = PN.charges(SIZE, SIZE) / SIZE + 2 * x.hs.fillna(0.0005)
    lng = x.nlargest(5, "imb")
    sht = x.nsmallest(5, "imb")
    pnl = np.r_[(lng.fwd - cost[lng.index]).values, (-sht.fwd - cost[sht.index]).values] * SIZE
    print(f"  9:30 book -> 9:33..15:10: {len(x)} stocks, rank IC {ic:+.3f}; by fifths of the buyers/sellers ratio "
          f"(sellers-heavy .. buyers-heavy): " + " ".join(f"{v:+.2f}%" for v in by.values))
    print(f"  paper: long the 5 most buyer-heavy + short the 5 most seller-heavy at 9:33, out 15:10: "
          f"net Rs{pnl.sum():+,.0f} on 10 trades of Rs{SIZE:,} (Rs{pnl.mean():+,.0f} each)")


def main():
    mirror = sys.argv[1] if len(sys.argv) > 1 else "/home/claude/mirror"
    files = sorted(glob.glob(f"{mirror}/data/lab/rec_*.csv.gz"))
    if len(sys.argv) > 2:
        files = [f for f in files if any(d in f for d in sys.argv[2:])]
    fcols = ["imb", "imb5", "d_imb", "vwap_gap", "r5", "r15", "vol_x", "day_ret"]
    for f in files:
        df = feats(load_day(f))
        n_sym = df.sym.nunique()
        print(f"\n{os.path.basename(f)}: {n_sym} symbols, {df.t.nunique()} snapshots, median half-spread "
              f"{np.nanmedian(df.hs) * 100:.3f}%")
        for y in ("f5", "f15", "f30"):
            tab = ic_table(df, fcols, y)
            print(f"  rank IC with the next {y[1:]} min: " + ", ".join(f"{k} {v[0]:+.3f} (t {v[1]:+.1f})" for k, v in
                                                                  sorted(tab.items(), key=lambda z: -abs(z[1][1]))))
        morning(df)
        for fc in ("imb", "d_imb", "vwap_gap", "r15"):
            for sign in (+1, -1):
                for y in ("f15", "f30"):
                    rs = paper(df, fc, y, 3, sign)
                    if len(rs):
                        print(f"  paper {'follow' if sign > 0 else 'fade  '} {fc:8s} top/bottom 3, hold {y[1:]:>2s} min: "
                              f"{len(rs):4d} trades, net Rs{rs.mean():+6.0f}/trade (t {PN.tstat(rs):+.1f}), "
                              f"win {(rs > 0).mean() * 100:.0f}%")


if __name__ == "__main__":
    main()
