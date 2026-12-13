#!/usr/bin/env python3
"""
paper_trader.py - LIVE PAPER trading of the frozen gap-up SHORT recipe   (v1.5, 2026-10-25)

PAPER ONLY: it never places an order (it does not even load Angel One).
The frozen recipe (data/trades/final_recipe.json, made by final_check.py):
  1. SHORT the ML's best gap-up at 9:20 (old 27 factors, top 6%, max 1 a day)
  2. exit = the exit that did best on the ML's own earlier trades
  3. skip gaps above 4%
  4. pause after 2 losses in a row (paused picks are followed on paper; a paper win restarts)
live:    8:30 get ready (this month's model, every stock's history) -> wait for your Kite login ->
         price snapshot of every stock at 9:14:40 and 9:20 (Kite, 500 per call) -> the same 27 factors and the
         same model as the backtest -> pick -> paper short at the real bid -> watch it until stop / target / 3:10
         -> trade card in data/paper/cards/ (and Telegram if telegram.json works)
evening: once collect.py has today's candles: the backtest on today's real candles -> same pick? same result?
test:    safe any time: replays the live code on the last 25 days of real candles (it must pick the same
         stocks as the backtest), checks Kite + Telegram, prints the cron lines
cron:    adds the two cron lines (8:30 live, 18:30 evening, India time, Mon-Fri); your other cron jobs stay
v1.2:    a 5% safety stop on the exit that has no stop ("no stop + target 5%" -> "stop 5% + target 5%").
         The rest of the market (BSE-only stocks in bse/ml_data, NSE stocks missing from ml_data in nse_new/ml_data,
         kept up to date by kite_history.py --daily) is scanned at 9:20 as a SEPARATE list: same model, same cut,
         its real bid-ask spreads saved; its best stock above the cut is a paper "side pick" (journal_side.csv,
         result in the evening check). The main pick and its test stay exactly as before.
v1.3:    paper size per trade from data/paper/size.txt (one number; default Rs20,000, was Rs50,000). The
         backtest keeps its Rs50,000 charges (recipe frozen), so live results at Rs20,000 come out ~0.14% lower.
v1.4:    research only, no trading change: the full order book of every stock in the 9:14 and 9:20 snapshots
         (total buy/sell quantity, the 5 best bids and asks with quantity and orders, VWAP, price limits) is saved
         after the card to data/paper/depth/depth_<date>_<time>_<n|x>.csv.gz (n = main list, x = extra list).
v1.5:    from November 2026 the exit is always 'no stop + target 5%' + the 5% safety stop (= stop 5% + target 5%)
         instead of the monthly choice, live and in the backtest (user 2026-10-25, after more_check).
    python3 paper_trader.py test | cron | live | evening | report
"""
import os, sys, json, time, fcntl, warnings
from datetime import datetime, date, timedelta
from zoneinfo import ZoneInfo
import numpy as np
import pandas as pd

warnings.filterwarnings("ignore")
SAI = os.environ.get("SAI", "/root/sai")
sys.path.insert(0, SAI)
import gapshort_replay as GR

IST = ZoneInfo("Asia/Kolkata")
OUT = f"{SAI}/data/paper"
JOURNAL = f"{OUT}/journal.csv"
SETTINGS = f"{OUT}/settings.json"
RECIPE = f"{SAI}/data/trades/final_recipe.json"
FROZEN = ["SHORT the ML's best gap-up at 9:20 (old 27 factors, top ~6%, max 1 a day)",
          "exit: the one that did best on the ML's own earlier trades", "skip gaps above 4%",
          "pause after 2 losses in a row"]
SX = [(None, 5.0), ("b0", None), ("b0", 5.0), (3.0, None)]       # the 4 exits the ML chooses from (factor_lab.SX)
Q, GAP_MAX, N_LOSS, MIN_PAST = 0.06, 4.0, 2, 30
LOCK_FROM = 2026 * 12 + 10                         # v1.5: from Nov 2026 the exit is always SX[0]
def paper_size(default=20000.0):
    """v1.3: paper size per trade (Rs) from data/paper/size.txt - one number; default Rs20,000."""
    try:
        v = float(open(f"{SAI}/data/paper/size.txt").read().split()[0].replace(",", ""))
        return v if 1000 <= v <= 1e7 else default
    except Exception:
        return default


SIZE, POLL = paper_size(), 5
SAFETY = float(os.environ.get("SAFETY", "5"))      # v1.2: % safety stop for the exit that has no stop (0 = off)
SIDE = [("BSE", f"{SAI}/bse/ml_data"), ("NSE", f"{SAI}/nse_new/ml_data")]   # v1.2: the rest of the market
SIDE_KEYS = f"{SAI}/data/market/side_keys.json"
SIDE_J = f"{OUT}/journal_side.csv"
DEPTH_DIR, DEPTH = f"{OUT}/depth", []              # v1.4: order books of today's snapshots, saved after the card
DCOLS = (["buyq", "sellq"] + [f"{s}{k}{i}" for s in "ba" for k in "pqo" for i in range(1, 6)] +
         ["ltp", "vol", "vwap", "open", "high", "low", "ucl", "lcl", "ltt"])
SCOLS = ["nbars_all", "nb_all", "nb", "a", "pcb", "pcr", "last_day", "dc1", "dc2", "dc6", "dc21", "dh1", "dl1",
         "atr20", "hi20", "lo20"]
BCOLS = ["o0", "h0", "l0", "c0", "v0", "ep", "bar1"]
JCOLS = ["date", "status", "stock", "ml_score", "cut", "candidates", "gap_%", "volume_x", "candle_%", "entry_time",
         "entry_price", "bid", "ask", "spread_%", "entry_fill", "exit_rule", "stop", "target", "exit_time",
         "exit_reason", "exit_fill", "net_%", "net_rs", "eq_series", "circuit_room_%", "surveillance", "data_check",
         "vol_mode", "snap_secs", "bt_stock", "bt_status", "bt_net_%", "bt_same_stock_%", "same_pick", "notes",
         "safety_stop"]
SJCOLS = ["date", "stocks", "quoted", "gapups", "candidates", "best", "best_score", "cut", "pick", "score", "gap_%",
          "volume_x", "candle_%", "entry_time", "entry_price", "bid", "ask", "spread_%", "entry_fill", "exit_rule",
          "stop", "target", "prev_close", "exit_time", "exit_reason", "exit_fill", "net_%", "net_rs", "nse_pick",
          "nse_score", "beats_nse", "nse_gapup_spread_%", "side_gapup_spread_%", "notes"]


def now():
    return datetime.now(IST)


def nap(sec):
    time.sleep(sec)


def log(s=""):
    print(f"{now():%H:%M:%S} {s}", flush=True)


def dnum(d):
    return (d - date(1970, 1, 1)).days


def at(h, m, s=0):
    return now().replace(hour=h, minute=m, second=s, microsecond=0)


def sleep_until(t):
    while True:
        left = (t - now()).total_seconds()
        if left <= 0:
            return
        nap(min(left, 20))


def xname(x):
    return GR.exit_name(GR.EXITS.index(SX[x]))


def f2(x, nd=2):
    try:
        return "" if x is None or x != x else f"{float(x):.{nd}f}"
    except (TypeError, ValueError):
        return str(x)


# ---------------------------------------------------------------- Telegram (optional, never stops the run)
def tg(text):
    try:
        import requests
        d = json.load(open(f"{SAI}/telegram.json"))
        flat = {}

        def walk(x):
            if isinstance(x, dict):
                for k, v in x.items():
                    if isinstance(v, (dict, list)):
                        walk(v)
                    else:
                        flat.setdefault(str(k).lower(), v)
            elif isinstance(x, list):
                for v in x:
                    walk(v)
        walk(d)
        tok = next((str(v) for k, v in flat.items() if "token" in k and ":" in str(v)), None)
        chat = next((v for k, v in flat.items() if "chat" in k and str(v).strip()), None)
        if not tok or chat is None:
            return False
        r = requests.post(f"https://api.telegram.org/bot{tok}/sendMessage", data={"chat_id": chat, "text": text[:4000]},
                          timeout=15)
        return bool(r.ok)
    except Exception:
        return False


def recipe_problem():
    try:
        r = json.load(open(RECIPE))
    except Exception:
        return f"{RECIPE} not found - run final_check.py first"
    if r.get("recipe") != FROZEN or r.get("exits") != "own4" or not r.get("pause"):
        return ("final_recipe.json is not the recipe this paper trader was built for:\n      "
                + "\n      ".join(r.get("recipe", [])))
    return None


# ---------------------------------------------------------------- the recipe on past data (same as final_check.py)
def month_fit(X, SN, day, mon, M):
    """Model, top-6% cut and default exit for month M, learned from earlier months only (= improve_lab.wf)."""
    tr = mon < M
    if tr.sum() < 500:
        return None
    ntr = SN[tr]
    x = int(np.nanargmax(np.nanmean(ntr, axis=0)))
    a = day[tr] <= np.quantile(day[tr], 0.8)
    y = (ntr[:, x] > 0).astype(int)
    if y.min() == y.max() or a.all() or y[a].min() == y[a].max():
        return None
    pc = GR.model().fit(X[tr][a], y[a]).predict_proba(X[tr][~a])[:, 1]
    return dict(model=GR.model().fit(X[tr], y), thr=float(np.quantile(pc, 1 - Q)), x=x)


