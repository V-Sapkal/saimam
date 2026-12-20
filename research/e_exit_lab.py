"""Best way IN and OUT for the evening model (the user, 20 Dec 18:12: "Now do whatever it takes improve order entering and
exiting for max profit use past data to find out best one").
System: the evening model's picks (2025-2026, out of sample), 6 pots, safety rules (skip 20-day range > 8%, sized by
volatility, half size while 15% under the high), Rs40,000 x 4.75. Every trade replayed on 5-min candles 9:15-15:05:
stop first when both levels are inside one candle (cautious); a stop gapped through fills at the candle's open.
Costs: Angel One charges at the trade's size + 0.10% slippage; a partial exit pays one more order.
Searched: stop 2-8% or none, target 1-6% or none, 'arm' move before the target is set 0-1.5%, time exit 10:00-15:00,
trailing stops, break-even stops, stops / targets in units of the stock's 20-day range, half-and-half exits, and the
entry gap rule (skip picks opening below -1% ... +1%; the final open stands in for the 9:06 pre-open price).
Chosen on 2025 only (best rupees a day with a deepest fall no worse than today's), checked on 2026.
Usage: python3 e_exit_lab.py MIRROR"""
import itertools
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import panel  # noqa: E402
import e_risk_evening as R  # noqa: E402

ACC, LEV, LEGS = 40000, 4.75, 6
NBAR = 69                                                   # candles 0..68 = 9:15 .. 15:05


def bar_of(hhmm):
    h, m = divmod(hhmm, 100)
    return ((h * 60 + m) - (9 * 60 + 20)) // 5             # the candle that closes at hh:mm


def prepare(mirror):
    P = panel.load(mirror)
    D = R.load_picks(mirror, top=20)
    out = {}
    for un in ("liquid", "all"):
        S, _ = D[un]
        S = S.copy()
        s, j = S.s.values.astype(int), S.day.values.astype(int)
        B = {k: np.asarray(getattr(P, k)[s, j, :NBAR], dtype=np.float64) for k in "OHLC"}
        out[un] = (S.reset_index(drop=True), B)
    return out


def trade_res(B, atr, stop=5.0, tgt=3.0, arm=1.0, end=56, trail=None, be=None, stop_k=None, tgt_k=None):
    """short from the 9:15 open; returns % result per trade (before costs)"""
    O, H, L, C = B["O"], B["H"], B["L"], B["C"]
    n = O.shape[0]
    e = O[:, 0]
    sp = stop_k * atr * 100 if stop_k is not None else np.full(n, stop if stop is not None else 1000.0)
    tp = tgt_k * atr * 100 if tgt_k is not None else np.full(n, tgt if tgt is not None else 1000.0)
    stop_lvl = e * (1 + sp / 100)
    tgt_lvl = e * (1 - tp / 100)
    arm_lvl = e * (1 - arm / 100)
    lowest = e.copy()
    res = np.full(n, np.nan)
    done = ~np.isfinite(e)
    armed = np.zeros(n, bool)
    lastc = e.copy()
    for k in range(end + 1):
        h, lo, c, o = H[:, k], L[:, k], C[:, k], O[:, k]
        ok = np.isfinite(h) & ~done
        st = ok & (h >= stop_lvl)
        fill = np.maximum(np.where(np.isfinite(o), o, stop_lvl), stop_lvl)
        res[st] = (1 - fill[st] / e[st]) * 100
        done |= st
        ok &= ~st
        armed |= ok & (lo <= arm_lvl)
        tg = ok & armed & (lo <= tgt_lvl * (1 - 0.0002))
        res[tg] = (1 - tgt_lvl[tg] / e[tg]) * 100
        done |= tg
        lastc = np.where(np.isfinite(c), c, lastc)
        lowest = np.where(np.isfinite(lo), np.minimum(lowest, lo), lowest)
        gain = (1 - lowest / e) * 100
        if trail is not None:                               # (start %, gap %): once up `start`, stop = low x (1 + gap)
            t0, gap = trail
            act = ~done & (gain >= t0)
            stop_lvl = np.where(act, np.minimum(stop_lvl, lowest * (1 + gap / 100)), stop_lvl)
        if be is not None:                                  # once up `be` %, stop to the entry price
            act = ~done & (gain >= be)
            stop_lvl = np.where(act, np.minimum(stop_lvl, e), stop_lvl)
    rest = ~done
    res[rest] = (1 - lastc[rest] / e[rest]) * 100
    return res


