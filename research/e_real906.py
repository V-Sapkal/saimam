"""Honest check of the 3-year patterns with the gap the bot really sees before the auction (not the final 9:15 gap).
Days with a recorded pre-open: 16 November days (open_watch: indicative open at 9:05) and the tick days (indicative
open at 9:06; 15-16 Dec Nifty 200 only, 17-18 Dec every stock). Candidates: that early gap 1-8%, Rs20+, money AI kind
(first-5-min volume 19,000+ on 20 days), not locked at the top band yesterday. Result: the live bot's exit from the 9:15
open (5% stop; 3% target after 1% profit; out 14:00), after 0.17%; November from 5-min candles, December from ticks.
Compared, each day: the biggest early gaps; the 3-year rules (cheap + high gap rank, quiet mornings, gap-up streaks);
the gradient-boosting model trained on 3 years of final-gap data before November; the money AI's own list.
Usage: python3 e_real906.py MIRROR"""
import glob
import gzip
import json
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import panel
import e_overnight as EO
from e_multiday import walk, COST, CACHE

FEATS = ["gap", "gap_y", "fade_y", "cpos_y", "streak", "ret5", "rng20", "hi20", "volx_y", "price", "breadth", "gaprank"]


def early_gaps(mirror):
    """{day: {sym: (early_gap_pct, open, tick_trade_or_nan)}}"""
    out = {}
    for f in sorted(glob.glob(f"{mirror}/data/lab/copies/openwatch/ow_*.jsonl.gz")):
        ds = os.path.basename(f)[3:13]
        snaps = {}
        with gzip.open(f, "rt") as fh:
            for ln in fh:
                try:
                    r = json.loads(ln)
                except Exception:
                    continue
                if r.get("kind") == "full":
                    snaps[r["t"][:5]] = r
        s905, s1030 = snaps.get("09:05"), snaps.get("09:10")
        if not s905 or not s1030:
            continue
        ix5 = {c: i for i, c in enumerate(s905["cols"])}
        ix10 = {c: i for i, c in enumerate(s1030["cols"])}
        d = {}
        for sym, v in s905["rows"].items():
            try:
                iep, pc = float(v[ix5["open"]] or 0), float(v[ix5["prev_close"]] or 0)
                w = s1030["rows"].get(sym)
                op = float(w[ix10["open"]] or 0) if w else 0.0
            except (TypeError, ValueError):
                continue
            if iep > 0 and pc > 0 and op > 0:
                d[sym] = ((iep / pc - 1) * 100, op, np.nan)
        out[ds] = d
    cr = "/home/claude/results/cancel_rows.csv"
    if os.path.exists(cr):
        import pandas as pd
        C = pd.read_csv(cr)
        for ds, g in C.groupby("day"):
            out[ds] = {r.sym: (r.gap906, r.open, r.trade) for r in g.itertuples()}
    return out


