#!/usr/bin/env python3
"""open_paper.py v1.7 (2026-11-17) - PAPER ONLY, it never places an order: the 9:15 open trades found by open_lab and
more_lab, tested forward one day at a time. v1.3: the 9:06 picks go to data/openpaper/early_<date>.json the moment they
are made (~9:06:10) - live_trader v4 reads the day's best short from it for its pre-open trade. v1.4: THE STEADY PLAN
(user's choice after DAILY LAB 2026-11-08: the most green days that still pay - 88% green days, 92% green weeks in the
backtest): each day the AI's 2 best shorts + best buy at the 9:15 open sharing the money, stop 5% / target 3% / 15:10,
and everything closed at the first 5-min close where the day is up 0.25% of the money (Rs250 on Rs1 lakh) - tracked
on paper with the 9:06 and the 9:11 picks (data/openpaper/steady.csv), a Rs20,000 x5 account, on Telegram morning and
evening; 'python3 open_paper.py steady' fills in the days so far and prints them. v1.5 (2026-11-15): short, plain
Telegram messages - the morning's STEADY picks in one line, the evening's STEADY result in a few lines (user: "not long
text"); the full texts still go to the log. v1.6 (2026-11-17): S9 = the AI's 5 best gap-down buys a day (live_trader
v5.2 takes the next one when Angel One blocks a stock: the exchange's caution list), also at the 9:06 price in
early.csv; the paper STEADY passes over stocks Angel One blocks for the bot (data/live/blocked.json), like the bot.
  evening  (schedule 17:45 IST Mon-Fri) today's 9:15 picks from the 5-min candles with the backtest's own rules (the
           AI re-trained every month on earlier months only), their exit (stop 5% / target 5% / out 15:10), running
           totals since 2026-11-04 -> data/openpaper/journal.csv + Telegram; then tomorrow is made ready: this month's
           AI models and every stock's numbers up to today (data/openpaper/ready.pkl)
  morning  (schedule 9:00 IST Mon-Fri) waits for the Kite login; prices at 9:06:00 (the pre-open's indicative
           price; its picks are written at once for the live bot) and 9:11:15 (after the auction = the 9:15 open) -> the same AI scores ->
           "9:15 PAPER PICKS" on Telegram before 9:15. No orders.
  status | test  (test: the morning's maths vs the backtest on the last 10 days of the data)
Strategies (each on its own; Rs1 lakh a trade = Rs20,000 at 5x; Angel One charges + 0.05% a fill; pause after 2
losses in a row until a paper win, like the 9:20 bot):
  S1 SHORT gap-up 1-4%, the day's best | S2 SHORT 1-4% top 25%, best 3 | S3 SHORT 1-4% top 10%
  S4 BUY gap-down 1-4%, the day's best | S5 BUY 1-4% top 10%           | S6 SHORT gap-up 0.5-1% top 25%
  v1.1: S7 SHORT 1-4% best 10 a day | S8 SHORT 0.5-1% day's best (both without the pause) and the "12 A DAY" plan
  = S7 + S4 + S8, every trade (max_lab 2026-11-04: ~12 a day pass every check), in rupees at Rs1 lakh each and with
  Rs20,000 at 5x shared by the day's trades; journal written once per day AND strategy; self-test checks the market
  numbers against the same-day view (the backtest's look at past days uses later file lengths)."""
import fcntl, glob, json, os, pickle, subprocess, sys, time, warnings
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo
import numpy as np
import pandas as pd

warnings.filterwarnings("ignore")
SAI = os.environ.get("SAI", "/root/sai")
os.chdir(SAI)
sys.path.insert(0, SAI)
import gapshort_replay as GR

IST = ZoneInfo("Asia/Kolkata")
OUT = f"{SAI}/data/openpaper"
CACHE, READY, JOURNAL = f"{OUT}/scan.pkl", f"{OUT}/ready.pkl", f"{OUT}/journal.csv"
DONE = f"{OUT}/journal_done.json"                    # (day, strategy) pairs already written
EARLY = f"{OUT}/early.csv"                           # v1.2: the 9:06 picks (what a pre-open order gets) vs 9:11
ECOLS = ["date", "strat", "rank", "sym", "gap_906", "gap_open", "net_pct", "at_911", "note"]
STEADY = dict(short=2, buy=1, stop=5.0, tgt=3.0, lock=0.25)   # v1.4: DAILY LAB 2026-11-08, the user's choice
SFILE = f"{OUT}/steady.csv"
SCOLS = ["date", "src", "legs", "lock", "rs_1lakh", "note"]
START = os.environ.get("OP_START", "2026-11-04")    # strategies fixed on data up to 2026-11-03
HOLIDAYS = {"2026-11-10", "2026-11-24", "2026-12-25"}
SLIP, SIZE = 0.0005, 1e5
QS = [0.06, 0.10, 0.15, 0.25, 0.35, 0.50]
NUMS = ["day", "gap_real", "gap_bot", "entry", "avg_vol", "pc_real", "strict", "dsince", "prev_ret", "prev_rng", "ret5",
        "ret20", "atr20", "dhi", "dlo", "prev_cpos", "prev_vr", "room", "frozen0"]
OF = ["gap_real", "gap_bot", "log_price", "log_turn", "prev_ret", "prev_rng", "ret5", "ret20", "atr20", "gap_atr", "dhi",
      "dlo", "dow", "prev_cpos", "prev_vr", "room", "mkt_gap", "mkt_up", "mkt_dn", "n_side", "nifty_gap", "nifty_prev"]
UNIV = {("short", "normal"): (-1, 1.0, 4.0), ("buy", "normal"): (1, 1.0, 4.0), ("short", "small"): (-1, 0.5, 1.0)}
UNAME = {("short", "normal"): "SHORT gap-ups 1-4%", ("buy", "normal"): "BUY gap-downs 1-4%",
         ("short", "small"): "SHORT gap-ups 0.5-1%"}
STRATS = [("S1", "SHORT 1-4% day's best", ("short", "normal"), 1.0, 1, True),
          ("S2", "SHORT 1-4% top 25%, best 3", ("short", "normal"), 0.25, 3, True),
          ("S3", "SHORT 1-4% top 10%", ("short", "normal"), 0.10, 1, True),
          ("S4", "BUY 1-4% day's best", ("buy", "normal"), 1.0, 1, True),
          ("S5", "BUY 1-4% top 10%", ("buy", "normal"), 0.10, 1, True),
          ("S6", "SHORT 0.5-1% top 25%", ("short", "small"), 0.25, 1, True),
          ("S7", "SHORT 1-4% best 10 a day", ("short", "normal"), 1.0, 10, False),
          ("S8", "SHORT 0.5-1% day's best", ("short", "small"), 1.0, 1, False),
          ("S9", "BUY 1-4% best 5 a day", ("buy", "normal"), 1.0, 5, False)]       # v1.6: STEADY's buy candidates
PLAN12 = ("S7", "S4", "S8")                          # the "12 a day" plan: every trade of these, no pause
# the user's plan (2026-11-04): Rs20,000 -> 1 trade a day, +1 trade per Rs20,000 more (Rs40k 2, Rs1 lakh 5, Rs2.4
# lakh 12), the account x 5 shared by the day's trades, profits stay in the account; the AI's order of the 12
PLAN_CASH, PLAN_STEP, PLAN_MAX = 20000.0, 20000.0, 12
PRIO = [("S7", 1), ("S7", 2), ("S7", 3), ("S4", 1), ("S7", 4), ("S7", 5), ("S7", 6), ("S7", 7), ("S7", 8), ("S7", 9),
        ("S7", 10), ("S8", 1)]
WHY = {0: "15:10", 1: "stop", 2: "target", 3: "band", 4: "stuck"}
WHYR = {v: k for k, v in WHY.items()}
JCOLS = ["date", "strat", "rank", "sym", "side", "gap", "score", "cut", "counted", "entry", "exit", "why", "net_pct",
         "net0", "rs_1lakh", "morning"]
TEST = os.environ.get("OP_TEST")                      # rehearsal: fake clock (OP_NOW) and a fake Kite
os.makedirs(OUT, exist_ok=True)


_T0 = time.time()


def now():
    if os.environ.get("OP_NOW"):                                     # rehearsal clock: starts at OP_NOW, runs on
        return datetime.fromisoformat(os.environ["OP_NOW"]).replace(tzinfo=IST) + timedelta(seconds=time.time() - _T0)
    return datetime.now(IST)


def log(s):
    print(f"{now():%H:%M:%S} {s}", flush=True)


dnum = lambda d: (d - date(1970, 1, 1)).days
dt = lambda n: date(1970, 1, 1) + timedelta(days=int(n))
rs = lambda v: ("-" if v < 0 else "+") + f"Rs{abs(v):,.0f}"
EM = dict(paper="\U0001F4D2", green="\U0001F7E2", red="\U0001F534")


def inr(v, sign=False):
    """v1.5: rupees the Indian way: Rs1,00,000 (sign: +Rs500 / -Rs500)"""
    v = float(v)
    t = str(int(round(abs(v))))
    if len(t) > 3:
        head, parts = t[:-3], [t[-3:]]
        while len(head) > 2:
            parts.insert(0, head[-2:])
            head = head[:-2]
        t = ",".join(([head] if head else []) + parts)
    return ("-" if v < 0 and t != "0" else "+" if sign and t != "0" else "") + "Rs" + t
pl = lambda n, w: f"{n:,} {w}{'' if n == 1 else 's'}"


def trading_day(d):
    return d.weekday() < 5 and f"{d}" not in HOLIDAYS


def next_trading(d):
    d += timedelta(days=1)
    while not trading_day(d):
        d += timedelta(days=1)
    return d


def prev_trading(d):
    d -= timedelta(days=1)
    while not trading_day(d):
        d -= timedelta(days=1)
    return d


def tg(text):
    """Telegram through the paper bot's telegram.json (same as paper_trader); never stops the run"""
    if TEST:
        log("TELEGRAM >>>\n" + text + "\n<<<")
        return True
    if os.path.exists(f"{OUT}/QUIET"):     # v1.7 (user: only real money): paper messages to the log only
        log("Telegram off (data/openpaper/QUIET) - not sent:\n" + text)
        return True
    try:
        import requests
        d = json.load(open(f"{SAI}/telegram.json"))
        flat = {}

        def walk(x):
            if isinstance(x, dict):
                for k, v in x.items():
                    walk(v) if isinstance(v, (dict, list)) else flat.setdefault(str(k).lower(), v)
            elif isinstance(x, list):
                for v in x:
                    walk(v)
        walk(d)
        tok = next((str(v) for k, v in flat.items() if "token" in k and ":" in str(v)), None)
        chat = next((v for k, v in flat.items() if "chat" in k and str(v).strip()), None)
        if not tok or chat is None:
            return False
        ok = True
        for i in range(0, len(text), 3900):
            r = requests.post(f"https://api.telegram.org/bot{tok}/sendMessage",
                              data={"chat_id": chat, "text": text[i:i + 3900]}, timeout=15)
            ok = ok and bool(r.ok)
        return ok
    except Exception:
        return False