def system(S, res, extra_orders=0, years=(2025, 2026)):
    """6 pots, sized by volatility, half size while 15% under the high; per-year stats"""
    X = S.assign(res=res)
    X = X[np.isfinite(X.res)]
    w = 1 / X.atr.clip(lower=0.01)
    X = X.assign(w=w / w.groupby(X.day).transform("sum") * X.groupby("day").day.transform("size") / LEGS)
    X["leg"] = ACC * LEV * X.w
    brk_extra = extra_orders * 20 * 1.18
    lv = X.leg.values
    X["cost"] = (panel.charges(lv, lv) + brk_extra) / lv * 100 + 0.10
    X["rs"] = X.leg * (X.res - X.cost) / 100
    day = X.groupby("day").agg(rs=("rs", "sum"), year=("year", "first"))
    eq = peak = 0.0
    adj = []
    for v in day.rs.values:
        f = 0.5 if peak - eq > 0.15 * ACC else 1.0
        adj.append(v * f)
        eq += v * f
        peak = max(peak, eq)
    day["adj"] = adj
    net = X.res - X.cost
    out = {}
    for y in years:
        d = day[day.year == y].adj.values
        e_ = np.cumsum(d)
        dd = float((e_ - np.maximum.accumulate(np.r_[0, e_])[1:]).min()) if len(d) else np.nan
        m = X.year == y
        out[y] = dict(per_day=d.mean(), dd=dd, worst=d.min(), win=float((net[m] > 0).mean()), n=int(m.sum()),
                      per_trade=float(net[m].mean()))
    return out


def fmt(r):
    a, b = r[2025], r[2026]
    return (f"2025 Rs{a['per_day']:+6,.0f}/day ({a['per_trade']:+.2f}% a trade, win {100 * a['win']:.0f}%, fall {100 * a['dd'] / ACC:+.0f}%) | "
            f"2026 Rs{b['per_day']:+6,.0f}/day ({b['per_trade']:+.2f}%, win {100 * b['win']:.0f}%, fall {100 * b['dd'] / ACC:+.0f}%)")


