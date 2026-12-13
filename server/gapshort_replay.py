#!/usr/bin/env python3
"""
gapshort_replay.py - honest day-by-day replay of the gap-up SHORT on your own 5-min data   (v1, 2026-10-16)

Read-only: no Angel One calls, no orders. Uses every stock file in /root/sai/ml_data.
  1. Same rules as paper_bot_v2.py -> same trades?  (checked against paper_log_v2.csv)
  2. The real-world fixes one at a time: real gap, 9:20 entry + 3:10 exit, real Angel One charges,
     spread, upper-circuit trap
  3. 10 entry rules x 25 stop/target exits, strict, on every day of the data
  4. Walk-forward: each month pick the best combo using ONLY earlier months, trade the next month
  5. ML: learns which gap-ups to short (re-trained every month on earlier months only)
  6. Amounts: Rs 2K..70K x 1x/2x/5x on the trades it would really have taken
First run reads every file (about 5-15 min on the VPS) and caches it; later runs take a few minutes.
    cd /root/sai && nohup nice -n 10 python3 gapshort_replay.py > logs/gapshort.log 2>&1 &
Options: REBUILD=1 (re-read ml_data)  SLIP=0.10 (% lost per fill)  LOCK_PEN=5 (% extra when stuck at the
upper circuit at the close)  MAX_TRADES=2 (per day)  MIN_MONTHS=6 (history before the first test month)
"""
import os, sys, math, time, pickle, warnings
from datetime import date, timedelta
import numpy as np
import pandas as pd

warnings.filterwarnings("ignore")
SAI = os.environ.get("SAI", "/root/sai")
SRC = f"{SAI}/ml_data"
OUT = f"{SAI}/data/gapshort"
MOD = f"{SAI}/quant/gapshort"
CACHE = f"{OUT}/cands_v1.pkl"
IST = 19800
SLIP = float(os.environ.get("SLIP", "0.10")) / 100
LOCK_PEN = float(os.environ.get("LOCK_PEN", "5")) / 100
K = int(os.environ.get("MAX_TRADES", "2"))
MIN_MONTHS = int(os.environ.get("MIN_MONTHS", "6"))
KEEP_FRAC = float(os.environ.get("KEEP_FRAC", "0.3"))
EXCLUDE = ("-SM", "-ST", "-BE", "-BZ", "-XT")
BANDS = (0.02, 0.05, 0.10, 0.20)
TIERS = [2000, 20000, 30000, 40000, 50000, 60000, 70000]
LEVS = [1.0, 2.0, 5.0]
LIQ_CAP = 0.02           # one order may use at most 2% of the stock's usual first-5-minute turnover
GATE = dict(trades=100, pf=1.3, t=2.0, avg=0.15, months=0.6)
# paper_bot_v2.py settings, copied exactly
EFF, MIN_VOL, MAX_VOL, MAX_PRICE, COST, CAP_RET = 100000, 50000, 500000, 2000, 0.08, 10.0
BOT = [(1, 2.0, 0.5, 5.0), (2, 4.0, 0.0, 5.0), (3, 2.0, 0.5, None), (4, 4.0, 0.0, 4.0), (5, 4.0, 0.0, None),
       (6, 1.5, 0.5, 5.0), (7, 2.0, 0.5, 4.0), (8, 4.0, 0.3, 5.0), (9, 2.0, 0.5, 3.0), (10, 4.0, 0.5, 5.0),
       (11, 4.0, 0.5, None), (12, 1.5, 0.5, None), (13, 4.0, 0.3, None), (14, 2.0, 0.0, None),
       (15, 2.0, 0.3, None), (16, 3.0, 0.5, None), (17, 3.0, 0.0, None), (18, 5.0, 0.0, None),
       (19, 4.0, 0.5, 4.0), (20, 1.5, 0.5, 4.0)]                      # (id, rvol>=, body>=, target%) gap>=1.0
STOPS = [None, 1.0, 2.0, 3.0, "b0"]
TGTS = [None, 2.0, 3.0, 4.0, 5.0]
EXITS = [(s, t) for s in STOPS for t in TGTS]
RAWCOL = {3.0: "raw3", 4.0: "raw4", 5.0: "raw5", None: "rawE"}
NUM = ["day", "gap_bot", "gap_real", "rvol", "body", "entry", "avg_vol", "raw3", "raw4", "raw5", "rawE", "strict",
       "pc_real", "rng0", "pos0", "evh", "prev_ret", "prev_rng", "ret5", "ret20", "atr20", "dhi", "dlo", "dow",
       "dsince", "frozen0", "band_room"]
FEATS = ["gap_real", "gap_bot", "rvol", "body", "rng0", "pos0", "evh", "log_price", "log_turn", "prev_ret",
         "prev_rng", "ret5", "ret20", "atr20", "gap_atr", "dhi", "dlo", "dow", "mkt_gap", "mkt_up", "mkt_dn",
         "mkt_body", "n_cands", "nifty_gap", "nifty_body", "nifty_prev", "band_room"]
LINES = []


def say(s=""):
    print(s, flush=True)
    LINES.append(s)


def rs(x):
    s = f"Rs{abs(x):,.0f}"
    return "-" + s if x < 0 else s


def dstr(d):
    return (date(1970, 1, 1) + timedelta(days=int(d))).isoformat()


def month_of(d):
    x = date(1970, 1, 1) + timedelta(days=int(d))
    return x.year * 12 + x.month - 1


def mstr(m):
    return f"{m // 12}-{m % 12 + 1:02d}"


def tstat(a):
    a = np.asarray(a, float)
    a = a[~np.isnan(a)]
    if len(a) < 2 or a.std(ddof=1) == 0:
        return 0.0
    return float(a.mean() / (a.std(ddof=1) / math.sqrt(len(a))))


