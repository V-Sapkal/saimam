"""Candle patterns COMBINED with indicators - does any combination tell the direction? (the user, 20 Dec 16:07:
"Combinations of indicators and candle patterns")
Indicators (the usual ones, TA-Lib, on the same candles): RSI 14 (<30, >70, >50), MACD 12/26/9 (above signal, cross up,
cross down), SMA 20 / 50 / 200 (price above; SMA20 > SMA50), Bollinger 20/2 (below lower, above upper), Stochastic 14/3/3
(<20, >80), ADX 14 > 25, volume vs its 20-candle average (2x, half), CCI 20 (<-100, >100), MFI 14 (<20, >80), close near
the 20-candle high / low (within 1%), plus daily: today gapped up / down 1%+; 5-min: price above the day's VWAP / above
the day's open. 25 conditions, all known at the candle's close.
A) every candle pattern (61, its own direction) x every condition: 3,050 combinations;
B) every condition alone and every pair of conditions (325), direction chosen on the choosing years.
Daily candles -> next day 9:15 open to close / close to close; 5-min candles -> next 60 min (in at the next candle's open).
All stocks at Rs20+ and the liquid ones (20-day turnover >= Rs5 crore). Honest rule: a combination must (1) on Oct 2023 -
Dec 2025 beat the average stock with t > 3 AND make more than 0.17% a trade, then (2) in 2026 (never used to choose) make
more than 0.17% a trade with t > 2, still beat the average stock, and pay in 2024 and 2025 too. With no real effect about
2.5% of the stage-1 picks pass stage 2 by luck.
Usage: python3 e_combos.py MIRROR [daily] [intraday] [report]"""
import os
import sys

import numpy as np
import talib

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import panel  # noqa: E402
import e_overnight as EO  # noqa: E402
import e_candles as EC  # noqa: E402

RES = "/home/claude/results"
PATS = EC.PATS
NP = len(PATS)
NY = 4
COST = 0.17
CONDS_D = ["rsi<30", "rsi>70", "rsi>50", "macd>signal", "macd cross up", "macd cross down", "above sma20", "above sma50",
           "above sma200", "sma20>sma50", "below lower BB", "above upper BB", "stoch<20", "stoch>80", "adx>25", "volume 2x",
           "volume half", "cci<-100", "cci>100", "mfi<20", "mfi>80", "near 20 high", "near 20 low", "gapped up 1%", "gapped down 1%"]
CONDS_I = CONDS_D[:23] + ["above day vwap", "above day open"]
NC = len(CONDS_D)
NS = 6                                                    # n, sum, sumsq, hits (raw), sum, sumsq (vs the average stock)


def conds(o, h, l, c, v, x1, x2):
    with np.errstate(all="ignore"):
        rsi = talib.RSI(c, 14)
        macd, sig, _ = talib.MACD(c, 12, 26, 9)
        s20, s50, s200 = talib.SMA(c, 20), talib.SMA(c, 50), talib.SMA(c, 200)
        up, _, lo = talib.BBANDS(c, 20, 2, 2)
        k, _ = talib.STOCH(h, l, c, 14, 3, 0, 3, 0)
        adx = talib.ADX(h, l, c, 14)
        vma = talib.SMA(v, 20)
        cci = talib.CCI(h, l, c, 20)
        mfi = talib.MFI(h, l, c, v, 14)
        hh, ll = talib.MAX(h, 20), talib.MIN(l, 20)
        mu = macd > sig
        pmu = np.r_[False, mu[:-1]]
        X = np.column_stack([rsi < 30, rsi > 70, rsi > 50, mu, mu & ~pmu, ~mu & pmu & np.isfinite(macd), c > s20, c > s50,
                             c > s200, s20 > s50, c < lo, c > up, k < 20, k > 80, adx > 25, v > 2 * vma, v < 0.5 * vma,
                             cci < -100, cci > 100, mfi < 20, mfi > 80, c >= 0.99 * hh, c <= 1.01 * ll, x1, x2])
    return X


def acc_A(A, PS, Q, X, side, r, rm, yr, liq, h):
    """pattern x condition sums. PS = pattern*2+side index per signal, Q = position of the signal"""
    ok = np.isfinite(r[Q]) & np.isfinite(rm[Q])
    PS, Q, side = PS[ok], Q[ok], side[ok]
    if not len(Q):
        return
    rows, cols = np.nonzero(X[Q])
    if not len(rows):
        return
    sg = np.where(side[rows] > 0, 1.0, -1.0)
    x, xm = sg * r[Q[rows]], sg * rm[Q[rows]]
    idx = (PS[rows] * NC + cols) * NY + yr[Q[rows]]
    size = 2 * NP * NC * NY
    vals = (np.ones(len(x)), x, x * x, (x > 0).astype(float), xm, xm * xm)
    lq = liq[Q[rows]]
    for u, m in ((0, None), (1, lq)):
        ii = idx if m is None else idx[m]
        for k, v in enumerate(vals):
            A[..., u, h, k] += np.bincount(ii, weights=v if m is None else v[m], minlength=size).reshape(2 * NP, NC, NY)


