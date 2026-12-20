"""Cut the risk of the evening model (the user, 20 Dec 17:20: "Do whatever it takes go god mode but find way to fix or lower
down the ricks of deepest fall and all").
The evening model (e_ml_daily) ranks every stock after the close by how likely it is to fall tomorrow; the bot would short
the top picks in the 9:15 auction. Here every pick of 2025-2026 (out of sample) is replayed on its 5-min candles, candle by
candle, with any exit (stop / target after an 'arm' move / time), a day stop on the whole account (checked at every 5-min
close, everything closed there), N legs, equal or volatility-scaled sizes, filters, leverage and drawdown-based sizing.
Account Rs30,000; costs per trade = Angel One charges at the leg's size + 0.10% slippage. Choose on 2025, check on 2026.
Usage: python3 e_risk_evening.py MIRROR"""
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import panel  # noqa: E402

RES = "/home/claude/results"
ACC = 30000
NB = 57                                                   # 9:15 .. 14:00 (5-min candles 0..56)


def load_picks(mirror, top=10):
    import pandas as pd
    import e_overnight as EO
    P = panel.load(mirror)
    F = EO.build(P)
    T = pd.read_csv(f"{RES}/ml_daily_preds.csv")
    T = T[np.isfinite(T.pred)]
    c, h, l, o = (F[k].astype(np.float64) for k in ("c", "h", "l", "o"))
    n, d = c.shape
    with np.errstate(all="ignore"):
        rng = h / l - 1
        cs = np.concatenate([np.zeros((n, 1)), np.cumsum(np.nan_to_num(rng), axis=1)], axis=1)
        atr = np.full((n, d), np.nan)
        atr[:, 19:] = (cs[:, 20:] - cs[:, :-20])[:, :d - 19] / 20
        gapn = np.c_[o[:, 1:] / c[:, :-1] - 1, np.full((n, 1), np.nan)]        # tomorrow's open vs today's close
        mgap = np.nanmedian(np.where(np.isfinite(gapn) & (c >= 20), gapn, np.nan), axis=0)
    out = {}
    for un, U in (("liquid", T[T.liq]), ("all", T)):
        S = U.sort_values("pred").groupby("j").head(top).copy()
        S["rank"] = S.groupby("j").cumcount()
        s, j = S.s.values.astype(int), S.j.values.astype(int)
        S["atr"] = atr[s, j]
        S["gapn"] = gapn[s, j] * 100
        S["mgap"] = mgap[j] * 100
        bars = {k: np.asarray(getattr(P, k)[s, j + 1, :NB], dtype=np.float64) for k in "OHLC"}
        S["day"] = j + 1
        S["year"] = [int(str(P.dates[x])[:4]) for x in j + 1]
        out[un] = (S.reset_index(drop=True), bars)
    return out


def paths(B, stop, tgt, arm, end):
    """per-trade short P&L path (% of the trade) at each candle close, and the exit result.
    Stop first when both are inside one candle (conservative)."""
    O, H, L, C = B["O"], B["H"], B["L"], B["C"]
    n = O.shape[0]
    e = O[:, 0]
    res = np.full(n, np.nan)
    ex = np.full(n, end, int)
    done = np.zeros(n, bool)
    armed = np.zeros(n, bool)
    path = np.full((n, NB), np.nan)
    lastc = e.copy()
    for k in range(end + 1):
        h, lo, c = H[:, k], L[:, k], C[:, k]
        ok = np.isfinite(h) & ~done
        st = ok & (h >= e * (1 + stop / 100))
        px = np.maximum(np.where(np.isfinite(O[:, k]), O[:, k], e * (1 + stop / 100)), e * (1 + stop / 100))
        res[st] = -(px[st] / e[st] - 1) * 100
        ex[st] = k
        done |= st
        ok &= ~st
        armed |= ok & (lo <= e * (1 - arm / 100))
        tg = ok & armed & (lo <= e * (1 - tgt / 100) * (1 - 0.0002))
        res[tg] = tgt
        ex[tg] = k
        done |= tg
        lastc = np.where(np.isfinite(c), c, lastc)
        path[:, k] = np.where(done, res, (1 - lastc / e) * 100)
    rest = ~done
    res[rest] = (1 - lastc[rest] / e[rest]) * 100
    path[:, end:] = res[:, None]
    return path, res, ex