def charges(buy_val, sell_val):
    """Angel One equity intraday, per order: brokerage min(Rs20, 0.1%) but at least Rs5, STT 0.025% sell,
    exchange 0.0030699%, SEBI Rs10/crore, stamp 0.003% buy, GST 18%. Works on numbers or numpy arrays."""
    bv, sv = np.asarray(buy_val, float), np.asarray(sell_val, float)
    brk = np.clip(0.001 * bv, 5.0, 20.0) + np.clip(0.001 * sv, 5.0, 20.0)
    txn, sebi = 0.000030699 * (bv + sv), 1e-6 * (bv + sv)
    return brk + 0.00025 * sv + txn + sebi + 0.00003 * bv + 0.18 * (brk + txn + sebi)


def exit_name(x):
    s, t = EXITS[x]
    a = "no stop" if s is None else ("stop above 1st candle" if s == "b0" else f"stop {s:g}%")
    return a + (" + hold to 3:10" if t is None else f" + target {t:g}%")


# ---------------------------------------------------------------- reading ml_data
def read_bars(path):
    """Same cleaning as ai_brain.read_candles: IST day number, 5-min bar number (09:15 -> 0)."""
    df = pd.read_csv(path)
    if str(df.columns[0]).startswith("Unnamed"):
        df = df.iloc[:, 1:]
    df = df.iloc[:, :6]
    df.columns = ["ts", "o", "h", "l", "c", "v"]
    df = df.apply(pd.to_numeric, errors="coerce").dropna()
    df = df[(df.c > 0) & (df.h >= df.l)]
    df = df.drop_duplicates("ts").sort_values("ts")
    sec = df.ts.values.astype(np.int64) + IST
    mins = (sec % 86400) // 60
    m = (mins >= 555) & (mins < 930)
    day, bar = sec[m] // 86400, (mins[m] - 555) // 5
    o, h, l, c, v = (df[k].values[m].astype(float) for k in "ohlcv")
    key = day * 100 + bar
    if len(key) > 1 and (np.diff(key) <= 0).any():
        g = pd.DataFrame(dict(day=day, bar=bar, o=o, h=h, l=l, c=c, v=v)).groupby(["day", "bar"], sort=True)
        a = g.agg(o=("o", "first"), h=("h", "max"), l=("l", "min"), c=("c", "last"), v=("v", "sum")).reset_index()
        day, bar = a.day.values, a.bar.values
        o, h, l, c, v = (a[k].values.astype(float) for k in "ohlcv")
    return day.astype(np.int64), bar.astype(np.int64), o, h, l, c, v


def strict_exits(o, h, l, c, i0, i1, j70, e, pcr, ep):
    """Short at the 09:20 open; every stop/target pair, bar by bar until 15:10. If stop and target fall in the
    same candle we assume the stop came first. A candle frozen at an upper price band (high = low) means
    nobody is selling: a stop there can't fill. why: 0 time 1 stop 2 target 3 frozen-then-freed 4 frozen to close"""
    O, H, L, C = o[i1:j70 + 1], h[i1:j70 + 1], l[i1:j70 + 1], c[i1:j70 + 1]
    n = len(O)
    hh, ll = h[i0:e], l[i0:e]
    flat = hh == ll
    lock = np.zeros(len(hh), bool)
    if flat.any():
        lv = hh / pcr - 1
        near = np.zeros(len(hh), bool)
        for b in BANDS:
            near |= np.abs(lv - b) <= 0.004
        cl = flat & near & (hh >= np.maximum.accumulate(hh))
        if cl.any():
            lock = cl & np.r_[flat[1:] & (hh[1:] == hh[:-1]), True]
    lk = lock[1:n + 1]

    def stuck(q):
        return bool(np.all(flat[q + 1:] & (hh[q + 1:] == hh[q])))

    cumh = np.maximum.accumulate(H)
    ncl = -np.minimum.accumulate(L)
    b0stop = max(h[i0], ep) * 1.002
    px, why = np.empty(len(EXITS)), np.empty(len(EXITS), np.int8)
    for x, (s, t) in enumerate(EXITS):
        sp = None if s is None else (b0stop if s == "b0" else ep * (1 + s / 100))
        tp = None if t is None else ep * (1 - t / 100)
        ks = n if sp is None else int(np.searchsorted(cumh, sp, "left"))
        kt = n if tp is None else int(np.searchsorted(ncl, -tp, "left"))
        if ks < n and ks <= kt:
            if lk[ks]:
                px[x], why[x] = H[ks], (4 if stuck(ks + 1) else 3)
            elif ks > 0 and O[ks] >= sp:
                px[x], why[x] = O[ks], 1
            else:
                px[x], why[x] = sp, 1
        elif kt < n:
            px[x], why[x] = (min(O[kt], tp) if kt > 0 else tp), 2
        elif lk[n - 1]:
            px[x], why[x] = C[n - 1], (4 if stuck(n) else 3)
        else:
            px[x], why[x] = C[n - 1], 0
    return px, why