# ---------------------------------------------------------------- the scan (more_lab v1's, + each stock's "ready")
def exits(o, h, l, c, i0, j70, e, pcr, ep, d):
    """more_lab's exit engine for stop 5% / target 5% / 15:10 only. why: 0 time 1 stop 2 target 3 band 4 stuck"""
    O, H, L, C = o[i0:j70 + 1], h[i0:j70 + 1], l[i0:j70 + 1], c[i0:j70 + 1]
    n = len(O)
    hh = h[i0:e]
    flat = hh == l[i0:e]
    lock = np.zeros(len(hh), bool)
    if flat.any():
        lv = hh / pcr - 1
        near = np.zeros(len(hh), bool)
        for b in GR.BANDS:
            near |= np.abs(lv + (b if d > 0 else -b)) <= 0.004
        ext = hh >= np.maximum.accumulate(hh) if d < 0 else hh <= np.minimum.accumulate(hh)
        cl = flat & near & ext
        if cl.any():
            lock = cl & np.r_[flat[1:] & (hh[1:] == hh[:-1]), True]
    lk = lock[:n]

    def stuck(q):
        return bool(np.all(flat[q + 1:] & (hh[q + 1:] == hh[q])))

    adv = np.maximum.accumulate(H) if d < 0 else -np.minimum.accumulate(L)
    fav = -np.minimum.accumulate(L) if d < 0 else np.maximum.accumulate(H)
    s, t = 5.0, 5.0
    sp, tp = ep * (1 - d * s / 100), ep * (1 + d * t / 100)
    ks = int(np.searchsorted(adv, sp if d < 0 else -sp, "left"))
    kt = int(np.searchsorted(fav, -tp if d < 0 else tp, "left"))
    if ks < n and ks <= kt:
        if lk[ks]:
            return H[ks], (4 if stuck(ks) else 3)
        if ks > 0 and (O[ks] - sp) * -d >= 0:
            return O[ks], 1
        return sp, 1
    if kt < n:
        return ((min(O[kt], tp) if d < 0 else max(O[kt], tp)) if kt > 0 else tp), 2
    if lk[n - 1]:
        return C[n - 1], (4 if stuck(n - 1) else 3)
    return C[n - 1], 0



def exits_st(o, h, l, c, i0, j70, e, pcr, ep, d, stp, tgt):
    """v1.4: the same exit engine with the stop / target as settings (cycle_lab's and daily_lab's copy); returns
    (exit price, why, exit candle within o[i0:]); why: 0 time 1 stop 2 target 3 frozen-then-freed 4 frozen to the close"""
    O, H, L, C = o[i0:j70 + 1], h[i0:j70 + 1], l[i0:j70 + 1], c[i0:j70 + 1]
    n = len(O)
    hh = h[i0:e]
    flat = hh == l[i0:e]
    lock = np.zeros(len(hh), bool)
    if flat.any():
        lv = hh / pcr - 1
        near = np.zeros(len(hh), bool)
        for b in GR.BANDS:
            near |= np.abs(lv + (b if d > 0 else -b)) <= 0.004
        ext = hh >= np.maximum.accumulate(hh) if d < 0 else hh <= np.minimum.accumulate(hh)
        cl = flat & near & ext
        if cl.any():
            lock = cl & np.r_[flat[1:] & (hh[1:] == hh[:-1]), True]
    lk = lock[:n]

    def stuck(q):
        return bool(np.all(flat[q + 1:] & (hh[q + 1:] == hh[q])))

    adv = np.maximum.accumulate(H) if d < 0 else -np.minimum.accumulate(L)
    fav = -np.minimum.accumulate(L) if d < 0 else np.maximum.accumulate(H)
    sp, tp = ep * (1 - d * stp / 100), ep * (1 + d * tgt / 100)
    ks = int(np.searchsorted(adv, sp if d < 0 else -sp, "left"))
    kt = int(np.searchsorted(fav, -tp if d < 0 else tp, "left"))
    if ks < n and ks <= kt:
        if lk[ks]:
            return H[ks], (4 if stuck(ks) else 3), ks
        if ks > 0 and (O[ks] - sp) * -d >= 0:
            return O[ks], 1, ks
        return sp, 1, ks
    if kt < n:
        return ((min(O[kt], tp) if d < 0 else max(O[kt], tp)) if kt > 0 else tp), 2, kt
    if lk[n - 1]:
        return C[n - 1], (4 if stuck(n - 1) else 3), n - 1
    return C[n - 1], 0, n - 1

def ready_of(day, bar, o, h, l, c, v, mkt20=False):
    """the stock's numbers for the NEXT trading day's 9:15 row (all but the opening price), from candles before it;
    None when the scan would not use the stock (fewer than 21 days with a 9:15 candle, thin file). mkt20 (self-test
    only): a stock with exactly 20 such days counts in the market numbers, as in the scan of a later, longer file."""
    if len(day) < 299:
        return None
    st = np.flatnonzero(np.r_[True, day[1:] != day[:-1]])
    en = np.r_[st[1:], len(day)]
    dh, dl, dc = np.maximum.reduceat(h, st), np.minimum.reduceat(l, st), c[en - 1]
    dv = np.add.reduceat(v, st)
    b0d = np.flatnonzero(bar[st] == 0)
    nb, K = len(b0d), len(st)
    if nb < 20 or (nb < 21 and not mkt20):
        return None
    b0i = st[b0d]
    cs = np.r_[0.0, np.cumsum(v[b0i])]
    if nb < 21 or K < 21:
        return dict(elig=False, last_day=int(day[-1]), avg_cs=(cs[nb] - cs[nb - 20]) / 20, pcr=float(c[-1]))
    rng = dh[K - 1] - dl[K - 1]
    return dict(elig=True, last_day=int(day[-1]), avg_cs=(cs[nb] - cs[nb - 20]) / 20, yo=float(o[st[-1]]),
                avg_np=float(np.mean(v[b0i[nb - 20:nb]])),
                pcr=float(c[-1]), pcb=float(c[b0i[nb - 1]]), prev_ret=(dc[K - 1] / dc[K - 2] - 1) * 100,
                prev_rng=rng / dc[K - 1] * 100, ret5=(dc[K - 1] / dc[K - 6] - 1) * 100,
                ret20=(dc[K - 1] / dc[K - 21] - 1) * 100,
                atr20=float(np.mean((dh[K - 20:K] - dl[K - 20:K]) / dc[K - 20:K])) * 100,
                hi20=float(dh[K - 20:K].max()), lo20=float(dl[K - 20:K].min()),
                prev_cpos=(dc[K - 1] - dl[K - 1]) / rng if rng > 0 else 0.5,
                prev_vr=dv[K - 1] / max(float(np.mean(dv[K - 21:K - 1])), 1.0))


def scan_file(path):
    day, bar, o, h, l, c, v = GR.read_bars(path)
    rd = ready_of(day, bar, o, h, l, c, v)
    if len(day) < 300:
        return None
    st = np.flatnonzero(np.r_[True, day[1:] != day[:-1]])
    en = np.r_[st[1:], len(day)]
    dh, dl, dc = np.maximum.reduceat(h, st), np.minimum.reduceat(l, st), c[en - 1]
    dv = np.add.reduceat(v, st)
    b0d = np.flatnonzero(bar[st] == 0)
    nb = len(b0d)
    if nb < 22:
        return dict(rows=None, mkt=None, ready=rd)
    b0i = st[b0d]
    cs = np.r_[0.0, np.cumsum(v[b0i])]
    avg = np.full(nb, np.nan)
    avg[20:] = (cs[20:nb] - cs[:nb - 20]) / 20
    ok = b0d >= 1
    pcr = np.full(nb, np.nan)
    pcr[ok] = c[b0i[ok] - 1]
    gr = (o[b0i] - pcr) / pcr * 100
    mk = (day[b0i][ok].astype(np.int32), gr[ok].astype(np.float32), (avg >= 20000)[ok])
    pcb = np.r_[np.nan, c[b0i[:-1]]]
    gb = (o[b0i] - pcb) / pcb * 100
    sel = np.flatnonzero((np.arange(nb) >= 21) & (np.abs(gr) >= 0.5) & (np.abs(gr) <= 8.0) & (avg >= 19000))
    rows, pxs, whys = [], [], []
    for q in sel:
        k, i0 = b0d[q], b0i[q]
        e = en[k]
        ep = o[i0]
        if ep <= 0 or not np.isfinite(pcr[q]) or e - i0 < 2:
            continue
        d = -1 if gr[q] > 0 else 1
        j70 = i0 + int(np.searchsorted(bar[i0:e], 70, side="right")) - 1
        dsince = int(day[i0] - day[i0 - 1])
        strict = bool(bar[i0 + 1] == 1 and j70 >= i0 + 1 and dsince <= 5)
        px, why = exits(o, h, l, c, i0, j70, e, pcr[q], ep, d)
        lv = [pcr[q] * (1 - d * b) for b in GR.BANDS]
        room = [abs(x / ep - 1) * 100 for x in lv if (x - ep) * -d >= -ep * 0.0005]
        frozen0 = h[i0] == l[i0] and min(abs(ep / pcr[q] - 1 + d * b) for b in GR.BANDS) <= 0.004
        rng = dh[k - 1] - dl[k - 1]
        rows.append([day[i0], gr[q], gb[q], ep, float(np.mean(v[b0i[q - 20:q]])), pcr[q], strict, dsince,
                     (dc[k - 1] / dc[k - 2] - 1) * 100, rng / dc[k - 1] * 100, (dc[k - 1] / dc[k - 6] - 1) * 100,
                     (dc[k - 1] / dc[k - 21] - 1) * 100,
                     float(np.mean((dh[k - 20:k] - dl[k - 20:k]) / dc[k - 20:k])) * 100,
                     (ep / dh[k - 20:k].max() - 1) * 100, (ep / dl[k - 20:k].min() - 1) * 100,
                     (dc[k - 1] - dl[k - 1]) / rng if rng > 0 else 0.5,
                     dv[k - 1] / max(float(np.mean(dv[k - 21:k - 1])), 1.0),
                     min(room) if room else np.nan, frozen0])
        pxs.append(px)
        whys.append(why)
    if not rows:
        return dict(rows=None, mkt=mk, ready=rd)
    return dict(rows=np.array(rows, float), px=np.array(pxs, float), why=np.array(whys, np.int8), mkt=mk, ready=rd)


def nifty_ready():
    p = f"{GR.SRC}/NIFTYBEES.csv"
    if not os.path.exists(p):
        return None
    day, bar, o, h, l, c, v = GR.read_bars(p)
    st = np.flatnonzero(np.r_[True, day[1:] != day[:-1]])
    dc = c[np.r_[st[1:], len(day)] - 1]
    return dict(last_day=int(day[-1]), close=float(dc[-1]), prev=(dc[-1] / dc[-2] - 1) * 100 if len(dc) > 1 else np.nan)


