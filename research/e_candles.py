"""Do the classic candlestick patterns tell the direction? (the user, 20 Dec 15:57: "Use candle charts figure out directions
compare every chart avilable on internet compare to all stocks find any one make scene or not")
All 61 standard candlestick patterns (TA-Lib's set: doji, hammer, engulfing, harami, morning / evening star, three white
soldiers / black crows, shooting star, hanging man, piercing, dark cloud, marubozu, kicking, abandoned baby, ...), on
3 years of NSE candles (Oct 2023 - Dec 2026), every stock at Rs20+ ('all') and the liquid ones (20-day turnover >= Rs5 crore):
 A) daily candles (made from the 5-min candles): a pattern at a day's close -> the next day 9:15 open to the close (an
    intraday trade, 'oc') and close to close ('cc');
 B) 5-min candles: a pattern at a candle's close (its candles all from the same day) -> in at the next candle's open,
    out 30 / 60 min later.
Each pattern's own direction (bullish = buy, bearish = short). 'vs market' = the result minus the average stock over the
same time (so a rising market does not make every bullish pattern look good). Chosen on Oct 2023 - Dec 2025, judged on
2026. Costs: a trade needs more than ~0.17% (Angel One ~0.07% at Rs1.5 lakh + spread / slippage).
Usage: python3 e_candles.py MIRROR [daily] [intraday]"""
import os
import sys

import numpy as np
import talib

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import panel  # noqa: E402
import e_overnight as EO  # noqa: E402

RES = "/home/claude/results"
PATS = talib.get_function_groups()["Pattern Recognition"]
NP = len(PATS)
YEARS = (2023, 2024, 2025, 2026)
# stats: [pattern, side (0 bear, 1 bull), year, universe (0 all, 1 liquid), horizon, stat]
# stat: n, sum, sumsq, hits, sum_vs_mkt, sumsq_vs_mkt, hits_vs_mkt
NST = 7


def add(S, p, side, yr, liq, h, r, rm):
    """accumulate signed returns (in %) of one pattern's signals"""
    ok = np.isfinite(r) & np.isfinite(rm)
    if not ok.any():
        return
    side, yr, liq, r, rm = side[ok], yr[ok], liq[ok], r[ok], rm[ok]
    sg = np.where(side > 0, 1.0, -1.0)
    x, xm = sg * r, sg * rm
    ii = (side > 0).astype(np.int64) * len(YEARS) + yr
    vals = (np.ones(len(x)), x, x * x, (x > 0).astype(float), xm, xm * xm, (xm > 0).astype(float))
    for u, mask in ((0, None), (1, liq)):
        jj = ii if mask is None else ii[mask]
        if not len(jj):
            continue
        for k, v in enumerate(vals):
            w = v if mask is None else v[mask]
            S[p, :, :, u, h, k] += np.bincount(jj, weights=w, minlength=2 * len(YEARS)).reshape(2, len(YEARS))


def universe(F):
    c, vol = F["c"], F["vol"]
    n, d = c.shape
    turn = np.nan_to_num(c * vol)
    cs = np.concatenate([np.zeros((n, 1)), np.cumsum(turn, axis=1)], axis=1)
    avg20 = np.full((n, d), np.nan)
    avg20[:, 20:] = (cs[:, 20:d] - cs[:, 0:d - 20]) / 20          # days j-20 .. j-1
    prevc = np.c_[np.full((n, 1), np.nan), c[:, :-1]]
    allu = (prevc >= 20) & (vol > 0)
    liq = allu & (avg20 >= 5e7)
    return allu, liq


def daily(P, F, yidx, allu, liq):
    S = np.zeros((NP, 2, len(YEARS), 2, 2, NST))
    o, h, l, c = (F[k].astype(np.float64) for k in ("o", "h", "l", "c"))
    n, d = c.shape
    with np.errstate(all="ignore"):
        oc = c / o - 1
        cc = c / np.c_[np.full((n, 1), np.nan), c[:, :-1]] - 1
    moc = np.array([np.nanmean(oc[allu[:, j], j]) if allu[:, j].any() else np.nan for j in range(d)])
    mcc = np.array([np.nanmean(cc[allu[:, j], j]) if allu[:, j].any() else np.nan for j in range(d)])
    for s in range(n):
        ok = np.isfinite(o[s]) & np.isfinite(h[s]) & np.isfinite(l[s]) & np.isfinite(c[s]) & (o[s] > 0)
        js = np.flatnonzero(ok)
        if len(js) < 30:
            continue
        nxt = np.r_[js[1:], -1]
        has = nxt >= 0
        jn = np.where(has, nxt, 0)
        r_oc = np.where(has, oc[s, jn], np.nan) * 100
        r_cc = np.where(has, c[s, jn] / c[s, js] - 1, np.nan) * 100
        m_oc = np.where(has, moc[jn], np.nan) * 100
        m_cc = np.where(has, mcc[jn], np.nan) * 100
        u_all = has & allu[s, jn]
        args = (o[s, js], h[s, js], l[s, js], c[s, js])
        for p, name in enumerate(PATS):
            sig = getattr(talib, name)(*args)
            k = np.flatnonzero((sig != 0) & u_all)
            if not len(k):
                continue
            yr, lq = yidx[jn[k]], liq[s, jn[k]]
            add(S, p, sig[k], yr, lq, 0, r_oc[k], r_oc[k] - m_oc[k])
            add(S, p, sig[k], yr, lq, 1, r_cc[k], r_cc[k] - m_cc[k])
    return S