def scan_stock(path):
    day, bar, o, h, l, c, v = read_bars(path)
    res = dict(days=np.unique(day), rows=None, px=None, why=None, mkt=None)
    if len(day) < 300:
        return res
    st = np.flatnonzero(np.r_[True, day[1:] != day[:-1]])
    en = np.r_[st[1:], len(day)]
    dh, dl, dc = np.maximum.reduceat(h, st), np.minimum.reduceat(l, st), c[en - 1]
    b0d = np.flatnonzero(bar[st] == 0)                # day positions that have the 09:15 candle
    nb = len(b0d)
    if nb < 22:
        return res
    b0i = st[b0d]                                     # = paper_bot's bar0_idx
    cs = np.r_[0.0, np.cumsum(v[b0i])]
    avg = np.full(nb, np.nan)
    avg[20:] = (cs[20:nb] - cs[:nb - 20]) / 20        # quick version, exact mean below
    ok = b0d >= 1
    pcr = np.full(nb, np.nan)
    pcr[ok] = c[b0i[ok] - 1]                          # real previous close = last candle of the previous day
    gr = (o[b0i] - pcr) / pcr * 100
    body = (c[b0i] - o[b0i]) / o[b0i] * 100
    res["mkt"] = (day[b0i][ok].astype(np.int32), gr[ok].astype(np.float32), body[ok].astype(np.float32),
                  (avg >= 20000)[ok])
    pcb = np.r_[np.nan, c[b0i[:-1]]]                  # paper_bot's prev_close = previous day's 09:15 candle close
    gb = (o[b0i] - pcb) / pcb * 100
    has1 = b0i + 1 < en[b0d]
    sel = np.flatnonzero((np.arange(nb) >= 21) & has1 & ((gb >= 1.0) | (gr >= 1.0)) & (avg >= 19000))
    rows, pxs, whys = [], [], []
    nanpx, nowhy = np.full(len(EXITS), np.nan), np.full(len(EXITS), -1, np.int8)
    for q in sel:
        k, i0 = b0d[q], b0i[q]
        e, i1 = en[k], i0 + 1
        a = float(np.mean(v[b0i[q - 20:q]]))
        if a < 20000:
            continue
        rv = v[i0] / a if a > 0 else 0.0
        if rv < 1.0:
            continue
        ep = o[i1]
        if ep <= 0:
            continue
        lmin, last = l[i1:e].min(), c[e - 1]
        eod = (ep - last) / ep * 100
        raws = [T if lmin <= ep * (1 - T / 100) else eod for T in (3.0, 4.0, 5.0)] + [eod]
        j70 = i0 + int(np.searchsorted(bar[i0:e], 70, side="right")) - 1
        dsince = int(day[i0] - day[i0 - 1])
        strict = bool(bar[i1] == 1 and j70 >= i1 and dsince <= 5)
        if strict:
            px, why = strict_exits(o, h, l, c, i0, i1, j70, e, pcr[q], ep)
        else:
            px, why = nanpx, nowhy
        h0, l0, c0, o0 = h[i0], l[i0], c[i0], o[i0]
        lv = [pcr[q] * (1 + bb) for bb in BANDS]
        frozen0 = h0 == l0 and min(abs(h0 / pcr[q] - 1 - bb) for bb in BANDS) <= 0.004
        room = [(x / ep - 1) * 100 for x in lv if x >= ep * 0.9995]
        rows.append([day[i0], gb[q], gr[q], rv, body[q], ep, a] + raws + [
            strict, pcr[q], (h0 - l0) / o0 * 100, (c0 - l0) / (h0 - l0) if h0 > l0 else 0.5, (ep / h0 - 1) * 100,
            (dc[k - 1] / dc[k - 2] - 1) * 100, (dh[k - 1] - dl[k - 1]) / dc[k - 1] * 100,
            (dc[k - 1] / dc[k - 6] - 1) * 100, (dc[k - 1] / dc[k - 21] - 1) * 100,
            float(np.mean((dh[k - 20:k] - dl[k - 20:k]) / dc[k - 20:k])) * 100,
            (o0 / dh[k - 20:k].max() - 1) * 100, (o0 / dl[k - 20:k].min() - 1) * 100, (day[i0] + 3) % 7, dsince,
            frozen0, min(room) if room else np.nan])
        pxs.append(px)
        whys.append(why)
    if rows:
        res["rows"], res["px"], res["why"] = np.array(rows, float), np.array(pxs), np.array(whys, np.int8)
    return res


def nifty_context():
    p = f"{SRC}/NIFTYBEES.csv"
    if not os.path.exists(p):
        return None
    day, bar, o, h, l, c, v = read_bars(p)
    st = np.flatnonzero(np.r_[True, day[1:] != day[:-1]])
    en = np.r_[st[1:], len(day)]
    dc = c[en - 1]
    r = pd.DataFrame({"day": day[st][1:], "nifty_gap": (o[st][1:] / dc[:-1] - 1) * 100,
                      "nifty_body": np.where(bar[st][1:] == 0, (c[st][1:] / o[st][1:] - 1) * 100, np.nan),
                      "nifty_prev": np.r_[np.nan, (dc[1:-1] / dc[:-2] - 1) * 100]})
    return r