def files():
    return sorted(f for f in os.listdir(GR.SRC) if f.endswith(".csv") and not any(x in f for x in GR.EXCLUDE))


def scan_all():
    fl = files()
    log(f"reading {len(fl):,} files from ml_data ...")
    t0, syms, rows, pxs, whys, mk, rd, bad = time.time(), [], [], [], [], [], {}, 0
    for n, f in enumerate(fl, 1):
        try:
            r = scan_file(f"{GR.SRC}/{f}")
        except Exception:
            bad += 1
            continue
        if r is None:
            continue
        if r["ready"] is not None:
            rd[f[:-4]] = r["ready"]
        if r["mkt"] is not None:
            mk.append(r["mkt"])
        if r["rows"] is not None:
            syms += [f[:-4]] * len(r["rows"])
            rows.append(r["rows"])
            pxs.append(r["px"])
            whys.append(r["why"])
        if n % 1000 == 0:
            log(f"   {n:,}/{len(fl):,} files")
    if not rows:
        sys.exit("no usable data in ml_data")
    C = pd.DataFrame(np.vstack(rows), columns=NUMS)
    C.insert(0, "sym", pd.Categorical(syms))
    C["day"] = C.day.astype(np.int64)
    C["strict"], C["frozen0"] = C.strict.astype(bool), C.frozen0.astype(bool)
    M = pd.DataFrame({"day": np.concatenate([m[0] for m in mk]), "gap": np.concatenate([m[1] for m in mk]),
                      "liq": np.concatenate([m[2] for m in mk])})
    M = M[M.liq].groupby("day").gap
    for col, s in (("mkt_gap", M.median()), ("mkt_up", M.apply(lambda g: float((g >= 1).mean()))),
                   ("mkt_dn", M.apply(lambda g: float((g <= -1).mean())))):
        C[col] = C.day.map(s)
    nc = GR.nifty_context()
    for col in ("nifty_gap", "nifty_prev"):
        C[col] = C.day.map(nc.set_index("day")[col]) if nc is not None else np.nan
    C["month"] = [GR.month_of(x) for x in C.day]
    log(f"scan done in {(time.time() - t0) / 60:.1f} min: {len(C):,} opening gaps from {C.sym.nunique():,} stocks,"
        f" {len(rd):,} stocks ready for the next day ({bad} unreadable files)")
    return dict(C=C, PX=np.array(np.concatenate(pxs)), WHY=np.concatenate(whys), READY=rd, NIFTY=nifty_ready())


def load_or_scan():
    newest = max((e.stat().st_mtime for e in os.scandir(GR.SRC) if e.name.endswith(".csv")), default=0)
    if os.environ.get("REBUILD") != "1" and os.path.exists(CACHE) and os.path.getmtime(CACHE) >= newest:
        try:
            d = pickle.load(open(CACHE, "rb"))
            log(f"using the cached scan ({len(d['C']):,} opening gaps)")
            return d
        except Exception:
            pass
    d = scan_all()
    with open(CACHE + ".tmp", "wb") as f:
        pickle.dump(d, f, protocol=4)
    os.replace(CACHE + ".tmp", CACHE)
    return d


def nets(d, ep, px, why, size=SIZE, slip=SLIP):
    """more_lab's net %: 0.05% a fill (at least one 0.05 tick), stops twice, targets none, stuck +5%, charges"""
    s = np.maximum(slip, 0.05 / ep)
    mult = np.where(why == 2, 0.0, np.where((why == 1) | (why == 3), 2.0, 1.0))
    ef, xf = ep * (1 + d * s), px * (1 - d * mult * s)
    xf = np.where(why == 4, xf * (1 - d * GR.LOCK_PEN), xf)
    gross = d * (xf - ef) / ef * 100
    val = size / ef * xf
    ch = GR.charges(val, size) if d < 0 else GR.charges(size, val)
    return gross - ch / size * 100


NM = {}


def kite_names(k):
    global NM
    try:
        if k is not None:
            NM = {str(i["tradingsymbol"]): str(i.get("name") or "").upper() for i in k.instruments("NSE")}
    except BaseException as e:
        log(f"(Kite's names not read: {type(e).__name__} - symbol rules only)")


def junk(s):
    nm = NM.get(s, "")
    return ("-" in s or "NSETEST" in s or any(x in nm for x in ("ETF", "FUND", "INDEX"))
            or s.endswith(("BEES", "ETF", "IETF", "ADD", "CASE", "BETA")) or s.startswith(("SILVER", "GOLD"))
            or any(x in s for x in ("NIFTY", "SENSEX", "MSCI", "GSEC", "GILT", "LIQUID")))


def add_feats(C):
    C["log_price"], C["log_turn"] = np.log(C.entry), np.log(C.avg_vol * C.pc_real)
    C["gap_atr"] = C.gap_real / C.atr20.replace(0, np.nan)
    C["dow"] = (C.day + 3) % 7
    return C


def universes(C, JS):
    """more_lab's universes: same base rules (strict, volume, price, not frozen at a band, room >= 0.5%, no fund)"""
    if "n_side" not in C:
        C["n_side"] = np.nan
    bad = np.array([s in JS for s in C.sym.astype(str).values], bool)
    base = (C.strict & (C.avg_vol >= GR.MIN_VOL) & (C.entry <= 5000) & ~C.frozen0 & (C.room >= 0.5)).values & ~bad
    g, U = C.gap_real.values, {}
    for key, (d, lo, hi) in UNIV.items():
        a = g * -d
        m = base & (a >= lo) & ((a <= hi) if key[1] != "small" else (a < hi))
        I = np.flatnonzero(m)
        ns = pd.Series(C.day.values[I]).map(pd.Series(C.day.values[I]).value_counts()).values
        X = C[OF].values[I].astype(np.float32)
        X[:, OF.index("n_side")] = ns
        U[key] = dict(d=d, I=I, day=C.day.values[I], mon=C.month.values[I], X=X, ep=C.entry.values[I],
                      sym=C.sym.astype(str).values[I], gap=g[I])
    return U


def fit_month(X, y, day, mon, M):
    """ER.entry_walk's model for month M: trained on months before M; cut levels from a model on the first 80% of
    those days, scored on the last 20%. None when entry_walk would skip the month."""
    tr = mon < M
    if tr.sum() < 500:
        return None
    Xt, yt, dd = X[tr], y[tr], day[tr]
    a = dd <= np.quantile(dd, 0.8)
    if yt.min() == yt.max() or a.all() or yt[a].min() == yt[a].max():
        return None
    pc = GR.model().fit(Xt[a], yt[a]).predict_proba(Xt[~a])[:, 1]
    return dict(model=GR.model().fit(Xt, yt), thr={q: float(np.quantile(pc, 1 - q)) for q in QS}, month=int(M))


def walk(S):
    """the recipe's walk-forward (= exit_robust.entry_walk with sub=None) for every month from MIN_MONTHS on"""
    n = len(S["day"])
    p = np.full(n, np.nan)
    thr = {q: np.full(n, np.nan) for q in QS}
    ms = sorted(set(S["mon"]))
    y = (S["N"] > 0).astype(int)
    for mi in range(GR.MIN_MONTHS, len(ms)):
        M = ms[mi]
        te = S["mon"] == M
        if not te.any():
            continue
        f = fit_month(S["X"], y, S["day"], S["mon"], M)
        if f is None:
            continue
        p[te] = f["model"].predict_proba(S["X"][te])[:, 1]
        for q in QS:
            thr[q][te] = f["thr"][q]
    return p, thr


def pause_run(net, n_loss=2):
    """paper_trader's rule: after 2 losses in a row stop trading; follow the picks on paper; a paper win restarts"""
    live, losses, keep = True, 0, np.zeros(len(net), bool)
    for j, v in enumerate(net):
        if live:
            keep[j] = True
            losses = 0 if v > 0 else losses + 1
            if losses >= n_loss:
                live = False
        elif v > 0:
            live, losses = True, 0
    return keep, live


def picks(p, thr_q, day, q, k):
    """the day's best k scores above the cut (q >= 1: no cut), in date order, best first within a day"""
    ok = ~np.isnan(p) & ((p >= np.nan_to_num(thr_q, nan=9.0)) if q < 1 else True)
    idx = np.flatnonzero(ok)
    idx = idx[np.lexsort((-p[idx], day[idx]))]
    if len(idx):
        dd = day[idx]
        st = np.r_[0, np.flatnonzero(dd[1:] != dd[:-1]) + 1]
        rank = np.arange(len(idx)) - np.repeat(st, np.diff(np.r_[st, len(idx)]))
        idx = idx[rank < k]
    return idx


# ---------------------------------------------------------------- live maths: one row per stock from "ready" + price
def live_rows(RD, NF, prices, today, JS, circ=None):
    """the morning's rows: what the scan would compute for today's 9:15 row, from yesterday's numbers (RD) and the
    opening price. circ: {sym: (upper, lower)} Kite's price bands (replace the scan's flat-candle check)"""
    tn = dnum(today)
    out, mkt = [], []
    for s, r in RD.items():
        pr = prices.get(s)
        if not pr or pr <= 0:
            continue
        pcr = r["pcr"]
        gr = (pr - pcr) / pcr * 100
        if r["avg_cs"] >= 20000:
            mkt.append(np.float32(gr))
        if not (r["elig"] and 0.5 <= abs(gr) <= 8.0 and r["avg_cs"] >= 19000):
            continue
        d = -1 if gr > 0 else 1
        lv = [pcr * (1 - d * b) for b in GR.BANDS]
        room = [abs(x / pr - 1) * 100 for x in lv if (x - pr) * -d >= -pr * 0.0005]
        dsince = tn - r["last_day"]
        frozen = False
        if circ is not None and s in circ:
            up, lo = circ[s]
            frozen = (d < 0 and up > 0 and pr >= up * 0.9995) or (d > 0 and lo > 0 and pr <= lo * 1.0005)
        out.append(dict(sym=s, day=tn, gap_real=gr, gap_bot=(pr - r["pcb"]) / r["pcb"] * 100, entry=pr,
                        avg_vol=r["avg_np"], pc_real=pcr, strict=dsince <= 5, dsince=dsince, prev_ret=r["prev_ret"],
                        prev_rng=r["prev_rng"], ret5=r["ret5"], ret20=r["ret20"], atr20=r["atr20"],
                        dhi=(pr / r["hi20"] - 1) * 100, dlo=(pr / r["lo20"] - 1) * 100, prev_cpos=r["prev_cpos"],
                        prev_vr=r["prev_vr"], room=min(room) if room else np.nan, frozen0=frozen))
    C = pd.DataFrame(out)
    if not len(C):
        return C
    g = np.array(mkt, np.float32)
    C["mkt_gap"] = float(np.median(g)) if len(g) else np.nan
    C["mkt_up"] = float((g >= 1).mean()) if len(g) else np.nan
    C["mkt_dn"] = float((g <= -1).mean()) if len(g) else np.nan
    if NF and prices.get("NIFTYBEES"):
        C["nifty_gap"] = (prices["NIFTYBEES"] / NF["close"] - 1) * 100
    else:
        C["nifty_gap"] = prices.get("__NIFTY_GAP__", np.nan)
    C["nifty_prev"] = NF["prev"] if NF else np.nan
    C["month"] = GR.month_of(tn)
    C["sym"] = C.sym.astype(str)
    return add_feats(C)