def acc_B(B, X, sel, r, rm, yr, liq, h):
    """condition pairs (c1 <= c2, c1 == c2 = alone): sums over the selected positions"""
    q = sel[np.isfinite(r[sel]) & np.isfinite(rm[sel])]
    if not len(q):
        return
    Xq = X[q]
    t = np.nonzero(Xq[:, :, None] & Xq[:, None, :])
    if not len(t[0]):
        return
    rows, c1, c2 = t
    keep = c1 <= c2
    rows, c1, c2 = rows[keep], c1[keep], c2[keep]
    x, xm = r[q[rows]], rm[q[rows]]
    idx = (c1 * NC + c2) * NY + yr[q[rows]]
    size = NC * NC * NY
    vals = (np.ones(len(x)), x, x * x, (x > 0).astype(float), xm, xm * xm)
    lq = liq[q[rows]]
    for u, m in ((0, None), (1, lq)):
        ii = idx if m is None else idx[m]
        for k, v in enumerate(vals):
            B[..., u, h, k] += np.bincount(ii, weights=v if m is None else v[m], minlength=size).reshape(NC, NC, NY)


def daily(P, F, yidx, allu, liq):
    A = np.zeros((2 * NP, NC, NY, 2, 2, NS))
    B = np.zeros((NC, NC, NY, 2, 2, NS))
    o, h, l, c, vol = (F[k].astype(np.float64) for k in ("o", "h", "l", "c", "vol"))
    n, d = c.shape
    with np.errstate(all="ignore"):
        oc = c / o - 1
        cc = c / np.c_[np.full((n, 1), np.nan), c[:, :-1]] - 1
    moc = np.array([np.nanmean(oc[allu[:, j], j]) if allu[:, j].any() else np.nan for j in range(d)])
    mcc = np.array([np.nanmean(cc[allu[:, j], j]) if allu[:, j].any() else np.nan for j in range(d)])
    for s in range(n):
        ok = np.isfinite(o[s]) & np.isfinite(h[s]) & np.isfinite(l[s]) & np.isfinite(c[s]) & (o[s] > 0) & np.isfinite(vol[s])
        js = np.flatnonzero(ok)
        if len(js) < 60:
            continue
        nxt = np.r_[js[1:], -1]
        has = nxt >= 0
        jn = np.where(has, nxt, 0)
        oo, hh, ll, cc_, vv = o[s, js], h[s, js], l[s, js], c[s, js], vol[s, js]
        with np.errstate(all="ignore"):
            gap = oo / np.r_[np.nan, cc_[:-1]] - 1
        X = conds(oo, hh, ll, cc_, vv, gap >= 0.01, gap <= -0.01)
        r1 = np.where(has, oc[s, jn], np.nan) * 100
        r2 = np.where(has, c[s, jn] / c[s, js] - 1, np.nan) * 100
        rm1 = r1 - np.where(has, moc[jn], np.nan) * 100
        rm2 = r2 - np.where(has, mcc[jn], np.nan) * 100
        u_all = has & allu[s, jn]
        yr, lq = yidx[jn], liq[s, jn] & u_all
        PS, Q, SD = [], [], []
        for p, name in enumerate(PATS):
            sig = getattr(talib, name)(oo, hh, ll, cc_)
            q = np.flatnonzero((sig != 0) & u_all)
            if len(q):
                PS.append(p * 2 + (sig[q] > 0))
                Q.append(q)
                SD.append(sig[q])
        sel = np.flatnonzero(u_all)
        for hz, (r, rm) in enumerate(((r1, rm1), (r2, rm2))):
            if PS:
                acc_A(A, np.concatenate(PS), np.concatenate(Q), X, np.concatenate(SD), r, rm, yr, lq, hz)
            acc_B(B, X, sel, r, rm, yr, lq, hz)
    return A, B


def market_60(P, allu, chunk=200):
    n, d, _ = P.O.shape
    s60 = np.zeros((d, 75))
    n60 = np.zeros((d, 75))
    for a in range(0, n, chunk):
        b = min(n, a + chunk)
        O = np.asarray(P.O[a:b], dtype=np.float64)
        C = np.asarray(P.C[a:b], dtype=np.float64)
        with np.errstate(all="ignore"):
            r = np.full(O.shape, np.nan)
            r[:, :, :63] = C[:, :, 12:] / O[:, :, 1:64] - 1
            r = np.where(allu[a:b][:, :, None], r, np.nan)
            s60 += np.nansum(r, axis=0)
            n60 += np.isfinite(r).sum(axis=0)
        del O, C
    with np.errstate(all="ignore"):
        return s60 / n60 * 100