def scan_all():
    files = [n + ".csv" for n in sorted(f[:-4] for f in os.listdir(SRC)            # same order as paper_bot_v2
                                        if f.endswith(".csv") and not any(x in f for x in EXCLUDE))]
    say(f"  Reading {len(files):,} files from {SRC} (once; cached afterwards) ...")
    t0, ref_days, bad = time.time(), None, 0
    syms, rows, pxs, whys, mk = [], [], [], [], []
    for n, f in enumerate(files, 1):
        try:
            r = scan_stock(f"{SRC}/{f}")
        except Exception:
            bad += 1
            continue
        if n == 1:
            ref_days = [int(d) for d in r["days"]]
        if r["rows"] is not None:
            syms += [f[:-4]] * len(r["rows"])
            rows.append(r["rows"])
            pxs.append(r["px"])
            whys.append(r["why"])
        if r["mkt"] is not None:
            mk.append(r["mkt"])
        if n % 250 == 0:
            el = time.time() - t0
            print(f"    {n:>5}/{len(files)} files | {sum(len(x) for x in rows):,} gap-ups kept | "
                  f"{el / 60:.1f} min, ~{el / n * (len(files) - n) / 60:.0f} min left", flush=True)
    if not rows:
        sys.exit("  No usable data found in ml_data.")
    C = pd.DataFrame(np.vstack(rows), columns=NUM)
    C.insert(0, "sym", pd.Categorical(syms))
    C["day"] = C["day"].astype(np.int64)
    C["strict"] = C["strict"].astype(bool)
    C["frozen0"] = C["frozen0"].astype(bool)
    PX, WHY = np.vstack(pxs).astype(np.float64), np.vstack(whys)
    M = pd.DataFrame({"day": np.concatenate([m[0] for m in mk]), "gap": np.concatenate([m[1] for m in mk]),
                      "body": np.concatenate([m[2] for m in mk]), "liq": np.concatenate([m[3] for m in mk])})
    M = M[M.liq]
    mk_day = M.groupby("day").agg(mkt_gap=("gap", "median"), mkt_body=("body", "median"),
                                  mkt_up=("gap", lambda g: float((g >= 1).mean())),
                                  mkt_dn=("gap", lambda g: float((g <= -1).mean())))
    for col in mk_day.columns:
        C[col] = C["day"].map(mk_day[col])
    nc = nifty_context()
    for col in ("nifty_gap", "nifty_body", "nifty_prev"):
        C[col] = C["day"].map(nc.set_index("day")[col]) if nc is not None else np.nan
    base = C.strict & (C.gap_real >= 1.0) & (C.rvol >= 1.5)
    C["n_cands"] = C["day"].map(C[base].groupby("day").size()).fillna(0)
    C["log_price"] = np.log(C.entry)
    C["log_turn"] = np.log(C.avg_vol * C.pc_real)
    C["gap_atr"] = C.gap_real / C.atr20.replace(0, np.nan)
    C["month"] = [month_of(d) for d in C.day]
    say(f"  Done in {(time.time() - t0) / 60:.1f} min: {len(C):,} gap-up candidates from {C.sym.nunique():,} stocks "
        f"({bad} unreadable files)")
    return dict(C=C, PX=PX, WHY=WHY, ref_days=ref_days, files=len(files))


def load_or_scan():
    os.makedirs(OUT, exist_ok=True)
    newest = max((e.stat().st_mtime for e in os.scandir(SRC) if e.name.endswith(".csv")), default=0)
    if os.environ.get("REBUILD") != "1" and os.path.exists(CACHE) and os.path.getmtime(CACHE) >= newest:
        with open(CACHE, "rb") as f:
            d = pickle.load(f)
        say(f"  Using cached scan ({len(d['C']):,} candidates; REBUILD=1 to re-read ml_data)")
        return d
    d = scan_all()
    with open(CACHE + ".tmp", "wb") as f:
        pickle.dump(d, f, protocol=4)
    os.replace(CACHE + ".tmp", CACHE)
    return d
# ---------------------------------------------------------------- 1) replication
def bot_universe(C):
    return (C.avg_vol >= MIN_VOL) & (C.avg_vol <= MAX_VOL) & (C.entry <= MAX_PRICE)


def rule_name(r, b, T="-"):
    return f"rvol>={r:g} body>={b:g}" + ("" if T == "-" else (" EOD" if T is None else f" tgt{T:g}%"))


def bot_way(sub, T):
    """paper_bot_v2's money: Rs1L split equally over every signal of the day, each result capped at +-10%."""
    if sub.empty:
        return pd.Series(dtype=float)
    net = np.clip(sub[RAWCOL[T]].values - COST, -CAP_RET, CAP_RET)
    n = sub.groupby("day")["day"].transform("size").values
    return pd.Series(EFF / n * net / 100).groupby(sub["day"].values).sum()


def header(t):
    say("")
    say("=" * 100)
    say("  " + t)
    say("=" * 100)


def section1(C, ref_days):
    header("1) SAME RULES AS YOUR BOT -> SAME TRADES?")
    U = C[bot_universe(C) & (C.gap_bot >= 1.0)]
    logp = f"{SAI}/paper_log_v2.csv"
    if os.path.exists(logp):
        LG = pd.read_csv(logp)
        days = set(int(x) for x in LG.day.unique())
        parts = []
        for sid, r, b, T in BOT:
            m = U[U.day.isin(days) & (U.rvol >= r) & (U.body >= b)]
            parts.append(pd.DataFrame({"strategy": sid, "day": m.day.values, "sym": m.sym.astype(str).values,
                                       "raw": m[RAWCOL[T]].values}))
        O = pd.concat(parts, ignore_index=True)
        LG["sym"] = LG.sym.astype(str)
        M = LG.merge(O, on=["strategy", "day", "sym"], how="outer", indicator=True)
        both = M[M._merge == "both"]
        same = int(((both.raw_pct - both.raw).abs() <= 0.01).sum())
        say(f"  paper_log_v2.csv: {len(LG):,} trades, {dstr(min(days))} -> {dstr(max(days))}")
        say(f"  found again: {len(both):,} ({len(both) / max(len(LG), 1):.1%}) | same result (+-0.01%): {same:,} | "
            f"only in your log: {int((M._merge == 'left_only').sum()):,} | only in the replay: "
            f"{int((M._merge == 'right_only').sum()):,}")
    else:
        say("  (no paper_log_v2.csv - skipped the trade-by-trade check)")
    ref90 = set((ref_days or sorted(C.day.unique()))[-90:])
    say(f"\n  Your bot's scorecard replayed - last 90 days ({dstr(min(ref90))} -> {dstr(max(ref90))}), Rs1L split "
        f"over every signal, 0.08% cost, results capped at +-10%:")
    say(f"  {'#':>3}  {'rule':<30} {'T':>6} {'avg day':>9} {'win days':>9} {'total':>10}")
    for sid, r, b, T in BOT:
        dp = bot_way(U[U.day.isin(ref90) & (U.rvol >= r) & (U.body >= b)], T)
        say(f"  #{sid:02d}  {rule_name(r, b, T):<30} {tstat(dp):>6.2f} {rs(dp.mean() if len(dp) else 0):>9} "
            f"{(dp > 0).mean() * 100 if len(dp) else 0:>8.1f}% {rs(dp.sum()):>10}")
    say("  -> if these match your STRATEGY SCORECARD v2, the replay engine reads the data exactly like your bot.")


