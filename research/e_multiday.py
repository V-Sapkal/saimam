"""Make the gap-up short stronger with patterns that held for years (3-year 5-min candles).
Every small-cap gap-up 1-8% (money AI kind: Rs20+, first-5-min volume 19,000+ shares on 20 days, not locked at the top
band yesterday), shorted at the 9:15 open with the live bot's exit (5% stop always; once 1% in profit a 3% target;
out at 14:00; stop first when both are inside one 5-min candle), after 0.17% costs.
Features known before 9:15 (yesterday and earlier, and today's opening gap):
  gap, gap_y (yesterday's gap), fade_y (yesterday open -> close %), cpos_y (yesterday's close in its range 0-1),
  streak (days in a row with a 1%+ gap-up before today), ret5 (5-day move to yesterday's close %), rng20 (average day
  range %, 20 days), hi20 (yesterday's close vs the 20-day high %), volx_y (yesterday's volume vs 20 days), price,
  breadth (share of these stocks gapping up 1%+ today), gaprank (today's gap rank among them, 1 = biggest).
Honest split: choose on Oct 2023 - Dec 2025, judge on 2026 (never used to choose).
Part 1: buckets of each feature. Part 2: 2-condition rules chosen on the choosing years. Part 3: a walk-forward
gradient-boosting model (retrained every 40 days on all earlier days) vs the plain 'biggest gap' pick.
Usage: python3 e_multiday.py MIRROR"""
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import panel
import e_overnight as EO

COST = 0.17
CACHE = "/home/claude/results/multiday_rows.csv"


def walk(O, H, L, C):
    """vectorized live-bot exit over candidates: arrays [n, 57] -> move % for the short (before costs)"""
    n = O.shape[0]
    e = O[:, 0]
    res = np.full(n, np.nan)
    done = np.zeros(n, bool)
    armed = np.zeros(n, bool)
    for k in range(57):
        h, lo = H[:, k], L[:, k]
        ok = np.isfinite(h) & ~done
        stop = ok & (h >= e * 1.05)
        res[stop] = -np.maximum(np.where(np.isfinite(O[:, k]), O[:, k], e * 1.05), e * 1.05)[stop] / e[stop] * 100 + 100
        done |= stop
        ok &= ~stop
        armed |= ok & (lo <= e * 0.99)
        tgt = ok & armed & (lo <= e * 0.97 * (1 - 0.0002))
        res[tgt] = 3.0
        done |= tgt
    last = np.full(n, np.nan)
    for k in range(57):
        c = C[:, k]
        last = np.where(np.isfinite(c), c, last)
    rest = ~done & np.isfinite(last)
    res[rest] = (1 - last[rest] / e[rest]) * 100
    return res


def build_rows(P):
    import pandas as pd
    F = EO.build(P)
    n, d = F["c"].shape
    with np.errstate(all="ignore"):
        pc = np.c_[np.full((n, 1), np.nan), F["c"][:, :-1]]
        gap = (F["o"] / pc - 1) * 100
        oc = (F["c"] / F["o"] - 1) * 100
        cpos = (F["c"] - F["l"]) / (F["h"] - F["l"])
        rng = (F["h"] / F["l"] - 1) * 100
        v0avg = EO.roll_mean(F["v0"])
        rng20 = EO.roll_mean(rng)
        vol20 = EO.roll_mean(F["vol"])
        hi20 = np.full((n, d), np.nan)
        for j in range(21, d):
            hi20[:, j] = np.nanmax(F["h"][:, j - 20:j], axis=1)
    frozen_y = np.c_[np.zeros((n, 1), bool), (F["frozen_hi"][:, :-1] > 0)]
    U = (F["o"] >= 20) & (v0avg >= 19000) & (gap >= 1) & (gap <= 8) & ~frozen_y
    U[:, :25] = False
    rows = []
    for j in range(25, d):
        m = np.flatnonzero(U[:, j])
        if not len(m):
            continue
        gp = gap[m, j]
        rank = np.argsort(np.argsort(-gp)) + 1
        univ = (F["o"][:, j] >= 20) & (v0avg[:, j] >= 19000) & np.isfinite(gap[:, j])
        breadth = float(np.mean(gap[univ, j] >= 1)) if univ.any() else np.nan
        for s, r in zip(m, rank):
            streak = 0
            while streak < 5 and j - 1 - streak >= 1 and gap[s, j - 1 - streak] >= 1:
                streak += 1
            rows.append(dict(j=j, s=s, day=str(P.dates[j]), sym=str(P.syms[s]), gap=gap[s, j], gap_y=gap[s, j - 1],
                             fade_y=oc[s, j - 1], cpos_y=cpos[s, j - 1], streak=streak,
                             ret5=(pc[s, j] / F["c"][s, j - 6] - 1) * 100 if F["c"][s, j - 6] > 0 else np.nan,
                             rng20=rng20[s, j], hi20=(pc[s, j] / hi20[s, j] - 1) * 100, volx_y=F["vol"][s, j - 1] / vol20[s, j - 1]
                             if vol20[s, j - 1] > 0 else np.nan, price=F["o"][s, j], breadth=breadth, gaprank=int(r)))
    R = pd.DataFrame(rows)
    S, J = R.s.values, R.j.values
    out = np.full(len(R), np.nan)
    for a in range(0, len(R), 20000):
        b = min(len(R), a + 20000)
        O, H, L, C = (np.asarray(X[S[a:b], J[a:b], :57], dtype=np.float64) for X in (P.O, P.H, P.L, P.C))
        out[a:b] = walk(O, H, L, C)
    R["trade"] = out - COST
    R = R.dropna(subset=["trade"])
    R.to_csv(CACHE, index=False)
    return R


