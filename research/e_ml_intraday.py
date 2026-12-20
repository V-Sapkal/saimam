"""God mode, part 1: can a model that weighs ~40 signals at once predict intraday DIRECTION (and big moves)?
(the user, 20 Dec 16:21: "Go god mode do whatever it takes but find the way to predict directions and jumps and drops")
Data: 3 years of 5-min candles, liquid NSE stocks (Rs20+, 20-day turnover >= Rs5 crore; ~1,000 a day).
Decision at the close of 10 candles a day (9:45, 10:15, ..., 14:15); all signals use candles up to that moment only:
  own moves over 5 / 15 / 30 / 60 min and since the open, the gap, distance from the day's high / low / VWAP, the day's
  range, volume so far and in the last 30 min vs normal, 30-min volatility, the last candle's body / wicks; yesterday:
  open->close, close->close, 5 / 20-day move, range, 20-day average range, volume vs normal, distance from the 20-day
  high / low, daily RSI 14, Bollinger %B; price, turnover; time of day, weekday; the market (average liquid stock)
  since the open / 30 / 5 min, the day's average gap, breadth; the stock against the market.
Target: the next 30 min (in at the next candle's open) against the average liquid stock over the same 30 min.
Model: LightGBM, retrained every quarter on all EARLIER data only (walk-forward), tested on 2025 and 2026.
Then: rank link (IC), best vs worst tenth, and trades a bot could do (buy the top 3 / short the bottom 3 at each
decision, raw move, minus ~0.15% a trade for Angel One charges at Rs1.5 lakh + the spread of liquid stocks).
Big moves: a second model for 'moves 1%+ in the next 30 min' (AUC), and whether direction is any better for the stocks
it flags.
Usage: python3 e_ml_intraday.py MIRROR build|fit|report"""
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

RES = "/home/claude/results"
DS = f"{RES}/mlintra"
KS = (5, 11, 17, 23, 29, 35, 41, 47, 53, 59)
COST = 0.15
FEATS = ["k", "dow", "gap", "r5", "r15", "r30", "r60", "ropen", "dhigh", "dlow", "rng", "dvwap", "volday", "vol30", "rv30",
         "body", "uw", "lw", "d_oc", "d_cc", "d_r5", "d_r20", "d_rng", "atr20", "d_volx", "d_hi20", "d_lo20", "d_rsi", "d_bb",
         "lprice", "lturn", "m_ropen", "m_r30", "m_r5", "m_gap", "breadth", "x_ropen", "x_r30"]


def daily_ctx(F):
    import talib
    o, c, h, l, vol = (F[k].astype(np.float64) for k in ("o", "c", "h", "l", "vol"))
    n, d = c.shape
    with np.errstate(all="ignore"):
        rng = h / l - 1
        D = {}
        sh = lambda x, m: np.c_[np.full((n, m), np.nan), x[:, :-m]]           # value m days earlier
        D["d_oc"] = sh(c / o - 1, 1)
        D["d_cc"] = sh(c / sh(c, 1) - 1, 1)
        D["d_r5"] = sh(c, 1) / sh(c, 6) - 1
        D["d_r20"] = sh(c, 1) / sh(c, 21) - 1
        D["d_rng"] = sh(rng, 1)
        cs = lambda x: np.concatenate([np.zeros((n, 1)), np.cumsum(np.nan_to_num(x), axis=1)], axis=1)
        cr, cn = cs(rng), cs(np.isfinite(rng).astype(float))
        D["atr20"] = np.full((n, d), np.nan)
        D["atr20"][:, 20:] = (cr[:, 20:d] - cr[:, :d - 20]) / np.maximum(cn[:, 20:d] - cn[:, :d - 20], 1)
        cv, cvn = cs(vol), cs(np.isfinite(vol).astype(float))
        vol20 = np.full((n, d), np.nan)
        vol20[:, 20:] = (cv[:, 20:d] - cv[:, :d - 20]) / np.maximum(cvn[:, 20:d] - cvn[:, :d - 20], 1)
        D["vol20"] = vol20
        D["d_volx"] = sh(vol, 1) / vol20
        ct = cs(c * vol)
        t20 = np.full((n, d), np.nan)
        t20[:, 20:] = (ct[:, 20:d] - ct[:, :d - 20]) / 20
        D["lturn"] = np.log(np.maximum(t20, 1))
        hi20 = np.full((n, d), np.nan)
        lo20 = np.full((n, d), np.nan)
        for j in range(21, d):
            hi20[:, j] = np.nanmax(h[:, j - 20:j], axis=1)
            lo20[:, j] = np.nanmin(l[:, j - 20:j], axis=1)
        D["d_hi20"] = sh(c, 1) / hi20 - 1
        D["d_lo20"] = sh(c, 1) / lo20 - 1
        rsi = np.full((n, d), np.nan)
        bb = np.full((n, d), np.nan)
        for s in range(n):
            ok = np.isfinite(c[s])
            js = np.flatnonzero(ok)
            if len(js) < 30:
                continue
            x = c[s, js]
            rsi[s, js] = talib.RSI(x, 14)
            up, mid, lo = talib.BBANDS(x, 20, 2, 2)
            bb[s, js] = (x - lo) / (up - lo)
        D["d_rsi"] = sh(rsi, 1)
        D["d_bb"] = sh(bb, 1)
        D["pc"] = sh(c, 1)
    return D