# ---------------------------------------------------------------- 2) the fixes, one at a time
def real_money(sub, px, why, penalty=True):
    """Rs result per trade with real fills: Rs1L split over the day's signals, spread on market fills,
    Angel One charges per order, optional upper-circuit penalty."""
    ep = sub.entry.values
    unit = EFF / sub.groupby("day")["day"].transform("size").values
    slip = np.maximum(SLIP, 0.05 / ep)
    ef = ep * (1 - slip)
    xf = np.where(why == 2, px, px * (1 + slip))
    if penalty:
        xf = np.where(why == 4, xf * (1 + LOCK_PEN), xf)
    q = np.floor(unit / ef)
    return np.where(q >= 1, q * (ef - xf) - charges(q * xf, q * ef), 0.0), q


def section2(C, PX, WHY):
    header("2) WHAT EACH REAL-WORLD FIX DOES - all 20 rules, ALL days, Rs1L split over every signal (like your bot)")
    say("  A = your bot's way   B = real gap (vs yesterday's CLOSE, not its 9:20 price)")
    say("  C = enter at 9:20 only, exit by 3:10, no -10% loss cap   D = real Angel One charges (Rs5-20 per order)")
    say(f"  E = spread: lose {SLIP * 100:.2f}% per market fill (more on cheap stocks)   "
        f"F = stuck at the upper circuit at 3:10: extra {LOCK_PEN * 100:g}% loss")
    say("  G = F + safety rule: skip a stock whose 9:20 price is at/near its upper circuit (within 0.5% of")
    say("      +2/5/10/20% above yesterday's close) or frozen there at 9:15")
    say(f"  {'#':>3} {'A bot':>10} {'B':>10} {'C':>10} {'D':>10} {'E':>10} {'F':>10} {'G strict':>10} {'T(G)':>6} "
        f"{'win days':>8} {'trades':>7} {'stuck':>5}")
    base = bot_universe(C)
    tot = np.zeros(7)
    for sid, r, b, T in BOT:
        f = base & (C.rvol >= r) & (C.body >= b)
        A = bot_way(C[f & (C.gap_bot >= 1.0)], T).sum()
        B = bot_way(C[f & (C.gap_real >= 1.0)], T).sum()
        x = EXITS.index((None, T))
        m = (f & (C.gap_real >= 1.0) & C.strict).values
        sub = C[m]
        px, why, ep = PX[m, x], WHY[m, x], sub.entry.values
        unit = EFF / sub.groupby("day")["day"].transform("size").values
        Cc = float(np.sum(unit * ((ep - px) / ep * 100 - COST) / 100))
        q = np.floor(unit / ep)
        Dd = float(np.sum(np.where(q >= 1, q * (ep - px) - charges(q * px, q * ep), 0)))
        E, _ = real_money(sub, px, why, penalty=False)
        F, _ = real_money(sub, px, why)
        g = m & ~C.near_uc.values
        G, qg = real_money(C[g], PX[g, x], WHY[g, x])
        dpG = pd.Series(G).groupby(C.day.values[g]).sum()
        vals = [A, B, Cc, Dd, float(E.sum()), float(F.sum()), float(G.sum())]
        tot += vals
        say(f"  #{sid:02d} " + " ".join(f"{rs(v):>10}" for v in vals) + f" {tstat(dpG):>6.2f} "
            f"{(dpG > 0).mean() * 100 if len(dpG) else 0:>7.1f}% {int((qg >= 1).sum()):>7} "
            f"{int((WHY[g, x] == 4).sum()):>5}")
    say(f"  all " + " ".join(f"{rs(v):>10}" for v in tot))
    say("  T >= 2 means the edge is probably real; below 2 it could be luck. 'stuck' = trades still frozen at the")
    say("  upper circuit at 3:10 (you can't buy back a short when nobody is selling).")
    return tot


# ---------------------------------------------------------------- 3) every combo, strict
def build_net(C, PX, WHY):
    """Net % per trade for all 25 exits: spread on market fills (stops pay double, targets are limit orders),
    Angel One charges for a Rs50,000 order, upper-circuit penalty."""
    n = len(C)
    NET, XF = np.empty(PX.shape, np.float32), np.empty(PX.shape)
    epa = C.entry.values
    EF = epa * (1 - np.maximum(SLIP, 0.05 / epa))
    for a in range(0, n, 40000):
        b = min(n, a + 40000)
        ep, why = epa[a:b, None], WHY[a:b]
        slip = np.maximum(SLIP, 0.05 / ep)
        mult = np.where(why == 2, 0.0, np.where((why == 1) | (why == 3), 2.0, 1.0))
        ef = ep * (1 - slip)
        xf = PX[a:b] * (1 + mult * slip)
        xf = np.where(why == 4, xf * (1 + LOCK_PEN), xf)
        NET[a:b] = (ef - xf) / ef * 100 - charges(50000.0 / ef * xf, 50000.0) / 500.0
        XF[a:b] = xf
    return NET, EF, XF


def topk_rows(C, mask, key):
    sub = C.loc[mask, ["day", key]].sort_values(["day", key], ascending=[True, False], kind="mergesort")
    return sub.index.values[(sub.groupby("day").cumcount() < K).values]