def pause_run(net):
    """Your loop rule: after 2 losses in a row stop trading; follow the picks on paper; a paper win restarts."""
    live, losses, keep = True, 0, np.zeros(len(net), bool)
    for j, v in enumerate(net):
        if live:
            keep[j] = True
            losses = 0 if v > 0 else losses + 1
            if losses >= N_LOSS:
                live = False
        elif v > 0:
            live, losses = True, 0
    return keep, live, losses


def backtest():
    d0 = GR.load_or_scan()
    C, PX, WHY = d0["C"], d0["PX"], d0["WHY"]
    C["near_uc"] = C.frozen0 | (C.band_room < 0.5)
    U = (C.strict & (C.gap_real >= 1.0) & (C.rvol >= 1.5) & (C.avg_vol >= GR.MIN_VOL) & (C.entry <= 5000)).values
    NETS, _, _ = GR.build_net(C, PX, WHY)
    I = np.flatnonzero(U & ~C.near_uc.values)
    day, mon = C.day.values[I], C.month.values[I]
    SN = NETS[I][:, [GR.EXITS.index(x) for x in SX]].astype(float)
    X = C[GR.FEATS].values[I].astype(np.float32)
    log(f"backtest of the frozen recipe: {len(I):,} gap-ups, re-training the model month by month ...")
    p, thr, xb = np.full(len(I), np.nan), np.full(len(I), np.nan), np.full(len(I), -1)
    ms = sorted(set(mon))
    models = {}
    for M in ms[GR.MIN_MONTHS:]:
        te = mon == M
        mm = month_fit(X, SN, day, mon, M)
        if mm is None:
            continue
        models[M] = mm
        p[te] = mm["model"].predict_proba(X[te])[:, 1]
        thr[te], xb[te] = mm["thr"], mm["x"]
    ok = C.gap_real.values[I] <= GAP_MAX
    idx = np.flatnonzero(~np.isnan(p) & (p >= thr) & ok)
    idx = idx[np.lexsort((-p[idx], day[idx]))]
    pk = idx[np.r_[True, day[idx][1:] != day[idx][:-1]]] if len(idx) else idx
    xs = np.array([own_exit(pk, SN, mon, mon[i], xb[i]) for i in pk], int)
    net = SN[pk, xs] if len(pk) else np.zeros(0)
    keep, _, _ = pause_run(net)
    return dict(C=C, I=I, day=day, mon=mon, SN=SN, X=X, p=p, thr=thr, xb=xb, pk=pk, xs=xs, net=net, keep=keep,
                models=models, syms=C.sym.astype(str).values[I])


def own_exit(pk, SN, mon, M, default):
    if M >= LOCK_FROM:                              # v1.5: fixed exit from November 2026
        return 0
    past = pk[mon[pk] < M]
    return int(np.nanargmax(np.nanmean(SN[past], axis=0))) if len(past) >= MIN_PAST else int(default)


def for_month(B, M):
    """What the recipe uses in month M: model + cut + exit rule (all from earlier months only)."""
    mm = B["models"].get(M) or month_fit(B["X"], B["SN"], B["day"], B["mon"], M)
    if mm is None:
        raise SystemExit("not enough history to train the model")
    return dict(mm, xo=own_exit(B["pk"], B["SN"], B["mon"], M, mm["x"]))


def pause_before(B, Dn):
    m = B["day"][B["pk"]] < Dn
    _, live, losses = pause_run(B["net"][m])
    return live, losses


# ---------------------------------------------------------------- every stock's history -> today's 27 factors
def stock_files():
    return sorted(f[:-4] for f in os.listdir(GR.SRC) if f.endswith(".csv") and not any(x in f for x in GR.EXCLUDE))


def side_items():
    """v1.2: the rest of the market - every BSE-only / new NSE stock with a history file -> ('BSE:XYZ', path)."""
    main, out = set(stock_files()), []
    for ex, folder in SIDE:
        if not os.path.isdir(folder):
            continue
        for f in sorted(os.listdir(folder)):
            s = f[:-4]
            if (f.endswith(".csv") and s != "NIFTYBEES" and not any(x in f for x in GR.EXCLUDE)
                    and not (ex == "NSE" and s in main)):
                out.append((f"{ex}:{s}", f"{folder}/{f}"))
    return out


def side_path(key):
    ex, s = key.split(":", 1)
    return f"{dict(SIDE)[ex]}/{s}.csv"


def states(days, with_bars=False, items=None):
    """For each day D: what each stock looked like BEFORE D (the numbers gapshort_replay uses). with_bars=True also
    returns each stock's real 9:15 candle and 9:20 open on D, to replay the live code on past days.
    items: (name, file) pairs to read instead of ml_data (v1.2: the rest of the market)."""
    S, BQ = {D: [] for D in days}, {D: [] for D in days}
    files = [(s, f"{GR.SRC}/{s}.csv") for s in stock_files()] if items is None else items
    t0 = time.time()
    for n, (sym, path) in enumerate(files, 1):
        try:
            day, bar, o, h, l, c, v = GR.read_bars(path)
        except Exception:
            continue
        if len(day) < 50:
            continue
        st = np.flatnonzero(np.r_[True, day[1:] != day[:-1]])
        en = np.r_[st[1:], len(day)]
        dd = day[st]
        dh, dl, dc = np.maximum.reduceat(h, st), np.minimum.reduceat(l, st), c[en - 1]
        b0d = np.flatnonzero(bar[st] == 0)
        b0i = st[b0d]
        for D in days:
            k = int(np.searchsorted(dd, D, "left"))                 # days before D
            nb = int(np.searchsorted(b0d, k, "left"))                # ... of them with a 9:15 candle
            if k < 20 or nb < 20:
                continue
            alls = (len(day), len(b0d)) if with_bars else (int(en[k - 1]) + 75, nb + 1)
            S[D].append((sym,) + alls + (nb, float(np.mean(v[b0i[nb - 20:nb]])), float(c[b0i[nb - 1]]),
                                          float(dc[k - 1]), int(dd[k - 1]), dc[k - 1], dc[k - 2], dc[k - 6],
                                          dc[k - 21] if k >= 21 else np.nan, dh[k - 1], dl[k - 1],
                                          float(np.mean((dh[k - 20:k] - dl[k - 20:k]) / dc[k - 20:k])) * 100,
                                          float(dh[k - 20:k].max()), float(dl[k - 20:k].min())))
            if with_bars and k < len(dd) and dd[k] == D and bar[st[k]] == 0 and st[k] + 1 < en[k]:
                i0 = st[k]
                BQ[D].append((sym, o[i0], h[i0], l[i0], c[i0], v[i0], o[i0 + 1], bool(bar[i0 + 1] == 1)))
        if n % 500 == 0:
            log(f"  read {n:,} of {len(files):,} stock files ({time.time() - t0:.0f} s)")
    S = {D: pd.DataFrame(r, columns=["sym"] + SCOLS).set_index("sym") for D, r in S.items()}
    BQ = {D: pd.DataFrame(r, columns=["sym"] + BCOLS).set_index("sym") for D, r in BQ.items()}
    return S, BQ


def live_rows(S, BQ, Dn):
    """Today's gap-up candidates with the 27 factors, built exactly like gapshort_replay.scan_stock + scan_all.
    S: each stock before today; BQ: today's first 5-min candle (o0 h0 l0 c0 v0) and the 9:20 price (ep)."""
    T = S.join(BQ, how="inner")
    T = T[(T.o0 > 0) & (T.c0 > 0) & (T.h0 >= T.l0) & (T.nbars_all >= 300) & (T.nb_all >= 22)]
    gr = (T.o0 - T.pcr) / T.pcr * 100
    gb = (T.o0 - T.pcb) / T.pcb * 100
    body = (T.c0 - T.o0) / T.o0 * 100
    liq = (T.nb >= 20) & (T.a >= 20000)
    g32, b32 = gr[liq].astype(np.float32), body[liq].astype(np.float32)
    mk = dict(mkt_gap=g32.median(), mkt_body=b32.median(), mkt_up=float((g32 >= 1).mean()),
              mkt_dn=float((g32 <= -1).mean()), n_stocks=int(liq.sum()))
    rv = T.v0 / T.a
    sel = (T.nb >= 21) & ((gb >= 1.0) | (gr >= 1.0)) & (T.a >= 20000) & (rv >= 1.0) & (T.ep > 0)
    R = T[sel].copy()
    gr, gb, body, rv = gr[sel], gb[sel], body[sel], rv[sel]
    o0, h0, l0, c0, ep, pcr = R.o0, R.h0, R.l0, R.c0, R.ep, R.pcr
    R["gap_bot"], R["gap_real"], R["rvol"], R["body"], R["entry"], R["avg_vol"] = gb, gr, rv, body, ep, R.a
    R["dsince"] = Dn - R.last_day
    R["strict"] = R.bar1.astype(bool) & (R.dsince <= 5)
    R["pc_real"] = pcr
    R["rng0"] = (h0 - l0) / o0 * 100
    R["pos0"] = np.where(h0 > l0, (c0 - l0) / (h0 - l0).where(h0 > l0, 1.0), 0.5)
    R["evh"] = (ep / h0 - 1) * 100
    R["prev_ret"] = (R.dc1 / R.dc2 - 1) * 100
    R["prev_rng"] = (R.dh1 - R.dl1) / R.dc1 * 100
    R["ret5"] = (R.dc1 / R.dc6 - 1) * 100
    R["ret20"] = (R.dc1 / R.dc21 - 1) * 100
    R["dhi"] = (o0 / R.hi20 - 1) * 100
    R["dlo"] = (o0 / R.lo20 - 1) * 100
    R["dow"] = float((Dn + 3) % 7)
    dist = np.column_stack([np.abs(h0 / pcr - 1 - b) for b in GR.BANDS]).min(axis=1) if len(R) else np.zeros(0)
    R["frozen0"] = (h0 == l0).values & (dist <= 0.004)
    room = np.column_stack([np.where(pcr * (1 + b) >= ep * 0.9995, (pcr * (1 + b) / ep - 1) * 100, np.inf)
                            for b in GR.BANDS]).min(axis=1) if len(R) else np.zeros(0)
    R["band_room"] = np.where(np.isinf(room), np.nan, room)
    for k in ("mkt_gap", "mkt_up", "mkt_dn", "mkt_body"):
        R[k] = mk[k]
    nf = dict(nifty_gap=np.nan, nifty_body=np.nan, nifty_prev=np.nan)
    if "NIFTYBEES" in S.index and "NIFTYBEES" in BQ.index:
        s, b = S.loc["NIFTYBEES"], BQ.loc["NIFTYBEES"]
        nf = dict(nifty_gap=(b.o0 / s.pcr - 1) * 100, nifty_body=(b.c0 / b.o0 - 1) * 100,
                  nifty_prev=(s.dc1 / s.dc2 - 1) * 100)
    for k, v in nf.items():
        R[k] = v
    R["n_cands"] = float((R.strict & (R.gap_real >= 1.0) & (R.rvol >= 1.5)).sum())
    R["log_price"] = np.log(R.entry)
    R["log_turn"] = np.log(R.avg_vol * R.pc_real)
    R["gap_atr"] = R.gap_real / R.atr20.replace(0, np.nan)
    R["near_uc"] = R.frozen0 | (R.band_room < 0.5)
    R["cand"] = (R.strict & (R.gap_real >= 1.0) & (R.rvol >= 1.5) & (R.avg_vol >= GR.MIN_VOL) & (R.entry <= 5000)
                 & ~R.near_uc)
    return R, mk, nf


