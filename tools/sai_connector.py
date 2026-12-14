#!/usr/bin/env python3
"""sai_connector.py v2.2 (2026-12-15) - the Sai bot connector: a small READ-ONLY MCP server, so Claude can look at the
VPS during a chat: live prices through the bot's own Kite login, the lab's checks and reports, the bot's day, logs and
the server's health. It never places, changes or cancels an order, never logs in, never calls Angel One, never runs
a command it is sent, never shows keys, tokens or addresses. Caddy (HTTPS) passes only https://<web name>/<secret>/...
to it; everything else gets 404. Standard library only.
  serve          the server (systemd runs it as sai-connector.service); also serves data links (tool data_link):
                 https://<web name>/dl/<link>/index.txt and /f/<path> - ml_data/*.csv and data/lab/** only, 1-6 h;
                 v2.2: tool ticks - one stock second by second from tick_rec.py's recordings (Kite's live stream)
  install        set everything up (the paste block runs it): Caddy, the service, the web name, the checks
  url            print the private address to add in Claude (never paste it in a chat)
  status         is it running; web name; certificate
  selftest       start a copy on a spare port and talk MCP to it
  duckdns NAME   use NAME.duckdns.org as the web name (asks for the DuckDNS token here; never printed or kept)
  new-secret     a new secret: the old address stops working (run url again and update it in Claude)"""
import glob
import gzip
import http.server
import io
import json
import os
import re
import secrets
import shutil
import socket
import socketserver
import ssl
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from contextlib import redirect_stderr, redirect_stdout
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

VERSION = "2.2"
SAI = os.environ.get("SAI", "/root/sai")
sys.path.insert(0, SAI)
CDIR = f"{SAI}/data/connector"
LAB = f"{SAI}/data/lab"
PORT = int(os.environ.get("SC_PORT", "8765"))
IST = ZoneInfo("Asia/Kolkata")
PROTOCOLS = ("2025-11-25", "2025-06-18", "2025-03-26", "2024-11-05")
SECRET_WORDS = re.compile(r"(?i)token|secret|passw|api[_ -]?key|apikey|totp|jwt|bearer|authoriz|private ?key|smartconnect|"
                          r"headers|client[_ ]?code|cookie|internet address")
MASKS = (re.compile(r"eyJ[A-Za-z0-9_-]{6,}(?:\.[A-Za-z0-9_-]+)*"),                     # JWT
         re.compile(r"\b\d{8,10}:[A-Za-z0-9_-]{30,}\b"),                               # Telegram bot token
         re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b"),                                    # IPv4
         re.compile(r"\b(?=[0-9a-fA-F:]*(?:[a-fA-F]|::))(?:[0-9a-fA-F]{0,4}:){2,7}[0-9a-fA-F]{0,4}\b"),   # IPv6
         re.compile(r"\b(?:[0-9a-fA-F]{2}[:-]){5}[0-9a-fA-F]{2}\b"),                  # MAC
         re.compile(r"\b[A-Za-z0-9_-]{32,}\b"))                                         # long codes
JOBS = ("nse_fill.py", "kite_history.py")
REC_SLOTS = [(9, 7, 30), (9, 8, 30), (9, 30, 20)] + [(h, m, 30) for h in range(9, 16) for m in range(0, 60) if m % 5 in (3, 8)]
STARTED = time.time()
# v2.1 data links: short-lived read-only download links for ml_data/*.csv and data/lab/** (Claude's cloud copies them)
DL = {"tok": {}, "lock": threading.Lock(), "sem": threading.BoundedSemaphore(6), "host": None, "files": 0, "bytes": 0}
DL_PATH = re.compile(r"^(ml_data/[A-Za-z0-9&_.-]+\.csv|data/lab/[A-Za-z0-9&_.-]+(/[A-Za-z0-9&_.-]+){0,3})$")
DL_EXT = (".csv", ".gz", ".txt", ".json", ".npz")


# ---------------------------------------------------------------- helpers
def now():
    f = os.environ.get("SC_NOW")
    return datetime.strptime(f, "%Y-%m-%d %H:%M:%S").replace(tzinfo=IST) if f else datetime.now(IST)


def secret():
    try:
        return open(f"{CDIR}/secret").read().strip()
    except OSError:
        return ""


def clean(text):
    """drop lines with secret-looking words; mask codes, addresses and the connector's own secret"""
    sec = secret()
    out = []
    for ln in str(text).splitlines():
        if SECRET_WORDS.search(ln):
            continue
        for rx in MASKS:
            ln = rx.sub("<hidden>", ln)
        if sec and sec in ln:
            ln = ln.replace(sec, "<hidden>")
        out.append(ln)
    return "\n".join(out)


def clean_json(x):
    if isinstance(x, dict):
        return {k: clean_json(v) for k, v in x.items()
                if not SECRET_WORDS.search(str(k)) and str(k).lower() not in ("ip", "mac", "host", "address", "email", "phone")}
    if isinstance(x, list):
        return [clean_json(v) for v in x]
    if isinstance(x, str):
        return clean(x)
    return x


def jread(p):
    try:
        return json.load(open(p))
    except Exception:
        return None


def tail(path, n=60, maxb=400_000):
    try:
        with open(path, "rb") as fh:
            fh.seek(0, 2)
            size = fh.tell()
            fh.seek(max(0, size - maxb))
            lines = fh.read().decode("utf-8", "replace").splitlines()
        return lines[-n:]
    except OSError:
        return None


def busy_jobs():
    try:
        ps = subprocess.run(["ps", "-eo", "args="], capture_output=True, text=True, timeout=10).stdout.splitlines()
    except Exception:
        return set()
    out = set()
    for x in ps:
        w = x.split()
        if len(w) > 1 and os.path.basename(w[0]).startswith("python"):
            py = [os.path.basename(a) for a in w[1:] if a.endswith(".py")]
            if py:
                out.add(py[0])
    return out


def sym_ok(s):
    return bool(re.fullmatch(r"[A-Z0-9&-]{1,20}", s))


def num(x, d=2):
    try:
        return f"{float(x):,.{d}f}"
    except (TypeError, ValueError):
        return "-"


def lakh(x):
    try:
        x = float(x)
    except (TypeError, ValueError):
        return "-"
    return f"{x / 1e7:.2f} cr" if x >= 1e7 else (f"{x / 1e5:.2f} lakh" if x >= 1e5 else f"{x:,.0f}")


# ---------------------------------------------------------------- Kite (the bot's login; read-only calls only)
KLOCK = threading.Lock()
KSTATE = {"k": None, "t": 0.0, "last": 0.0}
QCACHE = {}


def kite():
    """the bot's Kite session (kite_auth.get_kite(), never a login), checked once in 10 minutes"""
    if time.time() - KSTATE["t"] > 600:
        buf = io.StringIO()
        try:
            with redirect_stdout(buf), redirect_stderr(buf):
                import kite_auth
                k = kite_auth.get_kite()
                KSTATE["k"] = k if k is not None and k.profile() else None
        except BaseException:
            KSTATE["k"] = None
        KSTATE["t"] = time.time()
    return KSTATE["k"]