def stats(net, days):
    net = np.asarray(net, float)
    if len(net) == 0:
        return dict(n=0, win=0, avg=0, pf=0, t=0, total=0, mpos=0, dr=pd.Series(dtype=float))
    dr = pd.Series(net).groupby(np.asarray(days)).mean()
    pos, neg = net[net > 0].sum(), -net[net < 0].sum()
    mo = dr.groupby([month_of(x) for x in dr.index]).sum()
    return dict(n=len(net), win=(net > 0).mean() * 100, avg=net.mean(), pf=pos / neg if neg > 0 else 99.0,
                t=tstat(dr), total=dr.sum() * EFF / 100, mpos=(mo > 0).mean() * 100, dr=dr)


def stat_line(name, s):
    return (f"  {name:<52} {s['n']:>6} {s['win']:>6.1f}% {s['avg']:>+7.2f}% {s['pf']:>5.2f} {s['t']:>6.2f} "
            f"{s['mpos']:>5.0f}% {rs(s['total']):>10}")


STAT_HDR = (f"  {'':<52} {'trades':>6} {'win':>7} {'avg net':>8} {'PF':>5} {'T':>6} {'+mon':>6} {'Rs1L acct':>10}")


def section3(C, NET):
    header(f"3) EVERY ENTRY RULE x EVERY STOP/TARGET - strict, ALL days, best {K} gap-ups a day by volume surge")
    filters = sorted(set((r, b) for _, r, b, _ in BOT))
    base = bot_universe(C) & C.strict & ~C.near_uc & (C.gap_real >= 1.0)
    combos, cols = [], {}
    for r, b in filters:
        rows = topk_rows(C, base & (C.rvol >= r) & (C.body >= b), "rvol")
        for x in range(len(EXITS)):
            s = stats(NET[rows, x], C.day.values[rows])
            combos.append(dict(r=r, b=b, x=x, rows=rows, s=s, name=f"{rule_name(r, b)} | {exit_name(x)}"))
            cols[len(combos) - 1] = s["dr"]
    RD = pd.DataFrame(cols).sort_index()
    say(f"  {len(combos)} combos. Net = after spread, Angel One charges (Rs50K order) and upper-circuit penalty.")
    say("  CAREFUL: the best of 250 on the same data is partly luck - section 4 is the honest test.")
    say(STAT_HDR)
    for c in sorted(combos, key=lambda c: -c["s"]["t"])[:10]:
        say(stat_line(c["name"], c["s"]))
    say("  ... and your bot's own 20 rules done strictly (no stop, its own target):")
    for sid, r, b, T in BOT:
        c = next(c for c in combos if c["r"] == r and c["b"] == b and c["x"] == EXITS.index((None, T)))
        say(stat_line(f"#{sid:02d} {rule_name(r, b, T)}", c["s"]))
    return combos, RD


# ---------------------------------------------------------------- 4) walk-forward combo choice
def section4(C, NET, EF, XF, combos, RD):
    header(f"4) WALK-FORWARD: each month, pick the best combo using ONLY earlier months, then trade that month")
    mon = np.array([month_of(x) for x in RD.index])
    ms = sorted(set(mon))
    rows_m = C.month.values
    picks, log = [], []
    for mi in range(MIN_MONTHS, len(ms)):
        tr = RD[mon < ms[mi]]
        n, mu, sd = tr.notna().sum(), tr.mean(), tr.std(ddof=1)
        T = mu / (sd / np.sqrt(n))
        ok = (n >= 20) & (T >= 2.0) & (mu > 0)
        if not ok.any():
            log.append((ms[mi], None, 0))
            continue
        j = int(T[ok].idxmax())
        c = combos[j]
        rows = c["rows"][rows_m[c["rows"]] == ms[mi]]
        log.append((ms[mi], j, len(rows)))
        picks.append(pd.DataFrame({"i": rows, "x": c["x"], "combo": c["name"]}))
    if not picks:
        say("  No month had a combo with T >= 2 in its past - nothing to trade.")
        return None
    P = pd.concat(picks, ignore_index=True)
    P["net"] = NET[P.i.values, P.x.values]
    P["day"] = C.day.values[P.i.values]
    s = stats(P.net.values, P.day.values)
    traded = sum(1 for _, j, _ in log if j is not None)
    say(f"  tested {len(log)} months ({mstr(log[0][0])} -> {mstr(log[-1][0])}), traded {traded}, sat out "
        f"{len(log) - traded} (no combo good enough)")
    say(STAT_HDR)
    say(stat_line("walk-forward pick (honest, out-of-sample)", s))
    fav = pd.Series([combos[j]["name"] for _, j, _ in log if j is not None]).value_counts().head(5)
    say("  most-picked combos: " + " ; ".join(f"{k} ({v} mo)" for k, v in fav.items()))
    return finish_trades(C, EF, XF, P, "walk-forward"), s


def finish_trades(C, EF, XF, P, method):
    i, x = P.i.values, P.x.values
    return pd.DataFrame({"method": method, "day": C.day.values[i], "date": [dstr(d) for d in C.day.values[i]],
                         "sym": C.sym.astype(str).values[i], "entry": C.entry.values[i], "ef": EF[i],
                         "xf": XF[i, x], "net": P.net.values, "exit": [exit_name(k) for k in x],
                         "turn": C.avg_vol.values[i] * C.entry.values[i],
                         "p": P["p"].values if "p" in P else np.nan}).sort_values(["day", "sym"])
