#!/usr/bin/env python3
"""lab_sim.py v1.0 (2026-12-14) - THE LIVE LAB'S SIMULATOR. Paper maths only: it reads the 5-minute candles in ml_data
(nse_fill adds each day's candles at 15:45), the recorder's snapshots (lab_rec) and, for 'check', Kite prices through the
bot's saved login. It never places, changes or cancels an order, never logs in, never calls Angel One.
  day [date]    after the close (cron 16:50 + 20:20 IST, Mon-Fri): every stock's day - every big move (1.5%+ in 15 min),
                what came just before it, which of the 7 fixed patterns fired early or failed, paper trades of each
                pattern with slippage + Angel One charges, the order book before the moves (recorder) -> Telegram +
                data/lab/sim/day_<date>.txt / .json + fwd/trades_<date>.csv.gz. A missed day (no Kite login) is done
                the next evening.
  history       the same 7 patterns on every year in ml_data (cron 22:30 IST until done; pauses at 7:30 on trading
                days and goes on the next night; nice 19) -> hist/summary.json + Telegram
  week          Saturday 11:00: the patterns ranked by profit a day after charges - only those that held up on the
                3 years AND on the forward days count -> week_<date>.txt + Telegram
  check SYM [date HH:MM]   one stock now (Kite, read-only) or at a past time (ml_data): VWAP, RSI 5m/15m, EMA 9/21,
                ATR, volume, order book, Nifty, sector -> the 0-100 score, its 3-year record, entry / stop / target
  status        what is done so far
The 7 patterns, the score and the exits were fixed on 14 Dec 2026 BEFORE any test, so every past and forward day is a
day they were not built on. A pattern is KEPT only when it holds on both; until then every signal is a GUESS."""
import os

os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
os.environ.setdefault("OMP_NUM_THREADS", "1")
import csv
import fcntl
import glob
import gzip
import io
import json
import math
import re
import resource
import subprocess
import sys
import time
import urllib.parse
import urllib.request
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

VERSION = "v1.0"
SAI = os.environ.get("SAI", "/root/sai")
sys.path.insert(0, SAI)
IST = ZoneInfo("Asia/Kolkata")
ML = f"{SAI}/ml_data"
LAB = f"{SAI}/data/lab"
SIM = f"{LAB}/sim"
HIST = f"{SIM}/hist"
NB, FIRST_SIG, LAST_SIG, LAST_EXIT = 75, 3, 66, 70      # 5-min bars 9:15 (0) .. 15:25 (74); signals on the 9:35-14:50
BIG = 0.015                                              # closes, entries at the next open, exits by the 15:10 close
TRADE_RS, ACCT = 50000.0, 30000.0                        # paper trade size; the account the fall is measured on
FALL_MAX = float(os.environ.get("LAB_FALL", "25"))      # deepest fall accepted, % of ACCT
LIQ, CENSUS = 1e8, 1e7                                   # Rs 10 crore / Rs 1 crore a day (average of the 10 days before)
SLIP_IN, SLIP_STOP, SLIP_TIME = 0.001, 0.002, 0.001      # targets are limit orders: no slippage
EXITS = (("30m", 0.0075, 0.015, 6), ("day", 0.015, 0.03, None))   # name, stop, target, most bars held
PATS = {"VS": "volume spike: 3x volume, a 0.3% bar, on its side of VWAP",
        "EC": "EMA 9/21 cross + RSI 5m 55+/45- + VWAP side",
        "OR": "first break of the 9:15-9:30 range with 1.5x volume (by 11:00)",
        "NM": "0.8% in 15 min with Nifty (0.15%+) and its sector the same way, 1.5x volume",
        "RF": "fade: RSI 5m 80+/20- and 1.5 ATR away from VWAP",
        "SQ": "a quiet stock (ATR 60% of normal) breaks its 1-hour high/low with 2x volume",
        "SC": "the 0-100 score reaches 70 its way"}
PL = list(PATS)
MODES = ("up", "dn", "both")
EXCL = ("-SM", "-ST", "-BE", "-BZ", "-XT")
TAIL = 200_000                                           # bytes read from the end of a file for a day (~45 days)
JOBS = ("nse_fill.py", "kite_history.py", "open_paper.py", "money_paper.py", "paper_trader.py", "add_all.py",
        "fast_ai.py", "deep_lab.py", "combo_history.py", "catchup.py")
N500_URLS = ("https://nsearchives.nseindia.com/content/indices/ind_nifty500list.csv",
             "https://archives.nseindia.com/content/indices/ind_nifty500list.csv",
             "https://www.niftyindices.com/IndexConstituent/ind_nifty500list.csv")
COND = (("vol2", "volume 2x+ normal"), ("vol3", "volume 3x+ normal"), ("vwap", "on the move's side of VWAP"),
        ("ema", "EMA 9/21 already pointing its way"), ("rsiz", "RSI 5m in its zone (55-75 up / 25-45 down)"),
        ("rsix", "RSI 5m stretched its way (75+ / 25-)"), ("nifty", "Nifty already moving its way (15 min)"),
        ("sect", "its sector moving its way"), ("atrx", "ATR expanding (1.2x an hour before)"),
        ("edge", "within 0.3% of the day's high (up) / low (down)"), ("sc70", "score 70+ its way"))
FEATS = ("O", "H", "L", "C", "V", "e9", "e21", "sp3", "up1", "rsi5", "rsi15", "atr", "atr12", "vwap", "volx", "r15",
         "rbar", "hi12", "lo12", "hod", "lod", "nr15")
SCALS = ("liq", "pc", "orh", "orl", "r20")
FIXED = "2026-12-14"                                     # the day the patterns were fixed: forward days start here
HOL = None
FORCE = os.environ.get("LS_FORCE") == "1"


# ---------------------------------------------------------------- small helpers
def now():
    f = os.environ.get("LS_NOW")
    return datetime.strptime(f, "%Y-%m-%d %H:%M").replace(tzinfo=IST) if f else datetime.now(IST)


def log(s):
    print(f"{now():%H:%M:%S} {s}", flush=True)


def dstr(d):
    return f"{date(1970, 1, 1) + timedelta(days=int(d))}"


def dnum(ds):
    return (date.fromisoformat(ds) - date(1970, 1, 1)).days


def hhmm(b):
    m = 555 + 5 * int(b)
    return f"{m // 60:02d}:{m % 60:02d}"


def rs(x):
    return f"Rs{x:+,.0f}"


def holidays():
    out = set()
    for f in ("live_trader.py", "open_paper.py"):
        try:
            m = re.search(r"^HOLIDAYS = \{([^}]*)\}", open(f"{SAI}/{f}").read(), re.M)
            out |= set(re.findall(r"\d{4}-\d\d-\d\d", m.group(1))) if m else set()
        except Exception:
            pass
    return out


def trading(d):
    global HOL
    if HOL is None:
        HOL = holidays()
    return d.weekday() < 5 and f"{d}" not in HOL


def busy():
    """a data job / paper bot evening running now -> its name (exact ps parsing, never pgrep -f)"""
    try:
        ps = subprocess.run(["ps", "-eo", "pid=,args="], capture_output=True, text=True).stdout.splitlines()
    except Exception:
        return None
    for x in ps:
        w = x.split()
        if len(w) > 2 and w[0].isdigit() and int(w[0]) != os.getpid() and os.path.basename(w[1]).startswith("python"):
            py = [os.path.basename(a) for a in w[2:] if a.endswith(".py")]
            if py and py[0] in JOBS and not (py[0] in ("open_paper.py", "money_paper.py") and "morning" in w):
                return py[0]
    return None


def wait_quiet(minutes):
    """wait while a data job runs (at most `minutes`); True when quiet"""
    end = time.time() + 60 * minutes
    while True:
        b = busy()
        if not b:
            return True
        if time.time() > end:
            log(f"  {b} is still running - not now")
            return False
        log(f"  waiting for {b} to finish")
        time.sleep(60)


def mem_mb():
    try:
        for ln in open("/proc/meminfo"):
            if ln.startswith("MemAvailable:"):
                return int(ln.split()[1]) / 1024
    except Exception:
        pass
    return 9999.0


def slow_down(gb):
    """nice 19 and a memory ceiling, so the bots always come first"""
    try:
        os.nice(max(0, 19 - os.nice(0)))
    except Exception:
        pass
    try:
        lim = int(gb * 2 ** 30)
        resource.setrlimit(resource.RLIMIT_AS, (lim, lim))
    except Exception:
        pass


def lock(name):
    os.makedirs(SIM, exist_ok=True)
    fh = open(f"{SIM}/.{name}.lock", "w")
    try:
        fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
        return fh
    except OSError:
        return None


def tg(text):
    """one Telegram message (telegram.json read the bot's way, never printed); never stops the run"""
    flat = {}

    def walk(x):
        for k, v in (x.items() if isinstance(x, dict) else enumerate(x) if isinstance(x, list) else []):
            walk(v) if isinstance(v, (dict, list)) else flat.setdefault(str(k).lower(), v)
    try:
        walk(json.load(open(f"{SAI}/telegram.json")))
        tok = next((str(v) for k, v in flat.items() if "token" in k and ":" in str(v)), None)
        chat = next((v for k, v in flat.items() if "chat" in k and str(v).strip()), None)
        if tok and chat:
            api = os.environ.get("TG_API", "https://api.telegram.org")
            data = urllib.parse.urlencode({"chat_id": chat, "text": text[:4000]}).encode()
            urllib.request.urlopen(urllib.request.Request(f"{api}/bot{tok}/sendMessage", data=data), timeout=20).read()
    except Exception as e:
        log(f"(Telegram not sent: {type(e).__name__})")


def jload(f, default=None):
    try:
        return json.load(open(f))
    except Exception:
        return default


def jsave(f, obj):
    os.makedirs(os.path.dirname(f), exist_ok=True)
    with open(f + ".tmp", "w") as fh:
        json.dump(obj, fh)
    os.replace(f + ".tmp", f)


def tsave(f, txt):
    with open(f + ".tmp", "w") as fh:
        fh.write(txt + "\n")
    os.replace(f + ".tmp", f)


# ---------------------------------------------------------------- reading ml_data
def bars_from(A):
    """rows [ts, o, h, l, c, v] -> day, bar (9:15 = 0), o, h, l, c, v (gapshort_replay.read_bars' cleaning)"""
    A = A[np.isfinite(A).all(1)]
    A = A[(A[:, 4] > 0) & (A[:, 2] >= A[:, 3])]
    if not len(A):
        return None
    ts = A[:, 0].astype(np.int64)
    o = np.argsort(ts, kind="stable")
    A, ts = A[o], ts[o]
    k = np.r_[True, ts[1:] != ts[:-1]]
    A, ts = A[k], ts[k]
    sec = ts + 19800
    mins = (sec % 86400) // 60
    m = (mins >= 555) & (mins < 930)
    if not m.any():
        return None
    day, bar, A = sec[m] // 86400, (mins[m] - 555) // 5, A[m]
    key = day * 100 + bar
    if len(key) > 1 and (np.diff(key) <= 0).any():
        g = pd.DataFrame(dict(day=day, bar=bar, o=A[:, 1], h=A[:, 2], l=A[:, 3], c=A[:, 4], v=A[:, 5]))
        a = g.groupby(["day", "bar"], sort=True).agg(o=("o", "first"), h=("h", "max"), l=("l", "min"), c=("c", "last"),
                                                       v=("v", "sum")).reset_index()
        return (a.day.values.astype(np.int64), a.bar.values.astype(np.int64),
                *(a[x].values.astype(float) for x in "ohlcv"))
    return day.astype(np.int64), bar.astype(np.int64), A[:, 1], A[:, 2], A[:, 3], A[:, 4], A[:, 5]