def gate_refusal(t, kind):
    """Kite calls the connector never makes: the paper bot's 9:05:30-9:07 and 9:11-9:12; candles while the data
    refresh (nse_fill / kite_history) runs"""
    s = t.hour * 3600 + t.minute * 60 + t.second
    if t.weekday() < 5 and 9 * 3600 + 5 * 60 + 30 <= s < 9 * 3600 + 7 * 60:
        return "9:05:30-9:07 is the paper bot's Kite time - ask again at 9:07"
    if t.weekday() < 5 and 9 * 3600 + 11 * 60 <= s < 9 * 3600 + 12 * 60:
        return "9:11-9:12 is the paper bot's Kite time - ask again at 9:12"
    if kind == "hist" and busy_jobs() & set(JOBS):
        return "the data refresh (nse_fill / kite_history) is using Kite candles now - ask again in a few minutes"
    return None


def clash(t, ahead):
    """True near another program's Kite second: the recorder's snapshots (:x3:30, :x8:30, 9:07:30, 9:08:30, 9:30:20)
    and the F&O paper bot (the first 20 s of minutes 1, 6, 11, ...) on trading-day hours"""
    s = t.hour * 3600 + t.minute * 60 + t.second
    return t.weekday() < 5 and 9 * 3600 <= s <= 15 * 3600 + 31 * 60 and (
        any(-1.0 <= (h * 3600 + m * 60 + c) - s <= ahead for h, m, c in REC_SLOTS)
        or (t.minute % 5 == 1 and t.second < 20))


def kite_gate(kind="quote", ahead=2.0):
    """None when a Kite call may go now (it waits up to 25 s to stay clear of the bots), else why not"""
    t0 = time.time()
    while True:
        t = now()
        why = gate_refusal(t, kind)
        if why:
            return why
        busy = clash(t, ahead)
        with KLOCK:
            gap = time.time() - KSTATE["last"]
            if not busy and gap >= 1.1:
                KSTATE["last"] = time.time()
                return None
        if time.time() - t0 > 25:
            return "Kite is busy with the bots right now - ask again in a minute"
        time.sleep(0.5)


def quote(keys):
    """Kite quotes, 10 s cache"""
    keys = list(dict.fromkeys(keys))
    fresh = {k: QCACHE[k][1] for k in keys if k in QCACHE and time.time() - QCACHE[k][0] < 10}
    need = [k for k in keys if k not in fresh]
    if need:
        k = kite()
        if k is None:
            raise RuntimeError("Kite is not logged in today (the bot's daily Kite login)")
        why = kite_gate("quote")
        if why:
            raise RuntimeError(why)
        q = k.quote(need) or {}
        for kk, v in q.items():
            QCACHE[kk] = (time.time(), v)
            fresh[kk] = v
    return fresh


# ---------------------------------------------------------------- the tools
def t_market_now(a):
    syms = [s.strip().upper() for s in re.split(r"[,\s]+", str(a.get("symbols") or "")) if s.strip()][:25]
    bad = [s for s in syms if not sym_ok(s)]
    if bad:
        return f"not NSE symbols: {', '.join(bad)}", True
    idx = ["NSE:NIFTY 50", "NSE:NIFTY BANK", "NSE:INDIA VIX"]
    q = quote([f"NSE:{s}" for s in syms] + idx)
    L = [f"{now():%d %b %H:%M:%S} IST - Kite quotes (read-only)"]
    for key in idx:
        v = q.get(key) or {}
        pc = (v.get("ohlc") or {}).get("close") or 0
        ch = (v.get("last_price", 0) / pc - 1) * 100 if pc else 0
        L.append(f"{key[4:]}: {num(v.get('last_price'))} ({ch:+.2f}%)")
    for s in syms:
        v = q.get(f"NSE:{s}")
        if not v:
            L.append(f"{s}: no quote from Kite")
            continue
        o = v.get("ohlc") or {}
        ltp, pc, vw = v.get("last_price") or 0, o.get("close") or 0, v.get("average_price") or 0
        d = v.get("depth") or {}
        bq5 = sum(x.get("quantity", 0) for x in d.get("buy", []))
        sq5 = sum(x.get("quantity", 0) for x in d.get("sell", []))
        bq, sq = v.get("buy_quantity") or 0, v.get("sell_quantity") or 0
        lt = v.get("last_trade_time")
        L.append(f"{s}: {num(ltp)} ({(ltp / pc - 1) * 100 if pc else 0:+.2f}% vs {num(pc)}) | open {num(o.get('open'))} high "
                 f"{num(o.get('high'))} low {num(o.get('low'))} | VWAP {num(vw)} ({(ltp / vw - 1) * 100 if vw else 0:+.2f}%) | "
                 f"volume {lakh(v.get('volume'))} | waiting buyers {lakh(bq)} vs sellers {lakh(sq)} "
                 f"({bq / sq if sq else 0:.2f}x) | top 5 levels {bq5 / sq5 if sq5 else 0:.2f}x | last trade "
                 f"{lt.strftime('%H:%M:%S') if hasattr(lt, 'strftime') else str(lt)[-8:]}")
    return "\n".join(L), False


def t_check_stock(a):
    s = str(a.get("symbol") or "").strip().upper()
    if not sym_ok(s):
        return "give one NSE symbol, like SBIN", True
    if not os.path.exists(f"{SAI}/lab_sim.py"):
        return "lab_sim.py is not installed on the VPS yet", True
    args = [s]
    if a.get("date"):
        ds, tm = str(a.get("date")), str(a.get("time") or "15:25")
        if not (re.fullmatch(r"\d{4}-\d\d-\d\d", ds) and re.fullmatch(r"\d\d:\d\d", tm)):
            return "date like 2026-12-11 and time like 10:40", True
        args += [ds, tm]
    else:
        why = kite_gate("quote", ahead=12.0)
        if why:
            return why, True
    code = ("import contextlib, io, runpy, sys\n"                 # lab_sim's own check, with the bot's Kite login made quiet
            f"sys.path.insert(0, {SAI!r})\n"
            "q = io.StringIO()\n"
            "try:\n"
            "    with contextlib.redirect_stdout(q), contextlib.redirect_stderr(q):\n"
            "        import kite_auth\n"
            "    g = kite_auth.get_kite\n"
            "    def quiet():\n"
            "        with contextlib.redirect_stdout(q), contextlib.redirect_stderr(q):\n"
            "            return g()\n"
            "    kite_auth.get_kite = quiet\n"
            "except BaseException:\n"
            "    pass\n"
            f"sys.argv = ['lab_sim.py', 'check'] + {args!r}\n"
            f"runpy.run_path({SAI + '/lab_sim.py'!r}, run_name='__main__')\n")
    try:
        p = subprocess.run([sys.executable, "-c", code], cwd=SAI, capture_output=True, text=True, timeout=120)
        return clean((p.stdout + p.stderr).strip()) or "no output", p.returncode != 0
    except subprocess.TimeoutExpired:
        return "the check took over 2 minutes - stopped", True


