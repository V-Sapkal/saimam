"""Choose after the auction, short just after 9:15. A new way for the gap-up short.
The bot now picks at 9:05-9:06 from the indicative pre-open price and joins the auction. Choosing by the FINAL open
gap is much better (tick days: top 10 by final gap +0.78% vs by the 9:06 gap +0.10%), and the final auction price is
public from about 9:08 (Kite's ltp after order entry closes). The catch: after 9:08 no order can join the auction, so
the short has to be sold after 9:15 at the bid. This measures what that costs and what is left.
Part A (tick days, real bid / ask each second): every gap-up of 1-8% at the open (Rs20+); short at the best bid
  T seconds after 9:15:00 (T = 5 .. 900); the live bot's exit walked second by second on the last price (5% stop
  always; once 1% in profit a 3% target; out at 14:00); 0.17% costs. Baseline: the same stocks at the auction price.
Part B (3 years of 5-min candles): the same idea with entry at the 9:20 / 9:25 / 9:30 candle open plus a measured
  half-spread; stocks chosen by the final gap and patterns known at the entry time; chosen on Oct 2023 - Dec 2025,
  judged on 2026.
Part C: the 19 money AI days (results/real906_rows.csv) head to head: the money AI at the 9:06 auction vs this way.
Usage: python3 e_after_open.py MIRROR [A] [B] [C]"""
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
COST = 0.17
RES = "/home/claude/results"
END = (14 * 3600 - (9 * 3600 + 15 * 60))           # 14:00 as a second index from 9:15:00 (17,100)
TS = (5, 15, 30, 60, 120, 300, 600, 900)


def tstat(x):
    x = np.asarray(x, float)
    x = x[np.isfinite(x)]
    if len(x) < 2:
        return f"n {len(x)}"
    return f"{x.mean():+.2f}% n {len(x)} win {100 * (x > 0).mean():.0f}% t {x.mean() / (x.std(ddof=1) / np.sqrt(len(x))):+.1f}"


def walk_1s(L, e, t0):
    """L [n, S] last price a second (carried forward), e [n] entry, t0 first second after the entry ->
    short result % before costs with the live exit"""
    seg = L[:, t0:END + 1]
    n = len(e)
    big = seg.shape[1] + 5
    with np.errstate(invalid="ignore"):
        hit_s = seg >= (e * 1.05)[:, None]
        hit_t = seg <= (e * 0.97)[:, None]
    ts = np.where(hit_s.any(1), hit_s.argmax(1), big)
    tt = np.where(hit_t.any(1), hit_t.argmax(1), big)
    last = np.full(n, np.nan)
    for i in range(n):
        v = seg[i][np.isfinite(seg[i])]
        if len(v):
            last[i] = v[-1]
    res = np.where(ts < tt, -5.0, np.where(tt < ts, 3.0, (1 - last / e) * 100))
    res[~np.isfinite(e) | (e <= 0)] = np.nan
    return res