def intraday(P, yidx, allu, liq, chunk=200):
    A = np.zeros((2 * NP, NC, NY, 2, 1, NS))
    B = np.zeros((NC, NC, NY, 2, 1, NS))
    m60 = market_60(P, allu)
    print("  market averages done", flush=True)
    n, d, _ = P.O.shape
    for a in range(0, n, chunk):
        b = min(n, a + chunk)
        O = np.asarray(P.O[a:b], dtype=np.float64)
        H = np.asarray(P.H[a:b], dtype=np.float64)
        L = np.asarray(P.L[a:b], dtype=np.float64)
        C = np.asarray(P.C[a:b], dtype=np.float64)
        V = np.asarray(P.V[a:b], dtype=np.float64)
        for i in range(b - a):
            s = a + i
            if not allu[s].any():
                continue
            o, h, l, c, v = O[i].ravel(), H[i].ravel(), L[i].ravel(), C[i].ravel(), V[i].ravel()
            ok = np.isfinite(o) & np.isfinite(h) & np.isfinite(l) & np.isfinite(c) & (o > 0) & np.isfinite(v)
            pos = np.flatnonzero(ok)
            if len(pos) < 1000:
                continue
            j, k = pos // 75, pos % 75
            okd = ok.reshape(d, 75)
            cs = np.concatenate([np.zeros((d, 1)), np.cumsum(okd, axis=1)], axis=1)
            kc = np.clip(k, 5, 62)
            good = (k >= 5) & (k <= 62) & ((cs[j, kc + 1] - cs[j, kc - 5]) == 6) & allu[s, j]
            if not good.any():
                continue
            oo, hh, ll, cc_, vv = o[pos], h[pos], l[pos], c[pos], v[pos]
            # the day's VWAP so far and the day's first open
            tp = (hh + ll + cc_) / 3
            newday = np.r_[True, j[1:] != j[:-1]]
            grp = np.cumsum(newday) - 1
            cpv = np.cumsum(tp * vv)
            cv = np.cumsum(vv)
            start = np.flatnonzero(newday)
            base_pv = np.r_[0, cpv[start[1:] - 1]] if len(start) > 1 else np.array([0.0])
            base_v = np.r_[0, cv[start[1:] - 1]] if len(start) > 1 else np.array([0.0])
            with np.errstate(all="ignore"):
                vwap = (cpv - base_pv[grp]) / (cv - base_v[grp])
            dopen = oo[start][grp]
            X = conds(oo, hh, ll, cc_, vv, cc_ > vwap, cc_ > dopen)
            with np.errstate(all="ignore"):
                r = (C[i, j, np.minimum(k + 12, 74)] / O[i, j, np.minimum(k + 1, 74)] - 1) * 100
            r = np.where(good, r, np.nan)
            rm = r - m60[j, kc]
            yr, lq = yidx[j], liq[s, j]
            PS, Q, SD = [], [], []
            for p, name in enumerate(PATS):
                sig = getattr(talib, name)(oo, hh, ll, cc_)
                q = np.flatnonzero((sig != 0) & good)
                if len(q):
                    PS.append(p * 2 + (sig[q] > 0))
                    Q.append(q)
                    SD.append(sig[q])
            if PS:
                acc_A(A, np.concatenate(PS), np.concatenate(Q), X, np.concatenate(SD), r, rm, yr, lq, 0)
            sel = np.flatnonzero(good & (k % 4 == 1))                       # every 4th candle for the pairs (enough)
            acc_B(B, X, sel, r, rm, yr, lq, 0)
        del O, H, L, C, V
        print(f"  intraday {b}/{n} stocks", flush=True)
    return A, B


def stats(T):
    """T [..., NY, NS] -> dict of arrays: choose (years 0-2) and 2026 (year 3) means / t, yearly raw means"""
    ch, ju = T[..., :3, :].sum(axis=-2), T[..., 3, :]
    out = {}
    for lab, v in (("ch", ch), ("26", ju)):
        n = v[..., 0]
        with np.errstate(all="ignore"):
            m = v[..., 1] / n
            sd = np.sqrt(np.maximum(v[..., 2] / n - m * m, 1e-12))
            mm = v[..., 4] / n
            sdm = np.sqrt(np.maximum(v[..., 5] / n - mm * mm, 1e-12))
            out[f"n_{lab}"], out[f"m_{lab}"], out[f"t_{lab}"] = n, m, m / (sd / np.sqrt(n))
            out[f"hit_{lab}"] = v[..., 3] / n
            out[f"mm_{lab}"], out[f"tm_{lab}"] = mm, mm / (sdm / np.sqrt(n))
    with np.errstate(all="ignore"):
        for y in range(NY):
            out[f"y{y}"] = T[..., y, 1] / T[..., y, 0]
    return out


