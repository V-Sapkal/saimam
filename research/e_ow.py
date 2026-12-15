"""Does the opening auction's order imbalance tell which gap-ups fade? (open_watch recordings, 4-27 Nov 2026)
open_watch.py saved Kite quotes of every stock at 9:02, 9:05, 9:07:30 (pre-open: indicative open, buy / sell quantity)
and 9:10:30, 9:12, 9:13:30 (after the 9:08 match: the final open and the orders left over), plus every second
9:14:58-9:15:40 for up to 480 gap stocks. The outcome comes from the saved 5-min candles (the 3-year panel).
For every gap-up 0.5-8% in the money AI's kind of stock (Rs20+, first-5-min volume 19,000+ shares on 20 days):
  features  imb905    (buy - sell) / (buy + sell) at 9:05 (what the bot could see at its 9:06 pick, no extra Kite call)
            pre_imb   the same at 9:07:30                         post_imb  the same at 9:10:30 (left-over orders)
            left_x    (buy - sell) left at 9:10:30 / shares matched in the auction
            auc_turn  shares matched in the auction / the stock's average day volume (20 days)
            iep_move  indicative open 9:07:30 vs 9:05 (% of yesterday's close)   gap   the opening gap %
            first10   the price 10 s after 9:15 vs the open (fast snapshots; needs no candle)
  outcomes  the short's move open -> 9:30 / 10:00 / 14:00 (positive = good for a short) and the money bot's kind of
            trade: short at the open, 5% stop, 2% target, out 14:00, stop first when both are in one 5-min candle,
            after 0.17% costs (Angel One charges at Rs1.5 lakh + 0.10% slippage)
Judged per day (rank links), then t over days, and by thirds of each feature.
With the money AI's replayed November lists (data/money/replay/picks_<date>.json: 40 names best first) the same
skip rules are tried on its own top picks.
Usage: python3 e_ow.py OWDIR MIRROR [MONEY_REPLAY_DIR]"""
import glob
import gzip
import json
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import panel

COST = 0.17


def load_day(path):
    full, fast = {}, []
    with gzip.open(path, "rt") as fh:
        for ln in fh:
            try:
                r = json.loads(ln)
            except Exception:
                continue
            ix = {c: i for i, c in enumerate(r["cols"])}
            if r["kind"] == "full":
                full[r["t"][:8]] = (ix, r["rows"])
            else:
                fast.append((r["t"][:8], ix, r["rows"]))
    return full, fast


def snap(full, prefix):
    for t, v in sorted(full.items()):
        if t.startswith(prefix):
            return v
    return None


def num(x):
    try:
        v = float(x)
        return v if v == v else np.nan
    except (TypeError, ValueError):
        return np.nan


def short_trade(O, H, L, C, stop=5.0, tgt=2.0, last=56):
    """short at O[0]; stop first on ties; returns the move in % (positive = profit for the short), before costs"""
    e = O[0]
    if not e > 0:
        return np.nan
    sp, tp = e * (1 + stop / 100), e * (1 - tgt / 100)
    for k in range(last + 1):
        if not (H[k] == H[k]):
            continue
        if H[k] >= sp:
            return -stop
        if L[k] <= tp:
            return tgt
    c = C[last]
    k = last
    while not (c == c) and k > 0:
        k -= 1
        c = C[k]
    return (1 - c / e) * 100 if c == c else np.nan


def rank_ic(x, y):
    m = ~(np.isnan(x) | np.isnan(y))
    if m.sum() < 10:
        return np.nan
    a = np.argsort(np.argsort(x[m])).astype(float)
    b = np.argsort(np.argsort(y[m])).astype(float)
    return float(np.corrcoef(a, b)[0, 1])