def read_file(path, tail=None):
    """ml_data/<SYM>.csv ([index,] ts, o, h, l, c, v [, more]) -> bars_from(); only its last `tail` bytes when given"""
    with open(path, "rb") as fh:
        head = fh.readline()
        start = len(head)
        if tail:
            fh.seek(0, 2)
            start = max(len(head), fh.tell() - tail)
        fh.seek(start)
        raw = fh.read()
    if start > len(head):
        raw = raw[raw.find(b"\n") + 1:]
    if not raw.strip():
        return None
    first = head.split(b",")[0].strip()
    skip = 1 if first == b"" or first.startswith(b"Unnamed") else 0
    cols = list(range(skip, skip + 6))
    try:
        try:
            df = pd.read_csv(io.BytesIO(raw), header=None, usecols=cols, on_bad_lines="skip")
        except TypeError:                                    # pandas older than 1.3
            df = pd.read_csv(io.BytesIO(raw), header=None, usecols=cols, error_bad_lines=False, warn_bad_lines=False)
    except Exception:
        return None
    return bars_from(df.apply(pd.to_numeric, errors="coerce").to_numpy(float))


def mats(day, bar, o, h, l, c, v):
    """-> days, M[5, n_days, 75] (O, H, L, C, V; NaN where a candle is missing)"""
    days, di = np.unique(day, return_inverse=True)
    M = np.full((5, len(days), NB), np.nan)
    for k, a in enumerate((o, h, l, c, v)):
        M[k, di, bar] = a
    return days, M


def stock_files():
    out = []
    for p in sorted(glob.glob(f"{ML}/*.csv")):
        s = os.path.basename(p)[:-4]
        u = s.upper()
        if any(x in u for x in EXCL) or any(x in u for x in ("BEES", "ETF", "NIFTY", "NIF50", "SENSEX", "LIQUID")):
            continue
        out.append((s, p))
    return out


def nifty(tail=None):
    """NIFTYBEES (Nifty 50) -> days, 15-min move matrix, the candles"""
    p = f"{ML}/NIFTYBEES.csv"
    R = read_file(p, tail) if os.path.exists(p) else None
    if R is None:
        return None
    days, M = mats(*R)
    NR = np.full(M[3].shape, np.nan)
    with np.errstate(invalid="ignore", divide="ignore"):
        NR[:, 3:] = M[3][:, 3:] / M[3][:, :-3] - 1
    return days, NR, M