def judge(st, labels, title, flip=None):
    """stage 1 / stage 2 selection; flip = direction per entry (+1 / -1) for B"""
    f = np.ones_like(st["m_ch"]) if flip is None else flip
    m_ch, mm_ch, tm_ch = f * st["m_ch"], f * st["mm_ch"], f * st["tm_ch"]
    m26, t26, mm26 = f * st["m_26"], f * st["t_26"], f * st["mm_26"]
    y1, y2 = f * st["y1"], f * st["y2"]
    hit26 = np.where(f > 0, st["hit_26"], 1 - st["hit_26"])
    valid = (st["n_ch"] >= 300) & (st["n_26"] >= 100)
    s1 = valid & (mm_ch > 0) & (tm_ch > 3) & (m_ch > COST)
    s2 = s1 & (m26 > COST) & (t26 > 2) & (mm26 > 0) & (y1 > COST) & (y2 > COST)
    print(f"\n== {title}: {int(valid.sum())} combinations with enough signals; stage 1 (2023-25) {int(s1.sum())}; "
          f"stage 2 (2026 too) {int(s2.sum())}  (luck alone ~{0.025 * s1.sum():.0f})")
    order = np.argsort(-np.where(s1, m26, -np.inf), axis=None)[:6]
    shown = 0
    for flat in order:
        ix = np.unravel_index(flat, m_ch.shape)
        if not s1[ix]:
            break
        tag = "PASS" if s2[ix] else "fail"
        print(f"  {tag} {labels(ix):<52} 2023-25 {m_ch[ix]:+.2f}% (vs avg {mm_ch[ix]:+.2f}, n {int(st['n_ch'][ix])}) | "
              f"2026 {m26[ix]:+.2f}% (t {t26[ix]:+.1f}, vs avg {mm26[ix]:+.2f}, right {100 * hit26[ix]:.0f}%, n {int(st['n_26'][ix])})")
        shown += 1
    if not shown:
        print("  (no combination passed stage 1)")
    return s2


def report(A, B, labs_h, conds_names, title):
    for u, un in ((1, "liquid"), (0, "all")):
        for hz, hn in enumerate(labs_h):
            stA = stats(A[:, :, :, u, hz, :])

            def labA(ix):
                p, c = ix
                return f"{PATS[p // 2][3:]} {'bull' if p % 2 else 'bear'} + {conds_names[c]}"
            judge(stA, labA, f"{title} pattern x indicator, {un} stocks, {hn}")
            stB = stats(B[:, :, :, u, hz, :])
            tri = np.triu(np.ones((NC, NC), bool))
            for k in stB:
                stB[k] = np.where(tri, stB[k], np.nan)
            flip = np.where(stB["mm_ch"] >= 0, 1.0, -1.0)

            def labB(ix):
                a, b = ix
                d = "buy" if flip[ix] > 0 else "short"
                return f"{d}: {conds_names[a]}" + ("" if a == b else f" + {conds_names[b]}")
            judge(stB, labB, f"{title} indicators alone / in pairs, {un} stocks, {hn}", flip=flip)


def main():
    mirror = sys.argv[1]
    parts = set(sys.argv[2:]) or {"daily", "intraday"}
    if "report" in parts:
        for fn, labs, names, title in (("combos_daily", ("next day open->close", "next day close->close"), CONDS_D, "DAILY"),
                                       ("combos_5min", ("next 60 min",), CONDS_I, "5-MIN")):
            if os.path.exists(f"{RES}/{fn}_A.npy"):
                report(np.load(f"{RES}/{fn}_A.npy"), np.load(f"{RES}/{fn}_B.npy"), labs, names, title)
        return
    P = panel.load(mirror)
    F = EO.build(P)
    yidx = np.array([max(0, min(3, int(str(x)[:4]) - 2023)) for x in P.dates])
    allu, liq = EC.universe(F)
    if "daily" in parts:
        A, B = daily(P, F, yidx, allu, liq)
        np.save(f"{RES}/combos_daily_A.npy", A)
        np.save(f"{RES}/combos_daily_B.npy", B)
        report(A, B, ("next day open->close", "next day close->close"), CONDS_D, "DAILY")
    if "intraday" in parts:
        A, B = intraday(P, yidx, allu, liq)
        np.save(f"{RES}/combos_5min_A.npy", A)
        np.save(f"{RES}/combos_5min_B.npy", B)
        report(A, B, ("next 60 min",), CONDS_I, "5-MIN")


if __name__ == "__main__":
    main()