def rows_for_day(path, P):
    ds = os.path.basename(path)[3:13]
    full, fast = load_day(path)
    s0730, s1030, s0905 = snap(full, "09:07"), snap(full, "09:10"), snap(full, "09:05")
    if s1030 is None or s0730 is None:
        return []
    d = np.searchsorted(P.dates, np.datetime64(ds))
    if d >= len(P.dates) or str(P.dates[d]) != ds or d < 21:
        return []
    ix7, r7 = s0730
    ix10, r10 = s1030
    ix5, r5 = s0905 if s0905 else (None, {})
    f10 = {}                                  # first fast snapshot at or after 9:15:10
    for t, ixf, rf in fast:
        if t >= "09:15:10":
            for s, v in rf.items():
                f10.setdefault(s, num(v[ixf["last"]]))
    out = []
    for s, v in r10.items():
        i = P.idx.get(s)
        if i is None:
            continue
        op, pc = num(v[ix10["open"]]), num(v[ix10["prev_close"]])
        if not (op > 0 and pc > 0):
            continue
        g = (op / pc - 1) * 100
        if not 0.5 <= g <= 8:
            continue
        V0 = np.asarray(P.V[i, d - 20:d, 0], dtype=float)
        Vd = np.nansum(np.asarray(P.V[i, d - 20:d, :], dtype=float), axis=1)
        if np.nanmean(V0) < 19000 or op < 20:
            continue
        O, H, L, C = (np.asarray(X[i, d, :], dtype=float) for X in (P.O, P.H, P.L, P.C))
        if not O[0] > 0 or abs(O[0] / op - 1) > 0.02:   # the candle's open must be the auction price
            continue
        w7 = r7.get(s)
        bq7, sq7 = (num(w7[ix7["buy_qty"]]), num(w7[ix7["sell_qty"]])) if w7 else (np.nan, np.nan)
        bq, sq, vol = num(v[ix10["buy_qty"]]), num(v[ix10["sell_qty"]]), num(v[ix10["volume"]])
        i7 = num(w7[ix7["open"]]) if w7 else np.nan
        w5 = r5.get(s) if r5 else None
        i5 = num(w5[ix5["open"]]) if w5 else np.nan
        bq5, sq5 = (num(w5[ix5["buy_qty"]]), num(w5[ix5["sell_qty"]])) if w5 else (np.nan, np.nan)
        avgv = np.nanmean(Vd[Vd > 0]) if (Vd > 0).any() else np.nan
        e = O[0]
        row = dict(day=ds, sym=s, gap=g, price=op,
                   pre_imb=(bq7 - sq7) / (bq7 + sq7) if (bq7 + sq7) > 0 else np.nan,
                   imb905=(bq5 - sq5) / (bq5 + sq5) if (bq5 + sq5) > 0 else np.nan,
                   post_imb=(bq - sq) / (bq + sq) if (bq + sq) > 0 else np.nan,
                   left_x=(bq - sq) / vol if vol and vol > 0 else np.nan,
                   auc_turn=vol / avgv if (avgv and avgv > 0 and vol == vol) else np.nan,
                   iep_move=(i7 - i5) / pc * 100 if (i7 > 0 and i5 > 0) else np.nan,
                   first10=(f10[s] / op - 1) * 100 if (s in f10 and f10[s] > 0) else np.nan,
                   s930=(1 - C[2] / e) * 100, s1000=(1 - C[8] / e) * 100, s1400=(1 - C[56] / e) * 100,
                   trade=short_trade(O, H, L, C) - COST)
        out.append(row)
    return out