def main():
    import pandas as pd
    P = panel.load(sys.argv[1])
    R = pd.read_csv(CACHE) if os.path.exists(CACHE) and "--rebuild" not in sys.argv else build_rows(P)
    R["year"] = R.day.str[:4]
    tr, te = R[R.day < "2026-01-01"], R[R.day >= "2026-01-01"]
    print(f"{len(R):,} gap-up shorts ({R.day.nunique()} days); choosing years {len(tr):,}, judging 2026 {len(te):,}")
    print(f"all: choose {tr.trade.mean():+.2f}%, judge {te.trade.mean():+.2f}% a trade; by year " +
          ", ".join(f"{y} {g.trade.mean():+.2f}" for y, g in R.groupby("year")))
    feats = ["gap", "gap_y", "fade_y", "cpos_y", "streak", "ret5", "rng20", "hi20", "volx_y", "price", "breadth", "gaprank"]
    print("\nPart 1 - fifths of each feature (cut on the choosing years): average trade choose | JUDGE 2026")
    cuts = {}
    for f in feats:
        if f == "streak":
            edges = [-0.5, 0.5, 1.5, 2.5, 10]
        else:
            edges = list(np.unique(np.nanquantile(tr[f], [0, .2, .4, .6, .8, 1])))
            edges[0], edges[-1] = -np.inf, np.inf
        cuts[f] = edges
        bt = pd.cut(tr[f], edges)
        be = pd.cut(te[f], edges)
        a = tr.groupby(bt, observed=True).trade.mean()
        b = te.groupby(be, observed=True).trade.mean()
        print(f"  {f:8s} " + "  ".join(f"[{iv.left:.2g},{iv.right:.2g}] {a[iv]:+.2f}|{b.get(iv, np.nan):+.2f}" for iv in a.index))
    print("\nPart 2 - rules with 1-2 conditions (fifths), chosen on the choosing years (n >= 1,500 there), judged on 2026:")
    conds = []
    for f in feats:
        e = cuts[f]
        for i in range(len(e) - 1):
            conds.append((f, e[i], e[i + 1]))
    best = []
    for i, c1 in enumerate(conds):
        m1t = (tr[c1[0]] > c1[1]) & (tr[c1[0]] <= c1[2])
        for c2 in [None] + conds[i + 1:]:
            if c2 is not None and c2[0] == c1[0]:
                continue
            mt = m1t if c2 is None else m1t & (tr[c2[0]] > c2[1]) & (tr[c2[0]] <= c2[2])
            if mt.sum() < 1500:
                continue
            best.append((tr.trade[mt].mean(), int(mt.sum()), c1, c2))
    best.sort(key=lambda x: -x[0])
    for v, nt, c1, c2 in best[:12]:
        me = (te[c1[0]] > c1[1]) & (te[c1[0]] <= c1[2])
        if c2 is not None:
            me &= (te[c2[0]] > c2[1]) & (te[c2[0]] <= c2[2])
        lab = f"{c1[0]} ({c1[1]:.2g},{c1[2]:.2g}]" + (f" & {c2[0]} ({c2[1]:.2g},{c2[2]:.2g}]" if c2 else "")
        print(f"  {lab:52s} choose {v:+.2f}% (n {nt:,}) -> JUDGE {te.trade[me].mean():+.2f}% (n {int(me.sum()):,}, "
              f"win {(te.trade[me] > 0).mean():.0%})")
    print("\nPart 3 - walk-forward model (gradient boosting on the features, retrained every 40 days on all earlier "
          "days) vs the plain biggest-gap pick, 2026 only:")
    from sklearn.ensemble import HistGradientBoostingRegressor
    days = sorted(R.day.unique())
    test_days = [x for x in days if x >= "2026-01-01"]
    R["pred"] = np.nan
    X = R[feats].values
    for k in range(0, len(test_days), 40):
        block = test_days[k:k + 40]
        trn = R.day < block[0]
        mdl = HistGradientBoostingRegressor(max_depth=3, learning_rate=0.05, max_iter=300, min_samples_leaf=200,
                                            random_state=1)
        mdl.fit(X[trn.values], np.clip(R.trade.values[trn.values], -6, 4))
        tb = R.day.isin(block).values
        R.loc[tb, "pred"] = mdl.predict(X[tb])
    T = R[R.day >= "2026-01-01"]
    for k in (1, 2, 3):
        mp = T.sort_values(["day", "pred"], ascending=[True, False]).groupby("day").head(k)
        bg = T.sort_values(["day", "gap"], ascending=[True, False]).groupby("day").head(k)
        print(f"  top {k}: model {mp.trade.mean():+.2f}% a trade (win {(mp.trade > 0).mean():.0%}, n {len(mp)}) | "
              f"biggest gap {bg.trade.mean():+.2f}% (win {(bg.trade > 0).mean():.0%}) | by half: model " +
              ", ".join(f"{h} {g.trade.mean():+.2f}" for h, g in mp.groupby(np.where(mp.day < "2026-07-01", "H1", "H2"))) +
              " / gap " + ", ".join(f"{h} {g.trade.mean():+.2f}" for h, g in bg.groupby(np.where(bg.day < "2026-07-01", "H1", "H2"))))
    q = T.copy()
    q["pq"] = q.groupby("day").pred.rank(ascending=False)
    print("  model's daily rank vs result (2026): " + ", ".join(f"rank {int(r)} {q[q.pq == r].trade.mean():+.2f}" for r in (1, 2, 3, 5, 10)))


if __name__ == "__main__":
    main()
