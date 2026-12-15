"""research/e_cost.py - the earlier labs priced every trade at Rs50,000 with 0.10% slippage a side (~0.35-0.40% a round
trip). On the most liquid large caps the real spread is ~0.01-0.03%, and at Rs1.5 lakh (Rs30k x 5) the Rs20 brokerage
cap makes charges ~0.07%. So the gross edges the strategy lab found (+0.1-0.2% a trade) may survive on large caps.
This re-tests the strategy-lab families on the top 50/100/200 stocks by turnover with that cost model.
  python3 research/e_cost.py /home/claude/mirror [spreads.csv]
Rules: decisions use only candles up to the decision bar; in at the NEXT candle's open; out at the 15:10 close or the
stop (stop first if both in one candle; a gap past the stop fills at the open); per-stock half-spread both sides + 2x
on stops; Angel One charges at SIZE. Train = first 60% of days (choose), test = last 40% (judge, never chosen on)."""
import sys

import numpy as np

import panel as PN

SIZE = 150_000
TOPS = (50, 100, 200)


def liquid(P, top, look=20, rows=None):
    """[n, d] bool: in the top `top` by average turnover over the `look` days BEFORE each day (no look-ahead)"""
    rows = np.arange(len(P.syms)) if rows is None else rows
    tv = np.concatenate([np.nansum(np.asarray(P.C[rows[k:k + 400]], np.float32) * np.asarray(P.V[rows[k:k + 400]], np.float32),
                                   axis=2) for k in range(0, len(rows), 400)])                    # Rs a day, 400 at a time
    tv[tv == 0] = np.nan
    avg = np.full_like(tv, np.nan)
    cs = np.nancumsum(np.nan_to_num(tv), axis=1)
    cnt = np.cumsum(np.isfinite(tv), axis=1)
    for d in range(look, tv.shape[1]):
        n = cnt[:, d - 1] - cnt[:, d - look - 1] if d - look - 1 >= 0 else cnt[:, d - 1]
        s = cs[:, d - 1] - (cs[:, d - look - 1] if d - look - 1 >= 0 else 0)
        avg[:, d] = np.where(n >= look // 2, s / np.maximum(n, 1), np.nan)
    rank = np.argsort(np.argsort(-np.nan_to_num(avg, nan=-1), axis=0), axis=0)
    return (rank < top) & np.isfinite(avg), avg


def exit_px(O, H, L, C, d, s, b0, side, stop, last=70):
    """walk candles b0..last of stock s, day d: entry at O[b0]; returns (exit price, stopped?)"""
    e = O[s, d, b0]
    if not np.isfinite(e):
        return np.nan, False
    sp = e * (1 + stop) if side < 0 else e * (1 - stop)
    for b in range(b0, last + 1):
        o, h, l = O[s, d, b], H[s, d, b], L[s, d, b]
        if not np.isfinite(o):
            continue
        if side < 0 and h >= sp:
            return max(o, sp), True
        if side > 0 and l <= sp:
            return min(o, sp), True
    c = C[s, d, last]
    if not np.isfinite(c):
        cc = C[s, d, :last + 1]
        c = cc[np.isfinite(cc)][-1] if np.isfinite(cc).any() else np.nan
    return c, False


def run(P, name, picks, side, b_in, stop, half_spread, split):
    """picks: list of (day, stock) entered at the open of bar b_in; returns per-trade net Rs (train, test)"""
    O, H, L, C = P._O, P._H, P._L, P._C
    out = {"train": [], "test": []}
    for d, s in picks:
        e = O[s, d, b_in]
        x, stopped = exit_px(O, H, L, C, d, s, b_in, side, stop)
        if not (np.isfinite(e) and np.isfinite(x)):
            continue
        g = side * (x / e - 1)
        hs = half_spread[s]
        cost = PN.charges(SIZE, SIZE) / SIZE + hs * (2 + (1 if stopped else 0))
        out["train" if d < split else "test"].append((d, (g - cost) * SIZE, g))
    return out


def summarize(name, res, P):
    rows = []
    for part in ("train", "test"):
        r = res[part]
        if len(r) < 30:
            rows.append(f"{part} n {len(r):4d}")
            continue
        net = np.array([x[1] for x in r])
        g = np.array([x[2] for x in r])
        days = np.array([x[0] for x in r])
        per_day = {}
        for d, v in zip(days, net):
            per_day[d] = per_day.get(d, 0) + v
        pdv = np.array(list(per_day.values()))
        yrs = (P.dates[days].astype("datetime64[Y]").astype(int) + 1970)
        by = " ".join(f"{y}:{net[yrs == y].mean():+.0f}" for y in np.unique(yrs))
        rows.append(f"{part} n {len(r):4d} gross {g.mean() * 100:+.3f}% net Rs{net.mean():+6.0f}/tr t {PN.tstat(net):+5.2f} "
                    f"Rs{pdv.mean():+6.0f}/day win {(net > 0).mean() * 100:3.0f}% [{by}]")
    print(f"{name:52s} | " + " | ".join(rows), flush=True)


def main():
    mirror = sys.argv[1] if len(sys.argv) > 1 else "/home/claude/mirror"
    P = PN.load(mirror)
    stocks = np.array([k for k, s in enumerate(P.syms) if not any(x in s for x in ("BEES", "NIFTY", "ETF", "LIQUID"))])
    liq_all, tv = liquid(P, max(TOPS), rows=stocks)
    sel = liq_all.any(1)
    keep = stocks[sel]
    P._O, P._H, P._L, P._C = (np.asarray(getattr(P, k)[keep], np.float64) for k in "OHLC")
    liqs = {t: liquid(P, t, rows=stocks)[0][sel] for t in TOPS}
    split = int(len(P.days) * 0.6)
    hs = np.full(len(keep), 0.0003)                   # half-spread default 0.03%; replaced by measured spreads if given
    if len(sys.argv) > 2:
        import csv
        m = {r["sym"]: float(r["half_spread"]) for r in csv.DictReader(open(sys.argv[2]))}
        hs = np.array([m.get(P.syms[k], 0.0005) for k in keep])
    O, C = P._O, P._C
    fin = np.isfinite(C)
    lastb = np.where(fin.any(2), 74 - np.argmax(fin[:, :, ::-1], axis=2), 0)
    dayc = np.where(fin.any(2), np.take_along_axis(C, lastb[:, :, None], 2)[:, :, 0], np.nan)   # each day's last close
    prevc = np.concatenate([np.full((len(keep), 1), np.nan), dayc[:, :-1]], axis=1)
    print(f"{len(keep)} stocks ever in the top {max(TOPS)}; {len(P.days)} days; unseen from {P.dates[split]}; "
          f"size Rs{SIZE:,}; charges {PN.charges(SIZE, SIZE) / SIZE * 100:.3f}% + spread")
    for top in TOPS:
        lq = liqs[top]
        print(f"\n=== top {top} by turnover (the 20 days before) ===")
        gap = O[:, :, 0] / prevc - 1
        for k in (1, 3):
            for thr in (0.01, 0.02, 0.03):
                for stop in (0.02, 0.05):
                    picks = []
                    for d in range(1, len(P.days)):
                        g = np.where(lq[:, d] & (gap[:, d] > thr), gap[:, d], -np.inf)
                        for s in np.argsort(-g)[:k]:
                            if np.isfinite(g[s]):
                                picks.append((d, s))
                    summarize(f"T{top} gap-up fade top{k} gap>{thr:.0%} stop{stop:.0%} 9:15->15:10",
                              run(P, "", picks, -1, 0, stop, hs, split), P)
        for when, b in (("9:45", 5), ("10:15", 11)):
            mv = C[:, :, b] / O[:, :, 0] - 1
            for side, nm in ((-1, "spike fade"), (+1, "crash buy")):
                for thr in (0.02, 0.03):
                    for stop in (0.02, 0.04):
                        picks = []
                        for d in range(len(P.days)):
                            x = side * -mv[:, d]                       # spike fade: biggest gains; crash buy: biggest falls
                            x = np.where(lq[:, d] & (x > thr), x, -np.inf)
                            for s in np.argsort(-x)[:3]:
                                if np.isfinite(x[s]):
                                    picks.append((d, s))
                        summarize(f"T{top} {nm} {when} move>{thr:.0%} top3 stop{stop:.0%} ->15:10",
                                  run(P, "", picks, side, b + 1, stop, hs, split), P)
            for side, nm in ((+1, "momentum"),):
                picks_l, picks_s = [], []
                for d in range(len(P.days)):
                    x = np.where(lq[:, d], mv[:, d], np.nan)
                    if np.isfinite(x).sum() < 20:
                        continue
                    o = np.argsort(np.nan_to_num(x, nan=0))
                    picks_s += [(d, s) for s in o[:3] if np.isfinite(x[s]) and x[s] < -0.01]
                    picks_l += [(d, s) for s in o[::-1][:3] if np.isfinite(x[s]) and x[s] > 0.01]
                summarize(f"T{top} {nm} {when} long top3 (>1%) stop2% ->15:10", run(P, "", picks_l, +1, b + 1, 0.02, hs, split), P)
                summarize(f"T{top} {nm} {when} short bottom3 (<-1%) stop2% ->15:10", run(P, "", picks_s, -1, b + 1, 0.02, hs, split), P)


if __name__ == "__main__":
    main()