def main():
    owdir, mirror = sys.argv[1], sys.argv[2]
    P = panel.load(mirror)
    R = []
    files = sorted(glob.glob(os.path.join(owdir, "ow_*.jsonl.gz")))
    for f in files:
        r = rows_for_day(f, P)
        print(f"{os.path.basename(f)}: {len(r)} gap-ups 0.5-8% (money AI kind of stock)", flush=True)
        R += r
    if not R:
        print("no rows")
        return
    import pandas as pd
    D = pd.DataFrame(R)
    D.to_csv("/home/claude/results/ow_rows.csv", index=False)
    feats = ["gap", "imb905", "pre_imb", "post_imb", "left_x", "auc_turn", "iep_move", "first10"]
    outs = ["s930", "s1000", "s1400", "trade"]
    nd = D.day.nunique()
    print(f"\n{len(D)} gap-ups on {nd} days; the short's average: " +
          ", ".join(f"{o} {D[o].mean():+.2f}%" for o in outs) + f"; trade win {(D.trade > 0).mean():.0%}")
    print("\nrank link per day (positive = a higher feature is better for the SHORT), mean over days and t:")
    for f in feats:
        line = f"  {f:9s}"
        for o in outs:
            ics = [rank_ic(g[f].values.astype(float), g[o].values.astype(float)) for _, g in D.groupby("day")]
            ics = np.array([x for x in ics if x == x])
            if len(ics) < 3:
                line += f" | {o} n/a"
                continue
            t = ics.mean() / (ics.std(ddof=1) / np.sqrt(len(ics))) if ics.std(ddof=1) > 0 else 0
            line += f" | {o} {ics.mean():+.3f} (t {t:+.1f}, {int((ics > 0).sum())}/{len(ics)} days +)"
        print(line)
    print("\nthe money bot's kind of trade (5% stop / 2% target / out 14:00, after 0.17%) by thirds of each feature"
          " (thirds made within each day):")
    for f in feats:
        D["_q"] = D.groupby("day")[f].transform(lambda x: pd.qcut(x.rank(method="first"), 3, labels=False)
                                                if x.notna().sum() >= 6 else np.nan)
        parts = []
        for q, lab in ((0, "low"), (1, "mid"), (2, "high")):
            g = D[D._q == q]
            parts.append(f"{lab} {g.trade.mean():+.2f}% (n {len(g)}, win {(g.trade > 0).mean():.0%})")
        print(f"  {f:9s} " + " | ".join(parts))
    if len(sys.argv) > 3:
        money_ai(D, sys.argv[3])
    print("\nmoney-AI-like picks: the 3 biggest gap-ups 1-8% a day, with and without a skip rule:")
    base = D[(D.gap >= 1)].sort_values(["day", "gap"], ascending=[True, False]).groupby("day").head(3)
    print(f"  all: {base.trade.mean():+.2f}% a trade (n {len(base)}, win {(base.trade > 0).mean():.0%})")
    for f, thr in (("imb905", 0.0), ("pre_imb", 0.0), ("post_imb", 0.0), ("left_x", 0.0)):
        k = D[(D.gap >= 1) & ~(D[f] > thr)].sort_values(["day", "gap"], ascending=[True, False]).groupby("day").head(3)
        print(f"  skip {f} > {thr}: {k.trade.mean():+.2f}% a trade (n {len(k)}, win {(k.trade > 0).mean():.0%})")


def money_ai(D, mdir):
    """the money AI's own order (replayed lists): top 1 / top 2 a day, then with a skip rule (skip and take the next)"""
    rk = {}
    for f in sorted(glob.glob(os.path.join(mdir, "picks_*.json"))):
        try:
            J = json.load(open(f))
        except Exception:
            continue
        for x in J.get("list") or []:
            rk[(J.get("date") or os.path.basename(f)[6:16], str(x.get("sym")))] = (int(x.get("rank") or 99), float(x.get("pred") or 0))
    D = D.copy()
    D["rank"] = [rk.get((a, b), (np.nan, np.nan))[0] for a, b in zip(D.day, D.sym)]
    D["pred"] = [rk.get((a, b), (np.nan, np.nan))[1] for a, b in zip(D.day, D.sym)]
    L = D[D["rank"].notna()].sort_values(["day", "rank"])
    print(f"\nthe money AI's replayed lists: {L.day.nunique()} days, {len(L)} of its names found in the recordings")
    if not len(L):
        return
    for f in ("imb905", "pre_imb", "post_imb", "left_x", "auc_turn", "first10"):
        ics = [rank_ic(g[f].values.astype(float), g.trade.values.astype(float)) for _, g in L.groupby("day") if len(g) >= 10]
        ics = np.array([x for x in ics if x == x])
        if len(ics) > 2:
            print(f"  inside its list, {f}: rank link with the trade {ics.mean():+.3f} (t {ics.mean() / (ics.std(ddof=1) / np.sqrt(len(ics))):+.1f}, {len(ics)} days)")
    for k in (1, 2):
        base = L.groupby("day").head(k)
        print(f"  top {k}: {base.trade.mean():+.2f}% a trade (n {len(base)}, win {(base.trade > 0).mean():.0%})")
        for f, thr in (("imb905", 0.0), ("imb905", 0.3), ("pre_imb", 0.0), ("post_imb", 0.0), ("left_x", 0.0)):
            kk = L[~(L[f] > thr)].groupby("day").head(k)
            print(f"    skip {f} > {thr}: {kk.trade.mean():+.2f}% a trade (n {len(kk)}, win {(kk.trade > 0).mean():.0%})")


if __name__ == "__main__":
    main()
