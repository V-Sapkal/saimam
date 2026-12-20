"""God mode, part 2: decide after today's close, trade tomorrow 9:15 open -> close. Can a ~40-signal model predict the
DIRECTION of tomorrow's day for each stock? (the user, 20 Dec 16:21: "Go god mode do whatever it takes but find the way to
predict directions and jumps and drops")
Signals known at today's close: today's candle (open->close, close->close, gap, range, body, wicks, close in range), the
last hour (move from 14:30, share of volume in the last hour, close vs the last-30-min VWAP), 5 / 20 / 60-day moves,
distance from the 20-day high / low, 20-day average range, volume vs normal, turnover, price, gap-up streak, yesterday's
open->close and close->close, RSI 14, Bollinger %B, MFI 14, MACD histogram, ADX 14, Stochastic %K, CCI 20, the market
today (average stock's open->close, close->close and gap; breadth) and tomorrow's weekday.
Target: tomorrow's 9:15 open -> close against the average stock (the shorts / buys enter in the opening auction, as the
money AI does; costs ~0.17% a trade). LightGBM retrained every quarter on earlier data only; tested on 2025-2026.
Usage: python3 e_ml_daily.py MIRROR"""
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

RES = "/home/claude/results"
COST = 0.17
FEATS = ["oc", "cc", "gap", "rng", "body", "uw", "lw", "cpos", "last_hr", "vol_last", "c_vs_vwap30", "r5", "r20", "r60",
         "hi20", "lo20", "atr20", "volx", "lturn", "lprice", "streak", "oc_y", "cc_y", "rsi", "bb", "mfi", "macdh", "adx",
         "stoch", "cci", "m_oc", "m_cc", "m_gap", "breadth", "dow"]


def build(mirror):
    import talib
    import pandas as pd
    import panel
    import e_overnight as EO
    import e_candles as EC
    P = panel.load(mirror)
    F = EO.build(P)
    allu, liq = EC.universe(F)
    o, c, h, l, vol = (F[k].astype(np.float64) for k in ("o", "c", "h", "l", "vol"))
    c1430, vlast, vw30 = (F[k].astype(np.float64) for k in ("c1430", "vol_last", "vwap30"))
    n, d = c.shape
    with np.errstate(all="ignore"):
        sh = lambda x, m: np.c_[np.full((n, m), np.nan), x[:, :-m]]
        pc = sh(c, 1)
        G = {"oc": c / o - 1, "cc": c / pc - 1, "gap": o / pc - 1, "rng": h / l - 1, "body": (c - o) / (h - l),
             "uw": (h - np.maximum(o, c)) / (h - l), "lw": (np.minimum(o, c) - l) / (h - l), "cpos": (c - l) / (h - l),
             "last_hr": c / c1430 - 1, "vol_last": vlast / vol, "c_vs_vwap30": c / vw30 - 1,
             "r5": c / sh(c, 5) - 1, "r20": c / sh(c, 20) - 1, "r60": c / sh(c, 60) - 1, "lprice": np.log(c)}
        G["oc_y"], G["cc_y"] = sh(G["oc"], 1), sh(G["cc"], 1)
        cs = lambda x: np.concatenate([np.zeros((n, 1)), np.cumsum(np.nan_to_num(x), axis=1)], axis=1)
        win = lambda x, w: (cs(x)[:, w:] - cs(x)[:, :-w])[:, :d - w + 1]
        for key, x in (("atr20", G["rng"]), ("v20", vol), ("t20", c * vol)):
            a = np.full((n, d), np.nan)
            a[:, 19:] = win(x, 20) / 20                                      # days j-19 .. j (known at today's close)
            G[key] = a
        G["volx"] = vol / G.pop("v20")
        G["lturn"] = np.log(np.maximum(G.pop("t20"), 1))
        hi20 = np.full((n, d), np.nan)
        lo20 = np.full((n, d), np.nan)
        for j in range(19, d):
            hi20[:, j] = np.nanmax(h[:, j - 19:j + 1], axis=1)
            lo20[:, j] = np.nanmin(l[:, j - 19:j + 1], axis=1)
        G["hi20"], G["lo20"] = c / hi20 - 1, c / lo20 - 1
        up1 = (G["gap"] >= 0.01).astype(float)
        st = np.zeros((n, d))
        for j in range(1, d):
            st[:, j] = np.where(up1[:, j] > 0, st[:, j - 1] + 1, 0)
        G["streak"] = st
        for key in ("rsi", "bb", "mfi", "macdh", "adx", "stoch", "cci"):
            G[key] = np.full((n, d), np.nan)
        for s in range(n):
            ok = np.isfinite(c[s]) & np.isfinite(h[s]) & np.isfinite(l[s]) & np.isfinite(vol[s])
            js = np.flatnonzero(ok)
            if len(js) < 40:
                continue
            cc_, hh, ll, vv = c[s, js], h[s, js], l[s, js], vol[s, js]
            G["rsi"][s, js] = talib.RSI(cc_, 14)
            up, _, lo_ = talib.BBANDS(cc_, 20, 2, 2)
            G["bb"][s, js] = (cc_ - lo_) / (up - lo_)
            G["mfi"][s, js] = talib.MFI(hh, ll, cc_, vv, 14)
            G["macdh"][s, js] = talib.MACD(cc_, 12, 26, 9)[2] / cc_
            G["adx"][s, js] = talib.ADX(hh, ll, cc_, 14)
            G["stoch"][s, js] = talib.STOCH(hh, ll, cc_, 14, 3, 0, 3, 0)[0]
            G["cci"][s, js] = talib.CCI(hh, ll, cc_, 20)
        # tomorrow (the trade day j+1): open -> close, close -> close, and the universe on that day
        noc = np.c_[(c / o - 1)[:, 1:], np.full((n, 1), np.nan)]
        ncc = np.c_[(c[:, 1:] / c[:, :-1] - 1), np.full((n, 1), np.nan)]
        nall = np.c_[allu[:, 1:], np.zeros((n, 1), bool)]
        nliq = np.c_[liq[:, 1:], np.zeros((n, 1), bool)]
    m = nall & np.isfinite(noc) & np.isfinite(G["oc"])
    si, ji = np.nonzero(m)
    df = pd.DataFrame({k: G[k][si, ji].astype(np.float32) for k in FEATS if k in G})
    df["noc"] = (noc[si, ji] * 100).astype(np.float32)
    df["ncc"] = (ncc[si, ji] * 100).astype(np.float32)
    df["liq"] = nliq[si, ji]
    df["j"] = ji
    df["s"] = si
    dates = P.dates
    df["year"] = np.array([int(str(x)[:4]) for x in dates])[np.minimum(ji + 1, d - 1)]
    df["month"] = np.array([int(str(x)[5:7]) for x in dates])[np.minimum(ji + 1, d - 1)]
    df["dow"] = np.array([int((np.datetime64(x, "D").view("int64") + 3) % 7) for x in dates])[np.minimum(ji + 1, d - 1)]
    g = df.groupby("j")
    df["m_oc"] = g.oc.transform("mean")
    df["m_cc"] = g.cc.transform("mean")
    df["m_gap"] = g.gap.transform("mean")
    df["breadth"] = g.cc.transform(lambda x: (x > 0).mean())
    df["mk_noc"] = g.noc.transform("mean")
    df["n_noc"] = df.noc - df.mk_noc
    return df


