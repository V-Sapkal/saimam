"""TRAINED ways in and out for the evening model (the user, 20 Dec 18:19: "Do whatever it takes to improve the entering and
exiting for max profit and use past data to train").
Trades: the evening model's walk-forward picks 2024-2026 (results/ml_daily_3y.pkl), top 20 a day, safety filter (20-day
range <= 8%, opening gap > -0.5%; the final open stands in for the 9:06 price). Short at the 9:15 open, 5-min candles to 14:00.
System: 6 pots sized by 1 / 20-day range, Rs40,000 x 4.75, half size while 15% under the high, costs = Angel One charges at
the trade's size + 0.10%. Trained on 2024-2025 trades, tested on 2026 (second fold: trained on 2024, tested on 2025).
  M1  exit chooser: one model per exit (stop / target pairs) predicts each trade's result from what is known at 9:15;
      the trade gets the exit with the best prediction.
  M2  candle-by-candle hold / exit: at every 5-min close a model predicts what holding to 14:00 (5% stop kept) would
      still make, from the trade so far (profit now, best / worst so far, last 15 / 30 min, the market since the open and
      in the last 30 min, the stock against the market, time) + the evening signals; exit when it predicts < threshold.
  M3  entry: a model predicts each pick's result with the best fixed exit; the day's 6 trades are the 6 best predictions
      (or picks predicted to lose are skipped).
Usage: python3 e_exit_ml.py MIRROR"""
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import panel  # noqa: E402

RES = "/home/claude/results"
ACC, LEV, LEGS, NB = 40000, 4.75, 6, 57
EXITS = [(5, 3, 1), (5, 4, 0), (5, 5, 0), (5, 6, 0), (5, 8, 0), (5, None, 0), (3, 6, 0), (4, 5, 0)]
STATIC = ["pred", "rank", "atr20", "lprice", "gap", "oc", "cc", "rng", "body", "cpos", "last_hr", "vol_last", "r5", "r20",
          "hi20", "lo20", "volx", "lturn", "streak", "rsi", "bb", "mfi", "macdh", "adx", "cci", "m_oc", "m_gap", "breadth",
          "dow", "gapn", "mgapn"]


def trade_res(O, H, L, C, stop=5.0, tgt=3.0, arm=1.0, end=NB - 1):
    n = O.shape[0]
    e = O[:, 0]
    stop_lvl = e * (1 + (stop if stop else 1000) / 100)
    tgt_lvl = e * (1 - (tgt if tgt else 1000) / 100)
    arm_lvl = e * (1 - arm / 100)
    res = np.full(n, np.nan)
    exb = np.full(n, end)
    done = ~np.isfinite(e)
    armed = np.zeros(n, bool)
    lastc = e.copy()
    for k in range(end + 1):
        h, lo, c, o = H[:, k], L[:, k], C[:, k], O[:, k]
        ok = np.isfinite(h) & ~done
        st = ok & (h >= stop_lvl)
        fill = np.maximum(np.where(np.isfinite(o), o, stop_lvl), stop_lvl)
        res[st] = (1 - fill[st] / e[st]) * 100
        exb[st] = k
        done |= st
        ok &= ~st
        armed |= ok & (lo <= arm_lvl)
        tg = ok & armed & (lo <= tgt_lvl * (1 - 0.0002))
        res[tg] = (1 - tgt_lvl[tg] / e[tg]) * 100
        exb[tg] = k
        done |= tg
        lastc = np.where(np.isfinite(c), c, lastc)
    rest = ~done
    res[rest] = (1 - lastc[rest] / e[rest]) * 100
    return res, exb


def build(mirror):
    import pandas as pd
    import e_overnight as EO
    import e_candles as EC
    P = panel.load(mirror)
    F = EO.build(P)
    allu, liq = EC.universe(F)
    o, c = F["o"].astype(np.float64), F["c"].astype(np.float64)
    T = pd.read_pickle(f"{RES}/ml_daily_3y.pkl")
    n, d = c.shape
    # the market (average liquid stock) since the open, candle by candle, every trade day
    days = np.sort(T.j.unique() + 1)
    days = days[days < d]
    mkt = np.full((d, NB), np.nan)
    for dd in days:
        idx = np.flatnonzero(liq[:, dd])
        if len(idx) < 50:
            continue
        Cc = np.asarray(P.C[idx, dd, :NB], dtype=np.float64)
        O0 = np.asarray(P.O[idx, dd, 0], dtype=np.float64)
        with np.errstate(all="ignore"):
            mkt[dd] = np.nanmean(Cc / O0[:, None] - 1, axis=0) * 100
    out = {}
    for un in ("liquid", "all"):
        U = T[T.liq] if un == "liquid" else T
        S = U.sort_values("pred").groupby("j").head(20).copy()
        S["rank"] = S.groupby("j").cumcount()
        S["day"] = S.j + 1
        s, dd = S.s.values.astype(int), S.day.values.astype(int)
        with np.errstate(all="ignore"):
            S["gapn"] = (o[s, dd] / c[s, dd - 1] - 1) * 100
            gp = o / np.c_[np.full((n, 1), np.nan), c[:, :-1]] - 1
            mg = np.nanmedian(np.where(allu, gp, np.nan), axis=0) * 100
        S["mgapn"] = mg[dd]
        S = S[(S.atr20 <= 0.08) & (S.gapn > -0.5)].copy()
        S["r2"] = S.groupby("day").cumcount()
        s, dd = S.s.values.astype(int), S.day.values.astype(int)
        B = {k: np.asarray(getattr(P, k)[s, dd, :NB], dtype=np.float64) for k in "OHLC"}
        ok = np.isfinite(B["O"][:, 0]) & (B["O"][:, 0] > 0)
        S = S[ok].reset_index(drop=True)
        B = {k: v[ok] for k, v in B.items()}
        S["year"] = S.year.astype(int)
        out[un] = (S, B, mkt)
    return out