def build(mirror):
    import panel
    import e_overnight as EO
    import e_candles as EC
    P = panel.load(mirror)
    F = EO.build(P)
    allu, liq = EC.universe(F)
    D = daily_ctx(F)
    dows = np.array([int(np.datetime64(x, "D").astype("datetime64[D]").view("int64") + 3) % 7 for x in P.dates])
    years = np.array([int(str(x)[:4]) for x in P.dates])
    n, d, _ = P.O.shape
    cols = {k: [] for k in FEATS[:31] + ["f30", "f60", "fcl", "j", "s"]}
    for a in range(0, n, 150):
        b = min(n, a + 150)
        if not liq[a:b].any():
            continue
        O, H, L, C, V = (np.asarray(X[a:b], dtype=np.float32) for X in (P.O, P.H, P.L, P.C, P.V))
        with np.errstate(all="ignore"):
            tp = (H + L + C) / 3
            Vz = np.nan_to_num(V)
            cumV = np.cumsum(Vz, axis=2)
            cumPV = np.cumsum(np.nan_to_num(tp) * Vz, axis=2)
            hi = np.fmax.accumulate(np.where(np.isfinite(H), H, -np.inf), axis=2)
            lo = np.fmin.accumulate(np.where(np.isfinite(L), L, np.inf), axis=2)
            o0 = O[:, :, 0]
            lr = np.log(C[:, :, 1:] / C[:, :, :-1])
            for k in KS:
                Ck = C[:, :, k]
                f30 = C[:, :, k + 6] / O[:, :, k + 1] - 1
                f60 = C[:, :, k + 12] / O[:, :, k + 1] - 1
                fcl = C[:, :, 68] / O[:, :, k + 1] - 1
                m = liq[a:b] & np.isfinite(Ck) & np.isfinite(f30) & np.isfinite(o0) & (o0 > 0)
                if not m.any():
                    continue
                si, ji = np.nonzero(m)
                v20 = D["vol20"][a:b][si, ji]
                base = lambda kk: C[:, :, kk] if kk >= 0 else o0
                vals = {
                    "k": np.full(len(si), k, np.float32), "dow": dows[ji].astype(np.float32),
                    "gap": (o0 / D["pc"][a:b])[si, ji], "r5": (Ck / C[:, :, k - 1] - 1)[si, ji],
                    "r15": (Ck / C[:, :, k - 3] - 1)[si, ji], "r30": (Ck / base(k - 6) - 1)[si, ji],
                    "r60": (Ck / base(k - 12) - 1)[si, ji], "ropen": (Ck / o0 - 1)[si, ji],
                    "dhigh": (Ck / hi[:, :, k] - 1)[si, ji], "dlow": (Ck / lo[:, :, k] - 1)[si, ji],
                    "rng": (hi[:, :, k] / lo[:, :, k] - 1)[si, ji],
                    "dvwap": (Ck / (cumPV[:, :, k] / cumV[:, :, k]) - 1)[si, ji],
                    "volday": cumV[:, :, k][si, ji] / v20,
                    "vol30": (cumV[:, :, k] - (cumV[:, :, k - 6] if k >= 6 else 0))[si, ji] / (v20 / 75 * min(6, k + 1)),
                    "rv30": np.nanstd(lr[:, :, max(k - 6, 0):k], axis=2)[si, ji],
                    "body": ((Ck - O[:, :, k]) / (H[:, :, k] - L[:, :, k]))[si, ji],
                    "uw": ((H[:, :, k] - np.maximum(O[:, :, k], Ck)) / (H[:, :, k] - L[:, :, k]))[si, ji],
                    "lw": ((np.minimum(O[:, :, k], Ck) - L[:, :, k]) / (H[:, :, k] - L[:, :, k]))[si, ji],
                    "lprice": np.log(Ck[si, ji]),
                    "f30": f30[si, ji], "f60": f60[si, ji], "fcl": fcl[si, ji], "j": ji.astype(np.float32),
                    "s": (si + a).astype(np.float32)}
                for key in ("d_oc", "d_cc", "d_r5", "d_r20", "d_rng", "atr20", "d_volx", "d_hi20", "d_lo20", "d_rsi", "d_bb", "lturn"):
                    vals[key] = D[key][a:b][si, ji]
                for key, v in vals.items():
                    cols[key].append(np.asarray(v, np.float32))
        del O, H, L, C, V
        print(f"  {b}/{n} stocks", flush=True)
    os.makedirs(DS, exist_ok=True)
    X = {}
    for key in list(cols):
        X[key] = np.concatenate(cols.pop(key))
    # market (the average liquid stock at the same decision) and the stock against it
    import pandas as pd
    df = pd.DataFrame(X)
    del X
    g = df.groupby(["j", "k"])
    for src, dst in (("ropen", "m_ropen"), ("r30", "m_r30"), ("r5", "m_r5"), ("f30", "m_f30"), ("f60", "m_f60"), ("fcl", "m_fcl")):
        df[dst] = g[src].transform("mean").astype(np.float32)
    df["m_gap"] = df.groupby("j")["gap"].transform("mean").astype(np.float32)
    df["breadth"] = g["ropen"].transform(lambda x: (x > 0).mean()).astype(np.float32)
    df["x_ropen"] = (df.ropen - df.m_ropen).astype(np.float32)
    df["x_r30"] = (df.r30 - df.m_r30).astype(np.float32)
    df["n30"] = ((df.f30 - df.m_f30) * 100).astype(np.float32)
    df["n60"] = ((df.f60 - df.m_f60) * 100).astype(np.float32)
    df["ncl"] = ((df.fcl - df.m_fcl) * 100).astype(np.float32)
    df["year"] = years[df.j.astype(int).values].astype(np.int16)
    for c in df.columns:
        np.save(f"{DS}/{c}.npy", df[c].values)
    print(f"built {len(df):,} rows ({df.j.nunique()} days, {df.s.nunique()} stocks)")