def run(S, B, legs=2, stop=5.0, tgt=3.0, arm=1.0, end=56, lev=4.75, daystop=None, sizing="equal", filt=None,
        ddcut=None, years=(2025, 2026)):
    """-> dict per year: per-day rupees, trades, wins ..."""
    ok = np.ones(len(S), bool) if filt is None else np.asarray(filt(S), bool)
    r2 = np.full(len(S), 99)
    r2[ok] = S[ok].groupby("day").cumcount().values             # rank among the picks that pass (next pick replaces a skipped one)
    idx = np.flatnonzero(ok & (r2 < legs))
    Bs = {k: v[idx] for k, v in B.items()}
    path, res, ex = paths(Bs, stop, tgt, arm, end)
    X = S.iloc[idx].copy()
    X["res"] = res
    cap = ACC * lev
    # leg sizes
    if sizing == "equal":
        X["w"] = 1.0
    else:                                                  # volatility-scaled: size ~ 1 / 20-day average range
        X["w"] = 1.0 / X.atr.clip(lower=0.01)
    X["w"] = X.w / X.groupby("day").w.transform("sum") * X.groupby("day").w.transform("size") / legs
    X["rs_leg"] = cap * X.w                                 # a day with fewer picks uses less money
    import panel as PN
    X["cost"] = [float(PN.charges(r, r)) / r * 100 + 0.10 for r in X.rs_leg]
    out = {}
    days = np.sort(X.day.unique())
    pos = {dd: i for i, dd in enumerate(days)}
    di = X.day.map(pos).values
    rs_path = path * (X.rs_leg.values[:, None] / 100)
    day_path = np.zeros((len(days), NB))
    np.add.at(day_path, di, np.nan_to_num(rs_path))
    day_cost = np.bincount(di, weights=X.rs_leg.values * X.cost.values / 100, minlength=len(days))
    if daystop is not None:
        lim = -daystop / 100 * ACC
        hit = day_path <= lim
        first = np.where(hit.any(axis=1), hit.argmax(axis=1), NB - 1)
        day_rs = day_path[np.arange(len(days)), first]
    else:
        day_rs = day_path[:, -1]
    day_rs = day_rs - day_cost
    yr = np.array([X.year.values[di == i][0] for i in range(len(days))])
    if ddcut is not None:                                  # half size while the account is ddcut% under its high
        eq, peak, adj = 0.0, 0.0, np.empty(len(days))
        for i, v in enumerate(day_rs):
            f = 0.5 if (peak - eq) > ddcut / 100 * ACC else 1.0
            adj[i] = v * f
            eq += adj[i]
            peak = max(peak, eq)
        day_rs = adj
    net = X.res.values - X.cost.values
    for y in years:
        m = yr == y
        v = day_rs[m]
        eq = np.cumsum(v)
        dd = float((eq - np.maximum.accumulate(np.r_[0, eq])[1:]).min()) if len(v) else np.nan
        mt = X.year.values == y
        out[y] = dict(per_day=v.mean(), total=v.sum(), worst=v.min(), deepest=dd, green=(v > 0).mean(),
                      trades=int(mt.sum()), win=float((net[mt] > 0).mean()), days=int(m.sum()),
                      right=int((net[mt] > 0).sum()), wrong=int((net[mt] <= 0).sum()), day_series=v,
                      day_index=days[m])
    return out


def show(name, r):
    a, b = r[2025], r[2026]
    print(f"  {name:<44} 2025: Rs{a['per_day']:+6,.0f}/day fall Rs{a['deepest']:+8,.0f} ({100 * a['deepest'] / ACC:+4.0f}%) worst Rs{a['worst']:+7,.0f} | "
          f"2026: Rs{b['per_day']:+6,.0f}/day fall Rs{b['deepest']:+8,.0f} ({100 * b['deepest'] / ACC:+4.0f}%) worst Rs{b['worst']:+7,.0f} win {100 * b['win']:.0f}%")


def main():
    D = load_picks(sys.argv[1])
    for un in ("liquid", "all"):
        S, B = D[un]
        print(f"\n===== {un.upper()} stocks (account Rs30,000; % = of the account) =====")
        show("BASE: 2 legs, stop 5, target 3, 14:00, 4.75x", run(S, B))
        print(" -- leverage")
        for lev in (3.0, 2.0):
            show(f"leverage {lev}x", run(S, B, lev=lev))
        print(" -- stop / target")
        for st, tg in ((4, 3), (3, 3), (2, 2), (3, 2), (5, 2), (5, 4)):
            show(f"stop {st}%, target {tg}%", run(S, B, stop=st, tgt=tg))
        print(" -- day stop (close everything when the day loses X% of the account)")
        for ds in (5, 8, 10, 15):
            show(f"day stop {ds}% (Rs{ds * 300:,})", run(S, B, daystop=ds))
        print(" -- legs and sizing")
        for lg in (3, 4, 6):
            show(f"{lg} legs equal", run(S, B, legs=lg))
            show(f"{lg} legs sized by volatility", run(S, B, legs=lg, sizing="vol"))
        print(" -- filters")
        show("skip if it opens 0.5%+ down (auction proxy)", run(S, B, filt=lambda X: X.gapn > -0.5))
        show("skip broad gap-up mornings (median open > 0.38%)", run(S, B, filt=lambda X: X.mgap <= 0.38))
        q = S.groupby("day").pred.transform("min")
        show("only confident picks (pred <= -0.5)", run(S, B, legs=4, filt=lambda X: X.pred <= -0.5))
        show("skip the most volatile (20-day range > 8%)", run(S, B, legs=3, filt=lambda X: X.atr <= 0.08))
        print(" -- time exit / drawdown sizing")
        for end, lab in ((27, "11:30"), (39, "12:30")):
            show(f"out at {lab}", run(S, B, end=end))
        show("half size while 15% under the high", run(S, B, ddcut=15))


if __name__ == "__main__":
    main()