def part_a(mirror):
    import pandas as pd
    C = pd.read_csv(f"{RES}/cancel_rows.csv")
    C = C[(C.gap_open >= 1) & (C.gap_open <= 8) & (C.open >= 20)].copy()
    rows = []
    for day, g in C.groupby("day"):
        z = np.load(f"{mirror}/data/lab/ticks/{day}/panel_1s.npz")
        syms = list(z["syms"])
        pos = {s: i for i, s in enumerate(syms)}
        g = g[g.sym.map(lambda s: f"NSE:{s}" in pos)].copy()
        if not len(g):
            continue
        ix = np.array([pos[f"NSE:{s}"] for s in g.sym])
        L = z["ltp"][ix, :END + 1].astype(np.float64)
        B1, A1 = z["b1"][ix, :901].astype(np.float64), z["a1"][ix, :901].astype(np.float64)
        B1Q, BQ5 = z["b1q"][ix, :901].astype(np.float64), z["bq5"][ix, :901].astype(np.float64)
        op = g.open.values
        g["auction"] = walk_1s(L, op, 0) - COST
        for t in TS:
            b, a = B1[:, t], A1[:, t]
            ok = (b > 0) & (a >= b)
            e = np.where(ok, b, np.nan)
            g[f"bid_vs_open_{t}"] = (e / op - 1) * 100
            g[f"spread_{t}"] = np.where(ok, (a - b) / ((a + b) / 2) * 100, np.nan)
            g[f"rs_best_{t}"] = np.where(ok, b * B1Q[:, t], np.nan)
            g[f"rs_5_{t}"] = np.where(ok, b * BQ5[:, t], np.nan)
            g[f"after_{t}"] = walk_1s(L, e, t + 1) - COST
        rows.append(g)
    A = pd.concat(rows)
    A["rank"] = A.groupby("day").gap_open.rank(ascending=False, method="first")
    A.to_csv(f"{RES}/after_open_rows.csv", index=False)
    print(f"Part A: {len(A)} gap-ups of 1-8% at the open on {A.day.nunique()} tick days ({A.groupby('day').size().to_dict()})")
    for name, S in (("all", A), ("top 10 by final gap", A[A["rank"] <= 10]), ("cheap < Rs61, top 20", A[(A.open < 61) & (A["rank"] <= 20)])):
        print(f"\n== {name} (n {len(S)}) ==  at the auction price {tstat(S.auction)}")
        print("  T s | bid vs open | spread | Rs at best bid | Rs in 5 bids | short at the bid")
        for t in TS:
            print(f"  {t:>4} | {S[f'bid_vs_open_{t}'].median():+6.2f}% med | {S[f'spread_{t}'].median():.2f}% | "
                  f"{S[f'rs_best_{t}'].median():>10,.0f} | {S[f'rs_5_{t}'].median():>11,.0f} | {tstat(S[f'after_{t}'])}")
    print("\nBy day, top 10 by final gap: auction vs at the bid 60 s / 300 s after 9:15")
    for day, S in A[A["rank"] <= 10].groupby("day"):
        print(f"  {day}: auction {S.auction.mean():+.2f}  60 s {S.after_60.mean():+.2f}  300 s {S.after_300.mean():+.2f}  (n {len(S)})")
    return A


def walk_from(O, H, L, C, b):
    """5-min candles, entry at candle b's open: the live exit from candle b to 14:00 (candle 56) -> short % before costs"""
    import e_multiday as EM
    n = O.shape[0]
    pad = np.full((n, b), np.nan)
    O2 = np.c_[O[:, b:57], pad]
    H2 = np.c_[H[:, b:57], pad]
    L2 = np.c_[L[:, b:57], pad]
    C2 = np.c_[C[:, b:57], pad]
    return EM.walk(O2, H2, L2, C2)