def main():
    D = prepare(sys.argv[1])
    for un in ("liquid", "all"):
        S0, B0 = D[un]
        print(f"\n================ {un.upper()} stocks (Rs40,000 x 4.75, 6 pots, safety rules) ================")
        # entry gap rule
        print(" ENTRY: which opening gaps to short (pre-open price at 9:06 in real life):")
        best_gap = None
        for g in (-99, -1.0, -0.5, 0.0, 0.5, 1.0):
            keep = (S0.atr <= 0.08) & (S0.gapn > g)
            S = S0[keep].copy()
            S["r2"] = S.groupby("day").cumcount()
            sel = (S.r2 < LEGS).values
            S = S[sel]
            idx = S.index.values
            B = {k: v[idx] for k, v in B0.items()}
            r = system(S, trade_res(B, S.atr.values))
            lab = "no gap rule" if g == -99 else f"skip if it opens below {g:+.1f}%"
            print(f"   {lab:<28} {fmt(r)}")
            if best_gap is None or r[2025]["per_day"] > best_gap[0]:
                best_gap = (r[2025]["per_day"], g)
        g = best_gap[1]
        print(f"   -> chosen on 2025: {'no gap rule' if g == -99 else f'skip if it opens below {g:+.1f}%'}")
        keep = (S0.atr <= 0.08) & (S0.gapn > g)
        S = S0[keep].copy()
        S["r2"] = S.groupby("day").cumcount()
        S = S[S.r2 < LEGS]
        idx = S.index.values
        B = {k: v[idx] for k, v in B0.items()}
        atr = S.atr.values
        base = system(S, trade_res(B, atr))
        print(f"\n TODAY'S EXIT (stop 5%, target 3% after +1%, out 14:00): {fmt(base)}")
        base_dd = base[2025]["dd"]
        cands = []
        ends = {"10:00": bar_of(1000), "10:30": bar_of(1030), "11:30": bar_of(1130), "12:30": bar_of(1230),
                "14:00": bar_of(1400), "15:00": bar_of(1500)}
        for stop, tgt, arm, (en, eb) in itertools.product((2, 3, 4, 5, 6, 8, None), (1, 1.5, 2, 3, 4, 5, 6, None),
                                                         (0, 0.5, 1, 1.5), ends.items()):
            if tgt is None and arm > 0:
                continue
            r = system(S, trade_res(B, atr, stop=stop, tgt=tgt, arm=arm, end=eb))
            cands.append((f"stop {stop if stop else 'none'}, target {tgt if tgt else 'none'} after +{arm}%, out {en}", r))
        for t0, gap in itertools.product((1, 1.5, 2, 3), (0.5, 1, 1.5, 2, 3)):
            for stop in (3, 5):
                r = system(S, trade_res(B, atr, stop=stop, tgt=None, arm=0, end=ends["14:00"], trail=(t0, gap)))
                cands.append((f"stop {stop}, trailing: once +{t0}% keep {gap}% above the low, out 14:00", r))
                r = system(S, trade_res(B, atr, stop=stop, tgt=None, arm=0, end=ends["15:00"], trail=(t0, gap)))
                cands.append((f"stop {stop}, trailing: once +{t0}% keep {gap}% above the low, out 15:00", r))
        for b_, (stop, tgt) in itertools.product((0.5, 1, 1.5, 2), ((5, 3), (5, 4), (4, 3), (5, None))):
            r = system(S, trade_res(B, atr, stop=stop, tgt=tgt, arm=1 if tgt else 0, end=ends["14:00"], be=b_))
            cands.append((f"stop {stop}, target {tgt}, break-even after +{b_}%, out 14:00", r))
        for sk, tk in itertools.product((0.5, 0.75, 1.0, 1.5), (0.3, 0.5, 0.75, 1.0, None)):
            r = system(S, trade_res(B, atr, stop_k=sk, tgt_k=tk, tgt=None if tk is None else 3, arm=1 if tk else 0, end=ends["14:00"]))
            cands.append((f"stop {sk}x range, target {tk if tk else 'none'}x range, out 14:00", r))
        for (t1, t2), stop in itertools.product(((1, 3), (1.5, 3), (1.5, 4), (2, 4), (2, 5), (1, None)), (4, 5)):
            r1 = trade_res(B, atr, stop=stop, tgt=t1, arm=0.5, end=ends["14:00"])
            r2 = trade_res(B, atr, stop=stop, tgt=t2, arm=1 if t2 else 0, end=ends["14:00"])
            r = system(S, 0.5 * r1 + 0.5 * r2, extra_orders=1)
            cands.append((f"half out at {t1}%, half at {t2 if t2 else '14:00'}, stop {stop}", r))
        ok = [c for c in cands if c[1][2025]["dd"] >= base_dd * 1.0]
        ok.sort(key=lambda c: -c[1][2025]["per_day"])
        print(f"\n EXITS: {len(cands)} tested; best on 2025 with a deepest fall no worse than today's:")
        for name, r in ok[:8]:
            print(f"   {name:<62} {fmt(r)}")
        allbest = sorted(cands, key=lambda c: -c[1][2025]["per_day"])[:3]
        print("  best on 2025 regardless of risk:")
        for name, r in allbest:
            print(f"   {name:<62} {fmt(r)}")
        rank26 = sorted(cands, key=lambda c: -c[1][2026]["per_day"])
        pos = {nm: i for i, (nm, _) in enumerate(rank26)}
        if ok:
            print(f"  the 2025 pick ranks #{pos[ok[0][0]] + 1} of {len(cands)} in 2026; today's exit ranks "
                  f"#{1 + sum(1 for _, r in cands if r[2026]['per_day'] > base[2026]['per_day'])}")


if __name__ == "__main__":
    main()