def system(S, gross, sel=None):
    """6 pots (the first 6 selected a day), sized by 1 / 20-day range, half size 15% under the high"""
    import pandas as pd
    X = S.assign(res=gross)
    if sel is not None:
        X = X[sel]
    X = X[np.isfinite(X.res)]
    X = X.assign(o2=X.groupby("day").cumcount())
    X = X[X.o2 < LEGS]
    w = 1 / X.atr20.clip(lower=0.01)
    X = X.assign(w=w / w.groupby(X.day).transform("sum") * X.groupby("day").day.transform("size") / LEGS)
    lv = (ACC * LEV * X.w).values
    X["cost"] = panel.charges(lv, lv) / lv * 100 + 0.10
    X["rs"] = lv * (X.res - X.cost) / 100
    day = X.groupby("day").agg(rs=("rs", "sum"), year=("year", "first"))
    eq = peak = 0.0
    adj = []
    for v in day.rs.values:
        f = 0.5 if peak - eq > 0.15 * ACC else 1.0
        adj.append(v * f)
        eq += v * f
        peak = max(peak, eq)
    day["adj"] = adj
    out = {}
    net = X.res - X.cost
    for y in (2024, 2025, 2026):
        dv = day[day.year == y].adj.values
        if not len(dv):
            continue
        e_ = np.cumsum(dv)
        dd = float((e_ - np.maximum.accumulate(np.r_[0, e_])[1:]).min())
        m = X.year == y
        out[y] = dict(per_day=dv.mean(), dd=dd, win=float((net[m] > 0).mean()), per_trade=float(net[m].mean()), n=int(m.sum()))
    return out


def fmt(r, ys=(2025, 2026)):
    return " | ".join(f"{y} Rs{r[y]['per_day']:+6,.0f}/day ({r[y]['per_trade']:+.2f}% a trade, win {100 * r[y]['win']:.0f}%, "
                      f"fall {100 * r[y]['dd'] / ACC:+.0f}%)" for y in ys if y in r)


def lgbm(X, y, rounds=300, obj="regression"):
    import lightgbm as lgb
    p = dict(objective=obj, learning_rate=0.03, num_leaves=31, min_child_samples=200, feature_fraction=0.8,
             bagging_fraction=0.8, bagging_freq=1, lambda_l2=10.0, verbose=-1, num_threads=2)
    return lgb.train(p, lgb.Dataset(X, y), num_boost_round=rounds)


def dyn_rows(S, B, mkt, idx):
    """candle-by-candle rows for trades idx: features at each 5-min close + what holding to 14:00 (5% stop) still makes"""
    O, H, L, C = (B[k][idx] for k in "OHLC")
    e = O[:, 0]
    r_stop, exb = trade_res(O, H, L, C, stop=5, tgt=None, arm=0)        # hold with the stop only
    final_px = e * (1 - r_stop / 100)
    rows = []
    days = S.day.values[idx].astype(int)
    with np.errstate(all="ignore"):
        lo_run = np.fmin.accumulate(np.where(np.isfinite(L), L, np.inf), axis=1)
        hi_run = np.fmax.accumulate(np.where(np.isfinite(H), H, -np.inf), axis=1)
        Cf = C.copy()
        for k in range(1, NB):
            Cf[:, k] = np.where(np.isfinite(Cf[:, k]), Cf[:, k], Cf[:, k - 1])
        for k in range(0, NB - 1):
            alive = exb > k
            pnl = (1 - Cf[:, k] / e) * 100
            rem = (Cf[:, k] - final_px) / e * 100
            m_k = mkt[days, k]
            m_30 = mkt[days, k] - mkt[days, max(k - 6, 0)] if k >= 6 else mkt[days, k]
            f = np.column_stack([np.full(len(e), k), pnl, (1 - lo_run[:, k] / e) * 100, (1 - hi_run[:, k] / e) * 100,
                                 (Cf[:, k] / Cf[:, max(k - 3, 0)] - 1) * 100, (Cf[:, k] / Cf[:, max(k - 6, 0)] - 1) * 100,
                                 m_k, m_30, (Cf[:, k] / e - 1) * 100 - m_k])
            rows.append((np.flatnonzero(alive), k, f[alive], rem[alive], pnl[alive]))
    return rows, r_stop, exb