def intraday(P, yidx, allu, liq, chunk=200):
    S = np.zeros((NP, 2, len(YEARS), 2, 2, NST))
    n, d, _ = P.O.shape
    # pass 1: the average stock's 30 / 60 min move from each candle (in at k+1 open, out at k+6 / k+12 close)
    s30 = np.zeros((d, 75))
    n30 = np.zeros((d, 75))
    s60 = np.zeros((d, 75))
    n60 = np.zeros((d, 75))
    for a in range(0, n, chunk):
        b = min(n, a + chunk)
        O = np.asarray(P.O[a:b], dtype=np.float64)
        C = np.asarray(P.C[a:b], dtype=np.float64)
        U = allu[a:b][:, :, None]
        with np.errstate(all="ignore"):
            for (k_out, ss, nn) in ((6, s30, n30), (12, s60, n60)):
                r = np.full(O.shape, np.nan)
                r[:, :, :75 - k_out] = C[:, :, k_out:] / O[:, :, 1:76 - k_out] - 1
                r = np.where(U, r, np.nan)
                ss += np.nansum(r, axis=0)
                nn += np.isfinite(r).sum(axis=0)
        del O, C
    with np.errstate(all="ignore"):
        m30, m60 = s30 / n30 * 100, s60 / n60 * 100
    print("  intraday pass 1 done (market averages)", flush=True)
    kk = np.arange(75)
    for a in range(0, n, chunk):
        b = min(n, a + chunk)
        O = np.asarray(P.O[a:b], dtype=np.float64)
        H = np.asarray(P.H[a:b], dtype=np.float64)
        L = np.asarray(P.L[a:b], dtype=np.float64)
        C = np.asarray(P.C[a:b], dtype=np.float64)
        for i in range(b - a):
            s = a + i
            if not allu[s].any():
                continue
            o, h, l, c = O[i].ravel(), H[i].ravel(), L[i].ravel(), C[i].ravel()
            ok = np.isfinite(o) & np.isfinite(h) & np.isfinite(l) & np.isfinite(c) & (o > 0)
            pos = np.flatnonzero(ok)
            if len(pos) < 500:
                continue
            j, k = pos // 75, pos % 75
            okd = ok.reshape(d, 75)
            cs = np.concatenate([np.zeros((d, 1)), np.cumsum(okd, axis=1)], axis=1)
            good = (k >= 5) & (k <= 62)
            kc = np.clip(k, 5, 62)
            good &= (cs[j, kc + 1] - cs[j, kc - 5]) == 6                 # candles k-5 .. k all there, same day
            good &= allu[s, j]
            with np.errstate(all="ignore"):
                r30 = (C[i, j, np.minimum(k + 6, 74)] / O[i, j, np.minimum(k + 1, 74)] - 1) * 100
                r60 = (C[i, j, np.minimum(k + 12, 74)] / O[i, j, np.minimum(k + 1, 74)] - 1) * 100
            if not good.any():
                continue
            args = (o[pos], h[pos], l[pos], c[pos])
            yr_all, lq_all = yidx[j], liq[s, j]
            mm30, mm60 = m30[j, kc], m60[j, kc]
            for p, name in enumerate(PATS):
                sig = getattr(talib, name)(*args)
                q = np.flatnonzero((sig != 0) & good)
                if not len(q):
                    continue
                add(S, p, sig[q], yr_all[q], lq_all[q], 0, r30[q], r30[q] - mm30[q])
                add(S, p, sig[q], yr_all[q], lq_all[q], 1, r60[q], r60[q] - mm60[q])
        del O, H, L, C
        print(f"  intraday {b}/{n} stocks", flush=True)
    return S