# ---------------------------------------------------------------- 5) ML
def model():
    try:
        from sklearn.ensemble import HistGradientBoostingClassifier
    except ImportError:                                            # scikit-learn older than 1.0
        from sklearn.experimental import enable_hist_gradient_boosting  # noqa: F401
        from sklearn.ensemble import HistGradientBoostingClassifier
    return HistGradientBoostingClassifier(max_iter=150, learning_rate=0.05, max_leaf_nodes=15, min_samples_leaf=100,
                                          l2_regularization=1.0, early_stopping=False, random_state=0)


def gate(s, base=None):
    checks = [(s["n"] >= GATE["trades"], f"trades {s['n']}>={GATE['trades']}"),
              (s["pf"] >= GATE["pf"], f"PF {s['pf']:.2f}>={GATE['pf']}"),
              (s["t"] >= GATE["t"], f"T {s['t']:.2f}>={GATE['t']}"),
              (s["avg"] >= GATE["avg"], f"avg {s['avg']:+.2f}%>=+{GATE['avg']}%"),
              (s["mpos"] >= GATE["months"] * 100, f"green months {s['mpos']:.0f}%>={GATE['months'] * 100:.0f}%")]
    if base is not None:
        checks.append((s["total"] > base["total"], "beats no-ML"))
    ok = all(c for c, _ in checks)
    say("  GATE: " + ("PASS" if ok else "FAIL") + " | " + " | ".join(("ok " if c else "NO ") + t for c, t in checks))
    return ok


def section5(C, NET, EF, XF):
    header(f"5) ML: learns WHICH gap-ups to short - re-trained every month on earlier months only, max {K} a day")
    U = (C.strict & ~C.near_uc & (C.gap_real >= 1.0) & (C.rvol >= 1.5) & (C.body >= 0) & (C.avg_vol >= MIN_VOL)
         & (C.entry <= 5000)).values
    idx = np.flatnonzero(U)
    if len(idx) < 1000:
        say(f"  Only {len(idx)} candidates - too few for ML.")
        return None
    X = C[FEATS].values[idx].astype(np.float32)
    mon, day, rv = C.month.values[idx], C.day.values[idx], C.rvol.values[idx]
    ms = sorted(set(mon))
    picks, base, allp = [], [], []
    for mi in range(MIN_MONTHS, len(ms)):
        tr, te = mon < ms[mi], mon == ms[mi]
        if tr.sum() < 500 or not te.any():
            continue
        ntr = NET[idx[tr]]
        x = int(np.nanargmax(np.nanmean(ntr, axis=0)))           # exit that worked best in the past
        y = (ntr[:, x] > 0).astype(int)
        dtr = day[tr]
        a = dtr <= np.quantile(dtr, 0.8)
        if y.min() == y.max() or a.all() or y[a].min() == y[a].max():
            continue
        thr = float(np.quantile(model().fit(X[tr][a], y[a]).predict_proba(X[tr][~a])[:, 1], 1 - KEEP_FRAC))
        p = model().fit(X[tr], y).predict_proba(X[te])[:, 1]
        T_ = pd.DataFrame({"i": idx[te], "day": day[te], "p": p, "rv": rv[te], "x": x})
        picks.append(T_[T_.p >= thr].sort_values(["day", "p"], ascending=[True, False]).groupby("day").head(K))
        base.append(T_.sort_values(["day", "rv"], ascending=[True, False]).groupby("day").head(K))
        allp.append(T_)
        print(f"    {mstr(ms[mi])}: learned from {int(tr.sum()):,} earlier gap-ups | exit: {exit_name(x)} | "
              f"picked {len(picks[-1])} of {int(te.sum())}", flush=True)
    if not picks:
        say("  Not enough history to train.")
        return None
    P, B, A = (pd.concat(z, ignore_index=True) for z in (picks, base, allp))
    for D in (P, B, A):
        D["net"] = NET[D.i.values, D.x.values]
    sP, sB = stats(P.net.values, P.day.values), stats(B.net.values, B.day.values)
    say(f"  tested {len(allp)} months ({mstr(min(A.day.map(month_of)))} -> {mstr(max(A.day.map(month_of)))})")
    say(STAT_HDR)
    say(stat_line("ML picks (honest, out-of-sample)", sP))
    say(stat_line(f"no ML: top {K} by volume surge, same exit", sB))
    g = A.assign(grp=pd.qcut(A.p.rank(method="first"), 5, labels=False)).groupby("grp").net.mean()
    say("  Does the ML's score mean anything? Avg net of ALL out-of-sample gap-ups, lowest -> highest score: "
        + " | ".join(f"{v:+.2f}%" for v in g.values))
    ex = np.nanmean(NET[P.i.values], axis=0)
    say("  Exits that would have suited the ML's picks best (hindsight, info only): "
        + " ; ".join(f"{exit_name(k)} {ex[k]:+.2f}%" for k in np.argsort(-ex)[:3]))
    ok = gate(sP, sB)
    if ok:
        nall = NET[idx]
        x = int(np.nanargmax(np.nanmean(nall, axis=0)))
        y = (nall[:, x] > 0).astype(int)
        a = day <= np.quantile(day, 0.8)
        thr = float(np.quantile(model().fit(X[a], y[a]).predict_proba(X[~a])[:, 1], 1 - KEEP_FRAC))
        os.makedirs(MOD, exist_ok=True)
        with open(f"{MOD}/model_candidate.pkl", "wb") as f:
            pickle.dump(dict(model=model().fit(X, y), thr=thr, exit=EXITS[x], feats=FEATS, k=K,
                             made=time.strftime("%Y-%m-%d %H:%M"), oos={k: v for k, v in sP.items() if k != "dr"}), f)
        say(f"  saved {MOD}/model_candidate.pkl (no bot uses it until you switch it on)")
    return finish_trades(C, EF, XF, P, "ml"), sP, sB, ok