def main():
    import pandas as pd
    D = build(sys.argv[1])
    for un in ("all", "liquid"):
        S, B, mkt = D[un]
        print(f"\n================ {un.upper()} stocks: {len(S):,} candidate trades 2024-2026 ================")
        R = {}
        for ex in EXITS:
            R[ex], _ = trade_res(B["O"], B["H"], B["L"], B["C"], stop=ex[0], tgt=ex[1], arm=ex[2])
        base3, base5 = R[(5, 3, 1)], R[(5, 5, 0)]
        top6 = (S.r2 < LEGS).values
        print(f"  today's exit (stop 5, target 3):  {fmt(system(S, base3, top6))}")
        print(f"  fixed stop 5 / target 5:          {fmt(system(S, base5, top6))}")
        for feats_name, feats in (("without the 9:15 gap", [f for f in STATIC if f not in ("gapn", "mgapn")]),
                                  ("with the 9:15 gap (proxy)", STATIC)):
            X = S[feats].values.astype(np.float32)
            # ---- M1: exit chooser
            choice = np.full(len(S), np.nan)
            for tr_years, te_year in (((2024,), 2025), ((2024, 2025), 2026)):
                tr = S.year.isin(tr_years).values
                te = (S.year == te_year).values
                preds = []
                for ex in EXITS:
                    m = lgbm(X[tr], np.clip(R[ex][tr], -8, 8))
                    preds.append(m.predict(X[te]))
                best = np.argmax(np.vstack(preds), axis=0)
                choice[te] = np.array([R[EXITS[b]][i] for b, i in zip(best, np.flatnonzero(te))])
            print(f"  M1 exit chooser {feats_name}:  {fmt(system(S, choice, top6))}")
            # ---- M3: re-rank the day's picks by a model of the result with stop 5 / target 5
            score = np.full(len(S), np.nan)
            for tr_years, te_year in (((2024,), 2025), ((2024, 2025), 2026)):
                tr = S.year.isin(tr_years).values
                te = (S.year == te_year).values
                m = lgbm(X[tr], np.clip(base5[tr], -8, 8))
                score[te] = m.predict(X[te])
            S2 = S.assign(score=score)
            order = S2.sort_values(["day", "score"], ascending=[True, False]).index
            Sr = S2.loc[order]
            print(f"  M3 re-rank by trained result {feats_name}: {fmt(system(Sr, base5[order]))}")
            keep = (score > 0) & top6
            print(f"  M3 skip predicted losers {feats_name}:    {fmt(system(S, base5, keep))}")
        # ---- M2: candle-by-candle hold / exit
        feats_s = ["pred", "atr20", "lprice", "rsi", "m_oc", "gap"]
        res_m2 = {}
        for tr_years, te_year in (((2024,), 2025), ((2024, 2025), 2026)):
            tr_idx = np.flatnonzero(S.year.isin(tr_years).values)
            te_idx = np.flatnonzero((S.year == te_year).values)
            rows, _, _ = dyn_rows(S, B, mkt, tr_idx)
            Xs = S[feats_s].values.astype(np.float32)
            Xtr = np.vstack([np.c_[f, Xs[tr_idx[a]]] for a, k, f, r, p in rows])
            ytr = np.concatenate([r for a, k, f, r, p in rows])
            if len(ytr) > 1_500_000:
                pick = np.random.default_rng(0).choice(len(ytr), 1_500_000, replace=False)
                Xtr, ytr = Xtr[pick], ytr[pick]
            m = lgbm(Xtr, np.clip(ytr, -8, 8), rounds=300)
            for idxs, lab in ((tr_idx, "train"), (te_idx, "test")):
                rows_, r_stop, exb = dyn_rows(S, B, mkt, idxs)
                preds = {k: (a, m.predict(np.c_[f, Xs[idxs[a]]]), p) for a, k, f, r, p in rows_}
                for th in (-0.5, -0.3, -0.2, -0.1, 0.0, 0.1):
                    out = r_stop.copy()
                    closed = np.zeros(len(idxs), bool)
                    for k in range(0, NB - 1):
                        a, pr, p = preds[k]
                        go = (~closed[a]) & (pr < th)
                        out[a[go]] = p[go]
                        closed[a[go]] = True
                    res_m2[(te_year, lab, th)] = (idxs, out)
        # choose the threshold on the training fold (2024-25 for 2026), apply to the test year
        for te_year in (2025, 2026):
            best_th = max((-0.5, -0.3, -0.2, -0.1, 0.0, 0.1),
                          key=lambda th: np.nanmean(res_m2[(te_year, "train", th)][1]))
            full = np.full(len(S), np.nan)
            idxs, out = res_m2[(te_year, "test", best_th)]
            full[idxs] = out
            r = system(S, full, top6 & np.isfinite(full))
            print(f"  M2 candle-by-candle exit (threshold {best_th:+.1f}, chosen on the training years): {fmt(r, ys=(te_year,))}")


if __name__ == "__main__":
    main()