def score_live(C, R, JS, paused):
    """score the morning's rows with this month's models; returns {universe: DataFrame of its rows, best first}"""
    out = {}
    if not len(C):
        return out
    bad = C.sym.map(lambda s: s in JS).values
    base = (C.strict & (C.avg_vol >= GR.MIN_VOL) & (C.entry <= 5000) & ~C.frozen0 & (C.room >= 0.5)).values & ~bad
    g = C.gap_real.values
    for key, (d, lo, hi) in UNIV.items():
        a = g * -d
        m = base & (a >= lo) & ((a <= hi) if key[1] != "small" else (a < hi))
        T = C[m].copy()
        f = R["models"].get(key)
        if not len(T) or f is None:
            out[key] = T.assign(p=[]) if not len(T) else T.assign(p=np.nan)
            continue
        T["n_side"] = float(len(T))
        T["p"] = f["model"].predict_proba(T[OF].values.astype(np.float32))[:, 1]
        out[key] = T.sort_values("p", ascending=False, kind="stable")
    return out


def strat_picks(SC, R):
    """{strategy: [(sym, gap, score, cut), ...]} from the scored morning rows"""
    res = {}
    for sid, name, key, q, k, pz in STRATS:
        T, f = SC.get(key), R["models"].get(key)
        if T is None or not len(T) or f is None:
            res[sid] = []
            continue
        cut = f["thr"][q] if q < 1 else None
        T = T[T.p >= cut] if cut is not None else T
        res[sid] = [(s, float(gp), float(pp), cut) for s, gp, pp in zip(T.sym.values[:k], T.gap_real.values[:k],
                                                                        T.p.values[:k])]
    return res


# ---------------------------------------------------------------- evening: forward test + tomorrow's models
def busy():
    names = ("nse_fill.py", "kite_history.py", "paper_trader.py", "wide_paper.py", "spike_watch.py", "add_all.py",
             "more_lab.py", "open_lab.py", "open_check.py", "deep_check.py", "price_lab.py", "cut_lab.py",
             "deep_lab.py", "combo_history.py", "fast_ai.py", "hunt.py", "target_lab.py")
    for x in subprocess.run(["ps", "-eo", "pid=,args="], capture_output=True, text=True).stdout.splitlines():
        w = x.split()
        if len(w) > 1 and os.path.basename(w[1]).startswith("python") and int(w[0]) != os.getpid():
            py = [os.path.basename(a) for a in w[2:] if a.endswith(".py")]
            if py and py[0] in names and not (py[0] == "paper_trader.py" and "live" in w):
                return py[0]
    return None


def free_mb():
    return int(open("/proc/meminfo").read().split("MemAvailable:")[1].split()[0]) // 1024


def wait_quiet():
    """never next to the data jobs (nse_fill writes ml_data) or a lab: wait up to 60 min; needs 1,200 MB free"""
    for i in range(60):
        b = busy()
        if not b:
            break
        if i == 0:
            log(f"waiting while {b} runs ...")
        time.sleep(60)
    else:
        sys.exit(f"STOP: {busy()} still running after 60 min - try again later")
    if free_mb() < 1200:
        log(f"only {free_mb()} MB free - waiting 10 min")
        time.sleep(600)
        if free_mb() < 1200:
            sys.exit("STOP: less than 1,200 MB of free memory")


def evening(send=True):
    t = now()
    wait_quiet()
    try:
        import kite_auth as KA
        kite_names(KA.get_kite())
    except BaseException as e:
        log(f"(no Kite: {type(e).__name__} - symbol rules only for funds / ETFs)")
    d0 = load_or_scan()
    C, PX, WH = d0["C"], d0["PX"], d0["WHY"]
    C = add_feats(C)
    SYM = C.sym.astype(str).values
    JS = {s for s in set(SYM) | set(d0["READY"]) if junk(s)}
    U = universes(C, JS)
    last = int(C.day.max())
    for key, S in U.items():
        I = S["I"]
        S["N"] = nets(S["d"], S["ep"], PX[I], WH[I])
        S["N0"] = nets(S["d"], S["ep"], PX[I], WH[I], 5e4, GR.SLIP)
        S["px"], S["why"] = PX[I], WH[I]
        log(f"{UNAME[key]}: {len(I):,} rows, walk-forward AI ...")
        S["p"], S["thr"] = walk(S)
    # the forward test since START: a day's picks are written once (the journal never changes afterwards, even if
    # older data or the stock list changes later); the 2-loss pause runs over the journal's own trades from START
    st0, hist, rows = dnum(date.fromisoformat(START)), {}, []
    J0 = pd.read_csv(JOURNAL, dtype={"morning": str}) if os.path.exists(JOURNAL) else pd.DataFrame(columns=JCOLS)
    try:
        done = {tuple(x) for x in json.load(open(DONE))}
    except Exception:                                # v1's journal: its days are done for S1-S6
        done = {(d_, s_) for d_ in set(J0.date.astype(str)) for s_ in ("S1", "S2", "S3", "S4", "S5", "S6")}
    for sid, name, key, q, k, pz in STRATS:
        S = U[key]
        ix = picks(S["p"], S["thr"][q] if q < 1 else None, S["day"], q, k)
        old = ix[S["day"][ix] < st0]
        hist[sid] = (len(old), float(S["N"][old].mean()) if len(old) else np.nan)
        for j in ix:
            ds = f"{dt(S['day'][j])}"
            if S["day"][j] >= st0 and (ds, sid) not in done:
                rank = int(((S["day"][ix] == S["day"][j]) & (S["p"][ix] > S["p"][j])).sum()) + 1
                rows.append(dict(date=ds, strat=sid, rank=rank, sym=S["sym"][j], side="SHORT" if S["d"] < 0 else "BUY",
                                 gap=round(float(S["gap"][j]), 2), score=round(float(S["p"][j]), 4),
                                 cut="" if q >= 1 else round(float(S["thr"][q][j]), 4), counted=0,
                                 entry=float(S["ep"][j]), exit=round(float(S["px"][j]), 4),
                                 why=WHY.get(int(S["why"][j]), "?"), net_pct=round(float(S["N"][j]), 3),
                                 net0=round(float(S["N0"][j]), 4), rs_1lakh=round(float(S["N"][j]) * 1000), morning=""))
    new_days = sorted({r["date"] for r in rows})
    for r in rows:                                   # the morning's pick at the same place, if it ran
        mf = f"{OUT}/morning_{r['date']}.json"
        try:
            lst = json.load(open(mf)).get("main", {}).get("picks", {}).get(r["strat"], [])
            r["morning"] = lst[r["rank"] - 1][0] if r["rank"] - 1 < len(lst) else "-"
        except Exception:
            pass
    J = pd.concat([J0, pd.DataFrame(rows, columns=JCOLS)], ignore_index=True) if rows else J0.copy()
    done |= {(f"{dt(d_)}", sid) for d_ in set(C.day[C.day >= st0]) for sid, *_ in STRATS}
    J["morning"] = J.morning.fillna("").astype(str)
    J = J.sort_values(["date", "strat", "rank"], kind="stable").reset_index(drop=True)
    live = {}
    for sid, name, key, q, k, pz in STRATS:
        m = (J.strat == sid).values
        keep, lv = pause_run(J.net0.values[m].astype(float)) if pz else (np.ones(int(m.sum()), bool), True)
        J.loc[m, "counted"] = keep.astype(int)
        live[sid] = lv
    J.to_csv(JOURNAL + ".tmp", index=False)
    os.replace(JOURNAL + ".tmp", JOURNAL)
    json.dump(sorted(done), open(DONE + ".tmp", "w"))
    os.replace(DONE + ".tmp", DONE)
    if new_days:
        log("journal: added " + ", ".join(new_days))
    try:
        E = early_track(C, PX, WH)
    except Exception as e:
        E = None
        log(f"(9:06 picks not tracked: {type(e).__name__}: {str(e)[:100]})")
    try:
        SD = steady_track(J, E)
    except Exception as e:
        SD = None
        log(f"(STEADY not tracked: {type(e).__name__}: {str(e)[:100]})")
    today = t.date()
    log(f"data up to {dt(last)}; forward test since {START}: {len(J)} picks")
    if last != dnum(today) and trading_day(today):
        log(f"no candles for {today} in ml_data yet (nse_fill not done, or a holiday)")
    # Telegram: the newest day's results + running totals (once a day; a late day is sent by the next run)
    md = dt(last)
    mark = f"{OUT}/sent_{md}"
    if send and f"{md}" >= START and (not os.path.exists(mark) or os.environ.get("OP_FORCE")):
        txt = evening_text(J, U, md, hist, E)
        try:
            txt += steady_text(SD, f"{md}")
        except Exception as e:
            txt += f"\n(STEADY lines not shown: {type(e).__name__})"
        tell(txt, lambda: steady_short(SD, f"{md}"))
        open(mark, "w").write(f"{now():%Y-%m-%d %H:%M:%S}\n")
    # tomorrow's models + every stock's numbers (only if the data runs to the last trading day)
    nxt = next_trading(today if trading_day(today) and t.hour >= 16 else today - timedelta(days=1))
    exp = prev_trading(nxt)
    if last != dnum(exp):
        log(f"NOT READY for {nxt}: the data ends {dt(last)}, expected {exp} - the morning will skip")
        if os.path.exists(READY):
            os.remove(READY)
        return J
    M = GR.month_of(dnum(nxt))
    models = {}
    for key, S in U.items():
        models[key] = fit_month(S["X"], (S["N"] > 0).astype(int), S["day"], S["mon"], M)
    R = dict(day=f"{nxt}", asof=f"{exp}", models=models, ready=d0["READY"], nifty=d0["NIFTY"], junk=sorted(JS),
             live=live, made=f"{now():%Y-%m-%d %H:%M:%S}")
    with open(READY + ".tmp", "wb") as f:
        pickle.dump(R, f, protocol=4)
    os.replace(READY + ".tmp", READY)
    log(f"READY for {nxt}: {len(d0['READY']):,} stocks, models for "
        + ", ".join(f"{UNAME[k]} {'ok' if v else 'MISSING'}" for k, v in models.items())
        + "; paused: " + (", ".join(s for s, v in live.items() if not v) or "none"))
    return J