def industries():
    """{symbol: NSE industry} from NSE's Nifty 500 list (kept a week; lab_rec's Nifty 200 list as a fallback)"""
    f = f"{LAB}/nifty500.csv"
    old = os.path.exists(f) and time.time() - os.path.getmtime(f) < 7 * 86400
    for url in (() if old or os.environ.get("LS_OFFLINE") == "1" else N500_URLS):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0", "Accept": "text/csv,*/*"})
            txt = urllib.request.urlopen(req, timeout=15).read().decode("utf-8", "replace")
            if "symbol" in txt[:300].lower() and txt.count("\n") > 400:
                os.makedirs(LAB, exist_ok=True)
                tsave(f, txt.rstrip("\n"))
                break
        except Exception as e:
            log(f"  (Nifty 500 list not downloaded from {url.split('/')[2]}: {type(e).__name__})")
    out = {}
    for src in (f, f"{LAB}/nifty200.csv"):
        try:
            for r in csv.DictReader(open(src)):
                r = {k.strip().lower(): (v or "").strip() for k, v in r.items() if k}
                if r.get("symbol") and r.get("series", "EQ") == "EQ" and r.get("industry"):
                    out.setdefault(r["symbol"], r["industry"])
        except Exception:
            pass
    return out


# ---------------------------------------------------------------- the indicators (only candles up to each bar)
def ewm(x, a):
    return np.array(pd.Series(x).ewm(alpha=a, adjust=False).mean(), float) if len(x) else np.array(x, float)


def lag(x, k):
    out = np.full(len(x), np.nan)
    if 0 < k < len(x):
        out[k:] = x[:-k]
    return out


def rsi(c, n=14):
    out = np.full(len(c), np.nan)
    if len(c) > n:
        d = np.diff(c)
        ag, al = ewm(np.clip(d, 0, None), 1 / n), ewm(np.clip(-d, 0, None), 1 / n)
        with np.errstate(divide="ignore", invalid="ignore"):
            r = np.where(al > 0, 100 - 100 / (1 + ag / np.where(al > 0, al, 1)), np.where(ag > 0, 100.0, 50.0))
        out[1:] = r
        out[:n] = np.nan
    return out


def roll_prev(X, n, need):
    """the mean of the previous n rows (days) - never the row itself; NaN with fewer than `need` known"""
    X = np.asarray(X, float)
    z = np.zeros((1,) + X.shape[1:])
    S = np.concatenate([z, np.cumsum(np.nan_to_num(X), 0)], 0)
    K = np.concatenate([z, np.cumsum(np.isfinite(X), 0)], 0)
    hi = np.arange(len(X))
    lo = np.clip(hi - n, 0, None)
    s, k = S[hi] - S[lo], K[hi] - K[lo]
    with np.errstate(invalid="ignore", divide="ignore"):
        return np.where(k >= need, s / np.maximum(k, 1), np.nan)


def feats(days, M, nif=None):
    """every indicator for every candle of one stock, from candles up to that candle only"""
    O, H, L, C, V = M
    n = len(days)
    F = dict(days=days, O=O, H=H, L=L, C=C, V=V)
    ix = np.flatnonzero(np.isfinite(C).ravel())
    c, h, l = C.ravel()[ix], H.ravel()[ix], L.ravel()[ix]

    def back(x):
        out = np.full(n * NB, np.nan)
        out[ix] = x
        return out.reshape(n, NB)
    e9, e21 = ewm(c, 0.2), ewm(c, 2 / 22)
    F["e9"], F["e21"] = back(e9), back(e21)
    F["sp3"] = back(lag(np.abs(e9 - e21), 3))
    F["up1"] = back(lag((e9 > e21).astype(float), 1))
    F["rsi5"] = back(rsi(c))
    pc = lag(c, 1)
    with np.errstate(invalid="ignore"):
        tr = np.fmax(h - l, np.fmax(np.abs(h - pc), np.abs(l - pc)))
    at = ewm(tr, 1 / 14)
    at[:14] = np.nan
    F["atr"], F["atr12"] = back(at), back(lag(at, 12))
    C15 = C[:, 2::3].copy()                               # 15-min closes; a 15-min RSI counts once its candle closed
    for k in (1, 0):
        m = ~np.isfinite(C15)
        C15[m] = C[:, k::3][m]
    j = np.flatnonzero(np.isfinite(C15).ravel())
    R15 = np.full(n * 25, np.nan)
    R15[j] = rsi(C15.ravel()[j])
    g = np.arange(n)[:, None] * 25 + np.arange(NB)[None, :] // 3
    g = np.where((np.arange(NB) % 3 == 2)[None, :], g, g - 1)
    F["rsi15"] = np.where(g >= 0, R15[np.clip(g, 0, None)], np.nan)
    with np.errstate(invalid="ignore", divide="ignore"):
        cv = np.cumsum(np.nan_to_num(V), 1)
        F["vwap"] = np.where((cv > 0) & np.isfinite(C),
                             np.cumsum(np.nan_to_num((H + L + C) / 3 * V), 1) / np.where(cv > 0, cv, 1), np.nan)
        vn = roll_prev(V, 10, 5)
        F["volx"] = np.where(vn > 0, V / np.where(vn > 0, vn, 1), np.nan)
        r15 = np.full(C.shape, np.nan)
        r15[:, 3:] = C[:, 3:] / C[:, :-3] - 1
        F["r15"], F["rbar"] = r15, C / O - 1
        has = np.isfinite(C)
        li = NB - 1 - np.argmax(has[:, ::-1], 1)
        lastc = np.where(has.any(1), C[np.arange(n), li], np.nan)
        F["pc"] = lag(lastc, 1)
        turn = np.where(has.any(1), np.nansum(np.where(has, C * V, 0), 1), np.nan)
        F["liq"] = roll_prev(turn, 10, 5)
        rng = np.where(has.any(1), np.nansum(np.where(has, (H - L) / C, 0), 1) / np.maximum(has.sum(1), 1), np.nan)
        F["r20"] = roll_prev(rng, 20, 10)
        F["orh"], F["orl"] = np.fmax.reduce(H[:, :3], 1), np.fmin.reduce(L[:, :3], 1)
        P, Q = np.full(H.shape, np.nan), np.full(L.shape, np.nan)
        for k in range(1, 13):
            P[:, k:] = np.fmax(P[:, k:], H[:, :-k])
            Q[:, k:] = np.fmin(Q[:, k:], L[:, :-k])
        P[:, :6], Q[:, :6] = np.nan, np.nan
        F["hi12"], F["lo12"] = P, Q
        F["hod"], F["lod"] = np.fmax.accumulate(H, 1), np.fmin.accumulate(L, 1)
    F["nr15"] = np.full((n, NB), np.nan)
    if nif is not None:
        nd, NR = nif[0], nif[1]
        p = np.clip(np.searchsorted(nd, days), 0, len(nd) - 1)
        m = nd[p] == days
        F["nr15"][m] = NR[p[m]]
    F["sr15"] = np.full((n, NB), np.nan)
    return F


def score(F):
    """the 0-100 score for a big move in the next 30 min (fixed 14 Dec): its way = price on that side of VWAP AND EMA 9
    past EMA 21; then volume (20), VWAP side (10, +5 not stretched past 1 ATR), EMA side (10, +5 widening), RSI 5m in
    its zone (15) + RSI 15m on its side of 50 (5), Nifty its way (10), sector its way (10; 5 when unknown), ATR
    expanding (10) -> (up, down) matrices, 0 where that way does not apply"""
    C, vw, e9, e21, at = F["C"], F["vwap"], F["e9"], F["e21"], F["atr"]
    vx, r5, r15m, nr, sr = F["volx"], F["rsi5"], F["rsi15"], F["nr15"], F["sr15"]
    with np.errstate(invalid="ignore"):
        up, dn = (C > vw) & (e9 > e21), (C < vw) & (e9 < e21)
        base = (20 + np.select([vx >= 3, vx >= 2, vx >= 1.5], [20, 15, 8], 0) + 5 * (np.abs(C - vw) <= at)
                + 5 * (np.abs(e9 - e21) > F["sp3"]) + 10 * (at >= 1.2 * F["atr12"]))
        sk = np.isfinite(sr)
        su = base + 15 * ((r5 >= 55) & (r5 <= 75)) + 5 * (r15m > 50) + 10 * (nr >= 0.0005) + np.where(sk, 10 * (sr > 0), 5)
        sd = base + 15 * ((r5 >= 25) & (r5 <= 45)) + 5 * (r15m < 50) + 10 * (nr <= -0.0005) + np.where(sk, 10 * (sr < 0), 5)
    return np.where(up, su, 0), np.where(dn, sd, 0)


def fresh(X):
    """a signal counts only when the same one did not fire in the 6 candles (30 min) before, the same day"""
    R = np.zeros_like(X)
    for k in range(1, 7):
        R[:, k:] |= X[:, :-k]
    return X & ~R


def signals(F, su, sd):
    """the 7 patterns (fixed 14 Dec) -> {pattern: (up, down)} at candle closes; a liquid day (Rs10 Cr+), price Rs50-5,000,
    candles 9:35-14:50, a next candle that trades"""
    C, O, H, L = F["C"], F["O"], F["H"], F["L"]
    b = np.arange(NB)[None, :]
    with np.errstate(invalid="ignore"):
        no = np.full(C.shape, np.nan)
        no[:, :-1] = O[:, 1:]
        froz = np.zeros(C.shape, bool)
        froz[:, :-1] = H[:, 1:] == L[:, 1:]
        pc = F["pc"][:, None]
        elig = (np.isfinite(C) & np.isfinite(no) & ~froz & (b >= FIRST_SIG) & (b <= LAST_SIG)
                & (F["liq"] >= LIQ)[:, None] & (pc >= 50) & (pc <= 5000))
        vx, vw, r5, at = F["volx"], F["vwap"], F["rsi5"], F["atr"]
        cu = (F["e9"] > F["e21"]) & (F["up1"] == 0)
        cd = (F["e9"] < F["e21"]) & (F["up1"] == 1)
        bu, bd = C > F["orh"][:, None], C < F["orl"][:, None]
        bu[:, :3], bd[:, :3] = False, False
        sk = np.isfinite(F["sr15"])
        quiet = at / C <= 0.6 * F["r20"][:, None]
        pu, pdn = np.zeros(su.shape), np.zeros(sd.shape)
        pu[:, 1:], pdn[:, 1:] = su[:, :-1], sd[:, :-1]
        S = {"VS": ((vx >= 3) & (C > vw) & (F["rbar"] >= 0.003), (vx >= 3) & (C < vw) & (F["rbar"] <= -0.003)),
             "EC": (cu & (r5 >= 55) & (C > vw), cd & (r5 <= 45) & (C < vw)),
             "OR": (bu & (np.cumsum(bu, 1) == 1) & (vx >= 1.5) & (b <= 20),
                    bd & (np.cumsum(bd, 1) == 1) & (vx >= 1.5) & (b <= 20)),
             "NM": ((F["r15"] >= 0.008) & (F["nr15"] >= 0.0015) & (~sk | (F["sr15"] > 0)) & (vx >= 1.5),
                    (F["r15"] <= -0.008) & (F["nr15"] <= -0.0015) & (~sk | (F["sr15"] < 0)) & (vx >= 1.5)),
             "RF": ((r5 <= 20) & (vw - C >= 1.5 * at), (r5 >= 80) & (C - vw >= 1.5 * at)),
             "SQ": (quiet & (C > F["hi12"]) & (vx >= 2), quiet & (C < F["lo12"]) & (vx >= 2)),
             "SC": ((su >= 70) & (pu < 70), (sd >= 70) & (pdn < 70))}
    return {p: (fresh(u) & elig, fresh(d) & elig) for p, (u, d) in S.items()}


def charges(bv, sv):
    """Angel One equity intraday (= gapshort_replay.charges / live_trader): brokerage min(Rs20, 0.1%) but Rs5+ an
    order, STT 0.025% on the sell, exchange 0.0030699%, SEBI Rs10/crore, stamp 0.003% on the buy, GST 18%"""
    bv, sv = np.asarray(bv, float), np.asarray(sv, float)
    brk = np.clip(0.001 * bv, 5.0, 20.0) + np.clip(0.001 * sv, 5.0, 20.0)
    txn, sebi = 0.000030699 * (bv + sv), 1e-6 * (bv + sv)
    return brk + 0.00025 * sv + txn + sebi + 0.00003 * bv + 0.18 * (brk + txn + sebi)


def trades(F, r, b, side, ex):
    """paper trades: in at the open of the candle after signal candle b; stop first when the stop and the target fall
    in one candle; a candle that opens past the stop fills at its open (past the target: at its open too); else out at
    the close of the last candle allowed. Slippage 0.10% in, 0.20% on stops, 0.10% on time exits; a frozen exit candle
    costs 1% more; Angel One charges on Rs50,000 -> dict of arrays (only the trades with known prices)"""
    name, s, t, hold = ex
    r, b, side = np.asarray(r), np.asarray(b), np.asarray(side, float)
    if not len(r):
        return None
    O, H, L, C = F["O"], F["H"], F["L"], F["C"]
    j = b + 1
    J = np.minimum(j + hold - 1, LAST_EXIT) if hold else np.full(len(j), LAST_EXIT)
    W = LAST_EXIT - FIRST_SIG
    ix = j[:, None] + np.arange(W)[None, :]
    m = ix <= J[:, None]
    ixc = np.minimum(ix, NB - 1)
    rr = r[:, None]
    Ow, Hw, Lw, Cw = O[rr, ixc], H[rr, ixc], L[rr, ixc], C[rr, ixc]
    ep = O[r, j]
    sp, tp = ep * (1 - side * s), ep * (1 + side * t)
    lg = side[:, None] > 0
    with np.errstate(invalid="ignore"):
        hs = m & np.where(lg, Lw <= sp[:, None], Hw >= sp[:, None])
        ht = m & np.where(lg, Hw >= tp[:, None], Lw <= tp[:, None])
    ks = np.where(hs.any(1), hs.argmax(1), W)
    kt = np.where(ht.any(1), ht.argmax(1), W)
    q = np.arange(len(r))
    stop = (ks < W) & (ks <= kt)
    tgt = ~stop & (kt < W)
    os_, ot = Ow[q, np.minimum(ks, W - 1)], Ow[q, np.minimum(kt, W - 1)]
    with np.errstate(invalid="ignore"):
        gs = (ks > 0) & np.where(side > 0, os_ <= sp, os_ >= sp)
        gt = (kt > 0) & np.where(side > 0, ot >= tp, ot <= tp)
    Cm = np.where(m, Cw, np.nan)
    hv = np.isfinite(Cm)
    lk = W - 1 - np.argmax(hv[:, ::-1], 1)
    px = np.where(stop, np.where(gs, os_, sp), np.where(tgt, np.where(gt, ot, tp), Cm[q, lk]))
    k = np.where(stop, ks, np.where(tgt, kt, lk))
    why = np.where(stop, 1, np.where(tgt, 2, 0)).astype(np.int8)
    xb = j + k
    with np.errstate(invalid="ignore", divide="ignore"):
        ratio = px / ep
        gross = side * (ratio - 1)
        fz = Hw[q, np.minimum(k, W - 1)] == Lw[q, np.minimum(k, W - 1)]
        gross = gross - 0.01 * (fz & (why != 2))
        slip = SLIP_IN + np.where(stop, SLIP_STOP, np.where(tgt, 0.0, SLIP_TIME))
        bv = np.where(side > 0, TRADE_RS, TRADE_RS * ratio)
        sv = np.where(side > 0, TRADE_RS * ratio, TRADE_RS)
        net_rs = TRADE_RS * (gross - slip) - charges(np.nan_to_num(bv), np.nan_to_num(sv))
    ok = np.isfinite(px) & np.isfinite(ep) & (ep > 0) & hv.any(1)
    return dict(r=r[ok], b=b[ok], side=side[ok], ep=ep[ok], xb=xb[ok], px=px[ok], why=why[ok],
                net_rs=net_rs[ok], net=(net_rs / TRADE_RS * 100)[ok])


def fut6(F):
    """the highest high / lowest low of the next 6 candles (30 min), the same day"""
    H, L = F["H"], F["L"]
    FH, FL = np.full(H.shape, np.nan), np.full(L.shape, np.nan)
    for k in range(1, 7):
        FH[:, :-k] = np.fmax(FH[:, :-k], H[:, k:])
        FL[:, :-k] = np.fmin(FL[:, :-k], L[:, k:])
    return FH, FL


def big_moves(C, ok):
    """15-min moves of 1.5%+ (candles s, s+1, s+2 against the close of candle s-1), not overlapping -> [row, s, move]"""
    mv = np.full(C.shape, np.nan)
    with np.errstate(invalid="ignore", divide="ignore"):
        mv[:, 1:NB - 2] = C[:, 3:] / C[:, :NB - 3] - 1
        big = (np.abs(mv) >= BIG) & ok[:, None]
    nxt = np.zeros(len(C), int)
    out = []
    for s in range(1, NB - 2):
        tk = big[:, s] & (s >= nxt)
        if tk.any():
            r = np.flatnonzero(tk)
            nxt[r] = s + 3
            out.append(np.c_[r, np.full(len(r), s), mv[r, s]])
    return np.vstack(out) if out else np.zeros((0, 3))


def conds(F, su, sd, r, b, sgn):
    """the COND table at the close of candle b, for a move of direction sgn (+1 up / -1 down) -> bool [len(r), 11]"""
    g = lambda k: F[k][r, b]
    C, vw, e9, e21, r5 = g("C"), g("vwap"), g("e9"), g("e21"), g("rsi5")
    nr, sr, at, a12, vx = g("nr15"), g("sr15"), g("atr"), g("atr12"), g("volx")
    up = sgn > 0
    with np.errstate(invalid="ignore"):
        cols = [vx >= 2, vx >= 3, np.where(up, C > vw, C < vw), np.where(up, e9 > e21, e9 < e21),
                np.where(up, (r5 >= 55) & (r5 <= 75), (r5 >= 25) & (r5 <= 45)), np.where(up, r5 > 75, r5 < 25),
                np.where(up, nr >= 0.0005, nr <= -0.0005), np.where(up, sr > 0, sr < 0), at >= 1.2 * a12,
                np.where(up, C >= g("hod") * 0.997, C <= g("lod") * 1.003), np.where(up, su[r, b] >= 70, sd[r, b] >= 70)]
    return np.column_stack(cols)


def sector_rows(syms, r15, ok, ind):
    """each stock's sector move: the average 15-min move of the OTHER stocks of its NSE industry (one day's rows)"""
    lab = np.array([ind.get(s, "") for s in syms])
    out = np.full(r15.shape, np.nan)
    for g in set(lab.tolist()) - {""}:
        m = (lab == g) & ok
        if m.sum() < 4:
            continue
        X = r15[m]
        fin = np.isfinite(X)
        tot, cnt = np.where(fin, X, 0).sum(0), fin.sum(0)
        with np.errstate(invalid="ignore", divide="ignore"):
            out[m] = np.where(cnt - fin >= 3, (tot - np.where(fin, X, 0)) / np.maximum(cnt - fin, 1), np.nan)
    return out


# ---------------------------------------------------------------- the pattern list (keep / watch / drop)
def k_daily(df, K, all_days):
    """the first K trades of each day (earliest candle, then the bigger volume, one per stock) -> Rs on every day"""
    if df is None or not len(df):
        return np.zeros(len(all_days))
    d = df.sort_values(["day", "bar", "nvx", "sym"]).drop_duplicates(["day", "sym"])
    d = d.groupby("day", sort=False).head(K)
    s = d.groupby("day")["net_rs"].sum()
    return s.reindex(np.asarray(all_days, np.int64), fill_value=0.0).to_numpy(float)


def dstats(v):
    v = np.asarray(v, float)
    n = len(v)
    if not n:
        return dict(n=0, avg=0.0, t=0.0, fall=0.0, fall_pct=0.0)
    sd = v.std(ddof=1) if n > 1 else 0.0
    eq = np.cumsum(v)
    fall = float(np.max(np.maximum.accumulate(np.r_[0.0, eq]) - np.r_[0.0, eq]))
    return dict(n=n, avg=float(v.mean()), t=float(v.mean() / (sd / math.sqrt(n))) if sd > 0 else 0.0, fall=fall,
                fall_pct=fall / ACCT * 100)


def fwd_table():
    """the forward days so far: every reviewed day's paper trades -> {combo: stats}"""
    days = sorted(dnum(os.path.basename(f)[4:14]) for f in glob.glob(f"{SIM}/day_*.json"))
    parts = []
    for f in sorted(glob.glob(f"{SIM}/fwd/trades_*.csv.gz")):
        try:
            parts.append(pd.read_csv(f))
        except Exception:
            pass
    out = {}
    D = pd.concat(parts, ignore_index=True) if parts else None
    if D is not None and len(D):
        D["day"] = D["date"].map(dnum)
        D["nvx"] = -D["volx"].fillna(0)
    for p in PL:
        for mo in MODES:
            for e in (x[0] for x in EXITS):
                sub = None
                if D is not None and len(D):
                    sub = D[(D.pat == p) & (D.exit == e) & ((D.dir == mo) if mo != "both" else True)]
                v = k_daily(sub, 1, days)
                st = dstats(v)
                st["days"], st["trades"] = len(days), int(len(sub)) if sub is not None else 0
                st["win"] = float((sub.net_rs > 0).mean() * 100) if sub is not None and len(sub) else 0.0
                out[f"{p} {mo} {e}"] = st
    return out, len(days)


def verdict(h, f):
    """KEEP / WATCH / DROP by the rule fixed on 14 Dec. h = 3 years (first trade a day), f = forward days"""
    if not h:
        return "WATCH", "the 3-year test has not run yet"
    if h["avg"] <= 0 or h["t"] < 1:
        return "DROP", f"3 years {rs(h['avg'])}/day, t {h['t']:.1f}"
    if f and f["days"] >= 20 and f["avg"] < 0 and f["t"] <= -1:
        return "DROP", f"lost {rs(f['avg'])}/day on {f['days']} forward days"
    passed = h["t"] >= 3 and h["h1"] > 0 and h["h2"] > 0 and h["fall_pct"] <= FALL_MAX
    if passed and f and f["days"] >= 20 and f["avg"] > 0:
        return "KEEP", f"3 years {rs(h['avg'])}/day (t {h['t']:.1f}) and {rs(f['avg'])}/day on {f['days']} new days"
    if passed:
        return "WATCH", f"passed 3 years ({rs(h['avg'])}/day, t {h['t']:.1f}); needs 20 new days ({f['days'] if f else 0} so far)"
    return "WATCH", f"3 years {rs(h['avg'])}/day, t {h['t']:.1f}, fall {h['fall_pct']:.0f}% - not enough"


def pattern_list(fw=None):
    H = jload(f"{HIST}/summary.json", {}) or {}
    if fw is None:
        fw, _ = fwd_table()
    out = []
    for key in (f"{p} {mo} {e[0]}" for p in PL for mo in MODES for e in EXITS):
        h = (H.get("combos") or {}).get(key, {}).get("k1")
        v, why = verdict(h, fw.get(key))
        out.append((key, v, why, h, fw.get(key)))
    return out, H


# ---------------------------------------------------------------- DAY: the review after the close
def load_day(dn, nif, ind):
    """every stock with candles on day dn: that day's indicators (from the days up to it only) -> rows"""
    close_ts = datetime.combine(date(1970, 1, 1) + timedelta(days=dn), datetime.min.time(), IST).timestamp() + 55800
    rows, scal, syms, seen = [], [], [], 0
    for s, p in stock_files():
        try:
            if os.path.getmtime(p) < close_ts:
                continue
            R = read_file(p, TAIL)
        except Exception:
            continue
        if R is None:
            continue
        days, M = mats(*R)
        k = int(np.searchsorted(days, dn))
        if k >= len(days) or days[k] != dn:
            continue
        seen += 1
        F = feats(days[:k + 1], M[:, :k + 1], nif)
        if not F["liq"][k] >= CENSUS:
            continue
        rows.append(np.stack([F[x][k] for x in FEATS]))
        scal.append([F[x][k] for x in SCALS])
        syms.append(s)
    if not rows:
        return None, seen
    A, S = np.stack(rows), np.array(scal, float)
    G = {x: A[:, i, :] for i, x in enumerate(FEATS)}
    for i, x in enumerate(SCALS):
        G[x] = S[:, i]
    G["days"] = np.full(len(syms), dn)
    G["syms"] = np.array(syms)
    G["sr15"] = sector_rows(syms, G["r15"], np.ones(len(syms), bool), ind)
    return G, seen


def rec_compare(ds, moves):
    """the recorder's order book just before each big move of a recorded stock vs all its snapshots"""
    f = f"{LAB}/rec_{ds}.csv.gz"
    try:
        R = pd.read_csv(f, usecols=["t", "sym", "buy_qty", "sell_qty"])
    except Exception:
        return None
    R = R[(R.buy_qty > 0) & (R.sell_qty > 0)]
    R["m"] = R.t.str.slice(0, 2).astype(int) * 60 + R.t.str.slice(3, 5).astype(int) + R.t.str.slice(6, 8).astype(int) / 60
    R = R[(R.m >= 9 * 60 + 18) & (R.m <= 15 * 60 + 29)]
    if not len(R):
        return None
    out = dict(base_buy=float((R.buy_qty > R.sell_qty).mean() * 100), base_sell=float((R.sell_qty > R.buy_qty).mean() * 100),
               up_n=0, up_buy=0, dn_n=0, dn_sell=0)
    by = {s: g.sort_values("m") for s, g in R.groupby("sym")}
    for sym, s, mv in moves:
        g = by.get(sym)
        if g is None:
            continue
        start = 555 + 5 * s
        x = g[(g.m <= start) & (g.m >= start - 6)]
        if not len(x):
            continue
        row = x.iloc[-1]
        if mv > 0:
            out["up_n"] += 1
            out["up_buy"] += int(row.buy_qty > row.sell_qty)
        else:
            out["dn_n"] += 1
            out["dn_sell"] += int(row.sell_qty > row.buy_qty)
    return out


def review(ds, quiet=False):
    """one day's review -> 'done' / 'nodata' / 'busy' / ..."""
    d = date.fromisoformat(ds)
    if not trading(d):
        return "holiday"
    if ds < FIXED:
        return "before the patterns were fixed (the 3-year test covers it)"
    if os.path.exists(f"{SIM}/day_{ds}.json") and not FORCE:
        return "done"
    dn = dnum(ds)

    def full_day(R):
        if R is None:
            return False
        days, M = mats(*R)
        k = int(np.searchsorted(days, dn))
        return k < len(days) and days[k] == dn and np.isfinite(M[3][k]).sum() >= 60 and np.isfinite(M[3][k][70])
    nb = f"{ML}/NIFTYBEES.csv"
    N = nifty(TAIL * 3) if os.path.exists(nb) and full_day(read_file(nb, TAIL * 3)) else None
    if N is None:
        big = [f"{ML}/{s}.csv" for s in ("RELIANCE", "HDFCBANK", "ICICIBANK", "INFY", "TCS")]
        n_ok = sum(1 for f in big if os.path.exists(f) and full_day(read_file(f, TAIL)))
        if n_ok < 3:
            log(f"{ds}: the day's candles are not in ml_data yet (Kite not logged in? nse_fill not done?)")
            return "nodata"
        log(f"{ds}: NIFTYBEES has no full day - {n_ok} of 5 big stocks do, so the day is reviewed without Nifty")
    t0 = time.time()
    ind = industries()
    G, seen = load_day(dn, N[:2] if N else None, ind)
    if G is None:
        log(f"{ds}: no stock candles for the day")
        return "nodata"
    n = len(G["syms"])
    liq = (G["liq"] >= LIQ) & (G["pc"] >= 50) & (G["pc"] <= 5000)
    full = np.isfinite(G["C"][:, 70])
    if liq.sum() and (full & liq).sum() < 0.6 * liq.sum():
        log(f"{ds}: only {(full & liq).sum()} of {liq.sum()} liquid stocks have the 15:10 candle - not complete yet")
        return "nodata"
    su, sd = score(G)
    SG = signals(G, su, sd)
    FH, FL = fut6(G)
    # paper trades of every pattern
    T, pat = [], {}
    for p in PL:
        st = dict(fired=0, right=0, wrong=0)
        for di, side in (("up", 1), ("dn", -1)):
            r, b = np.nonzero(SG[p][0 if side > 0 else 1])
            st["fired"] += len(r)
            if len(r):
                c0 = G["C"][r, b]
                with np.errstate(invalid="ignore"):
                    st["right"] += int(np.sum(FH[r, b] >= c0 * (1 + BIG) if side > 0 else FL[r, b] <= c0 * (1 - BIG)))
                    st["wrong"] += int(np.sum(FL[r, b] <= c0 * (1 - BIG) if side > 0 else FH[r, b] >= c0 * (1 + BIG)))
            for ex in EXITS:
                R = trades(G, r, b, np.full(len(r), side), ex)
                if R is None or not len(R["r"]):
                    continue
                T.append(pd.DataFrame(dict(date=ds, sym=G["syms"][R["r"]], pat=p, dir=di, exit=ex[0], bar=R["b"],
                                           time=[hhmm(x + 1) for x in R["b"]], entry=np.round(R["ep"], 2), exit_bar=R["xb"],
                                           exit_px=np.round(R["px"], 2), why=R["why"], net_pct=np.round(R["net"], 3),
                                           net_rs=np.round(R["net_rs"], 1), volx=np.round(G["volx"][R["r"], R["b"]], 2),
                                           score=np.where(side > 0, su[R["r"], R["b"]], sd[R["r"], R["b"]]))))
        pat[p] = st
    TR = pd.concat(T, ignore_index=True) if T else pd.DataFrame(
        columns=["date", "sym", "pat", "dir", "exit", "bar", "time", "entry", "exit_bar", "exit_px", "why", "net_pct",
                 "net_rs", "volx", "score"])
    for p in PL:
        for e in (x[0] for x in EXITS):
            x = TR[(TR.pat == p) & (TR.exit == e)]
            pat[p][e] = dict(n=int(len(x)), win=float((x.net_rs > 0).mean() * 100) if len(x) else 0.0,
                             rs=float(x.net_rs.sum()), first=float(k_daily(x.assign(day=dn, nvx=-x.volx), 1, [dn])[0]))
    # big moves: all stocks followed (Rs1 Cr+ a day) and the liquid ones
    BM = big_moves(G["C"], np.ones(n, bool))
    mv_r, mv_s, mv_x = BM[:, 0].astype(int), BM[:, 1].astype(int), BM[:, 2]
    lq = liq[mv_r]
    win = np.bincount(mv_s[lq] // 6, minlength=13)
    moves = []
    early = {p: 0 for p in PL}
    for r, s, x in zip(mv_r[lq], mv_s[lq], mv_x[lq]):
        side = 0 if x > 0 else 1
        fired = [p for p in PL if SG[p][side][r, max(0, s - 6):s].any()]
        for p in fired:
            early[p] += 1
        moves.append(dict(sym=str(G["syms"][r]), time=hhmm(s), move=round(float(x) * 100, 2),
                          volx=round(float(np.nanmax(G["volx"][r, s:s + 3])), 1) if np.isfinite(G["volx"][r, s:s + 3]).any() else None,
                          early=fired))
    # what came just before (close of candle s-1) vs every candle of the liquid stocks
    lr = np.flatnonzero(liq)
    lift = []
    if len(moves) and len(lr):
        bb = np.repeat(lr, NB - 3), np.tile(np.arange(NB - 3), len(lr))
        ok = np.isfinite(G["C"][bb[0], bb[1]])
        br, bc = bb[0][ok], bb[1][ok]
        base_u, base_d = conds(G, su, sd, br, bc, 1).mean(0), conds(G, su, sd, br, bc, -1).mean(0)
        r, s, x = mv_r[lq], mv_s[lq], mv_x[lq]
        u, dd = x > 0, x < 0
        cu = conds(G, su, sd, r[u], s[u] - 1, 1).sum(0) if u.any() else np.zeros(len(COND))
        cd = conds(G, su, sd, r[dd], s[dd] - 1, -1).sum(0) if dd.any() else np.zeros(len(COND))
        nm = len(r)
        for i, (key, txt) in enumerate(COND):
            share = (cu[i] + cd[i]) / nm
            base = (u.sum() * base_u[i] + dd.sum() * base_d[i]) / nm
            lift.append(dict(key=key, text=txt, moves=round(share * 100, 1), normal=round(base * 100, 1),
                             lift=round(share / base, 2) if base > 0 else None, n=int(cu[i] + cd[i])))
    rc = rec_compare(ds, [(str(G["syms"][r]), s, x) for r, s, x in zip(mv_r, mv_s, mv_x)])
    # files
    os.makedirs(f"{SIM}/fwd", exist_ok=True)
    TR.to_csv(f"{SIM}/fwd/trades_{ds}.csv.gz", index=False)
    J = dict(date=ds, version=VERSION, made=f"{now():%Y-%m-%d %H:%M}", followed=seen, census=n, liquid=int(liq.sum()),
             big_all=int(len(BM)), big_liquid=len(moves), up=int(sum(m["move"] > 0 for m in moves)),
             windows={hhmm(6 * i): int(c) for i, c in enumerate(win) if c}, moves=moves, lift=lift, patterns=pat,
             early=early, recorder=rc)
    jsave(f"{SIM}/day_{ds}.json", J)
    fw, ndays = fwd_table()
    txt = day_text(J, fw, ndays)
    tsave(f"{SIM}/day_{ds}.txt", txt)
    log(f"{ds}: reviewed in {time.time() - t0:.0f} s - {seen} stocks followed ({n} with Rs1 Cr+ a day, {int(liq.sum())} "
        f"liquid), {len(moves)} big moves in liquid stocks, {len(TR)} paper trades")
    if not quiet:
        tg(txt)
    return "reviewed"


def day_text(J, fw, ndays):
    d = date.fromisoformat(J["date"])
    L = [f"LAB REVIEW {d:%a %d %b} (paper maths only - nothing was traded)",
         f"Stocks followed: {J['followed']:,} ({J['liquid']:,} liquid: Rs10 Cr+ a day)",
         f"Big moves (1.5%+ in 15 min): {J['big_liquid']} in liquid stocks ({J['up']} up, {J['big_liquid'] - J['up']} down); "
         f"{J['big_all']} in all stocks with Rs1 Cr+ a day"]
    if J["windows"]:
        top = sorted(J["windows"].items(), key=lambda kv: -kv[1])[:3]
        L.append("Busiest times: " + ", ".join(f"{k}-{hhmm((int(k[:2]) * 60 + int(k[3:]) - 555) // 5 + 6)} {v}"
                                                for k, v in top))
    if J["moves"]:
        big = sorted(J["moves"], key=lambda m: -abs(m["move"]))[:5]
        L.append("Biggest: " + " | ".join(f"{m['time']} {m['sym']} {m['move']:+.1f}%"
                                          + (f" (vol {m['volx']}x)" if m["volx"] else "") for m in big))
    if J["lift"]:
        top = sorted([x for x in J["lift"] if x["lift"] and x["lift"] >= 1.2 and x["n"] >= 3], key=lambda x: -x["lift"])[:5]
        L.append("Just before the moves (vs every other 5-min candle of liquid stocks):" if top else
                 "Just before the moves: nothing stood out today (no sign 1.2x more common than normal).")
        for x in top:
            L.append(f"- {x['text']}: {x['n']} of {J['big_liquid']} moves ({x['moves']:.0f}%) vs {x['normal']:.0f}% of "
                     f"candles ({x['lift']:.1f}x)")
        if top:
            L.append("(today only - a sign counts only after the tests)")
    L.append("Patterns today (paper, Rs50k a trade, after slippage + Angel One charges):")
    for p in PL:
        s = J["patterns"][p]
        a, b = s["30m"], s["day"]
        L.append(f"{p} fired {s['fired']}, caught {J['early'][p]} moves early, right {s['right']} / wrong {s['wrong']} | "
                 f"30m: {a['n']} trades {a['win']:.0f}% win {rs(a['rs'])}, first trade {rs(a['first'])} | "
                 f"day: {rs(b['rs'])}, first {rs(b['first'])}")
    rc = J.get("recorder")
    if rc and (rc["up_n"] or rc["dn_n"]):
        L.append(f"Order book (recorder, Nifty 200): buyers > sellers just before {rc['up_buy']} of {rc['up_n']} up moves "
                 f"vs {rc['base_buy']:.0f}% of all snapshots; sellers > buyers before {rc['dn_sell']} of {rc['dn_n']} "
                 f"down moves vs {rc['base_sell']:.0f}%. GUESS until 20+ days.")
    PLs, H = pattern_list(fw)
    cnt = {v: sum(1 for x in PLs if x[1] == v) for v in ("KEEP", "WATCH", "DROP")}
    L.append(f"Pattern list ({len(PLs)} pattern/side/exit sets): KEEP {cnt['KEEP']}, WATCH {cnt['WATCH']}, DROP {cnt['DROP']}"
             + ("" if H.get("combos") else " - the 3-year test has not finished yet") + f"; forward days {ndays}")
    best = [x for x in PLs if x[1] == "KEEP"] or [x for x in PLs if x[1] == "WATCH" and x[3] and x[3]["t"] >= 3]
    for key, v, why, h, f in best[:3]:
        L.append(f"  {key}: {v} - {why}")
    L.append("What would prove these wrong? A pattern is dropped when it loses money after charges over 20 new days.")
    return "\n".join(L)


def day_cmd(ds=None):
    t = now()
    if t.weekday() < 5 and 8 * 60 + 15 <= t.hour * 60 + t.minute < 16 * 60 + 15:
        return log("not in market hours (8:15-16:15) - the review runs after the close")
    lk = lock("day")
    if lk is None:
        return log("another review is running")
    if mem_mb() < 600:
        return log(f"only {mem_mb():.0f} MB free memory - not now")
    slow_down(1.5)
    if not wait_quiet(40):
        return
    todo = [date.fromisoformat(ds)] if ds else []
    if not ds:                                    # today + up to 4 missed trading days (never before FIXED)
        d = t.date()
        while len(todo) < 5 and f"{d}" >= FIXED:
            if trading(d) and (d < t.date() or t.hour * 60 + t.minute >= 16 * 60 + 15):
                todo.append(d)
            d -= timedelta(days=1)
        todo.reverse()
    for i, d in enumerate(todo):
        try:
            res = review(f"{d}", quiet=i < len(todo) - 1)          # Telegram only for the latest day
        except MemoryError:
            res = "memory"
            log(f"{d}: stopped - not enough memory")
        log(f"{d}: {res}")


# ---------------------------------------------------------------- HISTORY: the 7 patterns on all the years
def heavy_ok(t):
    return not (t.weekday() < 5 and 7 * 60 + 30 <= t.hour * 60 + t.minute < 16 * 60 + 15)


class Acc:
    """running totals of the 3-year test (one part = one batch of stocks)"""

    def __init__(self, ny):
        nc = len(PL) * 2 * len(EXITS)
        self.a = dict(tr=np.zeros((nc, 4)), yr=np.zeros((nc, ny, 4)), hf=np.zeros((nc, 2, 4)), wn=np.zeros((nc, 11, 4)),
                      cal=np.zeros((2, 11, 3)), base=np.zeros(3), bw=np.zeros(13), cu=np.zeros(len(COND)),
                      cd=np.zeros(len(COND)), cu30=np.zeros(len(COND)), cd30=np.zeros(len(COND)), nu=np.zeros(1),
                      nd=np.zeros(1), nu30=np.zeros(1), nd30=np.zeros(1), bu=np.zeros(len(COND)), bd=np.zeros(len(COND)),
                      nb=np.zeros(1), stocks=np.zeros(1))
        self.c = []


def cidx(p, di, ei):
    return (PL.index(p) * 2 + di) * len(EXITS) + ei


def add4(arr, idx, x):
    np.add.at(arr, idx + (0,), 1)
    np.add.at(arr, idx + (1,), (x > 0).astype(float))
    np.add.at(arr, idx + (2,), x)
    np.add.at(arr, idx + (3,), x * x)


def scan_stock(sid, sym, path, ctx, acc):
    R = read_file(path)
    if R is None:
        return
    days, M = mats(*R)
    if len(days) < 30:
        return
    F = feats(days, M, ctx["nif"])
    if not (F["liq"] >= LIQ).any():
        return
    acc.a["stocks"] += 1
    F["sr15"] = ctx["sector"](sym, days, F["r15"], F["liq"])
    su, sd = score(F)
    SG = signals(F, su, sd)
    yi = np.searchsorted(ctx["years"], np.array([(date(1970, 1, 1) + timedelta(days=int(x))).year for x in days]))
    hf = (days >= ctx["mid"]).astype(int)
    for p in PL:
        for di, side in ((0, 1), (1, -1)):
            r, b = np.nonzero(SG[p][di])
            for ei, ex in enumerate(EXITS):
                T = trades(F, r, b, np.full(len(r), side), ex)
                if T is None or not len(T["r"]):
                    continue
                c, x = cidx(p, di, ei), T["net"]
                tr = T["r"]
                add4(acc.a["tr"], (np.full(len(x), c),), x)
                add4(acc.a["yr"], (np.full(len(x), c), yi[tr]), x)
                add4(acc.a["hf"], (np.full(len(x), c), hf[tr]), x)
                w = np.clip((5 * (T["b"] + 1) - 15) // 30, 0, 10)          # 9:30-10:00 = 0 .. 14:30-15:00 = 10
                add4(acc.a["wn"], (np.full(len(x), c), w), x)
                acc.c.append(np.c_[np.full(len(x), c), days[tr], T["b"], -F["volx"][tr, T["b"]], np.full(len(x), sid),
                                   T["net_rs"], np.full(len(x), di)])
    # the score's record: a 1.5% move its way / against it within 30 min
    FH, FL = fut6(F)
    elig = (F["liq"] >= LIQ)[:, None] & np.isfinite(F["C"]) & (np.arange(NB) >= FIRST_SIG)[None, :] \
        & (np.arange(NB) <= LAST_SIG)[None, :] & np.isfinite(FH)
    C = F["C"]
    with np.errstate(invalid="ignore"):
        upm, dnm = FH >= C * (1 + BIG), FL <= C * (1 - BIG)
    acc.a["base"] += [elig.sum(), (upm & elig).sum(), (dnm & elig).sum()]
    for di, S, fav, adv in ((0, su, upm, dnm), (1, sd, dnm, upm)):
        m = elig & (S > 0)
        bins = np.minimum(S[m] // 10, 10).astype(int)
        acc.a["cal"][di, :, 0] += np.bincount(bins, minlength=11)
        acc.a["cal"][di, :, 1] += np.bincount(bins, weights=fav[m].astype(float), minlength=11)
        acc.a["cal"][di, :, 2] += np.bincount(bins, weights=adv[m].astype(float), minlength=11)
    # big moves of the liquid days: when, and what came just before / 30 min before
    lq = (F["liq"] >= LIQ) & (F["pc"] >= 50) & (F["pc"] <= 5000)
    BM = big_moves(F["C"], lq)
    if len(BM):
        r, s, x = BM[:, 0].astype(int), BM[:, 1].astype(int), BM[:, 2]
        acc.a["bw"] += np.bincount(s // 6, minlength=13)
        for sgn, m in ((1, x > 0), (-1, x < 0)):
            if m.any():
                k = "cu" if sgn > 0 else "cd"
                acc.a[k] += conds(F, su, sd, r[m], s[m] - 1, sgn).sum(0)
                acc.a["nu" if sgn > 0 else "nd"] += m.sum()
                m30 = m & (s >= 7)
                if m30.any():
                    acc.a[k + "30"] += conds(F, su, sd, r[m30], s[m30] - 7, sgn).sum(0)
                    acc.a[("nu" if sgn > 0 else "nd") + "30"] += m30.sum()
        lr = np.flatnonzero(lq)
        br, bc = np.repeat(lr, NB - 3), np.tile(np.arange(NB - 3), len(lr))
        ok = np.isfinite(F["C"][br, bc])
        if ok.any():
            pick = np.flatnonzero(ok)[::7]                                 # every 7th candle is plenty for a base
            acc.a["bu"] += conds(F, su, sd, br[pick], bc[pick], 1).sum(0)
            acc.a["bd"] += conds(F, su, sd, br[pick], bc[pick], -1).sum(0)
            acc.a["nb"] += len(pick)


def first3(c):
    """keep the first 3 trades a day per pattern set (one per stock); the 'both' sides are made here too"""
    if not len(c):
        return np.zeros((0, 7))
    A = np.vstack(c)
    both = A.copy()
    both[:, 0] = -1 - (A[:, 0] // (2 * len(EXITS))) * len(EXITS) - A[:, 0] % len(EXITS)
    A = np.vstack([A, both])
    nvx = np.nan_to_num(A[:, 3], nan=0.0)
    o = np.lexsort((nvx, A[:, 2], A[:, 4], A[:, 1], A[:, 0]))         # per set, day, stock: its earliest trade
    A, nvx = A[o], nvx[o]
    key = np.c_[A[:, 0], A[:, 1], A[:, 4]]
    first = np.r_[True, (key[1:] != key[:-1]).any(1)]
    A, nvx = A[first], nvx[first]
    o = np.lexsort((A[:, 4], nvx, A[:, 2], A[:, 1], A[:, 0]))         # per set and day: earliest, bigger volume
    A = A[o]
    g = np.c_[A[:, 0], A[:, 1]]
    st = np.r_[True, (g[1:] != g[:-1]).any(1)]
    grp = np.cumsum(st) - 1
    pos = np.arange(len(A)) - np.flatnonzero(st)[grp]
    return A[pos < 3]


def sector_ctx(gdays, ind):
    """the 3-year sector moves: per NSE industry and candle, the sum and count of its stocks' 15-min moves"""
    f = f"{HIST}/sector.npz"
    groups = sorted(set(ind.values()))
    if os.path.exists(f):
        z = np.load(f, allow_pickle=False)
        if list(z["groups"]) == groups and len(z["days"]) == len(gdays) and (z["days"] == gdays).all():
            SS, SC = z["ss"], z["sc"]
            return groups, SS, SC
    SS = np.zeros((len(groups), len(gdays), NB), np.float32)
    SC = np.zeros((len(groups), len(gdays), NB), np.int16)
    files = dict(stock_files())
    n = 0
    for s, g in sorted(ind.items()):
        if s not in files:
            continue
        R = read_file(files[s])
        if R is None:
            continue
        days, M = mats(*R)
        C, V = M[3], M[4]
        with np.errstate(invalid="ignore", divide="ignore"):
            r15 = np.full(C.shape, np.nan)
            r15[:, 3:] = C[:, 3:] / C[:, :-3] - 1
            has = np.isfinite(C)
            turn = np.where(has.any(1), np.nansum(np.where(has, C * V, 0), 1), np.nan)
        liq = roll_prev(turn, 10, 5) >= CENSUS
        p = np.searchsorted(gdays, days)
        ok = (p < len(gdays)) & liq
        ok[ok] = gdays[p[ok]] == days[ok]
        fin = np.isfinite(r15[ok])
        gi = groups.index(g)
        SS[gi, p[ok]] += np.where(fin, r15[ok], 0).astype(np.float32)
        SC[gi, p[ok]] += fin.astype(np.int16)
        n += 1
    np.savez(f + ".tmp.npz", ss=SS, sc=SC, groups=np.array(groups), days=gdays)
    os.replace(f + ".tmp.npz", f)
    log(f"  sectors: {n} stocks in {len(groups)} industries")
    return groups, SS, SC


def history():
    t = now()
    if not heavy_ok(t):
        return log("not now: weekdays 7:30-16:15 IST are for the bots")
    lk = lock("hist")
    if lk is None:
        return log("the 3-year test is already running")
    os.makedirs(HIST, exist_ok=True)
    pg = jload(f"{HIST}/progress.json", {}) or {}
    if pg.get("stage") == "done" and not FORCE:
        return log("the 3-year test is done (status shows it)")
    if not wait_quiet(30):
        return
    if mem_mb() < 900:
        return log(f"only {mem_mb():.0f} MB free memory - tried again tomorrow night")
    slow_down(2.0)
    N = nifty(None)
    if N is None:
        return log("no NIFTYBEES candles in ml_data - cannot run")
    gdays = N[0]
    years = np.array(sorted({(date(1970, 1, 1) + timedelta(days=int(x))).year for x in gdays}))
    mid = int(gdays[len(gdays) // 2])
    ind = industries()
    if pg.get("version") != VERSION or FORCE:
        pg = dict(version=VERSION, stage="scan", done=[], parts=0, started=f"{t:%Y-%m-%d %H:%M}")
        for f in glob.glob(f"{HIST}/part_*.npz"):
            os.remove(f)
    groups, SS, SC = sector_ctx(gdays, ind)
    gidx = {g: i for i, g in enumerate(groups)}

    def sector(sym, days, r15, liqv):
        out = np.full(r15.shape, np.nan)
        g = ind.get(sym)
        if g is None:
            return out
        p = np.clip(np.searchsorted(gdays, days), 0, len(gdays) - 1)
        ok = gdays[p] == days
        s, c = SS[gidx[g], p].astype(float), SC[gidx[g], p].astype(float)
        own = (liqv >= CENSUS)[:, None] & np.isfinite(r15)
        s, c = s - np.where(own, r15, 0), c - own
        with np.errstate(invalid="ignore", divide="ignore"):
            out[ok] = np.where(c[ok] >= 3, s[ok] / np.maximum(c[ok], 1), np.nan)
        return out
    ctx = dict(nif=N[:2], years=years, mid=mid, sector=sector)
    files = stock_files()
    sid = {s: i for i, (s, _) in enumerate(files)}
    done = set(pg["done"])
    todo = [(s, p) for s, p in files if s not in done]
    log(f"3-year test: {len(files):,} files, {len(todo):,} to go, {dstr(gdays[0])} .. {dstr(gdays[-1])}")
    stop_after = int(os.environ.get("LS_STOP_AFTER", "0"))
    acc, batch, t0 = Acc(len(years)), [], time.time()

    def save_part():
        if not batch:
            return
        k = pg["parts"]
        np.savez(f"{HIST}/part_{k:03d}.tmp.npz", cands=first3(acc.c), **acc.a)
        os.replace(f"{HIST}/part_{k:03d}.tmp.npz", f"{HIST}/part_{k:03d}.npz")
        pg["parts"] = k + 1
        pg["done"] = sorted(set(pg["done"]) | set(batch))
        jsave(f"{HIST}/progress.json", pg)
    for i, (s, p) in enumerate(todo):
        if not heavy_ok(now()) or (stop_after and i >= stop_after):
            save_part()
            log(f"paused after {len(pg['done']):,} of {len(files):,} files - it goes on the next night")
            return
        try:
            scan_stock(sid[s], s, p, ctx, acc)
        except MemoryError:
            save_part()
            log("stopped: not enough memory - it goes on the next night")
            return
        except Exception as e:
            log(f"  {s}: skipped ({type(e).__name__}: {str(e)[:80]})")
        batch.append(s)
        if len(batch) >= 100:
            save_part()
            acc, batch = Acc(len(years)), []
            el = time.time() - t0
            log(f"  {len(pg['done']):,}/{len(files):,} files, {el / 60:.1f} min")
    save_part()
    summary(gdays, years, mid, files)
    pg["stage"], pg["finished"] = "done", f"{now():%Y-%m-%d %H:%M}"
    jsave(f"{HIST}/progress.json", pg)


def summary(gdays, years, mid, files):
    tot, cands = None, []
    for f in sorted(glob.glob(f"{HIST}/part_*.npz")):
        z = np.load(f, allow_pickle=False)
        a = {k: z[k] for k in z.files if k != "cands"}
        cands.append(z["cands"])
        tot = a if tot is None else {k: tot[k] + a[k] for k in tot}
    if tot is None:
        return log("nothing scanned")
    C = np.vstack(cands) if cands else np.zeros((0, 7))
    days = gdays[(gdays >= gdays[0])]
    combos = {}
    for p in PL:
        for mi, mo in enumerate(MODES):
            for ei, (e, *_r) in enumerate(EXITS):
                if mo == "both":
                    rows = [cidx(p, 0, ei), cidx(p, 1, ei)]
                    code = -1 - PL.index(p) * len(EXITS) - ei
                else:
                    rows = [cidx(p, mi, ei)]
                    code = cidx(p, mi, ei)
                tr = tot["tr"][rows].sum(0)
                n = tr[0]
                avg = tr[2] / n if n else 0.0
                sd = math.sqrt(max(tr[3] / n - avg * avg, 0) * n / (n - 1)) if n > 1 else 0.0
                one = dict(trades=int(n), win=float(tr[1] / n * 100) if n else 0.0, avg=avg,
                           t=avg / (sd / math.sqrt(n)) if sd > 0 else 0.0,
                           years={int(y): (float(tot["yr"][rows, i, 2].sum() / tot["yr"][rows, i, 0].sum())
                                           if tot["yr"][rows, i, 0].sum() else None) for i, y in enumerate(years)},
                           windows=[float(tot["wn"][rows, w, 2].sum() / tot["wn"][rows, w, 0].sum())
                                    if tot["wn"][rows, w, 0].sum() else None for w in range(11)],
                           wn_n=[int(tot["wn"][rows, w, 0].sum()) for w in range(11)])
                sub = C[C[:, 0] == code]
                df = pd.DataFrame(dict(day=sub[:, 1].astype(int), bar=sub[:, 2], nvx=sub[:, 3], sym=sub[:, 4],
                                       net_rs=sub[:, 5]))
                out = dict(per_trade=one)
                for K in (1, 3):
                    v = k_daily(df, K, days)
                    st = dstats(v)
                    h1, h2 = v[days < mid], v[days >= mid]
                    st.update(h1=float(h1.mean()) if len(h1) else 0.0, h2=float(h2.mean()) if len(h2) else 0.0,
                              days_traded=int((v != 0).sum()),
                              years_plus=int(sum(1 for y in years if v[[dt_year(x) == y for x in days]].sum() > 0)))
                    out[f"k{K}"] = st
                combos[f"{p} {mo} {e}"] = out
    a = tot
    cal = [[dict(n=int(a["cal"][di, b, 0]), fav=float(a["cal"][di, b, 1] / a["cal"][di, b, 0] * 100) if a["cal"][di, b, 0] else None,
                 adv=float(a["cal"][di, b, 2] / a["cal"][di, b, 0] * 100) if a["cal"][di, b, 0] else None)
            for b in range(11)] for di in range(2)]
    nb = a["nb"][0]
    lift = []
    for i, (key, txt) in enumerate(COND):
        for tag, cu, cd, nu, ndn in (("just before", a["cu"], a["cd"], a["nu"][0], a["nd"][0]),
                                     ("30 min before", a["cu30"], a["cd30"], a["nu30"][0], a["nd30"][0])):
            nm = nu + ndn
            if not nm or not nb:
                continue
            share = (cu[i] + cd[i]) / nm
            base = (nu * a["bu"][i] / nb + ndn * a["bd"][i] / nb) / nm
            lift.append(dict(key=key, text=txt, when=tag, moves=round(share * 100, 1), normal=round(base * 100, 1),
                             lift=round(share / base, 2) if base > 0 else None))
    S = dict(version=VERSION, made=f"{now():%Y-%m-%d %H:%M}", first=dstr(days[0]), last=dstr(days[-1]), days=len(days),
             stocks=int(a["stocks"][0]), files=len(files), combos=combos, cal=cal,
             base=dict(n=int(a["base"][0]), up=float(a["base"][1] / a["base"][0] * 100) if a["base"][0] else None,
                       dn=float(a["base"][2] / a["base"][0] * 100) if a["base"][0] else None),
             big=dict(up=int(a["nu"][0]), dn=int(a["nd"][0]), windows={hhmm(6 * i): int(c) for i, c in enumerate(a["bw"]) if c}),
             lift=lift, fall_max=FALL_MAX)
    jsave(f"{HIST}/summary.json", S)
    txt = hist_text(S)
    tsave(f"{HIST}/summary.txt", txt)
    log("3-year test done\n" + txt)
    tg(txt)


def dt_year(x):
    return (date(1970, 1, 1) + timedelta(days=int(x))).year


def cal_line(S, di, lo, hi):
    c = S["cal"][di]
    n = sum(c[b]["n"] for b in range(lo, hi + 1))
    if not n:
        return None
    fav = sum(c[b]["n"] * (c[b]["fav"] or 0) for b in range(lo, hi + 1)) / n
    adv = sum(c[b]["n"] * (c[b]["adv"] or 0) for b in range(lo, hi + 1)) / n
    return n, fav, adv


def hist_text(S):
    L = [f"LAB 3-YEAR TEST (paper maths; the 7 patterns were fixed on 14 Dec, nothing tuned)",
         f"{S['first']} .. {S['last']}: {S['days']} trading days, {S['stocks']:,} stocks that were liquid (Rs10 Cr+ a day)",
         f"Profit a day = the first trade of each day, Rs50k a trade, after slippage + Angel One charges; fall vs Rs30k:"]
    rows = sorted([kv for kv in S["combos"].items() if kv[1]["per_trade"]["trades"]], key=lambda kv: -kv[1]["k1"]["avg"])
    for key, c in rows[:6]:
        k = c["k1"]
        v, why = verdict(k, None)
        L.append(f"{key}: {rs(k['avg'])}/day, t {k['t']:.1f}, fall {k['fall_pct']:.0f}%, halves {rs(k['h1'])}/{rs(k['h2'])}, "
                 f"{c['per_trade']['trades']:,} trades {c['per_trade']['win']:.0f}% win -> {v}")
    npass = sum(1 for k, c in S["combos"].items() if verdict(c["k1"], None)[0] == "WATCH" and c["k1"]["t"] >= 3
                and c["k1"]["h1"] > 0 and c["k1"]["h2"] > 0 and c["k1"]["fall_pct"] <= FALL_MAX)
    ndrop = sum(1 for k, c in S["combos"].items() if verdict(c["k1"], None)[0] == "DROP")
    L.append(f"Passed (t 3+, both halves +, fall {FALL_MAX:.0f}% or less): {npass} of {len(S['combos'])}; dropped {ndrop}")
    for di, name in ((0, "up"), (1, "down")):
        x = cal_line(S, di, 7, 10)
        if x and S["base"]["n"]:
            base = S["base"]["up"] if di == 0 else S["base"]["dn"]
            L.append(f"Score 70+ {name}: a 1.5% move its way within 30 min {x[1]:.1f}% of the time, against it {x[2]:.1f}% "
                     f"({x[0]:,} candles); any candle: {base:.1f}%")
    lf = sorted([x for x in S["lift"] if x["when"] == "just before" and x["lift"]], key=lambda x: -x["lift"])[:4]
    if lf:
        L.append("Big moves had in common just before (vs any candle): " + "; ".join(
            f"{x['text']} {x['moves']:.0f}% vs {x['normal']:.0f}%" for x in lf))
    L.append("For scale: the live bot's own 3-year test (Shield 3 at 2x) made about Rs85 a trading day.")
    L.append("What would prove a pass wrong? Losing money after charges on the next 20 days - the day reviews track it.")
    return "\n".join(L)


# ---------------------------------------------------------------- WEEK: the Saturday ranking
def week():
    lk = lock("week")
    if lk is None:
        return log("already running")
    fw, ndays = fwd_table()
    PLs, H = pattern_list(fw)
    t = now()
    L = [f"LAB WEEK {t:%d %b %Y} (paper; ranked by profit a day after charges, first trade a day, Rs50k a trade)",
         f"3-year test: {'done ' + H.get('first', '') + ' .. ' + H.get('last', '') if H.get('combos') else 'not finished yet'}"
         f" | forward days reviewed: {ndays}"]
    order = {"KEEP": 0, "WATCH": 1, "DROP": 2}
    held = [x for x in PLs if x[3] and x[3]["t"] >= 3 and x[3]["h1"] > 0 and x[3]["h2"] > 0
            and x[3]["fall_pct"] <= FALL_MAX and (not x[4] or x[4]["days"] < 5 or x[4]["avg"] >= 0)]
    L.append("Held up on days they were not built on (3 years + new days):")
    if not held:
        L.append("  none yet")
    for key, v, why, h, f in sorted(held, key=lambda x: (order[x[1]], -x[3]["avg"]))[:8]:
        fx = f" | new days {rs(f['avg'])}/day over {f['days']}, {f['trades']} trades {f['win']:.0f}% win" if f and f["days"] else ""
        L.append(f"  {key}: {v} - 3 years {rs(h['avg'])}/day, t {h['t']:.1f}, fall {h['fall_pct']:.0f}%{fx}")
    rest = sorted([x for x in PLs if x not in held and x[1] != "DROP"], key=lambda x: -(x[3]["avg"] if x[3] else -1e9))[:5]
    if rest:
        L.append("Best of the rest (WATCH, not proven):")
        for key, v, why, h, f in rest:
            L.append(f"  {key}: {why}")
    nd = sum(1 for x in PLs if x[1] == "DROP")
    L.append(f"Dropped: {nd} of {len(PLs)} sets.")
    sug = []
    for key, v, why, h, f in (held or rest)[:3]:
        c = (H.get("combos") or {}).get(key, {}).get("per_trade")
        if not c:
            continue
        w = [(i, x, n) for i, (x, n) in enumerate(zip(c["windows"], c["wn_n"])) if x is not None and n >= 100]
        if w:
            i, x, n = max(w, key=lambda z: z[1])
            if x > 0 and x > 2 * c["avg"]:
                sug.append(f"  {key}: only signals {hhmm(3 + 6 * i)}-{hhmm(9 + 6 * i)} ({x:+.2f}% a trade there vs {c['avg']:+.2f}% "
                           f"overall, {n:,} trades) - GUESS, chosen after looking: paper only, judged on next week's days")
    L.append("Rule changes to test in paper next week:" if sug else "Rule changes to test: none suggested by the numbers this week.")
    L += sug
    L.append("What would prove these wrong? Each is judged only on days after today.")
    txt = "\n".join(L)
    tsave(f"{SIM}/week_{t:%Y-%m-%d}.txt", txt)
    print(txt)
    tg(txt)


# ---------------------------------------------------------------- CHECK: one stock now (or at a past time)
def get_kite():
    try:
        import kite_auth
        k = kite_auth.get_kite()
        return k if k is not None and k.profile() else None
    except BaseException:
        return None


def live_bars(k, token, d):
    """today's finished 5-minute candles from Kite (the forming one is dropped)"""
    c = k.historical_data(token, f"{d} 09:00:00", f"{now():%Y-%m-%d %H:%M:%S}", "5minute") or []
    rows = []
    for x in c:
        t = x["date"]
        if isinstance(t, str):
            t = datetime.fromisoformat(t)
        if t.tzinfo is None:
            t = t.replace(tzinfo=IST)
        if t + timedelta(minutes=5) <= now():
            rows.append([t.timestamp(), x["open"], x["high"], x["low"], x["close"], x["volume"]])
    return np.array(rows, float) if rows else np.zeros((0, 6))


def check(sym, ds=None, tm=None):
    sym = sym.upper()
    t = now()
    p = f"{ML}/{sym}.csv"
    if not os.path.exists(p):
        return print(f"{sym}: no candle file in ml_data")
    R = read_file(p, TAIL)
    N = nifty(TAIL)
    ind = industries()
    book, sect_txt = None, "unknown"
    if ds:
        d = date.fromisoformat(ds)
        hh, mm = (int(x) for x in tm.split(":"))
        if not R:
            return print(f"{sym}: no candles")
        bar = (hh * 60 + mm - 555) // 5 - 1                  # the last candle closed by that time
        days, M = mats(*R)
        k = int(np.searchsorted(days, dnum(ds)))
        if k >= len(days) or days[k] != dnum(ds):
            return print(f"{sym}: no candles on {ds}")
        days, M = days[:k + 1], M[:, :k + 1].copy()
        M[:, k, bar + 1:] = np.nan
        when = f"{ds} {tm} IST (past, from ml_data)"
        nif = N[:2] if N else None
    else:
        if not (9 * 60 + 20 <= t.hour * 60 + t.minute <= 15 * 60 + 30) or not trading(t.date()):
            return print("the market is closed - use: check SYM 2026-12-11 10:40 for a past time")
        if "0905" <= f"{t:%H%M}" < "0912":
            return print("not 9:05-9:12 (the paper bot's Kite seconds) - try at 9:12")
        k = get_kite()
        if k is None:
            return print("Kite is not logged in today")
        q = k.quote([f"NSE:{sym}", "NSE:NIFTY 50"]) or {}
        qs, qn = q.get(f"NSE:{sym}") or {}, q.get("NSE:NIFTY 50") or {}
        if not qs:
            return print(f"{sym}: Kite has no quote")
        time.sleep(0.4)
        A = live_bars(k, qs["instrument_token"], t.date())
        time.sleep(0.4)
        B = live_bars(k, qn["instrument_token"], t.date()) if qn else np.zeros((0, 6))
        old = (np.column_stack([R[0] * 86400 + 555 * 60 + R[1] * 300 - 19800, *R[2:]]).astype(float) if R
               else np.zeros((0, 6)))
        X = np.vstack([old[old[:, 0] < A[0, 0]] if len(A) else old, A]) if len(old) or len(A) else old
        RR = bars_from(X) if len(X) else None
        if RR is None:
            return print(f"{sym}: no candles")
        days, M = mats(*RR)
        nif = None
        if N:
            nd, NR, NM = N
            if len(B):
                b2 = bars_from(B)
                if b2:
                    dd, MM = mats(*b2)
                    nr = np.full(MM[3].shape, np.nan)
                    nr[:, 3:] = MM[3][:, 3:] / MM[3][:, :-3] - 1
                    keep = nd < dd[0]
                    nd, NR = np.r_[nd[keep], dd], np.vstack([NR[keep], nr])
            nif = (nd, NR)
        book = (qs.get("buy_quantity") or 0, qs.get("sell_quantity") or 0,
                sum(x.get("quantity", 0) for x in (qs.get("depth") or {}).get("buy", [])),
                sum(x.get("quantity", 0) for x in (qs.get("depth") or {}).get("sell", [])))
        when = f"{t:%d %b %H:%M:%S} IST (Kite now, read-only)"
    F = feats(days, M, nif)
    r = len(days) - 1
    bar = int(np.flatnonzero(np.isfinite(F["C"][r]))[-1]) if np.isfinite(F["C"][r]).any() else -1
    if bar < 2:
        return print(f"{sym}: not enough candles today yet")
    g = ind.get(sym)
    if g and not ds:
        try:
            rec = pd.read_csv(f"{LAB}/rec_{t:%Y-%m-%d}.csv.gz", usecols=["t", "sym", "ltp"])
            peers = [s for s, x in ind.items() if x == g and s != sym]
            rec = rec[rec.sym.isin(peers)]
            ts = sorted(rec.t.unique())
            if len(ts) >= 4:
                a, b = rec[rec.t == ts[-1]].set_index("sym").ltp, rec[rec.t == ts[-4]].set_index("sym").ltp
                m = (a / b - 1).dropna()
                if len(m) >= 3:
                    F["sr15"][r, bar] = float(m.mean())
                    sect_txt = f"{m.mean() * 100:+.2f}% ({len(m)} {g} stocks in the recorder, 15 min)"
        except Exception:
            pass
    su, sd = score(F)
    v = lambda x: F[x][r, bar]
    up, dn = su[r, bar], sd[r, bar]
    way, sc = ("UP", up) if up >= dn and up > 0 else (("DOWN", dn) if dn > 0 else ("NONE", 0))
    c, vw = v("C"), v("vwap")
    L = [f"{when} - {sym}{' (' + g + ')' if g else ''}",
         f"Price {c:,.2f} at the {hhmm(bar + 1)} close | VWAP {vw:,.2f} ({(c / vw - 1) * 100:+.2f}%) | day "
         f"{(c / F['pc'][r] - 1) * 100:+.2f}%",
         f"RSI 5m {v('rsi5'):.0f} | RSI 15m {v('rsi15'):.0f} | EMA 9 {v('e9'):,.2f} {'>' if v('e9') > v('e21') else '<'} "
         f"EMA 21 {v('e21'):,.2f}",
         f"ATR 5m {v('atr'):,.2f} ({v('atr') / c * 100:.2f}%), {v('atr') / v('atr12'):.1f}x an hour ago | volume last 5 min "
         f"{v('volx'):.1f}x normal",
         f"Nifty 15 min: {v('nr15') * 100:+.2f}% | sector: {sect_txt}"]
    if book:
        L.append(f"Order book: {book[0]:,} buyers vs {book[1]:,} sellers waiting ({book[0] / max(book[1], 1):.2f}x); "
                 f"top 5 levels {book[2] / max(book[3], 1):.2f}x")
    H = jload(f"{HIST}/summary.json", {}) or {}
    rec_txt = "the 3-year record is not ready yet"
    if H.get("cal") and way != "NONE":
        x = cal_line(H, 0 if way == "UP" else 1, int(sc // 10), int(sc // 10))
        base = H["base"]["up" if way == "UP" else "dn"]
        if x:
            rec_txt = (f"3 years, score {int(sc // 10) * 10}-{int(sc // 10) * 10 + 9} {way.lower()}: a 1.5% move its way within "
                       f"30 min {x[1]:.1f}% of the time, against it {x[2]:.1f}% ({x[0]:,} candles); any candle {base:.1f}%")
    L.append(f"SCORE {sc}/100 {way} - a GUESS until a pattern passes. {rec_txt}")
    if way != "NONE":
        sgn = 1 if way == "UP" else -1
        L.append(f"Paper plan (30m exit): entry ~{c:,.2f}, stop {c * (1 - sgn * 0.0075):,.2f} ({-sgn * 0.75:+.2f}%), "
                 f"target {c * (1 + sgn * 0.015):,.2f} ({sgn * 1.5:+.2f}%), out by {hhmm(min(bar + 7, LAST_EXIT + 1))}")
        L.append(f"What would prove this wrong? A 5-min close back {'below' if sgn > 0 else 'above'} VWAP ({vw:,.2f}) or the "
                 "stop - and you: what would?")
    print("\n".join(L))
    if not ds:
        os.makedirs(SIM, exist_ok=True)
        new = not os.path.exists(f"{SIM}/checks.csv")
        with open(f"{SIM}/checks.csv", "a") as fh:
            if new:
                fh.write("time,sym,bar,price,vwap,score,way\n")
            fh.write(f"{t:%Y-%m-%d %H:%M:%S},{sym},{bar},{c:.2f},{vw:.2f},{sc},{way}\n")


# ---------------------------------------------------------------- STATUS
def status():
    print(f"lab_sim {VERSION} on python {sys.version.split()[0]}, numpy {np.__version__}, pandas {pd.__version__}")
    N = nifty(TAIL)
    nf = len(glob.glob(f"{ML}/*.csv"))
    if N is None:
        print(f"ml_data: {nf:,} files; NIFTYBEES missing or unreadable")
    else:
        print(f"ml_data: {nf:,} files; NIFTYBEES read OK, last day {dstr(N[0][-1])} ({int(np.isfinite(N[2][3][-1]).sum())} "
              f"candles)")
    days = sorted(glob.glob(f"{SIM}/day_*.json"))
    print(f"days reviewed: {len(days)}" + (f" (last {os.path.basename(days[-1])[4:14]})" if days else ""))
    pg = jload(f"{HIST}/progress.json", {}) or {}
    if pg:
        print(f"3-year test: {pg.get('stage')} - {len(pg.get('done', [])):,} files scanned, started {pg.get('started')}"
              + (f", finished {pg['finished']}" if pg.get("finished") else ""))
    else:
        print("3-year test: not started (cron 22:30 IST)")
    H = jload(f"{HIST}/summary.json")
    if H:
        print(hist_text(H))


def main(argv):
    cmd = argv[1] if len(argv) > 1 else "status"
    if cmd == "day":
        day_cmd(argv[2] if len(argv) > 2 else None)
    elif cmd == "history":
        history()
    elif cmd == "week":
        week()
    elif cmd == "check" and len(argv) > 2:
        check(argv[2], *(argv[3:5] if len(argv) >= 5 else []))
    else:
        status()


if __name__ == "__main__":
    main(sys.argv)