def main():
    import pandas as pd
    from sklearn.ensemble import HistGradientBoostingRegressor
    mirror = sys.argv[1]
    P = panel.load(mirror)
    F = EO.build(P)
    n, d = F["c"].shape
    with np.errstate(all="ignore"):
        pc = np.c_[np.full((n, 1), np.nan), F["c"][:, :-1]]
        gap_f = (F["o"] / pc - 1) * 100
        oc = (F["c"] / F["o"] - 1) * 100
        cpos = (F["c"] - F["l"]) / (F["h"] - F["l"])
        rng = (F["h"] / F["l"] - 1) * 100
        v0avg = EO.roll_mean(F["v0"])
        rng20 = EO.roll_mean(rng)
        vol20 = EO.roll_mean(F["vol"])
    frozen_y = np.c_[np.zeros((n, 1), bool), (F["frozen_hi"][:, :-1] > 0)]
    dates = [str(x) for x in P.dates]
    EG = early_gaps(mirror)
    rows = []
    for ds, gm in sorted(EG.items()):
        if ds not in dates:
            continue
        j = dates.index(ds)
        y = j - 1                                           # yesterday's column
        cands = []
        for sym, (g, op, tt) in gm.items():
            s = P.idx.get(sym)
            if s is None or not (1 <= g <= 8) or op < 20:
                continue
            if not (v0avg[s, j] >= 19000) or frozen_y[s, j]:
                continue
            cands.append((sym, s, g, op))
        if not cands:
            continue
        allg = np.array([x[2] for x in cands])
        breadth = float(np.mean(np.array([v[0] for v in gm.values()]) >= 1))
        order = np.argsort(np.argsort(-allg)) + 1
        S = np.array([x[1] for x in cands])
        O, H, L, C = (np.asarray(X[S, j, :57], dtype=np.float64) for X in (P.O, P.H, P.L, P.C))
        trades = walk(O, H, L, C) - COST
        for (sym, s, g, op), rk, trade in zip(cands, order, trades):
            if not np.isfinite(trade):
                continue
            streak = 0
            while streak < 5 and y - streak >= 1 and gap_f[s, y - streak] >= 1:
                streak += 1
            hi20 = np.nanmax(F["h"][s, j - 20:j])
            rows.append(dict(day=ds, sym=sym, gap=g, gap_y=gap_f[s, y], fade_y=oc[s, y], cpos_y=cpos[s, y], streak=streak,
                             ret5=(F["c"][s, y] / F["c"][s, y - 5] - 1) * 100, rng20=rng20[s, j], hi20=(F["c"][s, y] / hi20 - 1) * 100,
                             volx_y=F["vol"][s, y] / vol20[s, y] if vol20[s, y] > 0 else np.nan, price=op, breadth=breadth,
                             gaprank=int(rk), open_c=O[np.flatnonzero(S == s)[0], 0], trade=trade))
    T = pd.DataFrame(rows)
    print(f"{len(T)} candidates by the early gap on {T.day.nunique()} days ({T.day.min()} .. {T.day.max()}); all: "
          f"{T.trade.mean():+.2f}% a trade")
    R = pd.read_csv(CACHE)
    trn = R[R.day < "2026-11-01"]
    mdl = HistGradientBoostingRegressor(max_depth=3, learning_rate=0.05, max_iter=300, min_samples_leaf=200, random_state=1)
    mdl.fit(trn[FEATS].values, np.clip(trn.trade.values, -6, 4))
    T["pred"] = mdl.predict(T[FEATS].values)
    money = {}
    for f in glob.glob(f"{mirror}/data/lab/copies/money/replay/picks_*.json") + glob.glob(f"{mirror}/data/lab/copies/money/picks_*.json") \
            + glob.glob("/home/claude/results/money_2026-12-1*.json"):
        try:
            J = json.load(open(f))
        except Exception:
            continue
        if J.get("list"):
            money[J.get("date") or os.path.basename(f)[6:16]] = {str(x["sym"]): int(x.get("rank") or i + 1) for i, x in enumerate(J["list"])}
    T["mrank"] = [money.get(a, {}).get(b, np.nan) for a, b in zip(T.day, T.sym)]
    print("\neach day's picks (only days with candidates), after 0.17%, % a trade (n):")
    for k in (1, 2, 3):
        bg = T.sort_values(["day", "gap"], ascending=[True, False]).groupby("day").head(k)
        md = T.sort_values(["day", "pred"], ascending=[True, False]).groupby("day").head(k)
        ch = T[(T.price < 61) & (T.gaprank <= 20)].sort_values(["day", "gap"], ascending=[True, False]).groupby("day").head(k)
        ma = T[T.mrank.notna()].sort_values(["day", "mrank"]).groupby("day").head(k)
        print(f"  top {k}: biggest early gap {bg.trade.mean():+.2f}% ({len(bg)}) | 3-year model {md.trade.mean():+.2f}% ({len(md)}) | "
              f"cheap & top-20 gap {ch.trade.mean():+.2f}% ({len(ch)}) | money AI list {ma.trade.mean():+.2f}% ({len(ma)})")
    print("\nby the 3-year patterns (all candidates):")
    for lab, m in (("price < Rs61", T.price < 61), ("price >= Rs61", T.price >= 61), ("quiet morning (breadth <= 0.11)", T.breadth <= 0.11),
                   ("crowded morning (breadth > 0.38)", T.breadth > 0.38), ("gap-up streak 2+", T.streak >= 2), ("no streak", T.streak == 0),
                   ("gap rank <= 20", T.gaprank <= 20), ("gap rank > 70", T.gaprank > 70)):
        print(f"  {lab:34s} {T.trade[m].mean():+.2f}% (n {int(m.sum())}, days {T.day[m].nunique()})")
    T.to_csv("/home/claude/results/real906_rows.csv", index=False)


if __name__ == "__main__":
    main()