def choose(R, mm):
    """Score every candidate with this month's model; the pick = highest score above the cut with gap <= 4%."""
    R["p"] = mm["model"].predict_proba(R[GR.FEATS].values.astype(np.float32))[:, 1] if len(R) else np.zeros(0)
    ok = R.cand & (R.gap_real <= GAP_MAX) & (R.p >= mm["thr"])
    return R[ok].p.idxmax() if ok.any() else None


def side_rows(SS, BQx, Dn, R, mk, nf):
    """v1.2: candidates from the rest of the market. The day's market numbers (breadth, Nifty, number of
    candidates) come from the main NSE list, because that is what the model learned them from."""
    Rx, _, _ = live_rows(SS, BQx, Dn)
    if len(Rx):
        for k in ("mkt_gap", "mkt_up", "mkt_dn", "mkt_body"):
            Rx[k] = mk[k]
        for k, v in nf.items():
            Rx[k] = v
        Rx["n_cands"] = float((R.strict & (R.gap_real >= 1.0) & (R.rvol >= 1.5)).sum()) if len(R) else 0.0
    return Rx
# ---------------------------------------------------------------- money
def net_of(ef, xf):
    q = max(int(SIZE // ef), 1)
    rs = q * (ef - xf) - float(GR.charges(q * xf, q * ef))
    return rs / (q * ef) * 100, rs


# ---------------------------------------------------------------- journal + cards
def jload(path=JOURNAL, cols=JCOLS):
    if os.path.exists(path):
        J = pd.read_csv(path, dtype=str).fillna("")
        for c in cols:
            if c not in J:
                J[c] = ""
        return J[cols]
    return pd.DataFrame(columns=cols)


def jsave(row, path=JOURNAL, cols=JCOLS):
    os.makedirs(OUT, exist_ok=True)
    J = jload(path, cols)
    J = J[J.date != row["date"]]
    new = pd.DataFrame([{c: ("" if row.get(c) is None else str(row.get(c))) for c in cols}])
    J = pd.concat([J, new], ignore_index=True).sort_values("date")
    J.to_csv(path + ".tmp", index=False)
    os.replace(path + ".tmp", path)


def jrow(d):
    J = jload()
    J = J[J.date == d]
    return J.iloc[0].to_dict() if len(J) else {}


def card(r):
    d = r["date"]
    side = r.get("side_lines") or []
    if r.get("status") in ("no trade", "no Kite login", "market closed", "error", "started too late"):
        return "\n".join([f"PAPER TRADER {d}: {r['status'].upper()} - {r.get('notes', '')}"] + side)
    L = [f"PAPER TRADE {d} - {r['status']} (no real order)",
         f"SHORT {r['stock']} at {r['entry_time']}  Rs{r['entry_price']}  (bid {r['bid']} / ask {r['ask']}, "
         f"spread {r['spread_%']}%) -> paper fill Rs{r['entry_fill']}",
         f"Why: gap +{r['gap_%']}%, 1st 5-min candle {r['candle_%']}%, volume {r['volume_x']}x usual, ML score "
         f"{r['ml_score']} (cut {r['cut']}), best of {r['candidates']} candidates",
         f"Exit rule this month: {r['exit_rule']}" + (f" + {SAFETY:g}% safety stop" if r.get("safety_stop") == "yes"
                                                      else "") + (f" | stop Rs{r['stop']}" if r.get("stop") else "")
         + (f" | target Rs{r['target']}" if r.get("target") else ""),
         f"Checks: EQ series {r['eq_series']} | upper circuit {r['circuit_room_%']}% away | NSE surveillance: "
         f"{r['surveillance']} | history data {r['data_check']}"]
    if r.get("status") == "PAUSED":
        L.append("PAUSED after 2 losses in a row: followed on paper only; a paper win restarts trading")
    if r.get("exit_reason"):
        L.append(f"Exit {r['exit_time']}: {r['exit_reason']} at Rs{r['exit_fill']} -> {r['net_%']}% after costs "
                 f"(Rs{r['net_rs']} on Rs{SIZE:,.0f})")
    if r.get("notes"):
        L.append(f"Note: {r['notes']}")
    return "\n".join(L + side)


def publish(r, send=True):
    os.makedirs(f"{OUT}/cards", exist_ok=True)
    jsave(r)
    txt = card(r)
    with open(f"{OUT}/cards/{r['date']}.txt", "w") as f:
        f.write(txt + "\n")
    print("\n" + txt + "\n", flush=True)
    if send:
        tg(txt)
    save_depth(r)                                   # v1.4: after the card


def settings():
    try:
        return json.load(open(SETTINGS))
    except Exception:
        return {"vol_mode": "with pre-open"}


# ---------------------------------------------------------------- Kite
def wait_kite(deadline):
    try:
        import kite_auth
    except Exception as e:
        log(f"kite_auth.py not usable: {type(e).__name__}: {e}")
        return None
    told = False
    while True:
        try:
            k = kite_auth.get_kite()
            if k is not None:
                k.profile()
                return k
        except SystemExit as e:
            log(f"Kite config problem: {e}")
            return None
        except Exception as e:
            log(f"Kite token found but not accepted yet ({type(e).__name__})")
        if not told:
            log("waiting for today's Kite login (run your kite_login.py) ...")
            tg("Paper trader: please log in to Kite before 9:14 (kite_login.py) - the 9:20 paper trade needs it.")
            told = True
        if now() >= deadline:
            return None
        nap(20)


def kite_universe(kite, syms):
    """Stocks Kite lists as plain NSE equity (EQ series) - BE/T2T stocks can't be shorted intraday."""
    eq = set()
    for attempt in range(3):
        try:
            eq = {i["tradingsymbol"] for i in kite.instruments("NSE")
                  if i.get("instrument_type") == "EQ" and i.get("segment") == "NSE"}
            break
        except Exception as e:
            log(f"instrument list failed ({type(e).__name__}) - retrying")
            nap(3)
    if not eq:
        log("no instrument list from Kite - asking for every stock")
        return list(syms), set(syms)
    return [s for s in syms if s in eq], eq


def snap(kite, syms, full=False):
    """One Kite quote pass over all stocks (500 per call, about 1 call a second). full=True: the names are already
    Kite keys like 'BSE:XYZ' and stay that way (v1.2: the rest of the market)."""
    t0, raw, stamp = time.time(), {}, now()
    keys = list(syms) if full else [f"NSE:{s}" for s in syms]
    for i in range(0, len(keys), 500):
        part = keys[i:i + 500]
        for attempt in range(4):
            t1 = time.time()
            try:
                raw.update(kite.quote(part) or {})
                break
            except Exception as e:
                log(f"  quote call {i // 500 + 1} failed ({type(e).__name__}: {str(e)[:60]}) - retrying")
                nap(1.5)
        nap(max(0.0, 1.1 - (time.time() - t1)))
    DEPTH.append((stamp, full, raw))                # v1.4: kept for save_depth() - costs nothing here
    rows = []
    for k, q in raw.items():
        try:
            oh, dp = q.get("ohlc") or {}, q.get("depth") or {}
            b, s = ((dp.get("buy") or [{}])[0] or {}), ((dp.get("sell") or [{}])[0] or {})
            rows.append((k if full else k.split(":", 1)[1], float(oh.get("open") or 0), float(oh.get("high") or 0),
                         float(oh.get("low") or 0), float(q.get("last_price") or 0),
                         float(q.get("volume", q.get("volume_traded", 0)) or 0), float(b.get("price") or 0),
                         float(s.get("price") or 0), float(q.get("sell_quantity") or 0),
                         float(q.get("upper_circuit_limit") or 0), float(oh.get("close") or 0),
                         str(q.get("last_trade_time") or "")))
        except Exception:
            continue
    df = pd.DataFrame(rows, columns=["sym", "open", "high", "low", "ltp", "vol", "bid", "ask", "sellq", "ucl",
                                     "pclose", "ltt"]).set_index("sym")
    return df, time.time() - t0


def depth_rows(raw):
    """v1.4: one row per stock - total buy/sell quantity, the 5 best bids (b) and asks (a): price p, quantity q,
    orders o - and last price, volume, VWAP, day open/high/low, price limits, last trade time."""
    out = {}
    for k, q in raw.items():
        try:
            dp, oh = q.get("depth") or {}, q.get("ohlc") or {}
            v = [float(q.get("buy_quantity") or 0), float(q.get("sell_quantity") or 0)]
            for side in ("buy", "sell"):
                lv = list(dp.get(side) or [])[:5]
                lv += [{}] * (5 - len(lv))
                for f in ("price", "quantity", "orders"):
                    v += [float((x or {}).get(f) or 0) for x in lv]
            v += [float(q.get("last_price") or 0), float(q.get("volume", q.get("volume_traded", 0)) or 0),
                  float(q.get("average_price") or 0), float(oh.get("open") or 0), float(oh.get("high") or 0),
                  float(oh.get("low") or 0), float(q.get("upper_circuit_limit") or 0),
                  float(q.get("lower_circuit_limit") or 0)]
            out[k] = v + [str(q.get("last_trade_time") or "")]
        except Exception:
            continue
    df = pd.DataFrame.from_dict(out, orient="index", columns=DCOLS) if out else pd.DataFrame(columns=DCOLS)
    df.index.name = "key"
    return df


def save_depth(r):
    """v1.4: write the order books of today's snapshots. Runs after the card; an error here never stops the bot."""
    todo = DEPTH[:]
    DEPTH.clear()
    if not todo or r.get("status") in ("market closed", "started too late"):
        return
    try:
        t0, n = time.time(), []
        os.makedirs(DEPTH_DIR, exist_ok=True)
        for stamp, full, raw in todo:
            df = depth_rows(raw)
            df.to_csv(f"{DEPTH_DIR}/depth_{stamp:%Y-%m-%d_%H%M%S}_{'x' if full else 'n'}.csv.gz", compression="gzip")
            n.append(len(df))
        log(f"order book saved (research only): {len(n)} snapshots, {sum(n):,} rows in {time.time() - t0:.1f} s")
    except Exception as e:
        log(f"order book not saved ({type(e).__name__}: {str(e)[:80]}) - trading not affected")


def quote1(kite, sym):
    key = sym if ":" in sym else f"NSE:{sym}"
    for attempt in range(3):
        try:
            q = (kite.quote([key]) or {}).get(key) or {}
            if float(q.get("last_price") or 0) > 0:
                return q
        except Exception:
            pass
        nap(1)
    return {}


def best(q, side):
    try:
        return float((((q.get("depth") or {}).get(side) or [{}])[0] or {}).get("price") or 0)
    except Exception:
        return 0.0


def surveillance(sym):
    """NSE's own page for the stock: is it under ASM/GSM surveillance? (Angel One may not allow shorting those)."""
    try:
        import requests
        s = requests.Session()
        s.headers.update({"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) "
                                        "Chrome/124.0 Safari/537.36", "Accept": "*/*", "Accept-Language": "en-US,en;q=0.9"})
        s.get("https://www.nseindia.com/", timeout=5)
        j = s.get("https://www.nseindia.com/api/quote-equity", params={"symbol": sym}, timeout=5).json()
        found = []

        def walk(x):
            if isinstance(x, dict):
                for k, v in x.items():
                    if "surv" in str(k).lower():
                        vals = v.values() if isinstance(v, dict) else [v]
                        found.extend(str(z) for z in vals if z not in (None, "", "-", "null"))
                    else:
                        walk(v)
            elif isinstance(x, list):
                for v in x:
                    walk(v)
        walk(j)
        return "; ".join(found)[:100] if found else "none listed"
    except Exception:
        return "unknown (NSE did not answer)"


def follow(kite, sym, ep, stop, tgt, hi0, lo0, end):
    """Watch the paper short until the stop, the target or 3:10. The day's high/low catch moves between checks."""
    hi, lo, stuck, fails = ep, ep, False, 0
    while True:
        t = now()
        q = quote1(kite, sym)
        ltp = float(q.get("last_price") or 0)
        if ltp > 0:
            fails = 0
            oh = q.get("ohlc") or {}
            dh, dl = float(oh.get("high") or 0), float(oh.get("low") or 0)
            hi = max(hi, ltp, dh if dh > hi0 else 0.0)
            lo = min(lo, ltp, dl if 0 < dl < lo0 else ltp)
            ask = best(q, "sell")
            ucl = float(q.get("upper_circuit_limit") or 0)
            locked = ucl > 0 and ltp >= ucl * 0.9995 and (ask <= 0 or float(q.get("sell_quantity") or 0) <= 0)
            buy = ask if ask > 0 else ltp * (1 + GR.SLIP)
            if stuck:
                if not locked:
                    return dict(reason="stop (after the upper-circuit freeze opened)", px=buy, t=t)
                if t >= end:
                    return dict(reason="STUCK at the upper circuit at 3:10 (5% penalty, like the backtest)",
                                px=ltp * (1 + GR.LOCK_PEN), t=t)
            elif stop is not None and hi >= stop:
                if locked:
                    stuck = True
                    log(f"  {sym} hit the stop but is frozen at the upper circuit (nobody selling) - waiting")
                else:
                    return dict(reason="stop", px=max(stop, buy), t=t)
            elif tgt is not None and lo <= tgt:
                return dict(reason="target", px=tgt, t=t)
            elif t >= end:
                if locked:
                    return dict(reason="STUCK at the upper circuit at 3:10 (5% penalty, like the backtest)",
                                px=ltp * (1 + GR.LOCK_PEN), t=t)
                return dict(reason="3:10 exit", px=buy, t=t)
        else:
            fails += 1
            if fails % 60 == 0:
                log(f"  no price for {sym} for {fails * POLL // 60} min - still trying")
            if t >= end + timedelta(minutes=10):
                return dict(reason="no price at 3:10 - finished in the evening from the 5-min candles", px=None, t=t)
        nap(POLL)


# ---------------------------------------------------------------- v1.2: the rest of the market (a separate list)
def side_states(Dn, last_main):
    """History of the extra stocks before today. Only stocks as up to date as the main list are used."""
    try:
        items = side_items()
        if not items:
            log("extra stocks: none yet (kite_history.py --daily downloads them)")
            return None
        SS = states([Dn], items=items)[0][Dn]
        old = SS.last_day < last_main
        log(f"extra stocks: {len(SS):,} with history ({int(old.sum())} skipped: candles older than the main list's)")
        return SS[~old]
    except Exception as e:
        log(f"extra stocks: could not read their history ({type(e).__name__}: {e}) - skipped today")
        return None


def side_keys(SS):
    """Kite keys of the extra stocks; if kite_history.py wrote today's list, only the ones it found on Kite."""
    if SS is None or not len(SS):
        return []
    keys = list(SS.index)
    try:
        ok = set(json.load(open(SIDE_KEYS)).get("keys") or [])
        if ok:
            keys = [k for k in keys if k in ok]
    except Exception:
        pass
    return keys


def side_snap(kite, keys):
    if not keys:
        return None
    try:
        nap(1.0)
        d, secs = snap(kite, keys, full=True)
        log(f"pre-open snapshot, extra stocks: {len(d):,} in {secs:.0f} s")
        return d
    except Exception as e:
        log(f"extra stocks: pre-open snapshot failed ({type(e).__name__}) - not needed for the main pick")
        return None


def spread_pct(bid, ask):
    bid, ask = pd.to_numeric(bid, errors="coerce"), pd.to_numeric(ask, errors="coerce")
    return ((ask - bid) / ((ask + bid) / 2) * 100).where((bid > 0) & (ask >= bid))


def side_live(kite, Dn, ds, mm, R, mk, nf, SS, xkeys, prex, mode, nse_pick, nse_p):
    """The rest of the market at 9:20 with the same model and cut. Paper only and kept apart from the main pick,
    so the main test stays clean. It never stops the main trade: an error here is only noted on the card."""
    sr = dict(date=ds, cut=f2(mm["thr"], 3), nse_pick=nse_pick or "", nse_score=f2(nse_p, 3))
    try:
        if SS is None or not len(SS) or not xkeys:
            sr["notes"] = "no extra stocks with up-to-date history yet (kite_history.py --daily adds them)"
        else:
            nap(1.0)
            sx, secs = snap(kite, xkeys, full=True)
            vol = sx.vol
            if mode.startswith("without") and prex is not None:
                vol = (sx.vol - prex.vol.reindex(sx.index).fillna(0)).clip(lower=0)
            BQx = pd.DataFrame({"o0": sx.open, "h0": sx.high, "l0": sx.low, "c0": sx.ltp, "v0": vol, "ep": sx.ltp,
                                "bar1": True})
            off = ((SS.pcr.reindex(sx.index) / sx.pclose - 1).abs() * 100).where(sx.pclose > 0)
            BQx = BQx[~(off > 2.0)]          # history and Kite disagree on yesterday's close (split, bonus, old data)
            n_off = int((off > 2.0).sum())
            if n_off:
                sr["notes"] = f"{n_off} skipped: yesterday's close in their history differs from Kite's by over 2%"
            if not (sx.ltp > 0).any():
                sr["notes"] = "Kite gave no prices for them at 9:20"
            Rx = side_rows(SS, BQx, Dn, R, mk, nf)
            xs = choose(Rx, mm)
            Rx = Rx.join(sx[["bid", "ask", "ucl"]])
            Rx.sort_values("p", ascending=False).to_csv(f"{OUT}/scan_side_{ds}.csv")
            g = Rx[Rx.strict & (Rx.gap_real >= 1.0) & (Rx.rvol >= 1.5)] if len(Rx) else Rx
            gm = R[R.strict & (R.gap_real >= 1.0) & (R.rvol >= 1.5)] if len(R) else R
            sps = spread_pct(g.bid, g.ask) if len(g) else pd.Series(dtype=float)
            spn = spread_pct(gm.bid, gm.ask) if len(gm) and "bid" in gm else pd.Series(dtype=float)
            c = Rx[Rx.cand] if len(Rx) else Rx
            sr.update(stocks=len(SS), quoted=int((sx.ltp > 0).sum()), gapups=len(g), candidates=len(c),
                      best=c.p.idxmax() if len(c) else "", best_score=f2(c.p.max(), 3) if len(c) else "",
                      **{"nse_gapup_spread_%": f2(spn.median(), 3), "side_gapup_spread_%": f2(sps.median(), 3)})
            log(f"extra stocks at 9:20: {len(sx):,} priced in {secs:.1f} s, {len(g)} gap-ups, {len(c)} candidates, "
                f"side pick: {xs or 'none'}")
            if xs is not None:
                r = Rx.loc[xs]
                q = quote1(kite, xs)
                ltp = float(q.get("last_price") or r.c0)
                bid, ask = best(q, "buy"), best(q, "sell")
                x = SX[mm["xo"]]
                stop = None if x[0] is None else (max(r.h0, ltp) * 1.002 if x[0] == "b0" else ltp * (1 + x[0] / 100))
                if x[0] is None and SAFETY > 0:
                    stop = ltp * (1 + SAFETY / 100)
                tgt = None if x[1] is None else ltp * (1 - x[1] / 100)
                sr.update(pick=xs, score=f2(r.p, 3), entry_time=f"{now():%H:%M:%S}", entry_price=f2(ltp),
                          bid=f2(bid), ask=f2(ask), entry_fill=f2(bid if bid > 0 else ltp * (1 - GR.SLIP)),
                          exit_rule=xname(mm["xo"]) + (f" + {SAFETY:g}% safety stop" if x[0] is None and SAFETY > 0
                                                       else ""),
                          stop=f2(stop), target=f2(tgt), prev_close=f2(r.pc_real),
                          beats_nse="yes" if (nse_pick is None or r.p > nse_p) else "no",
                          **{"gap_%": f2(r.gap_real), "volume_x": f2(r.rvol, 1), "candle_%": f2(r.body),
                             "spread_%": f2((ask - bid) / ((ask + bid) / 2) * 100, 3) if bid > 0 and ask > 0 else ""})
    except Exception as e:
        log(f"extra stocks: error {type(e).__name__}: {e} - the main trade is not affected")
        sr["notes"] = f"error: {type(e).__name__}: {str(e)[:120]}"
    try:
        jsave(sr, SIDE_J, SJCOLS)
    except Exception as e:
        log(f"extra stocks: could not save {SIDE_J} ({e})")
    try:
        return side_card(sr)
    except Exception as e:
        return [f"Rest of market: card problem ({type(e).__name__}: {e})"]


def side_card(sr):
    """The trade card's lines about the rest of the market."""
    if not sr.get("stocks"):
        return [f"Rest of market: {sr.get('notes') or 'nothing scanned'}"]
    L = [f"Rest of market (BSE-only + new NSE, separate list): {sr['stocks']} stocks, {sr.get('quoted', 0)} priced at "
         f"9:20, {sr.get('gapups', 0)} gap-ups, {sr.get('candidates', 0)} candidates"
         + (f", best {sr['best']} score {sr['best_score']} (cut {sr['cut']})" if sr.get("best") else ""),
         f"  9:20 bid-ask spread on gap-ups (median): NSE {sr.get('nse_gapup_spread_%') or '-'}% | rest of market "
         f"{sr.get('side_gapup_spread_%') or '-'}%"]
    if sr.get("pick"):
        L.append(f"  SIDE PICK (paper only): SHORT {sr['pick']} Rs{sr['entry_price']} (bid {sr['bid']} / ask "
                 f"{sr['ask']}, spread {sr.get('spread_%') or '?'}%) -> paper fill Rs{sr['entry_fill']}, score "
                 f"{sr['score']}, gap +{sr['gap_%']}%, {'above' if sr['beats_nse'] == 'yes' else 'below'} the NSE pick")
        L.append(f"  its exit: {sr['exit_rule']}" + (f" | stop Rs{sr['stop']}" if sr.get("stop") else "")
                 + (f" | target Rs{sr['target']}" if sr.get("target") else "") + " - result in the evening check")
    else:
        L.append("  no extra stock above the cut today")
    if sr.get("notes"):
        L.append(f"  note: {sr['notes']}")
    return L


def fl(x):
    try:
        v = float(x)
        return v if v == v else None
    except (TypeError, ValueError):
        return None


def clock(b):
    m = 555 + 5 * int(b)
    return f"{m // 60}:{m % 60:02d}"


def candle_exit(path, Dn, stop, tgt, pcr, slip):
    """Finish a paper short from the day's 5-min candles (9:20-15:10), like the backtest: a candle frozen at an
    upper price band can't fill a stop; frozen until 3:10 = stuck (+5% penalty). Stops pay double slippage."""
    day, bar, o, h, l, c, v = GR.read_bars(path)
    m = (day == Dn) & (bar >= 1) & (bar <= 70)
    if not m.any():
        return None
    O, H, L, C, Bn = o[m], h[m], l[m], c[m], bar[m]
    lock = np.zeros(len(H), bool)
    if pcr:
        for b in GR.BANDS:
            lock |= np.abs(H / pcr - 1 - b) <= 0.004
        lock &= H == L
    stuck = False
    for k in range(len(O)):
        if stuck:
            if not lock[k]:
                return "stop, after the upper-circuit freeze opened (from candles)", O[k] * (1 + 2 * slip), Bn[k]
            continue
        if stop is not None and H[k] >= stop:
            if lock[k]:
                stuck = True
                continue
            return "stop (from candles)", (O[k] if k > 0 and O[k] >= stop else stop) * (1 + 2 * slip), Bn[k]
        if tgt is not None and L[k] <= tgt:
            return "target (from candles)", (min(O[k], tgt) if k > 0 else tgt), Bn[k]
    if stuck or lock[-1]:
        return "STUCK at the upper circuit at 3:10 (5% penalty, from candles)", C[-1] * (1 + slip) * (1 + GR.LOCK_PEN), Bn[-1]
    return "3:10 exit (from candles)", C[-1] * (1 + slip), Bn[-1]


def side_evening(Dn, ds):
    """Finish today's side pick from its 5-min candles; the exit pays at least half the spread seen at 9:20."""
    try:
        J = jload(SIDE_J, SJCOLS)
        J = J[J.date == ds]
        if not len(J):
            return []
        sr = J.iloc[0].to_dict()
        if not sr.get("pick"):
            return [f"  rest of market: no side pick today ({sr.get('candidates') or 0} candidates"
                    + (f"; {sr['notes']}" if sr.get("notes") else "") + ")"]
        if not sr.get("exit_fill"):
            slip = max(GR.SLIP, (fl(sr.get("spread_%")) or 0.0) / 200)
            fin = candle_exit(side_path(sr["pick"]), Dn, fl(sr.get("stop")), fl(sr.get("target")),
                              fl(sr.get("prev_close")), slip)
            if fin is None:
                return [f"  side pick {sr['pick']}: no candles for today yet (kite_history.py --daily runs at 18:10) "
                        f"- run 'python3 paper_trader.py evening' again later"]
            n, rs = net_of(float(sr["entry_fill"]), fin[1])
            sr.update(exit_reason=fin[0], exit_fill=f2(fin[1]),
                      exit_time="15:10" if fin[0].startswith(("3:10", "STUCK")) else f"the {clock(fin[2])} candle",
                      **{"net_%": f2(n), "net_rs": f"{rs:.0f}"})
            jsave(sr, SIDE_J, SJCOLS)
        return [f"  side pick {sr['pick']} (paper, separate list): {sr['exit_reason']} at {sr['exit_time']}, "
                f"Rs{sr['exit_fill']} -> {sr['net_%']}% after costs (spread at entry {sr.get('spread_%') or '?'}%)"]
    except Exception as e:
        return [f"  side pick: could not finish it ({type(e).__name__}: {e})"]


def side_summary():
    try:
        J = jload(SIDE_J, SJCOLS)
    except Exception:
        return ""
    if J.empty:
        return ""
    pk = J[J.pick != ""]
    out = [f"  rest of market so far: {len(J)} days, {len(pk)} side picks"
           + (f" ({int((pk.beats_nse == 'yes').sum())} scored above the NSE pick)" if len(pk) else "")]
    n = pd.to_numeric(pk["net_%"], errors="coerce").dropna()
    if len(n):
        out.append(f"  side picks finished: {len(n)}, win {(n > 0).mean() * 100:.0f}%, avg {n.mean():+.2f}% per trade")
    a = pd.to_numeric(J["nse_gapup_spread_%"], errors="coerce").dropna()
    b = pd.to_numeric(J["side_gapup_spread_%"], errors="coerce").dropna()
    if len(a) or len(b):
        out.append(f"  9:20 spread on gap-ups, median of the days: NSE {f2(a.median(), 3) or '-'}% | rest of market "
                   f"{f2(b.median(), 3) or '-'}% (the backtest assumed 0.20%)")
    return "\n" + "\n".join(out)


def replay_side(B, days, S, BQ):
    """The rest of the market on recent days, from candles (the 9:15 candle and 9:20 open instead of live quotes)."""
    items = side_items()
    if not items:
        print("     no extra stocks yet - after 'python3 kite_history.py --daily' they show up here")
        return True
    n_ex = {}
    for k, _ in items:
        n_ex[k.split(":")[0]] = n_ex.get(k.split(":")[0], 0) + 1
    print(f"     {len(items):,} extra stocks with history (" + ", ".join(f"{v} {k}" for k, v in n_ex.items())
          + "); same model, same cut")
    SSd, BQd = states(days, with_bars=True, items=items)
    print(f"\n  {'date':<11} {'priced':>6} {'gap-ups':>7} {'cands':>5}  {'best extra stock':<20} {'score':>6}  "
          f"{'side pick':<20} {'NSE pick score':>14}")
    picks, above = 0, 0
    for D in days:
        mm = for_month(B, GR.month_of(D))
        R, mk, nf = live_rows(S[D], BQ[D], D)
        lp = choose(R, mm)
        Rx = side_rows(SSd[D], BQd[D], D, R, mk, nf)
        xp = choose(Rx, mm)
        c = Rx[Rx.cand] if len(Rx) else Rx
        g = Rx[Rx.strict & (Rx.gap_real >= 1.0) & (Rx.rvol >= 1.5)] if len(Rx) else Rx
        bx = c.p.idxmax() if len(c) else None
        if xp is not None:
            picks += 1
            above += lp is None or Rx.p[xp] > R.p[lp]
        print(f"  {GR.dstr(D):<11} {len(BQd[D]):>6} {len(g):>7} {len(c):>5}  {bx or '-':<20} "
              f"{f2(c.p.max(), 3) if bx else '':>6}  {xp or '-':<20} {f2(R.p[lp], 3) if lp else '-':>14}")
    print(f"\n  extra stocks: a side pick on {picks} of {len(days)} days ({above} of them scored above the NSE pick)")
    return True


# ---------------------------------------------------------------- LIVE
def live():
    row = dict(date=now().date().isoformat(), status="error")
    try:
        live_day(row)
    except Exception as e:
        import traceback
        traceback.print_exc()
        row.update(status="error" if not row.get("entry_fill") else "OPEN",
                   notes=f"crashed: {type(e).__name__}: {str(e)[:150]} (details in logs/paper_live.log)")
        publish(row)


def live_day(row):
    os.makedirs(f"{OUT}/cards", exist_ok=True)
    lockf = open(f"{OUT}/live.lock", "w")
    try:
        fcntl.flock(lockf, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        sys.exit("another 'paper_trader.py live' is already running - not starting a second one")
    D = now().date()
    if D.weekday() >= 5:
        return log("weekend - nothing to do")
    Dn, ds = dnum(D), D.isoformat()
    log(f"===== PAPER TRADER live {ds} (paper only, no orders) =====")
    bad = recipe_problem()
    if bad:
        row["notes"] = bad
        return publish(row)
    B = backtest()
    mm = for_month(B, GR.month_of(Dn))
    live_flag, _ = pause_before(B, Dn)
    log(f"model for this month: cut {mm['thr']:.3f}, exit rule: {xname(mm['xo'])} | trading "
        f"{'ON' if live_flag else 'PAUSED (2 losses in a row)'}")
    S = states([Dn])[0][Dn]
    age = Dn - int(S.last_day.max())
    log(f"history: {len(S):,} stocks, last candles {GR.dstr(int(S.last_day.max()))} ({age} days ago)")
    SS = side_states(Dn, int(S.last_day.max()))
    kite = wait_kite(at(9, 19, 0))
    if kite is None:
        row.update(status="no Kite login", notes="no Kite login by 9:19 - no live paper trade today (the evening "
                                                 "check still shows what the recipe would have done)")
        return publish(row)
    syms, eq = kite_universe(kite, list(S.index))
    log(f"Kite OK: {len(syms):,} of {len(S):,} stocks found as NSE EQ")
    xkeys = side_keys(SS)
    pre, prex = None, None
    if now() < at(9, 14, 30):
        sleep_until(at(9, 14, 40))
        pre, secs = snap(kite, syms)
        log(f"pre-open snapshot: {len(pre):,} stocks in {secs:.0f} s")
        prex = side_snap(kite, xkeys)
    if now() > at(9, 20, 30):
        row.update(status="started too late",
                   notes="started after 9:20 - the 9:20 snapshot can't be taken today (cron starts it at 8:30)")
        return publish(row)
    sleep_until(at(9, 20, 0))
    sn, secs = snap(kite, syms)
    row["snap_secs"] = f"{secs:.1f}"
    traded = sn[sn.ltp > 0]
    today_n = int(traded.ltt.str.startswith(ds).sum())
    log(f"9:20 snapshot: {len(sn):,} stocks in {secs:.1f} s, {today_n:,} traded today")
    if today_n < 0.3 * max(len(traded), 1):
        row.update(status="market closed", notes="almost no stock traded today - holiday?")
        return publish(row)
    pc = S.pcr.reindex(sn.index)
    diff = ((pc / sn.pclose - 1).abs() * 100)[(sn.pclose > 0) & pc.notna()]
    stale = len(diff) > 50 and diff.median() > 1.0
    row["data_check"] = (f"OLD ({age} days, median close diff {diff.median():.2f}%)" if stale else
                         f"ok (close diff {diff.median():.2f}%)" if len(diff) else "unknown")
    mode = settings().get("vol_mode", "with pre-open")
    vol = sn.vol
    if mode == "without pre-open":
        if pre is not None:
            vol = (sn.vol - pre.vol.reindex(sn.index).fillna(0)).clip(lower=0)
        else:
            mode = "with pre-open (pre-open snapshot missed: Kite login after 9:14)"
    row["vol_mode"] = mode
    BQ = pd.DataFrame({"o0": sn.open, "h0": sn.high, "l0": sn.low, "c0": sn.ltp, "v0": vol, "ep": sn.ltp,
                       "bar1": True})
    R, mk, nf = live_rows(S, BQ, Dn)
    sym = choose(R, mm)
    R = R.join(sn[["bid", "ask", "ucl", "pclose"]].rename(columns={"pclose": "kite_prev_close"}))
    keep = ["p", "cand", "gap_real", "gap_bot", "rvol", "body", "entry", "avg_vol", "o0", "h0", "l0", "c0", "v0",
            "band_room", "near_uc", "bid", "ask", "ucl"] + [f for f in GR.FEATS if f not in ("gap_real", "gap_bot",
                                                                                          "rvol", "body", "band_room")]
    R[keep].sort_values("p", ascending=False).to_csv(f"{OUT}/scan_{ds}.csv")
    snapf = sn.join(pre[["vol"]].rename(columns={"vol": "vol_pre"}) if pre is not None else pd.DataFrame(index=sn.index))
    snapf.to_csv(f"{OUT}/snap_{ds}.csv.gz", compression="gzip")
    nc = int(R.cand.sum())
    row.update(candidates=nc, cut=f2(mm["thr"], 3))
    if sym is None:
        bestp = R[R.cand].p.max() if nc else np.nan
        row.update(status="no trade", notes=f"{nc} candidates, best ML score {f2(bestp, 3) or '-'} below the cut "
                                            f"{mm['thr']:.3f} (or gap above {GAP_MAX:g}%) - like most days")
        row["side_lines"] = side_live(kite, Dn, ds, mm, R, mk, nf, SS, xkeys, prex, mode, None, np.nan)
        return publish(row)
    r = R.loc[sym]
    q = quote1(kite, sym)
    ltp = float(q.get("last_price") or r.c0)
    bid, ask = best(q, "buy"), best(q, "sell")
    fill = bid if bid > 0 else ltp * (1 - GR.SLIP)
    x = SX[mm["xo"]]
    stop = None if x[0] is None else (max(r.h0, ltp) * 1.002 if x[0] == "b0" else ltp * (1 + x[0] / 100))
    safe = x[0] is None and SAFETY > 0
    if safe:
        stop = ltp * (1 + SAFETY / 100)                  # v1.2: no trade without a stop
    tgt = None if x[1] is None else ltp * (1 - x[1] / 100)
    ucl = float(q.get("upper_circuit_limit") or r.ucl or 0)
    oh = q.get("ohlc") or {}
    row.update(status="TRADE" if live_flag else "PAUSED", stock=sym, ml_score=f2(r.p, 3), **{
        "gap_%": f2(r.gap_real), "volume_x": f2(r.rvol, 1), "candle_%": f2(r.body), "entry_time": f"{now():%H:%M:%S}",
        "entry_price": f2(ltp), "bid": f2(bid), "ask": f2(ask),
        "spread_%": f2((ask - bid) / ((ask + bid) / 2) * 100, 3) if bid > 0 and ask > 0 else "",
        "entry_fill": f2(fill), "exit_rule": xname(mm["xo"]), "stop": f2(stop), "target": f2(tgt),
        "eq_series": "yes" if sym in eq else "NO", "circuit_room_%": f2((ucl / ltp - 1) * 100) if ucl > 0 else "?",
        "surveillance": surveillance(sym)}, safety_stop="yes" if safe else "")
    row["side_lines"] = side_live(kite, Dn, ds, mm, R, mk, nf, SS, xkeys, prex, mode, sym, float(r.p))
    publish(row)
    res = follow(kite, sym, ltp, stop, tgt, float(oh.get("high") or r.h0), float(oh.get("low") or r.l0), at(15, 10))
    row.update(exit_time=f"{res['t']:%H:%M:%S}", exit_reason=res["reason"])
    if res["px"] is not None:
        n, rs = net_of(fill, res["px"])
        row.update(exit_fill=f2(res["px"]), **{"net_%": f2(n), "net_rs": f"{rs:.0f}"})
    else:
        row["status"] = "OPEN"
    publish(row)
# ---------------------------------------------------------------- EVENING: the backtest on today's real candles
def finish_from_candles(row, Dn):
    """The live watcher stopped early: finish the paper trade from today's 5-min candles in ml_data."""
    day, bar, o, h, l, c, v = GR.read_bars(f"{GR.SRC}/{row['stock']}.csv")
    m = (day == Dn) & (bar >= 1) & (bar <= 70)
    if not m.any():
        return None
    stop, tgt = row.get("stop"), row.get("target")
    stop, tgt = (float(stop) if stop else None), (float(tgt) if tgt else None)
    for H, L, b in zip(h[m], l[m], bar[m]):
        if stop is not None and H >= stop:
            return "stop (from candles)", stop * (1 + GR.SLIP), b
        if tgt is not None and L <= tgt:
            return "target (from candles)", tgt, b
    return "3:10 exit (from candles)", c[m][-1] * (1 + GR.SLIP), bar[m][-1]


def evening():
    D = now().date()
    if D.weekday() >= 5:
        return log("weekend - nothing to do")
    Dn, ds = dnum(D), D.isoformat()
    log(f"===== PAPER TRADER evening check {ds} =====")
    B = backtest()
    C, day, pk = B["C"], B["day"], B["pk"]
    last = int(C.day.max())
    if last < Dn:
        msg = (f"no candles for today in ml_data yet (last day {GR.dstr(last)}) - holiday, or collect.py has not "
               f"finished. Run 'python3 paper_trader.py evening' again later.")
        log(msg)
        return tg("Paper trader evening: " + msg)
    row = jrow(ds) or dict(date=ds, status="not run live")
    j = np.flatnonzero(day[pk] == Dn)
    bt = dict(stock="", net=np.nan, p=np.nan, taken="")
    if len(j):
        j = int(j[0])
        bt = dict(stock=B["syms"][pk[j]], net=float(B["net"][j]), p=float(B["p"][pk[j]]),
                  taken="TRADE" if B["keep"][j] else "PAUSED", exit=xname(int(B["xs"][j])))
    lines = [f"EVENING CHECK {ds}"]
    live_stock = row.get("stock", "")
    lines.append(f"  live pick: {live_stock or '-'} ({row.get('status')})   |   backtest on today's real candles: "
                 f"{bt['stock'] or 'no pick'}" + (f" ({bt['taken']}, score {bt['p']:.3f})" if bt["stock"] else ""))
    same = (live_stock or "") == (bt["stock"] or "")
    looked = row.get("status") in ("TRADE", "PAUSED", "OPEN", "no trade")
    row.update(bt_stock=bt["stock"] or "-", bt_status=bt["taken"], same_pick=("yes" if same else "NO") if looked else "",
               **{"bt_net_%": f2(bt["net"])})
    if live_stock:
        m = np.flatnonzero((B["syms"] == live_stock) & (day == Dn))
        names = [xname(k) for k in range(len(SX))]
        if len(m) and row.get("exit_rule") in names:
            row["bt_same_stock_%"] = f2(B["SN"][m[0], names.index(row["exit_rule"])])
        if row.get("status") == "OPEN" or (row.get("entry_fill") and not row.get("exit_fill")):
            fin = finish_from_candles(row, Dn)
            if fin:
                n, rs = net_of(float(row["entry_fill"]), fin[1])
                row.update(status="TRADE" if row.get("status") in ("OPEN", "TRADE") else row["status"],
                           exit_reason=fin[0], exit_fill=f2(fin[1]), exit_time=f"bar {fin[2]}",
                           **{"net_%": f2(n), "net_rs": f"{rs:.0f}"})
        lines.append(f"  result: live paper {row.get('net_%') or '?'}%  |  backtest, same stock "
                     f"{row.get('bt_same_stock_%') or '-'}%  |  backtest's own pick "
                     f"{f2(bt['net']) or '-'}%  (difference = real fills, timing, data"
                     + (f", the {SAFETY:g}% safety stop" if row.get("safety_stop") == "yes" else "")
                     + (f", charges on Rs{SIZE:,.0f} vs the backtest's Rs50,000" if SIZE != 50000 else "") + ")")
    elif bt["stock"]:
        lines.append(f"  backtest result: {bt['net']:+.2f}% ({bt['exit']})")
    sp = f"{OUT}/scan_{ds}.csv"
    if os.path.exists(sp):
        L = pd.read_csv(sp, index_col=0)
        Ct = C[C.day == Dn]
        Ct = Ct.set_index(Ct.sym.astype(str))
        both = L.index.intersection(Ct.index)
        lc = set(L.index[L.cand.astype(bool)])
        bc = set(B["syms"][day == Dn])
        lines.append(f"  candidates: live {len(lc)}, backtest {len(bc)}, in both {len(lc & bc)}")
        if len(both) >= 5:
            Lb, Cb = L.loc[both], Ct.loc[both]
            o_bt = Cb.pc_real * (1 + Cb.gap_real / 100)
            ok_o = ((Lb.o0 / o_bt - 1).abs() < 0.0005).mean() * 100
            ok_c = ((Lb.body - Cb.body).abs() < 0.05).mean() * 100
            v_bt = Cb.rvol * Cb.avg_vol
            e_in = float(np.median(np.abs(np.log(Lb.v0.clip(lower=1) / v_bt.clip(lower=1)))))
            lines.append(f"  data check on {len(both)} gap-ups: open price same {ok_o:.0f}%, 1st-candle move within "
                         f"0.05% {ok_c:.0f}%, volume off by {(np.exp(e_in) - 1) * 100:.0f}% (median)")
            snp = f"{OUT}/snap_{ds}.csv.gz"
            if os.path.exists(snp):
                sn = pd.read_csv(snp, index_col=0)
                if "vol_pre" in sn and sn.vol_pre.notna().any():
                    vi = sn.vol.reindex(both)
                    vx = (sn.vol - sn.vol_pre.fillna(0)).clip(lower=0).reindex(both)
                    ei = float(np.median(np.abs(np.log(vi.clip(lower=1) / v_bt.clip(lower=1)))))
                    ex = float(np.median(np.abs(np.log(vx.clip(lower=1) / v_bt.clip(lower=1)))))
                    st = settings()
                    cur = st.get("vol_mode", "with pre-open")
                    new = ("without pre-open" if ex + 0.02 < ei else "with pre-open" if ei + 0.02 < ex else cur)
                    st.update(vol_mode=new, checked=ds, err_with=round(ei, 4), err_without=round(ex, 4))
                    json.dump(st, open(SETTINGS, "w"), indent=1)
                    lines.append(f"  volume: with pre-open off by {(np.exp(ei) - 1) * 100:.0f}%, without "
                                 f"{(np.exp(ex) - 1) * 100:.0f}% -> from tomorrow: {new}")
            for f in GR.FEATS:
                if f in Lb and f in Cb:
                    dfx = (Lb[f] - Cb[f]).abs()
                    if dfx.max() > 0.05:
                        lines.append(f"    factor {f}: live vs candles differ up to {dfx.max():.3f} "
                                     f"(median {dfx.median():.3f})")
    jsave(row)
    txt = "\n".join(lines + side_evening(Dn, ds)) + "\n" + summary() + side_summary()
    print("\n" + txt, flush=True)
    tg(txt)


def summary():
    J = jload()
    if J.empty:
        return "  (no paper days yet)"
    done = J[J["net_%"] != ""]
    tr = done[done.status == "TRADE"]
    out = [f"  so far: {len(J)} days, {int((J.status.isin(['TRADE', 'PAUSED', 'OPEN'])).sum())} picks, "
           f"{len(tr)} counted trades"]
    if len(tr):
        n = pd.to_numeric(tr["net_%"], errors="coerce")
        out.append(f"  counted trades: win {(n > 0).mean() * 100:.0f}%, avg {n.mean():+.2f}% per trade, total "
                   f"Rs{pd.to_numeric(tr.net_rs, errors='coerce').sum():,.0f} on Rs{SIZE:,.0f} a trade")
        b = pd.to_numeric(tr["bt_net_%"], errors="coerce")
        if b.notna().any():
            out.append(f"  backtest on the same days: avg {b.mean():+.2f}% (the backtest expected about +0.8%)")
    bt = J[J.bt_status == "TRADE"]
    if len(bt):
        b = pd.to_numeric(bt["bt_net_%"], errors="coerce")
        out.append(f"  the recipe on the real candles since paper start (incl. days live didn't run): {len(bt)} counted "
                   f"trades, win {(b > 0).mean() * 100:.0f}%, avg {b.mean():+.2f}%")
    sp = pd.to_numeric(J["spread_%"], errors="coerce")
    if sp.notna().any():
        out.append(f"  real bid-ask spread at entry: median {sp.median():.3f}% (the backtest assumed 0.20%, i.e. "
                   f"0.10% lost on each fill)")
    sm = J[J.same_pick != ""]
    if len(sm):
        out.append(f"  live picked the same stock as the backtest on {(sm.same_pick == 'yes').mean() * 100:.0f}% "
                   f"of {len(sm)} checked days")
    return "\n".join(out)


def report():
    J = jload()
    if J.empty:
        return print("No paper days yet.")
    cols = ["date", "status", "stock", "entry_fill", "exit_reason", "net_%", "bt_stock", "bt_net_%", "same_pick"]
    print(J[cols].to_string(index=False))
    print(summary())
    X = jload(SIDE_J, SJCOLS)
    if len(X):
        print("\n  rest of the market (side list, paper only):")
        print(X[["date", "stocks", "gapups", "candidates", "best", "best_score", "pick", "spread_%", "exit_reason",
                 "net_%", "beats_nse", "nse_gapup_spread_%", "side_gapup_spread_%"]].to_string(index=False))
        print(side_summary())


# ---------------------------------------------------------------- TEST: replay the live code on recent real days
def replay(B, ndays=25):
    C, day, pk = B["C"], B["day"], B["pk"]
    days = sorted(int(d) for d in np.unique(C.day.values))[-ndays:]
    log(f"replaying the live code on {len(days)} recent days (reads every stock file once) ...")
    S, BQ = states(days, with_bars=True)
    print(f"\n  {'date':<11} {'live pick':<12} {'score':>6}   {'backtest pick':<13} {'score':>6}  same  "
          f"{'candidates live/bt':>18}  biggest factor difference")
    same, n_ok = 0, 0
    for D in days:
        mm = for_month(B, GR.month_of(D))
        R, mk, nf = live_rows(S[D], BQ[D], D)
        lp = choose(R, mm)
        j = np.flatnonzero(day[pk] == D)
        bs = B["syms"][pk[j[0]]] if len(j) else None
        bp = B["p"][pk[j[0]]] if len(j) else np.nan
        Ct = C[C.day == D]
        Ct = Ct.set_index(Ct.sym.astype(str))
        both = R.index.intersection(Ct.index)
        worst, wf = 0.0, "none"
        for f in GR.FEATS:
            a, b = R.loc[both, f].astype(float), Ct.loc[both, f].astype(float)
            d = (a - b).abs()
            d[a.isna() & b.isna()] = 0.0
            d[a.isna() ^ b.isna()] = 99.0
            if len(d) and d.max() > max(worst, 1e-4):
                worst, wf = float(d.max()), f
        lc, bc = set(R.index[R.cand]), set(B["syms"][day == D])
        ok = (lp or "") == (bs or "")
        same += ok
        n_ok += 1
        diff = "none" if wf == "none" else f"{wf} {worst:.4f}"
        print(f"  {GR.dstr(D):<11} {lp or '-':<12} {f2(R.p[lp], 3) if lp else '':>6}   {bs or '-':<13} "
              f"{f2(bp, 3):>6}  {'yes' if ok else 'NO':>4}  {len(lc):>8}/{len(bc):<9}  {diff}")
    print(f"\n  SAME PICK ON {same} OF {n_ok} DAYS" + ("  -> the live code matches the backtest" if same == n_ok else
                                                     "  -> NOT the same: send me this output"))
    return same == n_ok, days, S, BQ


def test():
    t0 = time.time()
    print("=" * 110)
    print(f"  PAPER TRADER TEST {now():%Y-%m-%d %H:%M} IST - read-only, no orders, nothing is changed")
    print("=" * 110)
    bad = recipe_problem()
    print("  1) frozen recipe: " + ("OK - " + " | ".join(FROZEN[1:]) if not bad else "PROBLEM - " + bad))
    B = backtest()
    pk, keep, net = B["pk"], B["keep"], B["net"]
    print(f"  2) backtest: {len(pk)} picks, {int(keep.sum())} counted, avg {net[keep].mean():+.2f}% per counted trade "
          f"(final_check said 212 picks, 180 counted, +0.82% at top 6%)")
    fp = f"{SAI}/data/trades/final_recipe_trades.csv"
    if os.path.exists(fp):
        F = pd.read_csv(fp)
        mine = pd.DataFrame({"date": [GR.dstr(d) for d in B["day"][pk]], "stock": B["syms"][pk]})
        mine = mine[mine.date <= F.date.max()]
        m = F.merge(mine, on=["date", "stock"], how="outer", indicator=True)
        print(f"     same trades as final_recipe_trades.csv: {int((m._merge == 'both').sum())} of {len(F)}"
              f" (only there {int((m._merge == 'left_only').sum())}, only here {int((m._merge == 'right_only').sum())})")
    D = now().date()
    mm = for_month(B, GR.month_of(dnum(D)))
    lf, ls = pause_before(B, dnum(D) + 1)
    print(f"  3) this month: model learned from {int((B['mon'] < GR.month_of(dnum(D))).sum()):,} earlier gap-ups, "
          f"cut {mm['thr']:.3f}, exit rule: {xname(mm['xo'])}")
    print(f"     pause rule now: {'trading ON' if lf else 'PAUSED (last 2 counted trades lost)'}")
    print(f"     safety stop: " + (f"ON - a trade on the 'no stop' exit gets a stop {SAFETY:g}% above the entry"
                                    if SAFETY > 0 else "OFF"))
    print("  4) replay of the live code on recent real days (must pick the same stock as the backtest):")
    rp, days, S, BQ = replay(B)
    print("\n  4b) the rest of the market on the same days (a separate list - it never changes the main pick):")
    try:
        sp = replay_side(B, days, S, BQ)
    except Exception as e:
        import traceback
        traceback.print_exc()
        print(f"     PROBLEM in the side list: {type(e).__name__}: {e}")
        sp = False
    print("\n  5) Kite:")
    try:
        import kite_auth
        k = kite_auth.get_kite()
        if k is None:
            print("     not logged in today - fine for this test. On trading days log in before 9:10 (kite_login.py)")
        else:
            p = k.profile()
            q = k.quote(["NSE:NIFTYBEES", "NSE:RELIANCE"])
            print(f"     logged in as {p.get('user_id')} | quote test: " + ", ".join(
                f"{a} {b.get('last_price')} (vol {b.get('volume')})" for a, b in q.items()))
            syms, eq = kite_universe(k, stock_files())
            print(f"     {len(syms):,} of your ml_data stocks are NSE EQ on Kite")
    except SystemExit as e:
        print(f"     Kite config problem: {e}")
    except Exception as e:
        print(f"     Kite check failed: {type(e).__name__}: {str(e)[:100]}")
    ok = tg("Paper trader test message - if you see this, trade cards will reach your phone.")
    print(f"  6) Telegram: {'message sent - check your phone' if ok else 'not working (cards are still saved in data/paper/cards/)'}")
    print(f"\n  7) cron lines (this VPS clock is UTC{time.localtime().tm_gmtoff / 3600:+g}; 8:30 and 18:30 India time):")
    for ln in cron_lines():
        print("     " + ln)
    print(f"\n  RESULT: {'ALL GOOD' if (not bad and rp and sp) else 'PROBLEM - send me this output'} "
          f"({(time.time() - t0) / 60:.1f} min)")


def cron_lines():
    off = time.localtime().tm_gmtoff // 60 - 330                 # VPS clock minus India time, in minutes
    out = []
    for hh, mm, mode in ((8, 30, "live"), (18, 30, "evening")):
        h, m = divmod((hh * 60 + mm + off) % 1440, 60)
        out.append(f"{m} {h} * * 1-5 cd {SAI} && python3 paper_trader.py {mode} >> logs/paper_{mode}.log 2>&1")
    return out


def cron():
    import subprocess
    cur = subprocess.run(["crontab", "-l"], capture_output=True, text=True).stdout
    keep = [ln for ln in cur.splitlines() if "paper_trader.py" not in ln]
    subprocess.run(["crontab", "-"], input="\n".join(keep + cron_lines()) + "\n", text=True, check=True)
    print(f"cron now has {len(keep)} other lines (unchanged) + these 2:")
    for ln in cron_lines():
        print("  " + ln)


if __name__ == "__main__":
    mode = sys.argv[1] if len(sys.argv) > 1 else "test"
    {"live": live, "evening": evening, "report": report, "test": test, "cron": cron}.get(mode, test)()