def trade_at_open(sym, dn, side):
    """a trade at the day's 9:15 open (= the auction price a pre-open order gets) with the backtest's exit (stop 5% /
    target 5% / 15:10, charges + 0.05% a fill): (open gap %, net %, note)"""
    try:
        day, bar, o, h, l, c, v = GR.read_bars(f"{GR.SRC}/{sym}.csv")
    except Exception:
        return "", "", "no candles"
    a, b = int(np.searchsorted(day, dn)), int(np.searchsorted(day, dn, side="right"))
    if b <= a or a == 0 or bar[a] != 0:
        return "", "", "no 9:15 candle"
    pcr, ep = float(c[a - 1]), float(o[a])
    if pcr <= 0 or ep <= 0:
        return "", "", "no price"
    j70 = a + int(np.searchsorted(bar[a:b], 70, side="right")) - 1
    px, why = exits(o, h, l, c, a, j70, b, pcr, ep, side)
    n = float(nets(side, np.array([ep]), np.array([float(px)]), np.array([int(why)], np.int8))[0])
    return round((ep / pcr - 1) * 100, 2), round(n, 3), ""


def early_track(C, PX=None, WH=None):
    """the 9:06 picks of the morning files made with the indicative price (v1.2), each traded at the 9:15 open with
    the same exit: written once a day to early.csv (only when the day's candles are in); returns the table"""
    E = pd.read_csv(EARLY, dtype={"sym": str, "date": str}) if os.path.exists(EARLY) else pd.DataFrame(columns=ECOLS)
    have, rows = set(E.date.astype(str)), []
    days = set(np.unique(C.day.values).tolist())
    for mf in sorted(glob.glob(f"{OUT}/morning_*.json")):
        ds = os.path.basename(mf)[8:18]
        if ds in have or ds < START:
            continue
        try:
            m = json.load(open(mf))
        except Exception:
            continue
        ea, ma = m.get("early") or {}, m.get("main") or {}
        if (ea.get("info") or {}).get("rule") != "early open":
            continue                                 # before v1.2 the 9:06 pass used yesterday's last price
        dn = dnum(date.fromisoformat(ds))
        if dn not in days:
            continue                                 # the day's candles are not in yet
        for sid in ("S1", "S7", "S4", "S8", "S9"):
            side = 1 if sid in ("S4", "S9") else -1
            at911 = {x[0] for x in (ma.get("picks") or {}).get(sid, [])}
            for rk, x in enumerate((ea.get("picks") or {}).get(sid, []), 1):
                go, n, note = trade_at_open(x[0], dn, side)
                rows.append(dict(date=ds, strat=sid, rank=rk, sym=x[0], gap_906=round(float(x[1]), 2), gap_open=go,
                                 net_pct=n, at_911=int(x[0] in at911), note=note))
    if rows:
        E = pd.concat([E, pd.DataFrame(rows, columns=ECOLS)], ignore_index=True)
        E.to_csv(EARLY + ".tmp", index=False)
        os.replace(EARLY + ".tmp", EARLY)
        log("9:06 picks: added " + ", ".join(sorted({r["date"] for r in rows})))
    return E


def early_text(E, J, ds):
    """the evening lines: 9:06 picks vs 9:11 picks, today and since the first day"""
    if E is None or not len(E):
        return []
    E = E.copy()
    E["date"] = E.date.astype(str)
    E["net_pct"] = pd.to_numeric(E.net_pct, errors="coerce")
    T = E[E.date == ds]
    if not len(T):
        return []
    L = ["\n9:06 EARLY (a pre-open order, filled at the open) vs 9:11:"]
    j1 = J[(J.date == ds) & (J.strat == "S1")]
    s11 = f" | 9:11 {j1.iloc[0].sym} {float(j1.iloc[0].net_pct):+.2f}%" if len(j1) else " | 9:11 no pick"
    e1 = T[T.strat == "S1"]
    if len(e1):
        x = e1.iloc[0]
        L.append(f"S1 9:06 {x.sym} " + (f"{x.net_pct:+.2f}%" if x.net_pct == x.net_pct else f"({x.note})") + s11)
    else:
        L.append("S1 9:06: no pick" + s11)
    e7, j7 = T[T.strat == "S7"], J[(J.date == ds) & (J.strat == "S7")]
    if len(e7):
        L.append(f"best 10 shorts: {len(e7)} at 9:06, {int(e7.at_911.sum())} also at 9:11; 9:06 avg "
                 f"{e7.net_pct.mean():+.2f}%" + (f" | 9:11 avg {j7.net_pct.astype(float).mean():+.2f}%" if len(j7) else ""))
    a1 = E[E.strat == "S1"]
    b1 = J[(J.strat == "S1") & J.date.isin(set(E.date))]
    if a1.net_pct.notna().any():
        L.append(f"since {E.date.min()}: S1 9:06 {pl(int(a1.net_pct.notna().sum()), 'trade')} avg "
                 f"{a1.net_pct.mean():+.2f}%" + (f" | 9:11 {pl(len(b1), 'trade')} avg {b1.net_pct.astype(float).mean():+.2f}%"
                                                 if len(b1) else "")
                 + f"; same stock on {int(a1.at_911.sum())} of {pl(len(a1), 'day')}")
    return L


BLOCKF = f"{SAI}/data/live/blocked.json"           # v1.6: stocks Angel One will not take for the bot (live_trader v5.2)
BLOCK_DAYS = 21


def blocked_on(ds):
    """v1.6: the stocks live_trader v5.2 passes over on day ds (Angel One refused them: the exchange's caution list)"""
    try:
        with open(BLOCKF) as fh:
            d = json.load(fh)
    except Exception:
        return set()
    out = set()
    for sym, e in (d if isinstance(d, dict) else {}).items():
        try:
            if str(e["first"]) <= ds and (date.fromisoformat(ds) - date.fromisoformat(str(e["last"]))).days <= BLOCK_DAYS:
                out.add(str(sym))
        except Exception:
            pass
    return out


def steady_pick(lists, ds):
    """v1.6: the STEADY stocks of a day from the AI's ordered lists, as live_trader v5.2 takes them: the first 2 shorts
    of S7 and the first buy of S9 (S4 before v1.6) that Angel One does not block -> [(sym, side)]"""
    blk = blocked_on(ds)
    out = []
    for sids, k, side in ((("S7",), STEADY["short"], -1), (("S9", "S4"), STEADY["buy"], 1)):
        lst = next((lists[s] for s in sids if lists.get(s)), [])
        out += [(sym, side) for sym in [str(y) for y in lst if str(y) not in blk][:k]]
    return out


def steady_legs(T, ds):
    """the STEADY legs of a day from the journal (9:11 = the picks at the open) or early.csv (9:06 = the pre-open
    picks): [(sym, side)] - the AI's 2 best shorts (S7) and its best buy (S9; S4 before v1.6), no cut (as daily_lab);
    v1.6: stocks Angel One blocks for the bot are passed over, as live_trader v5.2 does"""
    x = T[T.date.astype(str) == ds]
    return steady_pick({sid: [str(v) for v in x[x.strat == sid].sort_values("rank").sym.values]
                        for sid in ("S7", "S9", "S4")}, ds)


def steady_day(legs, dn, gross=1e5):
    """one STEADY day on the 5-min candles, as daily_lab: the legs with candles share `gross` at the 9:15 open, each
    with stop 5% / target 3% / out 15:10; at each 5-min close (9:20 .. 15:10) the book is valued (a leg still open at
    its close minus the costs of closing it, a closed leg at its exit, after Angel One charges + 0.05% a fill); all
    closed at the first close where it is up STEADY['lock'] % of gross. -> (rupees, lock time or '', [(sym, side, net %
    of the leg)]) or None if no leg has the day's candles"""
    grid, raw = np.arange(71), []
    for sym, side in legs:
        try:
            day, bar, o, h, l, c, v = GR.read_bars(f"{GR.SRC}/{sym}.csv")
        except Exception:
            continue
        a, b = int(np.searchsorted(day, dn)), int(np.searchsorted(day, dn, side="right"))
        if b > a and a > 0 and bar[a] == 0 and o[a] > 0:
            raw.append((sym, side, bar[a:b], o[a:b], h[a:b], l[a:b], c[a:b], float(c[a - 1])))
    if not raw:
        return None
    size, V = gross / len(raw), []
    for sym, side, bb, oo, hh, ll, cc, pcr in raw:
        ep = float(oo[0])
        j70 = int(np.searchsorted(bb, 70, side="right")) - 1
        px, why, k = exits_st(oo, hh, ll, cc, 0, j70, len(bb), pcr, ep, side, STEADY["stop"], STEADY["tgt"])
        mtm = side * (cc[np.searchsorted(bb, grid, side="right") - 1] - ep) / ep * 100
        c0 = -float(nets(side, np.array([ep]), np.array([ep]), np.zeros(1, np.int8), size)[0])
        nf = float(nets(side, np.array([ep]), np.array([float(px)]), np.array([int(why)], np.int8), size)[0])
        V.append(np.where(grid < min(int(bb[k]), 70), mtm - c0, nf))
    V = np.array(V)
    P = V.sum(0) * size / 100
    hit = np.flatnonzero(P >= STEADY["lock"] * gross / 100)
    t = int(hit[0]) if len(hit) else 70
    tm = f"{(560 + 5 * t) // 60:02d}:{(560 + 5 * t) % 60:02d}" if len(hit) else ""
    return float(P[t]), tm, [(x[0], x[1], round(float(V[i, t]), 2)) for i, x in enumerate(raw)]


def steady_read():
    if not os.path.exists(SFILE):
        return pd.DataFrame(columns=SCOLS)
    S = pd.read_csv(SFILE, dtype=str, keep_default_na=False)
    S["rs_1lakh"] = pd.to_numeric(S.rs_1lakh, errors="coerce").fillna(0.0)
    return S


def steady_track(J, E):
    """v1.4: each day's STEADY result with the 9:06 picks (early.csv) and the 9:11 picks (journal) - both hold only days
    whose candles are in - written once to steady.csv; returns the table"""
    S = steady_read()
    have, rows = {(a, b) for a, b in zip(S.date, S.src)}, []
    for src, T in (("9:06", E), ("9:11", J)):
        if T is None or not len(T):
            continue
        for ds in sorted(set(T.date.astype(str))):
            if (ds, src) in have or ds < START:
                continue
            legs = steady_legs(T, ds)
            r = steady_day(legs, dnum(date.fromisoformat(ds))) if legs else (0.0, "", [])
            if r is None:
                continue                                 # no candles for its stocks yet - tried again next evening
            rows.append(dict(date=ds, src=src, legs="|".join(f"{'BUY' if d_ > 0 else 'SHORT'}:{s_}:{n_:+.2f}"
                                                             for s_, d_, n_ in r[2]), lock=r[1], rs_1lakh=round(r[0], 1),
                             note="no picks" if not legs else "" if len(r[2]) == len(legs) else "a stock had no candles"))
    if rows:
        S = pd.concat([S, pd.DataFrame(rows, columns=SCOLS)], ignore_index=True).sort_values(["date", "src"])
        S.to_csv(SFILE + ".tmp", index=False)
        os.replace(SFILE + ".tmp", SFILE)
        log("STEADY: added " + ", ".join(sorted({f"{r['date']} {r['src']}" for r in rows})))
        S = steady_read()
    return S