def load(cols=None):
    import pandas as pd
    names = cols or [f[:-4] for f in os.listdir(DS) if f.endswith(".npy")]
    return pd.DataFrame({c: np.load(f"{DS}/{c}.npy", mmap_mode="r") for c in names})


def fit():
    import lightgbm as lgb
    df = load()
    jd = df.j.values
    pred = np.full(len(df), np.nan, np.float32)
    pbig = np.full(len(df), np.nan, np.float32)
    big = (np.abs(df.f30.values) >= 0.01).astype(np.int8)
    # quarter starts from 2025-01 (day index of the first day of each quarter)
    qstarts = []
    months = np.load(f"{RES}/mlintra_dates.npy")
    for y in (2025, 2026):
        for mth in (1, 4, 7, 10):
            first = np.flatnonzero((months[:, 0] == y) & (months[:, 1] >= mth))
            if len(first):
                qstarts.append(int(first[0]))
    qstarts.append(len(months))
    rng = np.random.default_rng(1)
    Xall = df[FEATS].values.astype(np.float32)
    ytr = np.clip(df.n30.values, -3, 3)
    params = dict(objective="regression", learning_rate=0.05, num_leaves=63, min_child_samples=2000, feature_fraction=0.8,
                  bagging_fraction=0.8, bagging_freq=1, lambda_l2=10.0, verbose=-1, num_threads=2)
    pbig_params = dict(objective="binary", learning_rate=0.05, num_leaves=63, min_child_samples=2000, feature_fraction=0.8,
                       bagging_fraction=0.8, bagging_freq=1, lambda_l2=10.0, verbose=-1, num_threads=2)
    for qa, qb in zip(qstarts[:-1], qstarts[1:]):
        tr = np.flatnonzero(jd < qa)
        te = np.flatnonzero((jd >= qa) & (jd < qb))
        if len(tr) > 2_500_000:
            tr = rng.choice(tr, 2_500_000, replace=False)
        m1 = lgb.train(params, lgb.Dataset(Xall[tr], ytr[tr]), num_boost_round=300)
        pred[te] = m1.predict(Xall[te])
        m2 = lgb.train(pbig_params, lgb.Dataset(Xall[tr], big[tr]), num_boost_round=200)
        pbig[te] = m2.predict(Xall[te])
        print(f"  quarter from day {qa}: trained on {len(tr):,}, predicted {len(te):,}", flush=True)
        if qb == qstarts[-1]:
            imp = sorted(zip(m1.feature_importance("gain"), FEATS), reverse=True)[:12]
            print("  most used signals (direction model): " + ", ".join(f"{n}" for _, n in imp))
    np.save(f"{DS}/pred.npy", pred)
    np.save(f"{DS}/pbig.npy", pbig)