def table(S, h, u, out):
    import pandas as pd
    rows = []
    for p, name in enumerate(PATS):
        for side in (0, 1):
            T = S[p, side, :, u, h]
            ch, ju = T[:3].sum(axis=0), T[3]
            def stat(v, off):
                n = v[0]
                if n < 30:
                    return np.nan, np.nan, np.nan, n
                m = v[1 + off] / n
                sd = np.sqrt(max(v[2 + off] / n - m * m, 1e-12))
                return m, m / (sd / np.sqrt(n)), v[3 + off] / n, n
            mc, tc, hc, nc = stat(ch, 0)
            mcm, tcm, hcm, _ = stat(ch, 3)
            mj, tj, hj, nj = stat(ju, 0)
            mjm, tjm, hjm, _ = stat(ju, 3)
            yrs = [T[y][1] / T[y][0] if T[y][0] >= 30 else np.nan for y in range(4)]
            rows.append(dict(pattern=name[3:], side="bull" if side else "bear", n_choose=int(nc), choose=mc, t_choose=tc,
                             choose_vs_mkt=mcm, t_choose_vs_mkt=tcm, hit_choose=hc, n_2026=int(nj), y2026=mj, t_2026=tj,
                             y2026_vs_mkt=mjm, t_2026_vs_mkt=tjm, hit_2026=hj, y2023=yrs[0], y2024=yrs[1], y2025=yrs[2]))
    D = pd.DataFrame(rows)
    D.to_csv(out, index=False)
    return D


def show(D, title, cost=0.17):
    D = D[D.n_choose >= 300].copy()
    print(f"\n== {title}: {len(D)} pattern-sides with 300+ signals ==")
    print("  pattern-side          | choose: % a trade vs mkt (t) hit | 2026: % a trade vs mkt (t) hit | 2023 / 2024 / 2025")
    for _, r in D.sort_values("t_choose_vs_mkt", ascending=False).head(8).iterrows():
        print(f"  {r.pattern[:16]:<16} {r.side} | {r.choose:+.2f} {r.choose_vs_mkt:+.2f} ({r.t_choose_vs_mkt:+.1f}) {100 * r.hit_choose:.0f}% | "
              f"{r.y2026:+.2f} {r.y2026_vs_mkt:+.2f} ({r.t_2026_vs_mkt:+.1f}) {100 * r.hit_2026:.0f}% n {r.n_2026} | "
              f"{r.y2023:+.2f} / {r.y2024:+.2f} / {r.y2025:+.2f}")
    keep = D[(D.t_choose_vs_mkt > 2) & (D.t_2026_vs_mkt > 2)]
    pay = D[(D.y2026 > cost) & (D.t_2026 > 2) & (D[["y2023", "y2024", "y2025"]] > cost).all(axis=1) & (D.choose > cost)]
    print(f"  beat the market in both periods (t > 2 each): {len(keep)} of {len(D)}: " +
          ", ".join(f"{a} {b}" for a, b in zip(keep.pattern, keep.side)))
    print(f"  pay more than {cost}% a trade in every year incl. 2026 (t > 2): {len(pay)}: " +
          ", ".join(f"{a} {b} ({c:+.2f}%)" for a, b, c in zip(pay.pattern, pay.side, pay.y2026)))
    hit = D.hit_2026
    print(f"  direction right in 2026 (share of signals that moved the pattern's way): median {100 * hit.median():.1f}%, "
          f"best {100 * hit.max():.1f}%, worst {100 * hit.min():.1f}%")


def main():
    mirror = sys.argv[1]
    if "report" in sys.argv[2:]:                   # just print again from the saved sums
        for fn, lab, hs in (("candles_daily_stats.npy", "DAILY", ("next day open->close", "next day close->close")),
                            ("candles_5min_stats.npy", "5-MIN", ("next 30 min", "next 60 min"))):
            if os.path.exists(f"{RES}/{fn}"):
                S = np.load(f"{RES}/{fn}")
                for u, un in ((1, "liquid"), (0, "all")):
                    for h, hn in enumerate(hs):
                        show(table(S, h, u, f"{RES}/{fn[:-10]}_{un}_{h}.csv"), f"{lab} candles, {un} stocks, {hn}")
        return
    P = panel.load(mirror)
    F = EO.build(P)
    yidx = np.array([max(0, min(3, int(str(x)[:4]) - 2023)) for x in P.dates])
    allu, liq = universe(F)
    print(f"{len(P.syms)} stocks x {len(P.dates)} days; stock-days in the universe: all {allu.sum():,}, liquid {liq.sum():,}", flush=True)
    parts = set(sys.argv[2:]) or {"daily", "intraday"}
    if "daily" in parts:
        Sd = daily(P, F, yidx, allu, liq)
        np.save(f"{RES}/candles_daily_stats.npy", Sd)
        for u, un in ((1, "liquid"), (0, "all")):
            for h, hn in ((0, "next day open->close"), (1, "next day close->close")):
                D = table(Sd, h, u, f"{RES}/candles_daily_{un}_{h}.csv")
                show(D, f"DAILY candles, {un} stocks, {hn}")
    if "intraday" not in parts:
        return
    Si = intraday(P, yidx, allu, liq)
    np.save(f"{RES}/candles_5min_stats.npy", Si)
    for u, un in ((1, "liquid"), (0, "all")):
        for h, hn in ((0, "next 30 min"), (1, "next 60 min")):
            D = table(Si, h, u, f"{RES}/candles_5min_{un}_{h}.csv")
            show(D, f"5-MIN candles, {un} stocks, {hn}")


if __name__ == "__main__":
    main()