def steady_plan(S, src):
    """the STEADY plan's Rs20,000 x5 account on the paper days (profits stay in; no trades under half its high)"""
    acct, peak = PLAN_CASH, PLAN_CASH
    for _, r in S[S.src == src].sort_values("date").iterrows():
        if acct >= 0.5 * peak and r.legs:
            acct += acct * 5 * float(r.rs_1lakh) / 1e5
            peak = max(peak, acct)
    return acct


def steady_short(S, ds):
    """v1.5: the evening Telegram - the STEADY plan with the 9:06 picks (what the real orders trade) in plain lines"""
    if S is None or not len(S):
        return ""
    r = S[(S.src == "9:06") & (S.date == ds)]
    T = S[(S.src == "9:06") & (S.legs != "")]
    L = [f"{EM['paper']} Paper result - {date.fromisoformat(ds):%a %d %b}"]
    if len(r) and r.iloc[0].legs:
        x = r.iloc[0]
        v = float(x.rs_1lakh)
        L.append("Steady (paper, Rs1 lakh): " + (f"{EM['green']} PROFIT" if v >= 0 else f"{EM['red']} LOSS") +
                 f" {inr(abs(v))}" + (f" (all closed {x.lock})" if x.lock else " (held to 15:10)"))
        L.append(" | ".join(f"{'SELL' if a[0] == 'SHORT' else a[0]} {a[1]} {float(a[2]):+.2f}%"
                            for a in (y.split(":") for y in x.legs.split("|"))))
    elif len(r):
        L.append("Steady (paper): no picks today")
    else:
        L.append("Steady (paper): no result for this day yet")
    if len(T):
        v = T.rs_1lakh.astype(float)
        L.append(f"Since {date.fromisoformat(T.date.min()):%d %b}: {pl(len(T), 'day')} - {int((v > 0).sum())} profit, "
                 f"{int((v < 0).sum())} loss, average {inr(v.mean(), sign=True)} a day")
    return "\n".join(L)


def morning_short(res, ds=""):
    """v1.5: the morning Telegram - the day's STEADY picks in one line (v1.6: blocked stocks passed over)"""
    sp = (res.get("early") or res["main"])["picks"]
    lg = [f"{'SELL' if d < 0 else 'BUY'} {s}" for s, d in steady_pick(
        {k: [x[0] for x in sp.get(k, [])] for k in ("S7", "S9", "S4")}, ds or f"{date.today()}")]
    return (f"{EM['paper']} Paper bot: Steady picks today - " + (", ".join(lg) or "none") +
            (" (9:06 prices)" if "early" in res else " (9:11 prices)"))


def tell(full, short=None):
    """v1.5: the full text to the log, the short one to Telegram (the full text if the short one fails or is empty)"""
    log("Telegram message, full text:\n" + full)
    s = None
    try:
        s = short() if callable(short) else short
    except Exception as e:
        log(f"(short Telegram text failed: {type(e).__name__}: {str(e)[:80]} - the full text is sent)")
    return tg(s or full)


def steady_line(x):
    """one steady.csv row in words"""
    if not x.legs:
        return "no picks"
    legs = ", ".join(f"{a[0]} {a[1]} {float(a[2]):+.2f}%" for a in (y.split(":") for y in x.legs.split("|")))
    return f"{legs} = {rs(float(x.rs_1lakh))}" + (f" (all closed {x.lock})" if x.lock else " (held to 15:10)")


def steady_text(S, ds=None, every=False):
    """the STEADY lines: every day (every) or the day ds (if given), and the totals since the first day"""
    if S is None or not len(S):
        return ""
    L = ["\nSTEADY PLAN (paper; at Rs1 lakh = Rs20,000 x5: 2 best shorts + best buy at the open, stop 5% target 3%,"
         " all closed once the day is up Rs250):"]
    if every:
        L += [f"{x.date} {x.src}: {steady_line(x)}" for x in S.itertuples()]
    for src in ("9:06", "9:11"):
        r = S[(S.src == src) & (S.date == ds)]
        if ds and len(r):
            L.append(f"today {src} picks: {steady_line(r.iloc[0])}")
    for src in ("9:06", "9:11"):
        T = S[(S.src == src) & (S.legs != "")]
        if len(T):
            v = T.rs_1lakh.astype(float)
            L.append(f"since {T.date.min()}, {src} picks: {pl(len(T), 'day')}, {int((v > 0).sum())} green {int((v < 0).sum())}"
                     f" red, avg {rs(v.mean())}/day, Rs20,000 -> Rs{steady_plan(S, src):,.0f}")
    return "\n".join(L)


def rs_shared(T):
    """rupees when each day's trades in T share Rs1 lakh (= Rs20,000 at 5x): smaller trades pay more charges"""
    out = 0.0
    for ds, g in T.groupby("date"):
        size = 1e5 / len(g)
        for side, gg in g.groupby("side"):
            v = nets(-1 if side == "SHORT" else 1, gg.entry.values.astype(float), gg.exit.values.astype(float),
                     gg.why.map(WHYR).fillna(0).values.astype(np.int8), size)
            out += float((v / 100 * size).sum())
    return out