def rec_rows(ds, syms=None):
    f = f"{LAB}/rec_{ds}.csv.gz"
    try:
        with gzip.open(f, "rt") as fh:
            head = None
            rows = []
            for ln in fh:
                p = ln.rstrip("\n").split(",")
                if head is None or p[0] == "t":
                    head = p
                    continue
                if syms is None or (len(p) > 1 and p[1] in syms):
                    rows.append(dict(zip(head, p)))
        return rows
    except (OSError, EOFError):
        return None


def fl(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return 0.0


def t_big_movers(a):
    mins = max(5, min(60, int(a.get("minutes") or 15)))
    thr = max(0.3, min(10.0, float(a.get("min_move") or 1.5)))
    ds = f"{now():%Y-%m-%d}"
    rows = rec_rows(ds)
    if not rows:
        return "no recorder file for today (lab_rec records Nifty 200 every 5 min on trading days)", True
    by = {}
    for r in rows:
        by.setdefault(r.get("sym"), []).append(r)
    times = sorted({r["t"] for r in rows})
    last = times[-1]
    tm = lambda x: int(x[:2]) * 60 + int(x[3:5])
    want = tm(last) - mins
    out = []
    for s, rs in by.items():
        rs.sort(key=lambda r: r["t"])
        now_r = rs[-1]
        then = [r for r in rs if tm(r["t"]) <= want]
        if not then or not fl(then[-1].get("ltp")) or not fl(now_r.get("ltp")):
            continue
        b = then[-1]
        mv = (fl(now_r["ltp"]) / fl(b["ltp"]) - 1) * 100
        if abs(mv) >= thr:
            out.append((mv, s, now_r, b))
    out.sort(key=lambda x: -abs(x[0]))
    start = max([x for x in times if tm(x) <= want] or [times[0]])
    L = [f"{now():%d %b %H:%M} IST - recorder (Nifty 200 + indices, 5-min snapshots): moves of {thr}%+ from {start} "
         f"to {last}"]
    if not out:
        L.append("none")
    for mv, s, n_, b in out[:25]:
        vw = fl(n_.get("vwap"))
        br = fl(b.get("buy_qty")) / fl(b.get("sell_qty")) if fl(b.get("sell_qty")) else 0
        nr = fl(n_.get("buy_qty")) / fl(n_.get("sell_qty")) if fl(n_.get("sell_qty")) else 0
        dv = fl(n_.get("volume")) - fl(b.get("volume"))
        L.append(f"{s}: {mv:+.2f}% to {num(n_.get('ltp'))} | vs VWAP {(fl(n_['ltp']) / vw - 1) * 100 if vw else 0:+.2f}% | "
                 f"buyers/sellers waiting {br:.2f}x before -> {nr:.2f}x now | volume in the window {lakh(dv)}")
    L.append("Before the move = the snapshot at the start of the window. A GUESS of why until the evening review tests it.")
    return "\n".join(L), False


def t_recorder(a):
    s = str(a.get("symbol") or "").strip().upper()
    ds = str(a.get("date") or f"{now():%Y-%m-%d}")
    if not sym_ok(s) and s not in ("NIFTY 50", "NIFTY BANK", "INDIA VIX"):
        return "give one symbol, like SBIN or NIFTY 50", True
    if not re.fullmatch(r"\d{4}-\d\d-\d\d", ds):
        return "date like 2026-12-14", True
    rows = rec_rows(ds, {s})
    if rows is None:
        return f"no recorder file for {ds}", True
    n = max(1, min(80, int(a.get("last") or 12)))
    L = [f"{s} {ds} - recorder snapshots (time, price, VWAP, day volume, waiting buyers / sellers, top-5 bid / ask qty)"]
    for r in rows[-n:]:
        L.append(f"{r.get('t')} {num(r.get('ltp'))} vwap {num(r.get('vwap'))} vol {lakh(r.get('volume'))} buyers "
                 f"{lakh(r.get('buy_qty'))} sellers {lakh(r.get('sell_qty'))} bid5 {lakh(r.get('bidq5'))} ask5 "
                 f"{lakh(r.get('askq5'))}")
    if len(L) == 1:
        L.append("no rows for this symbol (the recorder keeps Nifty 200 + indices + your watchlist)")
    return "\n".join(L), False


def ml_candles(s, ds):
    p = f"{SAI}/ml_data/{s}.csv"
    if not os.path.exists(p):
        return None
    d0 = (date.fromisoformat(ds) - date(1970, 1, 1)).days
    out = []
    with open(p) as fh:
        head = fh.readline().split(",")
        skip = 1 if head[0].strip() in ("",) or head[0].startswith("Unnamed") else 0
        for ln in fh:
            x = ln.split(",")
            try:
                ts = int(float(x[skip]))
            except (ValueError, IndexError):
                continue
            if (ts + 19800) // 86400 == d0:
                t = datetime.fromtimestamp(ts, IST)
                out.append((f"{t:%H:%M}", *x[skip + 1:skip + 6]))
    return out


def t_candles(a):
    s = str(a.get("symbol") or "").strip().upper()
    ds = str(a.get("date") or f"{now():%Y-%m-%d}")
    if not sym_ok(s) or not re.fullmatch(r"\d{4}-\d\d-\d\d", ds):
        return "symbol like SBIN, date like 2026-12-11", True
    rows = None
    src = "ml_data"
    if ds == f"{now():%Y-%m-%d}":
        k = kite()
        if k is None:
            return "Kite is not logged in today", True
        q = quote([f"NSE:{s}"]).get(f"NSE:{s}")
        if not q:
            return f"{s}: no such NSE symbol on Kite", True
        why = kite_gate("hist")
        if why:
            return why, True
        c = k.historical_data(q["instrument_token"], f"{ds} 09:00:00", f"{now():%Y-%m-%d %H:%M:%S}", "5minute") or []
        rows = [((x["date"].strftime("%H:%M") if hasattr(x["date"], "strftime") else str(x["date"])[11:16]), x["open"],
                 x["high"], x["low"], x["close"], x["volume"]) for x in c]
        src = "Kite, the last one may still be forming"
    else:
        rows = ml_candles(s, ds)
        if rows is None:
            return f"{s}: no candle file in ml_data", True
    L = [f"{s} {ds} 5-min candles ({src}): time open high low close volume"]
    L += [" ".join(str(v).strip() for v in r) for r in rows]
    if len(L) == 1:
        L.append("none for that day")
    return "\n".join(L), False


def t_lab_reports(a):
    kind = str(a.get("kind") or "all").lower()
    ds = str(a.get("date") or f"{now():%Y-%m-%d}")
    if not re.fullmatch(r"\d{4}-\d\d-\d\d", ds):
        return "date like 2026-12-14", True
    weeks = sorted(f for f in os.listdir(f"{LAB}/sim") if f.startswith("week_")) if os.path.isdir(f"{LAB}/sim") else []
    files = {"pre": f"{LAB}/pre_{ds}.txt", "open": f"{LAB}/open_{ds}.txt", "day": f"{LAB}/sim/day_{ds}.txt",
             "week": f"{LAB}/sim/{weeks[-1]}" if weeks else "", "history": f"{LAB}/sim/hist/summary.txt"}
    keys = list(files) if kind == "all" else [kind]
    if any(k not in files for k in keys):
        return "kind: pre, open, day, week, history or all", True
    L = []
    for k in keys:
        try:
            L.append(f"== {k} ==\n" + open(files[k]).read().strip())
        except OSError:
            L.append(f"== {k} == not there ({'not made yet' if k in ('day', 'week', 'history') else 'no report for ' + ds})")
    return clean("\n\n".join(L)), False


def t_bot_today(a):
    ds = str(a.get("date") or f"{now():%Y-%m-%d}")
    if not re.fullmatch(r"\d{4}-\d\d-\d\d", ds):
        return "date like 2026-12-14", True
    L = [f"BOT {ds} (read from its files; nothing is changed)"]
    cfg = jread(f"{SAI}/data/live/live.json")
    if cfg is not None:
        keep = {k: v for k, v in clean_json(cfg).items() if not isinstance(v, (dict, list)) or len(json.dumps(v)) < 300}
        L.append("settings: " + json.dumps(keep, default=str)[:1500])
    pk = jread(f"{SAI}/data/money/picks_{ds}.json")
    if isinstance(pk, dict):
        lst = pk.get("list") or []
        L.append(f"money AI 9:06 list ({len(lst)}): " + json.dumps(clean_json(lst), default=str)[:1500])
        if pk.get("note"):
            L.append(f"note: {clean(str(pk.get('note')))[:300]}")
    else:
        L.append("money AI list: none for this day")
    md = jread(f"{SAI}/data/live/money_{ds}.json")
    L.append("the day's legs: " + (json.dumps(clean_json(md), default=str)[:2500] if md is not None else "no day file"))
    for f in ("money_log.csv", "money_track.csv"):
        t = tail(f"{SAI}/data/live/{f}", 400)
        if t:
            rows = [t[0]] + [x for x in t[1:] if ds in x][-6:]
            L.append(f"{f}:\n" + "\n".join(rows))
    lg = tail(f"{SAI}/logs/live_trader.log", 3000, 2_000_000) or []
    start = max([i for i, x in enumerate(lg) if "LIVE TRADER" in x and ds in x] or [-1])
    if start >= 0:
        sec = lg[start:]
        L.append(f"live_trader.log today ({len(sec)} lines, last 80):\n" + "\n".join(sec[-80:]))
    else:
        L.append("live_trader.log: no section for this day yet")
    return clean("\n".join(L)), False


def t_bot_log(a):
    name = str(a.get("name") or "live_trader").strip()
    n = max(5, min(300, int(a.get("lines") or 60)))
    if not re.fullmatch(r"[a-z0-9_]{1,40}", name):
        return "log name like live_trader, open_paper, money_paper, lab_rec, lab_sim, nse_fill, catchup", True
    p = f"{SAI}/logs/{name}.log"
    t = tail(p, n)
    if t is None:
        have = sorted(f[:-4] for f in os.listdir(f"{SAI}/logs") if f.endswith(".log")) if os.path.isdir(f"{SAI}/logs") else []
        return f"no logs/{name}.log. There are: {', '.join(have)[:1500]}", True
    st = os.stat(p)
    return clean(f"logs/{name}.log - last written {datetime.fromtimestamp(st.st_mtime, IST):%d %b %H:%M}, last {len(t)} lines:\n"
                 + "\n".join(t)), False


def t_server_health(a):
    L = [f"{now():%d %b %H:%M:%S} IST - server"]
    try:
        la = open("/proc/loadavg").read().split()[:3]
        up = float(open("/proc/uptime").read().split()[0])
        L.append(f"load {' '.join(la)} (1 CPU) | up {up / 86400:.1f} days")
    except OSError:
        pass
    try:
        mi = {ln.split(":")[0]: int(ln.split()[1]) for ln in open("/proc/meminfo") if ln.split()[1:2]}
        L.append(f"memory free {mi.get('MemAvailable', 0) / 1024:,.0f} MB of {mi.get('MemTotal', 0) / 1024:,.0f} MB")
    except (OSError, ValueError):
        pass
    du = shutil.disk_usage(SAI)
    L.append(f"disk free {du.free / 2**30:.1f} GB of {du.total / 2**30:.1f} GB")
    L.append("python jobs now: " + (", ".join(sorted(busy_jobs())) or "none"))
    for nm in ("live_trader", "open_paper", "money_paper", "lab_rec", "lab_sim", "nse_fill", "catchup", "tg_bot"):
        p = f"{SAI}/logs/{nm}.log"
        if os.path.exists(p):
            L.append(f"logs/{nm}.log last written {datetime.fromtimestamp(os.stat(p).st_mtime, IST):%d %b %H:%M}")
    for f in ("STOP",):
        if os.path.exists(f"{SAI}/data/live/{f}"):
            L.append("kill switch data/live/STOP is ON")
    k = kite()
    L.append("Kite: " + ("logged in today (the bot's login)" if k is not None else "not logged in today"))
    tf = glob.glob(f"{SAI}/data/lab/ticks/{now():%Y-%m-%d}/ticks_*.bin.gz")
    if tf:
        lw = max(os.path.getmtime(f) for f in tf)
        L.append(f"tick recorder today: {len(tf)} hour files, {sum(os.path.getsize(f) for f in tf) / 2**20:,.0f} MB, "
                 f"last written {datetime.fromtimestamp(lw, IST):%H:%M:%S}")
    elif os.path.exists(f"{SAI}/tick_rec.py"):
        L.append("tick recorder today: no files yet")
    with DL["lock"]:
        act = sum(1 for v in DL["tok"].values() if v > time.time())
    L.append(f"data links: {act} active; sent {DL['files']} files, {DL['bytes'] / 2**20:,.0f} MB since the start")
    L.append(f"connector v{VERSION}, up {(time.time() - STARTED) / 3600:.1f} h")
    return clean("\n".join(L)), False


def dl_files():
    """the only files a data link gives: ml_data/*.csv and data/lab/** (reports, recorder, simulator output)"""
    out = []
    for base, deep in (("ml_data", False), ("data/lab", True)):
        for dp, dns, fns in os.walk(f"{SAI}/{base}"):
            if not deep:
                dns[:] = []
            rel = os.path.relpath(dp, SAI)
            for fn in fns:
                rp = f"{rel}/{fn}"
                if DL_PATH.match(rp) and rp.endswith(DL_EXT) and ".." not in rp:
                    try:
                        st = os.stat(f"{SAI}/{rp}")
                    except OSError:
                        continue
                    out.append((rp, st.st_size, int(st.st_mtime)))
    return sorted(out)


def t_data_link(a):
    try:
        hrs = min(max(int(a.get("hours") or 2), 1), 6)
    except (TypeError, ValueError):
        hrs = 2
    base = os.environ.get("SC_TEST_BASE")                                  # rehearsals only
    if not base:
        if not DL["host"]:
            DL["host"] = web_name()
        if not DL["host"]:
            return "no web name for this server - no link made", True
        base = f"https://{DL['host']}"
    secs = int(os.environ.get("SC_DL_SECONDS") or hrs * 3600)            # SC_DL_SECONDS: tests only
    fl = dl_files()
    tok = secrets.token_urlsafe(24)
    t = time.time()
    with DL["lock"]:
        for k in [k for k, v in DL["tok"].items() if v < t]:
            del DL["tok"][k]
        while len(DL["tok"]) >= 5:
            del DL["tok"][min(DL["tok"], key=DL["tok"].get)]
        DL["tok"][tok] = t + secs
    ml = [x for x in fl if x[0].startswith("ml_data/")]
    u = f"{base}/dl/{tok}/"
    return (f"DATA LINK - read-only, valid {hrs} h (until {datetime.fromtimestamp(t + secs, IST):%H:%M} IST); "
            f"keep it private:\n{u}\nindex: {u}index.txt (path, bytes, modified epoch - one file a line)\n"
            f"a file: {u}f/<path> (Range requests work; zstd/gzip when asked)\n"
            f"{len(ml)} candle files ({sum(x[1] for x in ml) / 2**30:.2f} GB), {len(fl) - len(ml)} lab files "
            f"({sum(x[1] for x in fl if not x[0].startswith('ml_data/')) / 2**20:.1f} MB)"), False


def t_ticks(a):
    sym = str(a.get("symbol") or "").upper().strip()
    if not re.fullmatch(r"[A-Z0-9&_.\- ]{1,30}", sym):
        return "symbol like TVSMOTOR (or NIFTY 50, NIFTY26DECFUT)", True
    tm = re.compile(r"\d{1,2}:\d\d(:\d\d)?")
    t1, t2 = str(a.get("from") or "").strip(), str(a.get("to") or "").strip()
    if not tm.fullmatch(t1) or (t2 and not tm.fullmatch(t2)):
        return "from / to like 09:30 or 09:30:15", True
    ds = str(a.get("date") or now().strftime("%Y-%m-%d"))
    if not re.fullmatch(r"\d{4}-\d\d-\d\d", ds):
        return "date like 2026-12-15", True

    def sec(x):
        return sum(int(v) * m for v, m in zip((x.split(":") + ["0"])[:3], (3600, 60, 1)))
    if t2 and not 0 < sec(t2) - sec(t1) <= 1800:
        return "the window must be 1 s to 30 min (to after from)", True
    try:
        step = min(max(int(a.get("step") or 1), 1), 60)
    except (TypeError, ValueError):
        step = 1
    span = (sec(t2) - sec(t1)) if t2 else 300
    step = max(step, -(-span // 240))                               # at most 240 lines
    if not os.path.exists(f"{SAI}/tick_rec.py"):
        return "tick_rec.py is not installed on the VPS yet", True
    cmd = [sys.executable, f"{SAI}/tick_rec.py", "show", sym, t1] + ([t2] if t2 else []) + ["--step", str(step),
                                                                                           "--date", ds]
    try:
        r = subprocess.run(cmd, cwd=SAI, capture_output=True, text=True, timeout=120, env=dict(os.environ, SAI=SAI))
    except subprocess.TimeoutExpired:
        return "the recording took too long to read - try a shorter window", True
    out = (r.stdout or "") + (("\n" + r.stderr[-500:]) if r.returncode else "")
    return clean(out.strip())[:24000] or "no output", r.returncode != 0


TOOLS = [
    ("market_now", "Live NSE prices now from Kite (the bot's own login, read-only): price, change, open/high/low, VWAP, "
                   "volume, waiting buyers vs sellers, top-5 depth, plus NIFTY 50, NIFTY BANK and INDIA VIX. Up to 25 "
                   "symbols. Not 9:05:30-9:07 or 9:11-9:12 (the paper bot's Kite time).",
     {"symbols": {"type": "string", "description": "NSE symbols, comma separated, e.g. SBIN, RELIANCE"}}, []),
    ("check_stock", "The lab's live check of one stock (lab_sim.py check): VWAP, RSI 5m/15m, EMA 9/21, ATR, volume vs "
                    "normal, order book, Nifty and sector -> a 0-100 score for a 1.5% move in 30 min with its 3-year "
                    "record and a paper entry/stop/target. Give date+time to replay a past moment from saved candles.",
     {"symbol": {"type": "string"}, "date": {"type": "string", "description": "optional, YYYY-MM-DD (past replay)"},
      "time": {"type": "string", "description": "optional, HH:MM with date"}}, ["symbol"]),
    ("big_movers", "Nifty 200 stocks that moved X% or more in the last N minutes today (the recorder's 5-min snapshots), "
                   "with VWAP and the waiting buyers/sellers before and now.",
     {"minutes": {"type": "integer", "description": "5-60, default 15"},
      "min_move": {"type": "number", "description": "percent, default 1.5"}}, []),
    ("recorder", "One stock's or index's recorder snapshots (every 5 min): price, VWAP, volume, waiting buyers/sellers, "
                 "top-5 depth.",
     {"symbol": {"type": "string"}, "date": {"type": "string"}, "last": {"type": "integer", "description": "rows, max 80"}},
     ["symbol"]),
    ("candles", "5-minute candles of one NSE stock: today from Kite, past days from the VPS's saved candles (ml_data).",
     {"symbol": {"type": "string"}, "date": {"type": "string", "description": "YYYY-MM-DD, default today"}}, ["symbol"]),
    ("lab_reports", "The lab's saved reports: pre (9:09 pre-open), open (9:31), day (the evening review), week (Saturday "
                    "ranking), history (the 3-year test), or all.",
     {"kind": {"type": "string"}, "date": {"type": "string"}}, []),
    ("bot_today", "The trading bot's day from its own files: settings, the money AI's 9:06 list, the day's legs, the "
                  "money log lines and today's live_trader log (last 80 lines).",
     {"date": {"type": "string"}}, []),
    ("bot_log", "The last lines of one log in /root/sai/logs (e.g. live_trader, open_paper, money_paper, lab_rec, lab_sim, "
                "nse_fill, catchup). Lines with key/token words are dropped, codes and addresses hidden.",
     {"name": {"type": "string"}, "lines": {"type": "integer", "description": "5-300, default 60"}}, ["name"]),
    ("server_health", "The VPS now: load, memory, disk, running python jobs, when the main logs were last written, the "
                      "kill switch, whether Kite is logged in.", {}, []),
    ("ticks", "Second by second from the tick recorder (Kite's live stream, saved by tick_rec.py): one stock, index or "
              "future - price, high-low, quantity traded, last trade size, waiting buyers / sellers, best bid / ask with "
              "their quantities and the top-5 book - for a window of up to 30 minutes, today or a past recorded day.",
     {"symbol": {"type": "string", "description": "e.g. TVSMOTOR, NIFTY 50, NIFTY26DECFUT"},
      "from": {"type": "string", "description": "HH:MM or HH:MM:SS (IST)"},
      "to": {"type": "string", "description": "HH:MM or HH:MM:SS, at most 30 min after from (default 5 min)"},
      "step": {"type": "integer", "description": "seconds a line, 1-60 (default 1)"},
      "date": {"type": "string", "description": "YYYY-MM-DD, default today"}}, ["symbol", "from"]),
    ("data_link", "A private read-only download link (valid 1-6 hours, default 2) for the lab's data files - the saved "
                  "5-min candles (ml_data/*.csv) and the lab folder (recorder files, reports, simulator output) - so "
                  "Claude's cloud workspace can copy them and run simulations there. No other file can be downloaded.",
     {"hours": {"type": "integer", "description": "1-6, default 2"}}, []),
]
FN = {"market_now": t_market_now, "check_stock": t_check_stock, "big_movers": t_big_movers, "recorder": t_recorder,
      "candles": t_candles, "lab_reports": t_lab_reports, "bot_today": t_bot_today, "bot_log": t_bot_log,
      "server_health": t_server_health, "data_link": t_data_link, "ticks": t_ticks}
INSTRUCTIONS = ("Read-only view of the Sai trading bot's VPS (NSE intraday, practice mode). No tool can place, change or "
                "cancel orders. Prices come from the bot's own Kite login; keep Kite calls few (the bots share its limits). "
                "data_link gives a 1-6 hour read-only download link for the saved candles and the lab files; ticks "
                "shows one stock second by second from the tick recorder.")


def tool_list():
    return [{"name": n, "description": d, "inputSchema": {"type": "object", "properties": p, "required": r},
             "annotations": {"readOnlyHint": True, "destructiveHint": False, "openWorldHint": True}}
            for n, d, p, r in TOOLS]


def call_tool(name, args):
    fn = FN.get(name)
    if fn is None:
        return f"no tool {name}", True
    try:
        return fn(args if isinstance(args, dict) else {})
    except Exception as e:
        return clean(f"{name} failed: {type(e).__name__}: {e}")[:600], True


# ---------------------------------------------------------------- MCP over HTTP (Streamable HTTP, JSON replies)
def handle(m):
    if not isinstance(m, dict):
        return {"jsonrpc": "2.0", "id": None, "error": {"code": -32600, "message": "invalid request"}}
    mid, method, params = m.get("id"), m.get("method"), m.get("params") or {}
    if method is None:
        return None                                       # a response from the client: nothing to do
    if mid is None:
        return None                                       # notifications (initialized, cancelled, ...)
    if method == "initialize":
        pv = params.get("protocolVersion")
        res = {"protocolVersion": pv if pv in PROTOCOLS else PROTOCOLS[1], "capabilities": {"tools": {"listChanged": False}},
               "serverInfo": {"name": "sai-bot", "version": VERSION}, "instructions": INSTRUCTIONS}
    elif method == "ping":
        res = {}
    elif method == "tools/list":
        res = {"tools": tool_list()}
    elif method == "tools/call":
        text, err = call_tool(params.get("name"), params.get("arguments") or {})
        res = {"content": [{"type": "text", "text": text}], "isError": bool(err)}
    elif method in ("resources/list", "prompts/list"):
        res = {method.split("/")[0]: []}
    else:
        return {"jsonrpc": "2.0", "id": mid, "error": {"code": -32601, "message": f"no method {method}"}}
    return {"jsonrpc": "2.0", "id": mid, "result": res}


RATE = {"t": [], "lock": threading.Lock()}


class Handler(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server_version = "sai"
    sys_version = ""

    def log_message(self, *a):
        pass                                              # never log paths: they hold the secret

    def send(self, code, body=b"", ctype="application/json"):
        self.send_response(code)
        if body:
            self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        if body:
            self.wfile.write(body)

    def route(self):
        sec = secret()
        if not sec or not self.path.startswith(f"/{sec}/"):
            return None
        return self.path[len(sec) + 2:].split("?")[0].rstrip("/")

    def do_GET(self):
        if self.path.startswith("/dl/"):
            return self.dl()
        r = self.route()
        if r == "health":
            return self.send(200, b"ok", "text/plain")
        return self.send(405 if r == "mcp" else 404)

    def dl(self):
        """v2.1: GET /dl/<link>/index.txt or /dl/<link>/f/<path> - only ml_data/*.csv and data/lab/**; 404 otherwise"""
        parts = self.path.split("?")[0].split("/", 3)
        if len(parts) < 4:
            return self.send(404)
        tok, rest = parts[2], urllib.parse.unquote(parts[3])
        with DL["lock"]:
            exp = DL["tok"].get(tok, 0)
        if exp < time.time():
            return self.send(404)
        if rest == "index.txt":
            return self.send(200, "".join(f"{p}\t{n}\t{m}\n" for p, n, m in dl_files()).encode(), "text/plain")
        rp = rest[2:] if rest.startswith("f/") else ""
        if not rp or ".." in rp or not DL_PATH.match(rp) or not rp.endswith(DL_EXT):
            return self.send(404)
        full = os.path.realpath(f"{SAI}/{rp}")
        roots = tuple(os.path.realpath(f"{SAI}/{d}") + os.sep for d in ("ml_data", "data/lab"))
        if not full.startswith(roots) or not os.path.isfile(full):
            return self.send(404)
        if not DL["sem"].acquire(timeout=30):
            return self.send(503)
        try:
            size = os.path.getsize(full)
            a, b, code = 0, size - 1, 200
            m = re.fullmatch(r"bytes=(\d*)-(\d*)", (self.headers.get("Range") or "").strip())
            if m and (m.group(1) or m.group(2)):
                if m.group(1):
                    a, b = int(m.group(1)), min(int(m.group(2) or size - 1), size - 1)
                else:
                    a = max(size - int(m.group(2)), 0)
                if a > b:
                    self.send_response(416)
                    self.send_header("Content-Range", f"bytes */{size}")
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                    return
                code = 206
            self.send_response(code)
            self.send_header("Content-Type", "text/csv" if rp.endswith(".csv") else "application/octet-stream")
            self.send_header("Content-Length", str(b - a + 1))
            self.send_header("Accept-Ranges", "bytes")
            if code == 206:
                self.send_header("Content-Range", f"bytes {a}-{b}/{size}")
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            left = b - a + 1
            with open(full, "rb") as fh:
                fh.seek(a)
                while left > 0:
                    chunk = fh.read(min(262144, left))
                    if not chunk:
                        break
                    self.wfile.write(chunk)
                    left -= len(chunk)
            with DL["lock"]:
                DL["files"] += 1
                DL["bytes"] += b - a + 1 - left
        except (BrokenPipeError, ConnectionResetError):
            pass
        finally:
            DL["sem"].release()

    def do_DELETE(self):
        return self.send(405 if self.route() == "mcp" else 404)

    def do_POST(self):
        if self.route() != "mcp":
            return self.send(404)
        with RATE["lock"]:
            t = time.time()
            RATE["t"] = [x for x in RATE["t"] if t - x < 60] + [t]
            busy = len(RATE["t"]) > 60
        n = int(self.headers.get("Content-Length") or 0)
        if n > 1_000_000:
            return self.send(413)
        body = self.rfile.read(n)
        if busy:
            return self.send(429, json.dumps({"jsonrpc": "2.0", "id": None,
                                              "error": {"code": -32000, "message": "60 requests a minute at most"}}).encode())
        try:
            msg = json.loads(body)
        except ValueError:
            return self.send(400, json.dumps({"jsonrpc": "2.0", "id": None,
                                              "error": {"code": -32700, "message": "parse error"}}).encode())
        out = [r for r in (handle(x) for x in msg) if r is not None] if isinstance(msg, list) else handle(msg)
        if not out:
            return self.send(202)
        return self.send(200, json.dumps(out, default=str).encode())


class Server(socketserver.ThreadingMixIn, http.server.HTTPServer):
    daemon_threads = True
    allow_reuse_address = True


def serve(port=PORT):
    if not secret():
        sys.exit("no data/connector/secret - run: python3 sai_connector.py install")
    srv = Server(("127.0.0.1", port), Handler)
    print(f"sai_connector v{VERSION} on 127.0.0.1:{port}", flush=True)
    srv.serve_forever()


# ---------------------------------------------------------------- setup (install / url / status / duckdns)
def sh(cmd, timeout=600):
    p = subprocess.run(cmd, shell=isinstance(cmd, str), capture_output=True, text=True, timeout=timeout)
    return p.returncode, (p.stdout + p.stderr).strip()


def my_ips():
    out = set()
    rc, t = sh(["ip", "-o", "addr", "show", "scope", "global"])
    for w in t.split():
        if "/" in w and (w.count(".") == 3 or ":" in w):
            out.add(w.split("/")[0])
    return out


def public_ips(name):
    """v2.0.1: the name's addresses in public DNS (DNS over HTTPS) - /etc/hosts often maps a VPS's own name to
    127.0.1.1"""
    out = set()
    for base in ("https://dns.google/resolve", "https://cloudflare-dns.com/dns-query"):
        for t in ("A", "AAAA"):
            try:
                req = urllib.request.Request(f"{base}?name={name}&type={t}", headers={"accept": "application/dns-json"})
                d = json.loads(urllib.request.urlopen(req, timeout=8).read())
                out |= {a.get("data") for a in d.get("Answer", []) if a.get("type") in (1, 28)}
            except Exception:
                pass
        if out:
            break
    return out


def web_name():
    """the server's own Hostinger name if it points here, else the DuckDNS name set up before"""
    h = socket.gethostname().split(".")[0]
    cands = [f"{h}.hstgr.cloud"]
    try:
        cands.insert(0, open(f"{CDIR}/host").read().strip())
    except OSError:
        pass
    mine = my_ips()
    for c in [x for x in cands if x]:
        try:
            got = {a[4][0] for a in socket.getaddrinfo(c, 443)}
        except OSError:
            got = set()
        if got & mine or public_ips(c) & mine:
            return c
    return None


CADDY = """# Sai bot connector (sai_connector.py install): only /<secret>/... and /dl/<link>/... go to the connector
{host} {{
\thandle /{secret}/* {{
\t\treverse_proxy 127.0.0.1:{port}
\t}}
\thandle /dl/* {{
\t\tencode zstd gzip
\t\treverse_proxy 127.0.0.1:{port}
\t}}
\thandle {{
\t\trespond 404
\t}}
}}
"""
UNIT = """[Unit]
Description=Sai bot read-only connector for Claude
After=network-online.target

[Service]
WorkingDirectory={sai}
ExecStart={py} {sai}/sai_connector.py serve
Restart=always
RestartSec=5
Nice=15
CPUQuota=25%
MemoryMax=400M
IOSchedulingClass=idle
NoNewPrivileges=true
PrivateTmp=true
ProtectSystem=full
Environment=PYTHONUNBUFFERED=1

[Install]
WantedBy=multi-user.target
"""
CADDY_LIMITS = "[Service]\nNice=10\nCPUQuota=20%\nMemoryMax=150M\n"
ETC = os.environ.get("SC_ETC", "/etc")


def https_ok(host, sec, tries):
    base = os.environ.get("SC_TEST_BASE") or f"https://{host}"            # SC_TEST_BASE: rehearsals only
    for i in range(tries):
        try:
            ctx = ssl.create_default_context()
            body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "initialize",
                               "params": {"protocolVersion": "2025-06-18", "capabilities": {},
                                          "clientInfo": {"name": "install-check", "version": "1"}}}).encode()
            req = urllib.request.Request(f"{base}/{sec}/mcp", data=body, headers={
                "Content-Type": "application/json", "Accept": "application/json, text/event-stream"})
            r = json.loads(urllib.request.urlopen(req, timeout=10, context=ctx).read())
            if r.get("result", {}).get("serverInfo", {}).get("name") == "sai-bot":
                return True
        except Exception:
            pass
        time.sleep(3)
    return False


def install():
    os.makedirs(CDIR, exist_ok=True)
    if not secret():
        with open(f"{CDIR}/secret", "w") as fh:
            fh.write(secrets.token_urlsafe(24))
        os.chmod(f"{CDIR}/secret", 0o600)
        print("secret: made (data/connector/secret, only root can read it)")
    else:
        print("secret: kept")
    ok, why = selftest(quiet=True)
    print(f"self-test: {'OK' if ok else 'FAILED - ' + why}")
    if not ok:
        return print("STOP: the self-test failed - nothing else changed")
    host = web_name()
    if not host:
        return print("NEED A WEB NAME: this server's Hostinger name does not point here. Paste the DUCKDNS block, then this "
                     "block again.")
    print(f"web name: {host}")
    rc, t = sh(["ss", "-ltnp"])
    for port in (":80 ", ":443 "):
        used = [ln for ln in t.splitlines() if port in ln + " " and "LISTEN" in ln]
        if used and not all("caddy" in ln for ln in used):
            return print(f"STOP: PORT BUSY - port {port.strip(': ')} is used by another program; nothing else changed")
    if not shutil.which("caddy"):
        print("installing Caddy (the web server that does HTTPS)...")
        rc, t = sh("DEBIAN_FRONTEND=noninteractive apt-get -o DPkg::Lock::Timeout=300 update -qq && DEBIAN_FRONTEND=noninteractive "
                   "apt-get -o DPkg::Lock::Timeout=300 install -y -qq caddy", timeout=900)
        if rc or not shutil.which("caddy"):
            return print("STOP: Caddy did not install: " + clean(t)[-300:])
    cf = f"{ETC}/caddy/Caddyfile"
    try:
        old = open(cf).read()
    except OSError:
        old = ""
    if old.strip() and "Sai bot connector" not in old and ":80 {" not in old:
        return print("STOP: CADDY IN USE - /etc/caddy/Caddyfile serves another site; nothing else changed")
    os.makedirs(f"{ETC}/caddy", exist_ok=True)
    new = CADDY.format(host=host, secret=secret(), port=PORT)
    with open(cf + ".new", "w") as fh:
        fh.write(new)
    rc, t = sh(["caddy", "validate", "--config", cf + ".new", "--adapter", "caddyfile"])
    if rc:
        return print("STOP: the new Caddyfile is not valid: " + clean(t)[-300:])
    if old and not os.path.exists(cf + ".before_sai"):
        shutil.copy2(cf, cf + ".before_sai")
    os.replace(cf + ".new", cf)
    os.chmod(cf, 0o640)
    try:
        shutil.chown(cf, group="caddy")            # v2.0.2: Caddy runs as user caddy and must read this file
    except (LookupError, OSError):
        os.chmod(cf, 0o644)
    rc, t = sh(["ufw", "status"])
    if rc == 0 and "Status: active" in t:
        sh(["ufw", "allow", "80/tcp"])
        sh(["ufw", "allow", "443/tcp"])
        print("firewall (ufw): 80 and 443 opened")
    os.makedirs(f"{ETC}/systemd/system/caddy.service.d", exist_ok=True)
    with open(f"{ETC}/systemd/system/sai-connector.service", "w") as fh:
        fh.write(UNIT.format(sai=SAI, py=sys.executable))
    with open(f"{ETC}/systemd/system/caddy.service.d/sai-limits.conf", "w") as fh:
        fh.write(CADDY_LIMITS)
    sh(["systemctl", "daemon-reload"])
    sh(["systemctl", "enable", "--now", "sai-connector"])
    sh(["systemctl", "restart", "sai-connector"])
    sh(["systemctl", "enable", "caddy"])
    sh(["systemctl", "restart", "caddy"])
    time.sleep(2)
    rc, t = sh(["systemctl", "is-active", "caddy"])
    if not t.strip() == "active":
        rc, j = sh(["journalctl", "-u", "caddy", "-n", "20", "-o", "cat", "--no-pager"])
        e = [x for x in j.splitlines() if "rror" in x][-1:]
        return print("PROBLEM: Caddy did not start: " + clean(" ".join(e))[-250:] + " - send me these lines")
    loc = False
    for _ in range(10):
        try:
            loc = urllib.request.urlopen(f"http://127.0.0.1:{PORT}/{secret()}/health", timeout=5).read() == b"ok"
        except Exception:
            loc = False
        if loc:
            break
        time.sleep(1)
    print(f"connector service: {'running' if loc else 'NOT answering'}")
    if not loc:
        return print("PROBLEM: the connector service does not answer - send me: systemctl status sai-connector | tail -5")
    print("HTTPS: waiting for the certificate (up to 90 s)...")
    if https_ok(host, secret(), 30):
        print("ALL SET - next: python3 sai_connector.py url, then add that address in Claude as a custom connector "
              "named Sai bot (keep the address private)")
    else:
        print("PROBLEM: HTTPS does not answer yet (certificate or firewall). Everything else is in place; send me: "
              "python3 sai_connector.py status")


def selftest(quiet=False):
    """a copy on a spare port; initialize, tools/list, tools/call server_health"""
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    srv = Server(("127.0.0.1", port), Handler)
    th = threading.Thread(target=srv.serve_forever, daemon=True)
    th.start()
    sec = secret()
    try:
        def rpc(i, method, params=None):
            body = json.dumps({"jsonrpc": "2.0", "id": i, "method": method, "params": params or {}}).encode()
            req = urllib.request.Request(f"http://127.0.0.1:{port}/{sec}/mcp", data=body,
                                         headers={"Content-Type": "application/json"})
            return json.loads(urllib.request.urlopen(req, timeout=60).read())
        a = rpc(1, "initialize", {"protocolVersion": "2025-06-18", "capabilities": {}})
        b = rpc(2, "tools/list")
        c = rpc(3, "tools/call", {"name": "bot_log", "arguments": {"name": "no_such_log"}})
        bad = urllib.request.Request(f"http://127.0.0.1:{port}/wrong/mcp", data=b"{}")
        try:
            urllib.request.urlopen(bad, timeout=5)
            wrong = False
        except urllib.error.HTTPError as e:
            wrong = e.code == 404
        ok = (a["result"]["serverInfo"]["name"] == "sai-bot" and len(b["result"]["tools"]) == len(TOOLS)
              and c["result"]["isError"] and wrong)
        why = "" if ok else "unexpected replies"
    except Exception as e:
        ok, why = False, f"{type(e).__name__}"
    srv.shutdown()
    if not quiet:
        print(f"self-test: {'OK' if ok else 'FAILED ' + why} ({len(TOOLS)} tools)")
    return ok, why


def url():
    host = web_name()
    if not (host and secret()):
        return print("not set up yet - paste the install block first")
    print(f"https://{host}/{secret()}/mcp")
    print("^ private: add it in Claude as a custom connector named Sai bot; never paste it in a chat")


def status():
    rc1, a = sh(["systemctl", "is-active", "sai-connector"])
    rc2, b = sh(["systemctl", "is-active", "caddy"])
    print(f"connector service: {a or '-'} | Caddy: {b or '-'} | version {VERSION}")
    host = web_name()
    print(f"web name: {host or 'none - this server name does not point here (DuckDNS block)'}")
    try:
        ok = urllib.request.urlopen(f"http://127.0.0.1:{PORT}/{secret()}/health", timeout=5).read() == b"ok"
    except Exception:
        ok = False
    print(f"connector answers here: {'yes' if ok else 'no'}")
    if host:
        try:
            ctx = ssl.create_default_context()
            with socket.create_connection((host, 443), timeout=8) as so, ctx.wrap_socket(so, server_hostname=host) as ss:
                exp = ss.getpeercert().get("notAfter")
            print(f"HTTPS certificate: OK, valid until {exp}")
        except Exception as e:
            print(f"HTTPS certificate: not working ({type(e).__name__})")
        print(f"HTTPS + MCP from outside: {'OK' if https_ok(host, secret(), 1) else 'no answer'}")


def duckdns(name):
    import getpass
    name = name.lower().removesuffix(".duckdns.org")
    if not re.fullmatch(r"[a-z0-9-]{1,63}", name):
        return print("give the DuckDNS name, like saibot (for saibot.duckdns.org)")
    tok = getpass.getpass("DuckDNS token (typed here only, not shown, not kept): ").strip()
    try:
        r = urllib.request.urlopen(f"https://www.duckdns.org/update?domains={name}&token={tok}&ip=", timeout=20).read()
    except Exception as e:
        return print(f"DuckDNS did not answer ({type(e).__name__})")
    if r.strip() != b"OK":
        return print("DuckDNS said KO - check the name and the token on duckdns.org")
    os.makedirs(CDIR, exist_ok=True)
    with open(f"{CDIR}/host", "w") as fh:
        fh.write(f"{name}.duckdns.org")
    print(f"DUCKDNS OK - the web name is {name}.duckdns.org (it can take a minute to work). Now paste the install block.")


def new_secret():
    with open(f"{CDIR}/secret", "w") as fh:
        fh.write(secrets.token_urlsafe(24))
    os.chmod(f"{CDIR}/secret", 0o600)
    host = web_name()
    if host and os.path.exists(f"{ETC}/caddy/Caddyfile"):
        with open(f"{ETC}/caddy/Caddyfile", "w") as fh:
            fh.write(CADDY.format(host=host, secret=secret(), port=PORT))
        sh(["systemctl", "reload", "caddy"])
    sh(["systemctl", "restart", "sai-connector"])
    print("new secret made: the old address stopped working. Run: python3 sai_connector.py url and update it in Claude.")


def main(argv):
    cmd = argv[1] if len(argv) > 1 else "status"
    if cmd == "serve":
        serve()
    elif cmd == "install":
        install()
    elif cmd == "url":
        url()
    elif cmd == "selftest":
        selftest()
    elif cmd == "duckdns" and len(argv) > 2:
        duckdns(argv[2])
    elif cmd == "new-secret":
        new_secret()
    else:
        status()


if __name__ == "__main__":
    main(sys.argv)
