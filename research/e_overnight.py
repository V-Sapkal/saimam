"""Can today's last hour tell tomorrow's opening jump? (buy near the close, sell in tomorrow's 9:15 auction = BTST)
3-year panel of 5-min candles. Features at the close of day d, outcome = the gap: open(d+1) / close(d) - 1.
Delivery costs: STT 0.1% both sides etc. - about 0.35% at Rs30k (0.25% at Rs1 lakh+). Judged on unseen days
(the last 40% of days), by rank links per day and by the top picks' average gap after costs.
Usage: python3 e_overnight.py MIRROR"""
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import panel


def last_valid(X):
    """last non-NaN value along the bar axis (n, d, 75) -> (n, d)"""
    ok = ~np.isnan(X)
    idx = np.where(ok.any(axis=2), 74 - np.argmax(ok[:, :, ::-1], axis=2), 0)
    out = np.take_along_axis(X, idx[:, :, None], axis=2)[:, :, 0]
    out[~ok.any(axis=2)] = np.nan
    return out


def build(P, chunk=300):
    n, d = len(P.syms), len(P.days)
    F = {k: np.full((n, d), np.nan, np.float32) for k in
         ("o", "c", "h", "l", "c1500", "c1430", "vol", "vol_last", "v0", "o_next", "vwap30", "frozen_hi", "frozen_lo")}
    for a in range(0, n, chunk):
        b = min(n, a + chunk)
        O = np.asarray(P.O[a:b], dtype=np.float32)
        H = np.asarray(P.H[a:b], dtype=np.float32)
        L = np.asarray(P.L[a:b], dtype=np.float32)
        C = np.asarray(P.C[a:b], dtype=np.float32)
        V = np.asarray(P.V[a:b], dtype=np.float32)
        with np.errstate(all="ignore"):
            F["o"][a:b] = O[:, :, 0]
            F["c"][a:b] = last_valid(C)
            F["h"][a:b] = np.nanmax(H, axis=2)
            F["l"][a:b] = np.nanmin(L, axis=2)
            F["c1500"][a:b] = last_valid(np.where(np.arange(75) <= 68, C, np.nan))
            F["c1430"][a:b] = last_valid(np.where(np.arange(75) <= 62, C, np.nan))
            F["vol"][a:b] = np.nansum(V, axis=2)
            F["vol_last"][a:b] = np.nansum(V[:, :, 63:], axis=2)
            F["v0"][a:b] = V[:, :, 0]
            tp = (H[:, :, 69:] + L[:, :, 69:] + C[:, :, 69:]) / 3
            vv = np.where(np.isnan(tp), 0, V[:, :, 69:])
            F["vwap30"][a:b] = np.nansum(np.nan_to_num(tp) * vv, axis=2) / np.where(vv.sum(axis=2) > 0, vv.sum(axis=2), np.nan)
            last2 = (H[:, :, 73:] == L[:, :, 73:]).all(axis=2)
            F["frozen_hi"][a:b] = last2 & (np.abs(F["c"][a:b] - F["h"][a:b]) < 1e-6)
            F["frozen_lo"][a:b] = last2 & (np.abs(F["c"][a:b] - F["l"][a:b]) < 1e-6)
        F["o_next"][a:b, :-1] = O[:, 1:, 0]
        del O, H, L, C, V
        print(f"  {b}/{n} stocks", flush=True)
    return F


def roll_mean(X, w=20):
    """mean of the previous w days (not today), ignoring NaN"""
    Z = np.nan_to_num(X, nan=0.0).astype(np.float64)
    N = (~np.isnan(X)).astype(np.float64)
    cs = np.concatenate([np.zeros((X.shape[0], 1)), np.cumsum(Z, axis=1)], axis=1)   # cs[:, j] = sum of days < j
    cn = np.concatenate([np.zeros((X.shape[0], 1)), np.cumsum(N, axis=1)], axis=1)
    out = np.full(X.shape, np.nan)
    j = np.arange(w, X.shape[1])
    s, k = cs[:, j] - cs[:, j - w], cn[:, j] - cn[:, j - w]
    out[:, w:] = np.where(k > 0, s / np.maximum(k, 1), np.nan)
    return out


def rank_ic_days(f, y, mask, days):
    out = []
    for j in days:
        m = mask[:, j] & ~np.isnan(f[:, j]) & ~np.isnan(y[:, j])
        if m.sum() < 30:
            continue
        a = np.argsort(np.argsort(f[m, j])).astype(float)
        b = np.argsort(np.argsort(y[m, j])).astype(float)
        out.append(np.corrcoef(a, b)[0, 1])
    out = np.array(out)
    return out.mean(), out.mean() / (out.std(ddof=1) / np.sqrt(len(out))), len(out)