def part_b(mirror, half_spread):
    import pandas as pd
    import panel
    import e_multiday as EM
    from sklearn.ensemble import HistGradientBoostingRegressor
    P = panel.load(mirror)
    EM.CACHE = f"{RES}/multiday_rows2.csv"
    R = pd.read_csv(EM.CACHE) if os.path.exists(EM.CACHE) else EM.build_rows(P)
    S, J = R.s.values.astype(int), R.j.values.astype(int)
    res = {b: np.full(len(R), np.nan) for b in (0, 1, 2, 3)}
    mv = {b: np.full(len(R), np.nan) for b in (1, 2, 3)}
    for a in range(0, len(R), 20000):
        z = min(len(R), a + 20000)
        O, H, L, C = (np.asarray(X[S[a:z], J[a:z], :57], dtype=np.float64) for X in (P.O, P.H, P.L, P.C))
        for b in (0, 1, 2, 3):
            res[b][a:z] = walk_from(O, H, L, C, b) if b else EM.walk(O, H, L, C)
        for b in (1, 2, 3):
            with np.errstate(all="ignore"):
                mv[b][a:z] = (O[:, b] / O[:, 0] - 1) * 100
    R["t0"] = res[0] - COST
    hsr = np.where(R.price.values < 61, half_spread[0], half_spread[1])
    for b in (1, 2, 3):
        R[f"t{b}"] = res[b] - COST - hsr
        R[f"mv{b}"] = mv[b]
    R = R.dropna(subset=["t0", "t1"])
    R["yr"] = R.day.str[:4]
    tr, te = R[R.day < "2026-01-01"], R[R.day >= "2026-01-01"]
    print(f"\nPart B: {len(R):,} gap-ups 1-8% (3 years); entry after the open pays an extra half-spread "
          f"({half_spread[0]:.2f}% under Rs61, {half_spread[1]:.2f}% above; measured 5 min after 9:15 on the tick days)")
    print("  entry       | 2023-25 (choose)        | 2026 (judge)")
    for b, lab in ((0, "9:15 auction*"), (1, "9:20 open"), (2, "9:25 open"), (3, "9:30 open")):
        print(f"  {lab:<12}| {tstat(tr[f't{b}']):<24}| {tstat(te[f't{b}'])}")
    print("  * the auction row chooses by the final gap = hindsight (the bot can't know it at 9:06)")
    rule = (R.price < 61) & (R.gaprank <= 20)
    print("\n  cheap < Rs61 & gap rank <= 20 (rule chosen on 2023-25):")
    for b, lab in ((0, "9:15 auction*"), (1, "9:20 open"), (2, "9:25 open"), (3, "9:30 open")):
        print(f"  {lab:<12}| {tstat(tr[rule.loc[tr.index]][f't{b}']):<24}| {tstat(te[rule.loc[te.index]][f't{b}'])}")
    print("\n  9:20 entry by the 9:15-9:20 move (known at 9:20), all gap-ups, 2026:")
    for lo, hi in ((-99, -2), (-2, -1), (-1, 0), (0, 1), (1, 2), (2, 99)):
        m = (te.mv1 >= lo) & (te.mv1 < hi)
        m2 = (tr.mv1 >= lo) & (tr.mv1 < hi)
        print(f"    move {lo:>3}..{hi:<3}%  choose {tstat(tr[m2].t1):<24} judge {tstat(te[m].t1)}")
    feats = ["gap", "gap_y", "fade_y", "cpos_y", "streak", "ret5", "rng20", "hi20", "volx_y", "price", "breadth", "gaprank", "mv1"]
    days = np.array(sorted(R.day.unique()))
    R["pred"] = np.nan
    start = int(np.searchsorted(days, "2025-01-01"))
    for k in range(start, len(days), 40):
        trn = R[R.day < days[k]]
        hi = days[k + 40] if k + 40 < len(days) else "9999"
        tst = R[(R.day >= days[k]) & (R.day < hi)]
        mdl = HistGradientBoostingRegressor(max_depth=3, learning_rate=0.05, max_iter=300, min_samples_leaf=200)
        mdl.fit(trn[feats], trn.t1.clip(-6, 4))
        R.loc[tst.index, "pred"] = mdl.predict(tst[feats])
    W = R[R.pred.notna()]
    print("\n  walk-forward model (13 features incl. the 9:15-9:20 move), entry 9:20, retrained every 40 days:")
    for yr, G in W.groupby("yr"):
        out = []
        for k in (1, 2, 3):
            pick = G.sort_values("pred", ascending=False).groupby("day").head(k)
            out.append(f"top {k} {tstat(pick.t1)}")
        big = G.sort_values("gap", ascending=False).groupby("day").head(2)
        print(f"    {yr}: " + " | ".join(out) + f" | biggest gap top 2 {tstat(big.t1)}")
    R.to_csv(f"{RES}/after_open_3y.csv", index=False)
    return R


def part_c(R3):
    import pandas as pd
    M = pd.read_csv(f"{RES}/real906_rows.csv")
    days = sorted(M.day.unique())
    X = R3[R3.day.isin(days)]
    print(f"\nPart C: the {len(days)} money AI days (4 Nov - 18 Dec), a trade's average:")
    m = M[M.mrank.notna()]
    for k in (1, 2, 3):
        ai = m.sort_values("mrank").groupby("day").head(k)
        mod = X[X.pred.notna()].sort_values("pred", ascending=False).groupby("day").head(k)
        rule = X[(X.price < 61) & (X.gaprank <= 20)].sort_values("gaprank").groupby("day").head(k)
        print(f"  top {k}: money AI at the 9:06 auction {tstat(ai.trade)} | 9:20 model {tstat(mod.t1)} | 9:20 cheap & top gap {tstat(rule.t1)}")


def main():
    mirror = sys.argv[1]
    parts = set(sys.argv[2:]) or {"A", "B", "C"}
    hs = (0.25, 0.06)
    if "A" in parts:
        A = part_a(mirror)
        cheap, dear = A[A.open < 61], A[A.open >= 61]
        hs = (float(np.nanmedian(cheap["spread_300"])) / 2, float(np.nanmedian(dear["spread_300"])) / 2)
        print(f"\nmeasured half-spread 300 s after 9:15: under Rs61 {hs[0]:.2f}% (n {len(cheap)}), Rs61+ {hs[1]:.2f}% (n {len(dear)})")
    if "B" in parts or "C" in parts:
        R3 = part_b(mirror, hs)
        if "C" in parts:
            part_c(R3)


if __name__ == "__main__":
    main()