def report():
    import pandas as pd
    from scipy.stats import spearmanr
    df = load(["j", "k", "s", "year", "f30", "f60", "fcl", "n30", "n60", "ncl", "pred", "pbig", "rv30"])
    df = df[np.isfinite(df.pred)].copy()
    print(f"\n{len(df):,} out-of-sample predictions ({df.j.nunique()} days, 2025-2026)")
    df["f30p"], df["fclp"] = (df.f30 * 100).clip(-10, 10), (df.fcl * 100).clip(-10, 10)     # bad prints / circuits capped
    df["n30"] = df.n30.clip(-10, 10)
    # rank link per decision, averaged per day
    ic = df.groupby(["j", "k"]).apply(lambda g: spearmanr(g.pred, g.n30).statistic if len(g) > 30 else np.nan)
    icd = ic.groupby(level=0).mean()
    yr_of_j = df.groupby("j").year.first()
    for y in (2025, 2026):
        v = icd[yr_of_j.loc[icd.index] == y].dropna()
        print(f"  {y}: rank link with the next 30 min (vs the market) {v.mean():+.4f}, t {v.mean() / (v.std(ddof=1) / np.sqrt(len(v))):+.1f}, "
              f"positive on {100 * (v > 0).mean():.0f}% of {len(v)} days")
    df["dec"] = df.groupby(["j", "k"]).pred.transform(lambda x: pd.qcut(x.rank(method="first"), 10, labels=False))
    print("  next 30 min vs the market by tenth of the prediction (0 = most bearish, 9 = most bullish), % a trade:")
    for y in (2025, 2026):
        t = df[df.year == y].groupby("dec").n30.mean()
        print(f"    {y}: " + " ".join(f"{v:+.3f}" for v in t.values))
    print("\n  trades a bot could do at each decision (raw move, before / after ~0.15% costs):")
    for y in (2025, 2026):
        Y = df[df.year == y]
        top = Y.sort_values("pred").groupby(["j", "k"]).tail(3)
        bot = Y.sort_values("pred").groupby(["j", "k"]).head(3)
        lt, st = top.f30p, -bot.f30p
        print(f"    {y}: buy top 3 {lt.mean():+.3f}% (right {100 * (lt > 0).mean():.0f}%) -> {lt.mean() - COST:+.3f}% | "
              f"short bottom 3 {st.mean():+.3f}% (right {100 * (st > 0).mean():.0f}%) -> {st.mean() - COST:+.3f}%  (n {len(lt):,} each)")
        byk = Y.sort_values("pred").groupby(["j", "k"]).tail(1).groupby("k").f30p.mean()
        byk2 = -Y.sort_values("pred").groupby(["j", "k"]).head(1).groupby("k").f30p.mean()
        print("      top 1 buy by time: " + " ".join(f"{int(k)}:{v:+.2f}" for k, v in byk.items()))
        print("      bottom 1 short by time: " + " ".join(f"{int(k)}:{v:+.2f}" for k, v in byk2.items()))
    # big moves
    from sklearn.metrics import roc_auc_score
    big = (np.abs(df.f30) >= 0.01).astype(int)
    for y in (2025, 2026):
        m = df.year == y
        print(f"\n  big moves (1%+ in 30 min) {y}: base rate {100 * big[m].mean():.1f}%, AUC {roc_auc_score(big[m], df.pbig[m]):.3f}")
        q = df[m].pbig.quantile(0.99)
        sel = m & (df.pbig >= q)
        print(f"    top 1% flagged: {100 * big[sel].mean():.1f}% move 1%+ ({big[sel].mean() / big[m].mean():.1f}x); "
              f"direction model right on {100 * (np.sign(df.pred[sel]) == np.sign(df.f30[sel])).mean():.0f}% of them; "
              f"buy if bullish / short if bearish: {(np.sign(df.pred[sel]) * df.f30p[sel]).mean():+.3f}% a trade (n {sel.sum():,})")


def main():
    mirror, what = sys.argv[1], sys.argv[2]
    if what == "build":
        build(mirror)
        import panel
        P = panel.load(mirror)
        np.save(f"{RES}/mlintra_dates.npy", np.array([[int(str(x)[:4]), int(str(x)[5:7])] for x in P.dates]))
    elif what == "fit":
        fit()
    elif what == "report":
        report()


if __name__ == "__main__":
    main()