# ---------------------------------------------------------------- 6) amounts
def run_tier(groups, cap, lev):
    eq = peak = cap
    maxdd = worst = fees = gw = 0.0
    taken = skipped = 0
    for g in groups:
        start, pnl = eq, 0.0
        if start <= 0:
            break
        for ef, xf, turn in g:
            q = math.floor(min(start * lev / len(g), LIQ_CAP * turn) / ef)
            if q < 1:
                skipped += 1
                continue
            gross = q * (ef - xf)
            c = float(charges(q * xf, q * ef))
            pnl += gross - c
            fees += c
            gw += max(gross, 0.0)
            taken += 1
        eq += pnl
        worst = min(worst, pnl / start)
        peak = max(peak, eq)
        maxdd = max(maxdd, (peak - eq) / peak if peak > 0 else 0.0)
    return dict(end=eq, ret=eq / cap - 1, dd=maxdd, worst=worst, fees=fees, taken=taken, skipped=skipped,
                share=fees / gw if gw > 0 else float("nan"))


def section6(T, title):
    header(f"6) AMOUNTS - the same out-of-sample trades ({title}), different accounts, compounding daily")
    say(f"  max {K} trades a day, equal share x leverage each, an order never above {LIQ_CAP * 100:g}% of the stock's "
        f"usual first-5-min turnover, real charges + spread")
    groups = [list(zip(g.ef.values, g.xf.values, g.turn.values)) for _, g in T.groupby("day", sort=True)]
    say(f"  {'start':>8} {'lev':>5} {'trades':>7} {'end balance':>12} {'return':>8} {'worst day':>10} "
        f"{'max drawdown':>13} {'charges':>10} {'charges/gross wins':>19}")
    for cap in TIERS:
        for lev in LEVS:
            r = run_tier(groups, cap, lev)
            share = f"{r['share'] * 100:.0f}%" if r["share"] == r["share"] else "-"
            note = f"  ({r['skipped']} skipped: too small)" if r["skipped"] else ""
            say(f"  {rs(cap):>8} {lev:>4g}x {r['taken']:>7} {rs(r['end']):>12} {r['ret'] * 100:>+7.1f}% "
                f"{r['worst'] * 100:>+9.1f}% {-r['dd'] * 100:>+12.1f}% {rs(r['fees']):>10} {share:>19}{note}")
        say("")
    say("  5x only works if Angel One allows 5x INTRADAY SHORT on that stock - many small caps allow less, or none.")


# ---------------------------------------------------------------- main
def main():
    from datetime import datetime
    from zoneinfo import ZoneInfo
    t0 = time.time()
    say("=" * 100)
    say(f"  GAP-UP SHORT - STRICT REPLAY | {datetime.now(ZoneInfo('Asia/Kolkata')):%Y-%m-%d %H:%M} IST | "
        f"read-only, no orders")
    say(f"  spread {SLIP * 100:.2f}% per fill | upper-circuit penalty {LOCK_PEN * 100:g}% | max {K} trades a day | "
        f"first {MIN_MONTHS} months only for learning")
    say("=" * 100)
    d = load_or_scan()
    C, PX, WHY = d["C"], d["PX"], d["WHY"]
    C["near_uc"] = C.frozen0 | (C.band_room < 0.5)
    say(f"  Data: {C.sym.nunique():,} stocks had gap-ups | {dstr(C.day.min())} -> {dstr(C.day.max())} | "
        f"{C.day.nunique():,} trading days | {len(C):,} gap-up candidates")
    section1(C, d["ref_days"])
    tot = section2(C, PX, WHY)
    NET, EF, XF = build_net(C, PX, WHY)
    combos, RD = section3(C, NET)
    wf = section4(C, NET, EF, XF, combos, RD)
    ml = section5(C, NET, EF, XF)
    runs = ([(wf[0], wf[1], "walk-forward combo")] if wf else []) + ([(ml[0], ml[1], "ML picks")] if ml else [])
    if runs:
        best = max(runs, key=lambda z: z[1]["t"])
        section6(best[0], best[2])
        pd.concat([z[0] for z in runs], ignore_index=True).to_csv(f"{OUT}/gapshort_oos_trades.csv", index=False)
    header("IN SIMPLE WORDS")
    say(f"  - Your 20 rules added up, your bot's way, all days: {rs(tot[0])}. Same rules done honestly: {rs(tot[5])}"
        f" (with the upper-circuit safety rule: {rs(tot[6])}).")
    if not wf:
        say("  - Choosing a combo each month from the past only: no month had a combo good enough to trade.")
    else:
        say(f"  - Choosing a combo each month from the past only: {wf[1]['n']} trades, T {wf[1]['t']:.2f}, "
            f"avg {wf[1]['avg']:+.2f}% per trade, {rs(wf[1]['total'])} on a Rs1L account.")
    if not ml:
        say("  - ML: not enough history to train and test it.")
    else:
        say(f"  - ML picking {K} gap-ups a day: {ml[1]['n']} trades, T {ml[1]['t']:.2f}, avg {ml[1]['avg']:+.2f}% "
            f"per trade, {rs(ml[1]['total'])} on a Rs1L account -> gate {'PASSED' if ml[3] else 'FAILED'}.")
    say("  - T below 2 = could be luck. Nothing here places orders; keep \"live\": false until a gate passes AND")
    say("    a few weeks of paper trading agree.")
    say(f"\n  Done in {(time.time() - t0) / 60:.1f} min | report: {OUT}/gapshort_report.txt | trades: "
        f"{OUT}/gapshort_oos_trades.csv")
    with open(f"{OUT}/gapshort_report.txt", "w") as f:
        f.write("\n".join(LINES) + "\n")


if __name__ == "__main__":
    main()