def main():
    import lightgbm as lgb
    import pandas as pd
    df = build(sys.argv[1])
    print(f"{len(df):,} stock-days ({df.liq.sum():,} liquid), {df.j.nunique()} days")
    X = df[FEATS].values.astype(np.float32)
    y = np.clip(df.n_noc.values, -5, 5)
    pred = np.full(len(df), np.nan)
    params = dict(objective="regression", learning_rate=0.03, num_leaves=31, min_child_samples=500, feature_fraction=0.8,
                  bagging_fraction=0.8, bagging_freq=1, lambda_l2=10.0, verbose=-1, num_threads=2)
    for yy in (2025, 2026):
        for q in (1, 4, 7, 10):
            te = np.flatnonzero((df.year == yy) & (df.month >= q) & (df.month < q + 3))
            if not len(te):
                continue
            j0 = df.j.values[te].min()
            tr = np.flatnonzero(df.j.values < j0 - 1)
            mdl = lgb.train(params, lgb.Dataset(X[tr], y[tr]), num_boost_round=400)
            pred[te] = mdl.predict(X[te])
    imp = sorted(zip(mdl.feature_importance("gain"), FEATS), reverse=True)[:10]
    print("most used signals: " + ", ".join(nm for _, nm in imp))
    df["pred"] = pred
    T = df[np.isfinite(df.pred)].copy()
    T["noc_c"] = T.noc.clip(-20, 20)
    from scipy.stats import spearmanr
    for un, U in (("liquid", T[T.liq]), ("all", T)):
        print(f"\n== {un} stocks: tomorrow 9:15 open -> close ==")
        for yy in (2025, 2026):
            Y = U[U.year == yy]
            ic = Y.groupby("j").apply(lambda g: spearmanr(g.pred, g.n_noc).statistic if len(g) > 30 else np.nan).dropna()
            dec = Y.groupby("j").pred.transform(lambda x: pd.qcut(x.rank(method="first"), 10, labels=False))
            t = Y.groupby(dec).n_noc.mean()
            print(f"  {yy}: rank link {ic.mean():+.4f} (t {ic.mean() / (ic.std(ddof=1) / np.sqrt(len(ic))):+.1f}, positive {100 * (ic > 0).mean():.0f}% of days) | "
                  f"vs market by tenth: " + " ".join(f"{v:+.2f}" for v in t.values))
            for k in (1, 2, 5):
                bot = Y.sort_values("pred").groupby("j").head(k)
                top = Y.sort_values("pred").groupby("j").tail(k)
                sh_, bu = -bot.noc_c, top.noc_c
                print(f"    {k} a day: short the most bearish {sh_.mean():+.2f}% (right {100 * (sh_ > 0).mean():.0f}%) -> {sh_.mean() - COST:+.2f}% after costs | "
                      f"buy the most bullish {bu.mean():+.2f}% (right {100 * (bu > 0).mean():.0f}%) -> {bu.mean() - COST:+.2f}%")
            byq = Y.sort_values("pred").groupby("j").head(2).groupby("month").noc_c.mean()
            print("    short 2 a day by month: " + " ".join(f"{int(mn)}:{-v:+.2f}" for mn, v in byq.items()))
    T[["j", "s", "year", "liq", "pred", "noc", "n_noc"]].to_csv(f"{RES}/ml_daily_preds.csv", index=False)


if __name__ == "__main__":
    main()