def topk(f, y, mask, days, k, hi=True):
    vals, per_day = [], []
    for j in days:
        m = np.flatnonzero(mask[:, j] & ~np.isnan(f[:, j]) & ~np.isnan(y[:, j]))
        if len(m) < 30:
            continue
        o = m[np.argsort(f[m, j])]
        pick = o[-k:] if hi else o[:k]
        vals += list(y[pick, j])
        per_day.append(np.mean(y[pick, j]))
    v, pdy = np.array(vals), np.array(per_day)
    return v.mean(), (pdy.mean() / (pdy.std(ddof=1) / np.sqrt(len(pdy)))) if len(pdy) > 2 else 0, len(v), (v > 0).mean()


def main():
    P = panel.load(sys.argv[1])
    F = build(P)
    o, c, h, l = F["o"], F["c"], F["h"], F["l"]
    with np.errstate(all="ignore"):
        gap_next = (F["o_next"] / c - 1) * 100
        prev_c = np.c_[np.full((c.shape[0], 1), np.nan), c[:, :-1]]
        feats = {
            "day_ret": (c / o - 1) * 100,
            "last30": (c / F["c1500"] - 1) * 100,
            "last60": (c / F["c1430"] - 1) * 100,
            "close_pos": (c - l) / (h - l),
            "vol_x": F["vol"] / roll_mean(F["vol"]),
            "last_hour_share": F["vol_last"] / F["vol"],
            "gap_today": (o / prev_c - 1) * 100,
            "c2c": (c / prev_c - 1) * 100,
        }
        v0avg = roll_mean(F["v0"])
        turn = roll_mean(F["vol"] * c)
    can_buy = ~(F["frozen_hi"] > 0)                                 # no seller when locked at the top band
    money = (c >= 20) & (v0avg >= 19000) & ~np.isnan(gap_next) & (np.abs(gap_next) < 20) & can_buy
    big = (c >= 20) & (turn >= 5e7) & ~np.isnan(gap_next) & (np.abs(gap_next) < 20) & can_buy
    with np.errstate(all="ignore"):
        gap_vw = (F["o_next"] / F["vwap30"] - 1) * 100              # bought at the official close (15:00-15:30 VWAP)
    print(f"closes locked at the day's high (last 10 min no range): {(F['frozen_hi'] > 0).sum():,} stock-days left out")
    nd = len(P.days)
    cut = int(nd * 0.6)
    tr, te = range(25, cut), range(cut, nd - 1)
    print(f"\n{nd} days; train {P.dates[25]}..{P.dates[cut - 1]}, unseen {P.dates[cut]}..{P.dates[nd - 2]}")
    for name, U in (("money AI kind (Rs20+, first-5-min volume 19,000+)", money), ("liquid (Rs5 Cr+ a day)", big)):
        g = gap_next[U]
        print(f"\n== {name}: avg next gap {np.nanmean(g):+.3f}% (median {np.nanmedian(g):+.3f}%), stock-days {U.sum():,}")
        print(f"  {'feature':16s} {'rank link train (t)':>22s} {'unseen (t)':>18s} | top-3 high: train / UNSEEN gap, win | top-3 low: UNSEEN")
        for fn, f in feats.items():
            a, ta, _ = rank_ic_days(f, gap_next, U, tr)
            b, tb, _ = rank_ic_days(f, gap_next, U, te)
            h1 = topk(f, gap_next, U, tr, 3, True)
            h2 = topk(f, gap_next, U, te, 3, True)
            l2 = topk(f, gap_next, U, te, 3, False)
            hv = topk(f, gap_vw, U, te, 3, True)
            lv = topk(f, gap_vw, U, te, 3, False)
            print(f"  {fn:16s} {a:+.3f} ({ta:+5.1f}) {b:+.3f} ({tb:+5.1f}) | {h1[0]:+.2f}% / {h2[0]:+.2f}% (t {h2[1]:+.1f}), "
                  f"{h2[3]:.0%} | {l2[0]:+.2f}% (t {l2[1]:+.1f}), {l2[3]:.0%} || at the official close: high {hv[0]:+.2f}%,"
                  f" low {lv[0]:+.2f}%")
    print("\nBTST pays ~0.35% (Rs30k) / ~0.25% (Rs1 lakh+) in delivery charges: a pick needs a bigger average gap than that.")


if __name__ == "__main__":
    main()