def plan_run(J):
    """the user's plan on the paper days since START: start Rs20,000; each day 1 trade per Rs20,000 in the account
    (at least 1, at most 12) in the AI's order (short 1-3, buy 1, short 4-10, small gap 1); the account x 5 shared by
    the day's trades; profits stay in the account; no new trades while it is under half its high (the live 50% stop)"""
    acct, peak, out = PLAN_CASH, PLAN_CASH, []
    for ds in sorted(set(J.date)):
        T = J[J.date == ds]
        lst = []
        for sid, rk in PRIO:
            r = T[(T.strat == sid) & (T["rank"] == rk)]
            if len(r):
                lst.append(r.iloc[0])
        if acct < 0.5 * peak or not lst:
            out.append((ds, 0, 0.0, acct))
            continue
        lst = lst[:max(1, min(PLAN_MAX, int(acct // PLAN_STEP)))]
        size, pnl = acct * 5 / len(lst), 0.0
        for x in lst:
            v = float(nets(-1 if x.side == "SHORT" else 1, np.array([float(x.entry)]), np.array([float(x.exit)]),
                           np.array([WHYR.get(x.why, 0)], np.int8), size)[0])
            pnl += v / 100 * size
        acct += pnl
        peak = max(peak, acct)
        out.append((ds, len(lst), pnl, acct))
    return out


def plan_next(pr):
    """trades the plan takes on the next day: 1 per Rs20,000 (1..12), none while under half its high"""
    acct = pr[-1][3] if pr else PLAN_CASH
    peak = max([PLAN_CASH] + [x[3] for x in pr])
    return 0 if acct < 0.5 * peak else max(1, min(PLAN_MAX, int(acct // PLAN_STEP)))


def evening_text(J, U, today, hist, E=None):
    ds = f"{today}"
    L = [f"9:15 PAPER {today:%a %d %b} - results (5-min candles, Rs1 lakh a trade, after costs; no orders)"]
    T = J[J.date == ds]
    for sid, name, key, q, k, pz in STRATS:
        r = T[T.strat == sid].sort_values("rank")
        if not len(r):
            L.append(f"{sid} {name}: no pick")
        elif len(r) == 1:
            x = r.iloc[0]
            L.append(f"{sid} {x.side} {x.sym} {x.gap:+.2f}% -> {x.why} {x.net_pct:+.2f}% {rs(x.rs_1lakh)}"
                     + ("" if x.counted else " (paused: paper only)")
                     + ("" if not x.morning or x.morning == x.sym else f" [morning: {x.morning}]"))
        else:
            L.append(f"{sid} {name}: {len(r)} trades, {int((r.net_pct > 0).sum())} won, avg {r.net_pct.mean():+.2f}%,"
                     f" {rs(r.rs_1lakh.sum())}" + ("" if r.counted.all() else " (paused: paper only)"))
            L.append("   " + ", ".join(f"{x.sym} {x.net_pct:+.1f}%" for _, x in r.iterrows()))
    t12 = T[T.strat.isin(PLAN12)]
    if len(t12):
        L.append(f"12 A DAY (S7+S4+S8, every trade): {pl(len(t12), 'trade')}, {int((t12.net_pct > 0).sum())} won, avg "
                 f"{t12.net_pct.mean():+.2f}%: {rs(t12.rs_1lakh.sum())} at Rs1 lakh each, {rs(rs_shared(t12))} with "
                 f"Rs20,000 shared")
    L.append(f"\nSince {START}:")
    for sid, name, key, q, k, pz in STRATS:
        r = J[(J.strat == sid) & (J.counted == 1)]
        n0, a0 = hist[sid]
        L.append(f"{sid} {name}: {len(r)} trade{'' if len(r) == 1 else 's'}, {int((r.net_pct > 0).sum())} won"
                 + (f", avg {r.net_pct.mean():+.2f}%, {rs(r.rs_1lakh.sum())}" if len(r) else "")
                 + (f" (backtest avg {a0:+.2f}%)" if n0 else ""))
    a12 = J[J.strat.isin(PLAN12)]
    if len(a12):
        L.append(f"12 A DAY: {pl(len(a12), 'trade')} on {pl(a12.date.nunique(), 'day')}, {int((a12.net_pct > 0).sum())} won, avg "
                 f"{a12.net_pct.mean():+.2f}%: {rs(a12.rs_1lakh.sum())} at Rs1 lakh each, {rs(rs_shared(a12))} with "
                 f"Rs20,000 shared")
    pr = plan_run(J)
    if pr:
        td = [x for x in pr if x[0] == ds]
        L.append(f"\nYOUR PLAN (Rs20,000 from {START}, 1 trade per Rs20,000, x5, profits reinvested):")
        if td:
            L.append(f"today {pl(td[0][1], 'trade')}: {rs(td[0][2])} -> account Rs{td[0][3]:,.0f}")
        nt, nx = sum(x[1] for x in pr), plan_next(pr)
        L.append(f"since {START}: {pl(nt, 'trade')} on {pl(len(pr), 'day')}, account Rs{pr[-1][3]:,.0f} "
                 f"({(pr[-1][3] / PLAN_CASH - 1) * 100:+.1f}%), next day "
                 + (pl(nx, "trade") if nx else "no trades (under half its high: the 50% stop)"))
    mm = J[(J.morning != "") & (J.date == ds)]
    if len(mm):
        L.append(f"Morning picks = evening picks: {int((mm.morning == mm.sym).sum())} of {len(mm)}")
    try:
        L += early_text(E, J, ds)
    except Exception as e:
        L.append(f"(9:06 lines not shown: {type(e).__name__})")
    return "\n".join(L)


# ---------------------------------------------------------------- morning: Kite prices -> picks on Telegram
def quote_all(K, keys, tries=3):
    out, last = {}, 0.0
    for i in range(0, len(keys), 500):
        for a in range(tries):
            w = 1.05 - (time.time() - last)
            if w > 0:
                time.sleep(w)
            last = time.time()
            try:
                out.update(K.quote(keys[i:i + 500]) or {})
                break
            except Exception as e:
                log(f"  quote failed ({type(e).__name__}: {str(e)[:60]})")
                time.sleep(1.5)
    return out


def prices_of(Q, today, early, RD):
    """{sym: opening price}. Main pass (9:11): Kite's open (or last price) of a stock with a trade today; if Kite
    shows no pre-open trade times at all, an open that is not yesterday's. Early pass (9:06, before the auction):
    Kite's open while it is not yesterday's open = the auction's indicative price (v1.2; Kite's last price is still
    yesterday's at 9:06)."""
    rows, nq, nfresh, circ = [], 0, 0, {}
    for k, q in Q.items():
        s = k.split(":", 1)[1]
        oh = q.get("ohlc") or {}
        op, lp = float(oh.get("open") or 0), float(q.get("last_price") or 0)
        ltt = q.get("last_trade_time")
        fresh = ltt is not None and str(ltt)[:10] == f"{today}"
        circ[s] = (float(q.get("upper_circuit_limit") or 0), float(q.get("lower_circuit_limit") or 0))
        rows.append((s, op, lp, fresh, float(oh.get("close") or 0)))
        if s != "NIFTY 50" and (op > 0 or lp > 0):
            nq += 1
            nfresh += fresh
    rule = "early open" if early else ("trade time" if nfresh >= 0.2 * max(nq, 1) else "open not yesterday's")
    P, info = {}, {"open": 0, "last": 0, "none": 0, "rule": rule}
    for s, op, lp, fresh, cl in rows:
        if s == "NIFTY 50":
            if cl > 0 and lp > 0:
                P["__NIFTY_GAP__"] = (lp / cl - 1) * 100
            continue
        px, src = 0.0, "none"
        if early:
            yo = (RD.get(s) or {}).get("yo")
            if op > 0 and yo is not None and abs(op - yo) > 1e-9:
                px, src = op, "open"
        elif rule == "trade time":
            if fresh:
                px, src = (op, "open") if op > 0 else (lp, "last")
        else:
            yo = (RD.get(s) or {}).get("yo")
            if op > 0 and yo is not None and abs(op - yo) > 1e-9:
                px, src = op, "open"
        if px > 0:
            P[s] = px
            info[src] += 1
        else:
            info["none"] += 1
    return P, circ, info


def early_file(today, t1, info, pk, P, circ, R):
    """v1.3: the 9:06 picks, written at once for live_trader v4's pre-open trade (data/openpaper/early_<date>.json:
    the picks, each picked stock's 9:06 price and Kite's price band); never stops the paper run"""
    try:
        syms = sorted({x[0] for v in pk.values() for x in v})
        d = dict(date=f"{today}", t=f"{t1:%H:%M:%S}", made=f"{now():%H:%M:%S}", info=info,
                 picks={k: [[x[0], round(float(x[1]), 3), round(float(x[2]), 4)] for x in v] for k, v in pk.items()},
                 px={s: round(float(P[s]), 2) for s in syms if P.get(s)},
                 band={s: [float(circ[s][0]), float(circ[s][1])] for s in syms if s in circ},
                 paused=sorted(s for s, v in (R.get("live") or {}).items() if not v))
        f = f"{OUT}/early_{today}.json"
        with open(f + ".tmp", "w") as fh:
            json.dump(d, fh)
        os.replace(f + ".tmp", f)
        log("9:06 pick file written: the day's best short " + (pk.get("S7") or [["-"]])[0][0])
    except Exception as e:
        log(f"(the 9:06 pick file was not written: {type(e).__name__}: {str(e)[:80]})")


def morning():
    t = now()
    today = t.date()
    if not trading_day(today) and not TEST:
        return log(f"{today} is not a trading day")
    lk = open(f"{OUT}/.morning.lock", "w")
    try:
        fcntl.flock(lk, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        sys.exit("open_paper morning is already running")
    try:
        R = pickle.load(open(READY, "rb"))
    except Exception:
        R = None
    if R is None or R["day"] != f"{today}":
        msg = f"not ready for {today} (last evening's run made {R['day'] if R else 'nothing'})"
        log(msg)
        tg(f"9:15 PAPER {today:%a %d %b}: {msg} - no picks today")
        return
    at = lambda h, m, s=0: datetime(today.year, today.month, today.day, h, m, s, tzinfo=IST)
    if TEST:
        T0 = now()
        at = lambda h, m, s=0: T0 + timedelta(seconds=(h * 3600 + m * 60 + s - 9 * 3600) / 30)

    def sleep_until(x):
        while (x - now()).total_seconds() > 0:
            time.sleep(min(30.0, max(0.05, (x - now()).total_seconds())))

    import kite_auth as KA
    K = None
    while now() < at(9, 10, 50):
        try:
            K = KA.get_kite()
            if K is not None:
                K.profile()
                break
        except Exception as e:
            log(f"Kite not ready ({type(e).__name__}) - waiting")
            K = None
        time.sleep(2 if TEST else 30)
    if K is None:
        tg(f"9:15 PAPER {today:%a %d %b}: no Kite login by 9:11 - no picks today")
        return log("no Kite login by 9:11")
    JS = set(R["junk"])
    RD = {s: r for s, r in R["ready"].items() if r["avg_cs"] >= 19000}
    keys = list(dict.fromkeys([f"NSE:{s}" for s in sorted(RD)] + ["NSE:NIFTYBEES", "NSE:NIFTY 50"]))
    log(f"Kite OK - {len(keys):,} stocks to price; paused: " + (", ".join(s for s, v in R["live"].items() if not v)
                                                               or "none"))
    res = {}
    for tag, (h, m, s) in (("early", (9, 6, 0)), ("main", (9, 11, 15))):
        if now() > at(h, m, s) + timedelta(seconds=60):
            continue
        sleep_until(at(h, m, s))
        t1 = now()
        Q = quote_all(K, keys)
        P, circ, info = prices_of(Q, today, tag == "early", RD)
        C = live_rows(RD, R["nifty"], P, today, JS, circ)
        SC = score_live(C, R, JS, R["live"])
        pk = strat_picks(SC, R)
        if tag == "early":
            early_file(today, t1, info, pk, P, circ, R)
        res[tag] = dict(t=f"{t1:%H:%M:%S}", info=info, picks=pk,
                        top={f"{a}|{b}": [[s_, round(float(g_), 3), round(float(p_), 4)] for s_, g_, p_ in
                                          zip(T.sym.values[:10], T.gap_real.values[:10], T.p.values[:10])]
                             for (a, b), T in SC.items() if len(T) and "p" in T},
                        n={f"{a}|{b}": int(len(T)) for (a, b), T in SC.items()})
        log(f"{tag} prices {t1:%H:%M:%S} ({info['rule']}): open {info['open']}, last {info['last']}, "
            f"none {info['none']} | "
            + " | ".join(f"{sid} {','.join(x[0] for x in v) or '-'}" for sid, v in pk.items()))
        if len(C):
            C.to_csv(f"{OUT}/morning_{today}_{tag}.csv.gz", index=False, compression="gzip")
    json.dump(res, open(f"{OUT}/morning_{today}.json", "w"), indent=1)
    if "main" in res:
        txt = morning_text(res["main"], today, R)
        if "early" in res:
            ep = res["early"]["picks"]
            txt += (f"\n9:06 (pre-open price, {res['early']['info']['open']} stocks): S1 "
                    + (",".join(x[0] for x in ep.get("S1", [])) or "-") + " | shorts "
                    + (" ".join(x[0] for x in ep.get("S7", [])) or "-"))
        try:                                         # v1.4: the STEADY plan's legs (9:06 picks if there, else 9:11)
            sp = (res.get("early") or res["main"])["picks"]
            lg = [f"{'SHORT' if d < 0 else 'BUY'} {s}" for s, d in steady_pick(
                {k: [x[0] for x in sp.get(k, [])] for k in ("S7", "S9", "S4")}, f"{today}")]
            txt += (f"\nSTEADY today ({'9:06' if 'early' in res else '9:11'} picks, paper): " + (", ".join(lg) or "no picks")
                    + " - stop 5% target 3%, all closed once up 0.25%")
        except Exception as e:
            txt += f"\nSTEADY today: not shown ({type(e).__name__})"
        tell(txt, lambda: morning_short(res, f"{today}"))


def morning_text(m, today, R):
    L = [f"9:15 PAPER PICKS {today:%a %d %b} (prices {m['t'][:5]}; paper only, no orders)"]
    if m["info"]["open"] + m["info"]["last"] == 0:
        L.append("Kite showed no opening prices yet - no picks today (the evening still checks the day)")
    for key in UNIV:
        top = m["top"].get(f"{key[0]}|{key[1]}", [])
        n = m["n"].get(f"{key[0]}|{key[1]}", 0)
        L.append(f"{UNAME[key]} ({n}):")
        if not top:
            L.append("  none")
        for i, (s, g, p) in enumerate(top[:3], 1):
            who = [sid for sid, v in m["picks"].items() if any(x[0] == s for x in v)]
            L.append(f"  {i}. {s} {g:+.2f}% score {p:.3f}" + (" -> " + " ".join(
                sid + ("(paused)" if not R["live"].get(sid, True) else "") for sid in who) if who else ""))
    pk = m["picks"]
    L.append("12 A DAY: SHORT " + (" ".join(x[0] for x in pk.get("S7", [])) or "-") + " | BUY "
             + (" ".join(x[0] for x in pk.get("S4", [])) or "-") + " | SMALL " + (" ".join(x[0] for x in pk.get("S8", []))
                                                                              or "-"))
    try:                                             # the user's plan: today's trades from the paper account so far
        pr = plan_run(pd.read_csv(JOURNAL, dtype={"morning": str})) if os.path.exists(JOURNAL) else []
        acct, nx = (pr[-1][3] if pr else PLAN_CASH), plan_next(pr)
        lst = [f"{'BUY' if s == 'S4' else 'SHORT'} {pk[s][r - 1][0]}" for s, r in PRIO if len(pk.get(s, [])) >= r][:nx]
        L.append(f"YOUR PLAN today (account Rs{acct:,.0f}): "
                 + (", ".join(lst) + f" - Rs{acct * 5 / len(lst):,.0f}" + (" each" if len(lst) > 1 else "") if lst
                    else "no trades (under half its high: the 50% stop)" if not nx else "no pick"))
    except Exception as e:
        L.append(f"YOUR PLAN today: not shown ({type(e).__name__})")
    L.append("S1 short day's best | S2 short top 25% best 3 | S3 short top 10% | S4 buy day's best | "
             "S5 buy top 10% | S6 short 0.5-1% top 25% | S7 short best 10 | S8 short 0.5-1% day's best")
    return "\n".join(L)


# ---------------------------------------------------------------- self-test: morning maths = backtest
def selftest(ndays=10):
    """For the last ndays days of the data: every stock's numbers from the candles BEFORE the day + the day's real
    9:15 open -> live_rows() -> must equal the scan's rows; the market numbers must equal the SAME-DAY view (what that
    day's evening scan computes - the backtest's look at past days decides "file long enough" with later data for a
    few thin / new stocks); the month's model on the scan's rows with the same-day market numbers -> the same scores
    and picks."""
    wait_quiet()
    d0 = load_or_scan()
    C = add_feats(d0["C"])
    days = sorted(set(C.day))[-ndays:]
    fl = files()
    log(f"self-test on {dt(days[0])}..{dt(days[-1])}: re-reading {len(fl):,} files ...")
    RDs, OPENs, SAME, nifty = {d: {} for d in days}, {d: {} for d in days}, {d: [] for d in days}, {}
    for f in fl:
        try:
            day, bar, o, h, l, c, v = GR.read_bars(f"{GR.SRC}/{f}")
        except Exception:
            continue
        for d in days:
            j = int(np.searchsorted(day, d))
            if j >= len(day) or day[j] != d or bar[j] != 0:
                continue
            r = ready_of(day[:j], bar[:j], o[:j], h[:j], l[:j], c[:j], v[:j])
            if r is not None:
                RDs[d][f[:-4]] = r
                OPENs[d][f[:-4]] = float(o[j])
            e = int(np.searchsorted(day, d, side="right"))          # that day's evening scan: candles up to day d
            st = np.flatnonzero(np.r_[True, day[1:e] != day[:e - 1]])
            b0d = np.flatnonzero(bar[:e][st] == 0)
            nb = len(b0d)
            if e >= 300 and nb >= 22 and b0d[-1] >= 1:
                b0i = st[b0d]
                cs = np.r_[0.0, np.cumsum(v[:e][b0i])]
                q = nb - 1
                pcr = c[b0i[q] - 1]
                if (cs[q] - cs[q - 20]) / 20 >= 20000:
                    SAME[d].append(np.float32((o[j] - pcr) / pcr * 100))
            if f == "NIFTYBEES.csv" and j >= 2:
                st2 = np.flatnonzero(np.r_[True, day[1:j] != day[:j - 1]])
                dc = c[:j][np.r_[st2[1:], j] - 1]
                nifty[d] = dict(close=float(dc[-1]), prev=(dc[-1] / dc[-2] - 1) * 100 if len(dc) > 1 else np.nan)
    JS = {s_ for s_ in set(C.sym.astype(str)) if junk(s_)}
    U = universes(C, JS)
    for key, S in U.items():
        I = S["I"]
        S["N"] = nets(S["d"], S["ep"], d0["PX"][I], d0["WHY"][I])
    MK = [OF.index("mkt_gap"), OF.index("mkt_up"), OF.index("mkt_dn")]
    bad_f, bad_m, bt_m, shown, n_rows, same_days, n_days, maxdp, extra, MC = 0, 0, 0, 0, 0, 0, 0, 0.0, 0, {}
    for d in days:
        L = live_rows(RDs[d], nifty.get(d), dict(OPENs[d]), dt(d), JS)
        if not len(L):
            continue
        g = np.array(SAME[d], np.float32)
        emk = [float(np.median(g)), float((g >= 1).mean()), float((g <= -1).mean())] if len(g) else [np.nan] * 3
        for col, val in zip(("mkt_gap", "mkt_up", "mkt_dn"), emk):
            a = float(L[col].iloc[0])
            if not np.isclose(a, val, rtol=1e-9, atol=1e-12, equal_nan=True):
                bad_m += 1
                if shown < 5:
                    shown += 1
                    log(f"  MARKET DIFF {dt(d)} {col}: morning {a} vs same-day {val}")
        Cd = C[C.day == d].set_index(C[C.day == d].sym.astype(str))
        if len(Cd) and not np.allclose(Cd[["mkt_gap", "mkt_up", "mkt_dn"]].iloc[0].values.astype(float), emk,
                                       rtol=1e-9, atol=1e-12, equal_nan=True):
            bt_m += 1
        Lx = L.set_index("sym")
        common = Lx.index.intersection(Cd.index)
        extra += len(Lx.index.difference(Cd.index))
        for col in [c_ for c_ in OF if c_ not in ("n_side", "mkt_gap", "mkt_up", "mkt_dn")]:
            a, b = Lx.loc[common, col].astype(float).values, Cd.loc[common, col].astype(float).values
            ok = np.isclose(a, b, rtol=1e-9, atol=1e-9, equal_nan=True)
            if not ok.all():
                bad_f += int((~ok).sum())
                if shown < 5:
                    shown += 1
                    w = np.flatnonzero(~ok)[0]
                    log(f"  DIFF {dt(d)} {common[w]} {col}: morning {a[w]} vs scan {b[w]}")
        n_rows += len(common)
        # same scores / picks: the month's model; the morning rows with the scan's frozen / strict flags, the scan's
        # rows with the same-day market numbers
        L2 = L.copy()
        L2["frozen0"] = L2.sym.map(Cd.frozen0).fillna(False).astype(bool).values
        L2["strict"] = L2.sym.map(Cd.strict).fillna(False).astype(bool).values
        M = GR.month_of(d)
        if M not in MC:
            MC[M] = dict(models={key: fit_month(S["X"], (S["N"] > 0).astype(int), S["day"], S["mon"], M)
                                 for key, S in U.items()})
        R = MC[M]
        SC = score_live(L2, R, JS, {})
        pk = strat_picks(SC, R)
        ok_day = True
        for sid, name, key, q, k, pz in STRATS:
            S, f = U[key], R["models"][key]
            te = S["day"] == d
            if f is None or not te.any():
                continue
            Xd = S["X"][te].copy()
            for ci, val in zip(MK, emk):
                Xd[:, ci] = np.float32(val)
            p = f["model"].predict_proba(Xd)[:, 1]
            o_ = np.argsort(-p, kind="stable")
            cut = f["thr"][q] if q < 1 else -1
            want = [S["sym"][te][i] for i in o_ if p[i] >= cut][:k]
            got = [x[0] for x in pk.get(sid, [])]
            T = SC.get(key)
            if T is not None and len(T):
                mp = dict(zip(S["sym"][te], p))
                dp = [abs(mp[s_] - pp) for s_, pp in zip(T.sym, T.p) if s_ in mp]
                maxdp = max([maxdp] + dp)
            if want != got:
                ok_day = False
                if shown < 8:
                    shown += 1
                    log(f"  PICK DIFF {dt(d)} {sid}: backtest {want} vs morning maths {got}")
        n_days += 1
        same_days += ok_day
    log(f"SELF-TEST: {n_rows:,} rows, {bad_f} stock-number differences, {bad_m} market-number differences (vs the "
        f"same-day view); scores max diff {maxdp:.2e}; same picks on {same_days} of {n_days} days; {extra} morning-only "
        f"rows; (the backtest's own market numbers differ from the same-day view on {bt_m} of {n_days} days - later "
        f"file lengths, harmless)")
    good = bad_f == 0 and bad_m == 0 and same_days == n_days and maxdp < 1e-9
    print("SELF-TEST: " + ("ALL GOOD" if good else "PROBLEM - send me these lines"))
    return good


def status():
    if os.path.exists(READY):
        try:
            R = pickle.load(open(READY, "rb"))
            print(f"ready for {R['day']} (data to {R['asof']}, made {R['made']}), {len(R['ready']):,} stocks, paused: "
                  + (", ".join(s for s, v in R["live"].items() if not v) or "none"))
        except Exception as e:
            print(f"ready.pkl unreadable ({e})")
    else:
        print("not ready for a next day (the evening run makes it)")
    if os.path.exists(JOURNAL):
        J = pd.read_csv(JOURNAL)
        print(f"journal since {START}: {len(J)} picks on {J.date.nunique()} days")
        for sid, name, key, q, k, pz in STRATS:
            r = J[(J.strat == sid) & (J.counted == 1)]
            print(f"  {sid} {name}: {len(r)} counted, {int((r.net_pct > 0).sum())} won"
                  + (f", {r.net_pct.mean():+.2f}%, {rs(r.rs_1lakh.sum())}" if len(r) else ""))
    try:
        SD = steady_read()
        for src in ("9:06", "9:11"):
            tr = SD[(SD.src == src) & (SD.legs != "")]
            if len(tr):
                v = tr.rs_1lakh.astype(float)
                print(f"  STEADY {src} picks: {pl(len(tr), 'day')}, {int((v > 0).sum())} green, avg {rs(v.mean())}/day"
                      f" at Rs1 lakh, Rs20,000 -> Rs{steady_plan(SD, src):,.0f}")
    except Exception as e:
        print(f"  STEADY: not readable ({type(e).__name__})")
    for f in sorted(glob.glob(f"{OUT}/morning_*.json"))[-3:]:
        m = json.load(open(f))
        print(f"{os.path.basename(f)}: " + "; ".join(
            f"{tag} {v['t']}: " + " ".join(f"{s}={','.join(x[0] for x in p) or '-'}" for s, p in v["picks"].items())
            for tag, v in m.items()))


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "status"
    if cmd == "evening":
        lk = open(f"{OUT}/.evening.lock", "w")
        try:
            fcntl.flock(lk, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            sys.exit("open_paper evening is already running")
        evening(send="nosend" not in sys.argv)
    elif cmd == "morning":
        morning()
    elif cmd == "test":
        sys.exit(0 if selftest() else 1)
    elif cmd == "steady":                            # v1.4: fill in the STEADY days so far, print them + Telegram
        lk = open(f"{OUT}/.evening.lock", "w")
        try:
            fcntl.flock(lk, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            sys.exit("the paper bot's evening run is busy - try again in 10 minutes. Nothing changed.")
        if busy():
            sys.exit(f"{busy()} is running - try again when it is done. Nothing changed.")
        J = pd.read_csv(JOURNAL, dtype={"morning": str, "date": str, "sym": str}) if os.path.exists(JOURNAL) else None
        E = pd.read_csv(EARLY, dtype={"sym": str, "date": str}) if os.path.exists(EARLY) else None
        SD = steady_track(J, E)
        txt = steady_text(SD, every=True).lstrip("\n") or "STEADY PLAN: no paper days yet"
        print(txt)
        tg(txt)
    else:
        status()
