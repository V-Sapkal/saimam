#!/usr/bin/env python3
"""tick_rec.py v1.2.1 (2026-12-16) - the second-by-second recorder (Kite's live data stream, read-only).
Records every update Kite streams (about one a second for a busy stock) in FULL mode - price, last trade size, average
price, volume, waiting buyers / sellers, the 5-level book - for the Nifty 200, NIFTY 50 / NIFTY BANK / INDIA VIX, the
NIFTY and BANKNIFTY futures and (from 9:09) the money AI's 9:06 list, 9:00-15:31 IST on trading days.
v1.1: + 15 sector / size indices (IT, Auto, Pharma, FMCG, Metal, Realty, Energy, Fin Service, Media, PSU Bank, Pvt Bank,
Infra, Midcap 100, Smallcap 100, Next 50) and the nearest-month future (with open interest) of every Nifty 200 stock in F&O.
v1.2: + the WIDER LIST - every NSE stock at Rs20+ trading 100,000+ shares a day (about 1,300; data/lab/ticks/universe.json,
remade after each day's close): in full mode from 8:59 to 9:30 (pre-open book, the 9:08 auction, the first 15 minutes),
then quote mode (price, volume, waiting buyers / sellers, no book: 44-byte updates); a wider-list stock that moved or
gapped 3%+ by 9:30, or moves 3% from its 9:30 price later, goes back to full mode for the rest of the day (at most 200).
The money AI's names stay in full mode all day.
v1.2.1: a list run that finds no volume yet (before the open Kite shows 0 for the new day) keeps the old list;
the stock futures go to quote mode at 9:30 too (they were most of a day's 644 MB on 16 Dec).
Kite's frames are saved exactly as sent, each with its receive time, so nothing is lost:
  data/lab/ticks/<date>/ticks_<HH>.bin.gz   (one gzip file an hour; records: int64 ms, uint32 length, frame)
  data/lab/ticks/<date>/meta.json           (token -> symbol, the wider list, connects / reconnects / mode changes)
No orders: it only opens Kite's market-data stream (no order, GTT or position call is anywhere in this file). Kite REST:
profile + one ltp call at ~8:59, one ltp call at 9:09:10 (only names it has no token for), and after 15:31 one
instrument list + about 5 quote calls for tomorrow's wider list (all clear of the bots' Kite seconds). Low priority: run
by cron with nice 10 and CPU / memory caps; if free disk falls under 8 GB the oldest tick days are deleted (never
today's), and under 5 GB it stops recording, so the bot always has room.
  python3 tick_rec.py run                          cron every 10 min 8:30-15:29 IST on weekdays (flock: one copy)
  python3 tick_rec.py status [date]                today's files, frames, instruments seen
  python3 tick_rec.py show SYM [HH:MM[:SS] [HH:MM[:SS]]] [--step N] [--date D]   second-by-second view of one stock
  python3 tick_rec.py universe                     remake the wider list now (Kite login needed; not in market hours)
  python3 tick_rec.py selftest                     write + read back synthetic frames (no network)"""
import collections
import glob
import gzip
import json
import os
import re
import shutil
import struct
import sys
import threading
import time
import zlib
from datetime import datetime, timedelta, timezone

VERSION = "1.2.1"
SAI = os.environ.get("SAI", "/root/sai")
LAB = f"{SAI}/data/lab"
TDIR = f"{LAB}/ticks"
UNIV_MIN_VOL, UNIV_MIN_PX, UNIV_MAX = 100000, 20.0, 2000           # the wider list: shares a day (average), price
MAX_SUBS = 2900                                                     # Kite allows 3,000 instruments on one stream
MOVE_PCT, MOVERS_MAX = 3.0, 200                                     # wider-list stocks put back in full mode
JUNK = ("ETF", "BEES", "NIFTY", "SENSEX", "LIQUID", "GILT", "GSEC", "MSCI")
IST = timezone(timedelta(hours=5, minutes=30))
TEST = os.environ.get("TR_TEST") == "1"
INDICES = ("NSE:NIFTY 50", "NSE:NIFTY BANK", "NSE:INDIA VIX")
SECTORS = tuple(f"NSE:{x}" for x in ("NIFTY IT", "NIFTY AUTO", "NIFTY PHARMA", "NIFTY FMCG", "NIFTY METAL", "NIFTY REALTY",
                                     "NIFTY ENERGY", "NIFTY FIN SERVICE", "NIFTY MEDIA", "NIFTY PSU BANK", "NIFTY PVT BANK",
                                     "NIFTY INFRA", "NIFTY MIDCAP 100", "NIFTY SMLCAP 100", "NIFTY NEXT 50"))
KEEP_GB, STOP_GB = 8.0, 5.0
_OFF = [0.0]
if os.environ.get("TR_NOW"):                                       # tests: a fake start time, then real seconds
    _OFF[0] = datetime.strptime(os.environ["TR_NOW"], "%Y-%m-%d %H:%M:%S").replace(tzinfo=IST).timestamp() - time.time()


def now():
    return datetime.fromtimestamp(time.time() + _OFF[0], IST)


def at(t, h, m, s=0):
    return t.replace(hour=h, minute=m, second=s, microsecond=0)


def log(msg):
    print(f"{now():%H:%M:%S} {msg}", flush=True)


SECRET = re.compile(r"(api_key|access_token|token)=[^&\s'\"]+|[A-Za-z0-9]{24,}")


def safe(x):
    return SECRET.sub(lambda m: (m.group(1) + "=<hidden>") if m.group(1) else "<hidden>", str(x))[:300]


def free_gb():
    if os.environ.get("TR_FREE_GB"):
        return float(open(os.environ["TR_FREE_GB"]).read()) if os.path.exists(os.environ["TR_FREE_GB"]) else 99.0
    return shutil.disk_usage(SAI).free / 2 ** 30


# ------------------------------------------------------------------ reading the frames (stdlib only)
def records(path):
    """(ms, frame) from one hour file, read in 4 MB pieces (little memory). A file still being written (its last gzip
    part not finished) is read up to its last flush; a restart's new gzip part is read too."""
    try:
        fh = open(path, "rb")
    except OSError:
        return
    with fh:
        d = zlib.decompressobj(16 + zlib.MAX_WBITS)
        buf = b""
        done = False
        while not done:
            data = fh.read(1 << 22)
            if not data:
                done = True
            while data:
                try:
                    buf += d.decompress(data)
                except zlib.error:
                    done = True
                    break
                if d.eof:
                    data = d.unused_data
                    d = zlib.decompressobj(16 + zlib.MAX_WBITS)
                else:
                    data = b""
            i, n = 0, len(buf)
            while i + 12 <= n:
                ms, ln = struct.unpack_from("<qI", buf, i)
                if i + 12 + ln > n:
                    break
                yield ms, buf[i + 12:i + 12 + ln]
                i += 12 + ln
            buf = buf[i:]


def packets(frame):
    """Kite's binary frame -> raw packets"""
    if len(frame) < 4:
        return []
    cnt = struct.unpack_from(">H", frame, 0)[0]
    out, j = [], 2
    for _ in range(cnt):
        if j + 2 > len(frame):
            break
        ln = struct.unpack_from(">H", frame, j)[0]
        out.append(frame[j + 2:j + 2 + ln])
        j += 2 + ln
    return out


def parse(p):
    """one packet -> dict (prices in rupees); FULL equity packets carry the 5-level book"""
    if len(p) < 8:
        return None
    tok = struct.unpack_from(">I", p, 0)[0]
    div = 100.0
    d = {"tok": tok, "ltp": struct.unpack_from(">I", p, 4)[0] / div}
    if len(p) in (44, 184):
        u = struct.unpack_from(">10I", p, 4)
        d.update(ltp=u[0] / div, ltq=u[1], atp=u[2] / div, vol=u[3], tbq=u[4], tsq=u[5], o=u[6] / div, h=u[7] / div,
                 l=u[8] / div, c=u[9] / div)
    if len(p) == 184:
        d["ltt"], d["oi"] = struct.unpack_from(">II", p, 44)
        d["ext"] = struct.unpack_from(">I", p, 60)[0]
        book = []
        for k in range(10):
            q, pr, o = struct.unpack_from(">IIH", p, 64 + 12 * k)
            book.append((pr / div, q, o))
        d["bids"], d["asks"] = book[:5], book[5:]
    elif len(p) in (28, 32):
        u = struct.unpack_from(">5I", p, 4)
        d.update(ltp=u[0] / div, h=u[1] / div, l=u[2] / div, o=u[3] / div, c=u[4] / div)
        if len(p) == 32:
            d["ext"] = struct.unpack_from(">I", p, 28)[0]
    return d


def day_files(ds):
    return sorted(glob.glob(f"{TDIR}/{ds}/ticks_*.bin.gz"))


def meta(ds):
    try:
        return json.load(open(f"{TDIR}/{ds}/meta.json"))
    except Exception:
        return {}


# ------------------------------------------------------------------ recording
class Writer:
    def __init__(self, ds):
        self.ds, self.hour, self.fh, self.path = ds, None, None, None
        os.makedirs(f"{TDIR}/{ds}", exist_ok=True)
        self.frames = self.bytes = self.packets = 0
        self.seen = set()
        self.last_flush = time.time()
        self.last, self.first, self.pclose = {}, {}, {}             # v1.2: token -> price in paise (last, first from
        self.open_ms = datetime.strptime(ds, "%Y-%m-%d").replace(hour=9, minute=15, tzinfo=IST).timestamp() * 1000
        # 9:15 on, yesterday's close from full / quote updates) - for the wider list's 3% rule

    def _open(self, hh):
        if self.fh:
            self.fh.close()
        self.hour = hh
        self.path = f"{TDIR}/{self.ds}/ticks_{hh}.bin.gz"
        self.fh = gzip.open(self.path, "ab", compresslevel=5)

    def add(self, ms, frame):
        hh = datetime.fromtimestamp(ms / 1000, IST).strftime("%H")
        if hh != self.hour:
            self._open(hh)
        self.fh.write(struct.pack("<qI", ms, len(frame)) + frame)
        self.frames += 1
        self.bytes += len(frame)
        cnt = struct.unpack_from(">H", frame, 0)[0] if len(frame) >= 2 else 0
        self.packets += cnt
        j, n, after = 2, len(frame), ms >= self.open_ms
        for _ in range(cnt):
            if j + 6 > n:
                break
            ln = struct.unpack_from(">H", frame, j)[0]
            tok = struct.unpack_from(">I", frame, j + 2)[0]
            self.seen.add(tok)
            if ln >= 8 and j + 10 <= n:
                px = struct.unpack_from(">I", frame, j + 6)[0]
                if px > 0:
                    self.last[tok] = px
                    if after and tok not in self.first:
                        self.first[tok] = px
                if ln in (44, 184) and tok not in self.pclose and j + 46 <= n:
                    c = struct.unpack_from(">I", frame, j + 42)[0]
                    if c > 0:
                        self.pclose[tok] = c
            j += 2 + ln

    def flush(self):
        if self.fh:
            self.fh.flush(zlib.Z_SYNC_FLUSH)
        self.last_flush = time.time()

    def close(self):
        if self.fh:
            self.fh.close()
            self.fh = None


def disk_guard(ds):
    """free disk >= 8 GB: delete the oldest tick days (never today's); < 5 GB after that: stop recording"""
    f = free_gb()
    if f >= KEEP_GB:
        return True
    for d in sorted(x for x in os.listdir(TDIR) if re.fullmatch(r"\d{4}-\d\d-\d\d", x) and x < ds):
        shutil.rmtree(f"{TDIR}/{d}", ignore_errors=True)
        log(f"disk: {f:.1f} GB free - deleted the tick day {d}")
        f = free_gb()
        if f >= KEEP_GB:
            return True
    if f < STOP_GB:
        log(f"DISK LOW ({f:.1f} GB free) - stopped recording so the bot keeps room")
        return False
    return True


def kite_login(until):
    """the bot's own Kite login (kite_auth), checked with profile(); waits for the morning login until `until`"""
    while now() < until:
        try:
            import io
            import contextlib
            with contextlib.redirect_stdout(io.StringIO()):
                import kite_auth
                K = kite_auth.get_kite()
            if K is not None:
                K.profile()
                return K
        except Exception as e:
            log(f"Kite not ready ({type(e).__name__}) - waiting")
        time.sleep(1 if TEST else 60)
    return None


def busy(t):
    """the seconds other bots use Kite (open_paper 9:05:30-9:07 and 9:11-9:12, the recorder's snapshots, fo_paper)"""
    m = t.hour * 60 + t.minute
    sec = m * 60 + t.second
    if 9 * 3600 + 5 * 60 + 30 <= sec < 9 * 3600 + 7 * 60 or 9 * 3600 + 11 * 60 <= sec < 9 * 3600 + 12 * 60:
        return True
    if t.minute % 5 == 1 and t.second < 20:
        return True
    if t.minute % 5 in (3, 8) and 25 <= t.second < 40:
        return True
    return sec in range(9 * 3600 + 7 * 60 + 25, 9 * 3600 + 7 * 60 + 40) or \
        sec in range(9 * 3600 + 8 * 60 + 25, 9 * 3600 + 8 * 60 + 40) or sec in range(9 * 3600 + 30 * 60 + 15, 9 * 3600 + 30 * 60 + 30)


def tokens_for(K, keys):
    out = {}
    for k0 in range(0, len(keys), 500):
        for _ in range(120):
            if not busy(now()):
                break
            time.sleep(0.5)
        try:
            r = K.ltp(keys[k0:k0 + 500]) or {}
        except Exception as e:
            log(f"ltp failed ({type(e).__name__}: {safe(e)})")
            r = {}
        for k, v in r.items():
            if isinstance(v, dict) and v.get("instrument_token"):
                out[int(v["instrument_token"])] = k
        time.sleep(1.1)
    return out


def months(t):
    out = []
    for m in (0, 1):
        y, mo = t.year + (t.month - 1 + m) // 12, (t.month - 1 + m) % 12 + 1
        out.append(f"{y % 100:02d}{datetime(y, mo, 1).strftime('%b').upper()}")
    return out


def fut_keys(t):
    out = []
    for mm in months(t):
        out += [f"NFO:NIFTY{mm}FUT", f"NFO:BANKNIFTY{mm}FUT"]
    return out


def stock_fut_keys(t, syms):
    """this month's and next month's future of each stock (only F&O stocks have them: the rest are not found)"""
    return [f"NFO:{s}{mm}FUT" for s in syms for mm in months(t)]


def nearest_futs(toks, t):
    """keep one stock future per stock: this month's if Kite knows it, else next month's (index futures: both)"""
    cur, nxt = months(t)
    keep = {}
    for tok, k in toks.items():
        if not k.startswith("NFO:") or k.startswith(("NFO:NIFTY" + cur, "NFO:NIFTY" + nxt, "NFO:BANKNIFTY" + cur,
                                                      "NFO:BANKNIFTY" + nxt)):
            keep[tok] = k
    best = {}
    for tok, k in toks.items():
        if tok in keep:
            continue
        for rank, mm in enumerate((cur, nxt)):
            if k.endswith(mm + "FUT"):
                und = k[4:-len(mm + "FUT")]
                if und not in best or rank < best[und][0]:
                    best[und] = (rank, tok, k)
    for rank, tok, k in best.values():
        keep[tok] = k
    return keep


def n200():
    try:
        import csv
        out = []
        for r in csv.DictReader(open(f"{LAB}/nifty200.csv")):
            r = {k.strip().lower(): (v or "").strip() for k, v in r.items() if k}
            if r.get("symbol") and r.get("series", "EQ") == "EQ":
                out.append(r["symbol"])
        return out
    except Exception:
        return []


def money_list(ds):
    try:
        return [str(x.get("sym")) for x in (json.load(open(f"{SAI}/data/money/picks_{ds}.json")).get("list") or [])
                if x.get("sym")]
    except Exception:
        return []


# ------------------------------------------------------------------ v1.2: the wider list
def univ_path():
    return f"{TDIR}/universe.json"


def eq_symbol(s):
    """an ordinary NSE share: not another series (XYZ-BE, XYZ-SM, ...), not an ETF / fund / bond"""
    return bool(s) and not re.search(r"-[A-Z0-9]{1,2}$", s) and not any(x in s for x in JUNK)


def universe(K=None):
    """tomorrow's wider list from Kite: every NSE EQ stock, today's volume and price from quote (about 5 calls of 500),
    an average of the days this ran (30% weight on the newest), kept: Rs20+ and 100,000+ shares a day, at most 2,000
    by rupees traded. Run after the close (the recorder does it at 15:31) - in market hours the volume is not a day's."""
    t = now()
    ds = t.strftime("%Y-%m-%d")
    if K is None:
        K = kite_login(t + timedelta(seconds=90))
    if K is None:
        log("universe: no Kite login - the old list stays")
        return False
    try:
        inst = K.instruments("NSE") or []
    except Exception as e:
        log(f"universe: instrument list failed ({type(e).__name__}: {safe(e)}) - the old list stays")
        return False
    tokmap = {}
    for r in inst:
        s = str(r.get("tradingsymbol") or "")
        if r.get("segment") == "NSE" and r.get("instrument_type") == "EQ" and eq_symbol(s) and r.get("instrument_token"):
            tokmap[s] = int(r["instrument_token"])
    keys = [f"NSE:{s}" for s in sorted(tokmap)]
    Q, last = {}, 0.0
    for k0 in range(0, len(keys), 500):
        for _ in range(240):
            if not busy(now()):
                break
            time.sleep(0.5)
        w = 1.1 - (time.time() - last)
        if w > 0:
            time.sleep(w)
        last = time.time()
        for a in range(3):
            try:
                Q.update(K.quote(keys[k0:k0 + 500]) or {})
                break
            except Exception as e:
                log(f"universe: quote failed ({type(e).__name__}: {safe(e)})")
                time.sleep(2)
    if len(Q) < 0.5 * len(keys) or not Q:
        log(f"universe: only {len(Q)} of {len(keys)} quotes - the old list stays")
        return False
    vols = [float((q or {}).get("volume") or 0) for q in Q.values()]
    if sum(v > 0 for v in vols) < 0.2 * len(vols):              # before the open Kite shows 0 volume for the new day
        log(f"universe: Kite shows no volume yet for {sum(v <= 0 for v in vols):,} of {len(vols):,} shares (before the "
            "market opens the day's volume is 0) - the old list stays; the recorder remakes it after the close")
        return False
    try:
        old = json.load(open(univ_path()))
    except Exception:
        old = {}
    base = old.get("base") if old.get("day") == ds else old.get("ew")      # a second run the same day: no double count
    base = base if isinstance(base, dict) else {}
    ew = {}
    for k, q in Q.items():
        s = k.split(":", 1)[1]
        try:
            v, px = float(q.get("volume") or 0), float(q.get("last_price") or 0)
        except Exception:
            continue
        if px <= 0 or s not in tokmap:
            continue
        o = base.get(s)
        ev = v if not o else 0.7 * float(o[0]) + 0.3 * v
        ew[s] = [round(ev), round(px, 2)]
    pick = sorted((s for s, (ev, px) in ew.items() if px >= UNIV_MIN_PX and ev >= UNIV_MIN_VOL),
                  key=lambda s: -ew[s][0] * ew[s][1])[:UNIV_MAX]
    U = {"version": VERSION, "made": f"{now():%Y-%m-%d %H:%M:%S}", "day": ds, "n": len(pick),
         "pick": {s: tokmap[s] for s in pick}, "ew": ew, "base": base}
    os.makedirs(TDIR, exist_ok=True)
    tmp = univ_path() + ".tmp"
    json.dump(U, open(tmp, "w"))
    os.replace(tmp, univ_path())
    log(f"universe: {len(pick):,} stocks for the wider list (of {len(ew):,} NSE shares priced; Rs{UNIV_MIN_PX:.0f}+, "
        f"{UNIV_MIN_VOL:,}+ shares a day)")
    return True


def load_universe(ds):
    """{token: 'NSE:SYM'} of the wider list, if it was made in the last 10 days"""
    try:
        U = json.load(open(univ_path()))
        made = datetime.strptime(U["made"][:10], "%Y-%m-%d")
        if (datetime.strptime(ds, "%Y-%m-%d") - made).days > 10:
            log(f"wider list is from {U['made'][:10]} (older than 10 days) - not used")
            return {}
        return {int(t): f"NSE:{s}" for s, t in (U.get("pick") or {}).items()}
    except FileNotFoundError:
        return {}
    except Exception as e:
        log(f"wider list unreadable ({type(e).__name__}) - not used")
        return {}


def run():
    t = now()
    ds = t.strftime("%Y-%m-%d")
    if t.weekday() >= 5 and not TEST:
        return
    end = at(t, 15, 31)
    if os.environ.get("TR_SECONDS"):                               # tests: stop after N seconds
        end = min(end, t + timedelta(seconds=float(os.environ["TR_SECONDS"])))
    if t >= end:
        return
    os.makedirs(TDIR, exist_ok=True)
    if not disk_guard(ds):
        return
    start = at(t, 8, 59)
    if t < start and not TEST:
        log(f"tick recorder v{VERSION}: waiting for 8:59 (read-only, no orders)")
        while now() < start:
            time.sleep(min(30, (start - now()).total_seconds() + 0.1))
    log(f"tick recorder v{VERSION} {ds}: Kite login...")
    K = kite_login(at(t, 15, 20) if not TEST else end)
    if K is None:
        log("no Kite login today - nothing recorded")
        return
    stocks = n200()
    keys = [f"NSE:{s}" for s in stocks] + list(INDICES) + list(SECTORS) + fut_keys(now()) + stock_fut_keys(now(), stocks)
    toks = nearest_futs(tokens_for(K, keys), now())
    if not toks:
        log("no instrument tokens (Kite ltp gave nothing) - stopping")
        return
    wide = {k: v for k, v in load_universe(ds).items() if k not in toks}
    room = max(0, MAX_SUBS - len(toks) - 60)                        # 60: room for the money AI's names
    if len(wide) > room:
        wide = dict(list(wide.items())[:room])                      # the list is kept busiest first
    M = {"version": VERSION, "tokens": {str(k): v for k, v in toks.items()}, "events": []}
    for k, v in wide.items():
        M["tokens"][str(k)] = v
    old = meta(ds)
    for k, v in (old.get("tokens") or {}).items():
        M["tokens"].setdefault(k, v)
    M["events"] = (old.get("events") or [])[-200:]
    wide_set = set(wide)
    fut_set = {k for k, v in toks.items() if str(v).startswith("NFO:") and not str(v).startswith(("NFO:NIFTY", "NFO:BANKNIFTY"))}
    money_toks = set(int(x) for x in (old.get("money") or []))
    movers = set(int(x) for x in (old.get("movers") or [])) & wide_set
    M["wide"], M["money"], M["movers"] = sorted(wide_set), sorted(money_toks), sorted(movers)
    mlock = threading.Lock()

    def save_meta():
        with mlock:
            tmp = f"{TDIR}/{ds}/meta.json.tmp"
            os.makedirs(f"{TDIR}/{ds}", exist_ok=True)
            json.dump(M, open(tmp, "w"))
            os.replace(tmp, f"{TDIR}/{ds}/meta.json")

    def event(e):
        with mlock:
            M["events"].append(f"{now():%H:%M:%S} {e}")
        log(e)
        save_meta()

    save_meta()
    from kiteconnect import KiteTicker
    Q = collections.deque()
    st = {"connects": 0, "closes": 0, "gave_up": False, "msgs": 0}
    subs = set(int(x) for x in M["tokens"])
    kt = KiteTicker(K.api_key, K.access_token, reconnect=True, reconnect_max_tries=300, reconnect_max_delay=30)
    switched = now() >= at(now(), 9, 30)                            # started after 9:30: the wider list starts in quote mode
    slow = ((wide_set - money_toks - movers) | fut_set) if switched else set()   # stock futures: quote mode after 9:30
    mode_now = {k: ("quote" if k in slow else "full") for k in subs}  # what Kite was asked for (both threads: mlk)
    ltp_set, ref = set(slow), {}
    mlk = threading.Lock()

    def chunks(a, n=500):
        a = sorted(a)
        return [a[i:i + n] for i in range(0, len(a), n)]

    def on_connect(ws, response):
        st["connects"] += 1
        with mlk:
            allk = list(mode_now)
            full = [k for k, m in mode_now.items() if m == "full"]
            ltp = [k for k, m in mode_now.items() if m == "quote"]
        for c in chunks(allk):
            ws.subscribe(c)
        for c in chunks(full):
            ws.set_mode(ws.MODE_FULL, c)
        for c in chunks(ltp):
            ws.set_mode(ws.MODE_QUOTE, c)
        event(f"stream connected ({st['connects']}), {len(full)} instruments in full mode" +
              (f", {len(ltp)} in quote mode" if ltp else ""))

    def send(fn):
        """Kite's stream thread does the sending when it runs (Twisted); else (tests) here"""
        try:
            from twisted.internet import reactor
            running = reactor.running
        except Exception:
            running = False
        if running:
            reactor.callFromThread(fn)
        else:
            fn()

    def change(new=(), full=(), ltp=()):
        new, full, ltp = list(new), list(full), list(ltp)

        def _do():
            with mlk:
                for k in new + full:
                    mode_now[k] = "full"
                for k in ltp:
                    mode_now[k] = "quote"
            try:
                for c in chunks(new):
                    kt.subscribe(c)
                for c in chunks(new + full):
                    kt.set_mode(kt.MODE_FULL, c)
                for c in chunks(ltp):
                    kt.set_mode(kt.MODE_QUOTE, c)
            except Exception as e:                                  # the next connect sends mode_now again
                log(f"mode change not sent ({type(e).__name__}) - it is sent again on the next connect")
        send(_do)

    def short(k):
        return str(M["tokens"].get(str(k), k)).split(":", 1)[-1]

    def on_message(ws, payload, is_binary):
        if is_binary and len(payload) > 2:
            Q.append((int((time.time() + _OFF[0]) * 1000), payload))

    def on_close(ws, code, reason):
        st["closes"] += 1
        event(f"stream closed ({code}: {safe(reason)})")

    def on_error(ws, code, reason):
        event(f"stream error ({code}: {safe(reason)})")

    def on_noreconnect(ws):
        st["gave_up"] = True
        event("Kite stopped reconnecting - exiting (cron starts a new copy within 10 min)")

    kt.on_connect, kt.on_message, kt.on_close, kt.on_error = on_connect, on_message, on_close, on_error
    kt.on_noreconnect = on_noreconnect
    kt.on_ticks = None                                             # raw frames only: no parsing work here
    kt.connect(threaded=True)
    W = Writer(ds)
    last_status, last_mv, money_done, ok = time.time(), 0.0, False, True
    try:
        while now() < end and not st["gave_up"]:
            time.sleep(1.0)
            while Q:
                W.add(*Q.popleft())
            if time.time() - W.last_flush >= 5:
                W.flush()
            t = now()
            if not money_done and t >= at(t, 9, 9, 10):
                money_done = True
                ml = [s for s in money_list(ds)]
                known = {v.split(":", 1)[1]: int(k) for k, v in M["tokens"].items() if str(v).startswith("NSE:")}
                have = {known[s] for s in ml if s in known}
                miss = [s for s in ml if s not in known]
                new = tokens_for(K, [f"NSE:{s}" for s in miss]) if miss else {}
                add = [k for k in new if k not in subs]
                with mlock:                                         # the stream thread may be saving the meta
                    for k, v in new.items():
                        M["tokens"][str(k)] = v
                money_toks.update(have)
                money_toks.update(new)
                up = sorted(k for k in have if k in ltp_set)            # a restart after 9:30: back to full
                ltp_set.difference_update(up)
                if add:
                    subs.update(add)
                if add or up:
                    change(new=add, full=up)
                with mlock:
                    M["money"] = sorted(money_toks)
                if ml:
                    event(f"money AI list: {len(ml)} names, {len(add)} added to the stream" +
                          (f" ({len(have)} were on it already)" if have else ""))
            if (wide_set or fut_set) and not switched and t >= at(t, 9, 30):
                switched = True
                keep = []
                for k in wide_set - money_toks:
                    f0, l0, c0 = W.first.get(k), W.last.get(k), W.pclose.get(k)
                    mv = max(abs(l0 / f0 - 1) * 100 if (f0 and l0) else 0.0, abs(f0 / c0 - 1) * 100 if (f0 and c0) else 0.0)
                    if mv >= MOVE_PCT:
                        keep.append((mv, k))
                keep = [k for mv, k in sorted(keep, reverse=True)[:MOVERS_MAX]]
                movers.update(keep)
                to_ltp = sorted(wide_set - money_toks - movers)
                for k in to_ltp:
                    ref[k] = W.last.get(k)
                ltp_set.update(to_ltp)
                ltp_set.update(fut_set)
                change(ltp=to_ltp + sorted(fut_set))
                with mlock:
                    M["movers"] = sorted(movers)
                event(f"9:30 wider list: {len(to_ltp)} to quote mode, {len(keep)} kept in full mode (moved or gapped "
                      f"{MOVE_PCT:.0f}%+" + (": " + ", ".join(short(k) for k in keep[:8]) + (" ..." if len(keep) > 8 else "")
                                             if keep else "") + f"); {len(fut_set)} stock futures to quote mode")
            if switched and ltp_set and time.time() - last_mv >= 5:
                last_mv = time.time()
                ups = []
                for k in sorted(ltp_set - fut_set):                     # stock futures stay in quote mode
                    l0, r0 = W.last.get(k), ref.get(k)
                    if not l0:
                        continue
                    if not r0:
                        ref[k] = l0
                    elif abs(l0 / r0 - 1) * 100 >= MOVE_PCT and len(movers) + len(ups) < MOVERS_MAX:
                        ups.append(k)
                if ups:
                    ltp_set.difference_update(ups)
                    movers.update(ups)
                    change(full=ups)
                    with mlock:
                        M["movers"] = sorted(movers)
                    event("to full mode (moved 3%+ from its 9:30 price): " + ", ".join(
                        f"{short(k)} {W.last[k] / ref[k] * 100 - 100:+.1f}%" for k in ups[:8]) +
                        (f" and {len(ups) - 8} more" if len(ups) > 8 else ""))
            if time.time() - last_status >= 300:
                last_status = time.time()
                ok = disk_guard(ds)
                log(f"status: {W.frames:,} frames, {W.packets:,} updates, {len(W.seen)} of {len(subs)} instruments seen, "
                    f"{st['connects']} connects, {st['closes']} closes, {W.bytes / 2**20:,.0f} MB raw, free disk {free_gb():.1f} GB"
                    + (f", wider list {len(wide_set)} ({len(ltp_set)} in quote mode, {len(movers)} movers in full)" if wide_set else ""))
                if not ok:
                    break
    finally:
        while Q:
            W.add(*Q.popleft())
        W.close()
        try:
            kt.close()
        except Exception:
            pass
        try:
            kt.stop()
        except Exception:
            pass
        event(f"stopped: {W.frames:,} frames, {W.packets:,} updates, {len(W.seen)} instruments seen")
    t = now()
    if ok and not st["gave_up"] and at(t, 15, 30, 30) <= t < at(t, 17, 0):
        try:
            universe(K)                                             # tomorrow's wider list (after the close)
        except Exception as e:
            log(f"universe: failed ({type(e).__name__}: {safe(e)}) - the old list stays")
    os._exit(0)                                                     # Twisted's thread would keep the process alive


# ------------------------------------------------------------------ looking at the recordings
def status(ds=None):
    ds = ds or now().strftime("%Y-%m-%d")
    fs = day_files(ds)
    m = meta(ds)
    if not fs:
        print(f"{ds}: no tick files yet")
        next_list()
        return
    fr = up = 0
    seen = set()
    last = 0
    for f in fs:
        for ms, frame in records(f):
            fr += 1
            last = max(last, ms)
            for p in packets(frame):
                up += 1
                if len(p) >= 4:
                    seen.add(struct.unpack_from(">I", p, 0)[0])
    size = sum(os.path.getsize(f) for f in fs) / 2 ** 20
    lt = datetime.fromtimestamp(last / 1000, IST).strftime("%H:%M:%S") if last else "-"
    print(f"{ds}: {len(fs)} hour files, {size:,.1f} MB, {fr:,} frames, {up:,} updates, {len(seen)} of "
          f"{len(m.get('tokens') or {})} instruments seen, last frame {lt}")
    if m.get("wide"):
        print(f"  wider list: {len(m['wide'])} stocks, {len(m.get('movers') or [])} put back in full mode after 9:30")
    for e in (m.get("events") or [])[-6:]:
        print(f"  {e}")
    next_list()


def next_list():
    try:
        U = json.load(open(univ_path()))
        print(f"  next wider list: {U.get('n', 0):,} stocks (made {U.get('made', '?')})")
    except Exception:
        print("  next wider list: none yet (python3 tick_rec.py universe, after the close)")


def hms(s, ds):
    parts = [int(x) for x in s.split(":")] + [0, 0]
    return datetime.strptime(ds, "%Y-%m-%d").replace(hour=parts[0], minute=parts[1], second=parts[2], tzinfo=IST)


def show(sym, t1=None, t2=None, step=1, ds=None, maxrows=240):
    ds = ds or now().strftime("%Y-%m-%d")
    m = meta(ds)
    want = None
    for k, v in (m.get("tokens") or {}).items():
        if v.split(":", 1)[-1].upper() == sym.upper():
            want = int(k)
    if want is None:
        print(f"{sym}: not in the {ds} recording")
        return
    a = hms(t1, ds) if t1 else datetime.strptime(ds, "%Y-%m-%d").replace(hour=9, minute=0, tzinfo=IST)
    b = hms(t2, ds) if t2 else a + timedelta(minutes=5)
    a_ms, b_ms = a.timestamp() * 1000, b.timestamp() * 1000
    hours = sorted({f"{x:02d}" for x in range(a.hour, b.hour + 1)})
    rows = []
    for hh in hours:
        f = f"{TDIR}/{ds}/ticks_{hh}.bin.gz"
        if not os.path.exists(f):
            continue
        for ms, frame in records(f):
            if ms < a_ms - 60000 or ms > b_ms:
                continue
            for p in packets(frame):
                if len(p) >= 4 and struct.unpack_from(">I", p, 0)[0] == want:
                    d = parse(p)
                    if d:
                        rows.append((ms, d))
    if not rows:
        print(f"{sym} {ds} {a:%H:%M:%S} to {b:%H:%M:%S}: no updates recorded")
        return
    rows.sort(key=lambda x: x[0])
    prev_vol = None
    for ms, d in rows:
        if ms < a_ms and "vol" in d:
            prev_vol = d["vol"]
    out = []
    bucket = None
    agg = None
    for ms, d in rows:
        if ms < a_ms:
            continue
        k = int((ms - a_ms) // (step * 1000))
        if k != bucket:
            if agg:
                out.append(agg)
            bucket = k
            agg = {"t": a + timedelta(seconds=k * step), "n": 0, "hi": -1e18, "lo": 1e18, "v0": prev_vol}
        agg["n"] += 1
        agg["last"] = d
        agg["hi"] = max(agg["hi"], d["ltp"])
        agg["lo"] = min(agg["lo"], d["ltp"])
        if "vol" in d:
            prev_vol = d["vol"]
    if agg:
        out.append(agg)
    print(f"{sym} {ds} {a:%H:%M:%S} to {b:%H:%M:%S}, every {step} s (price, high-low, traded in the step, last trade size, "
          f"waiting buyers / sellers, best bid x qty / best ask x qty, top-5 book buyers / sellers, updates):")
    pv = out[0]["v0"]
    for g in out[:maxrows]:
        d = g["last"]
        dv = (d["vol"] - pv) if ("vol" in d and pv is not None) else None
        if "vol" in d:
            pv = d["vol"]
        line = f"{g['t']:%H:%M:%S} {d['ltp']:,.2f} ({g['hi']:,.2f}-{g['lo']:,.2f})"
        if dv is not None:
            line += f" traded {dv:,} last {d.get('ltq', 0):,}"
        if "tbq" in d:
            r = d["tbq"] / d["tsq"] if d["tsq"] else float("inf")
            line += f" | buyers {d['tbq']:,} sellers {d['tsq']:,} ({r:.2f}x)"
        if d.get("bids"):
            b1, a1 = d["bids"][0], d["asks"][0]
            bq, aq = sum(x[1] for x in d["bids"]), sum(x[1] for x in d["asks"])
            line += f" | {b1[0]:,.2f}x{b1[1]:,} / {a1[0]:,.2f}x{a1[1]:,} | book5 {bq:,}/{aq:,} ({bq / aq if aq else 0:.2f}x)"
        line += f" | {g['n']} upd"
        print(line)
    if len(out) > maxrows:
        print(f"... {len(out) - maxrows} more steps (use a shorter window or a bigger --step)")


def selftest():
    import tempfile
    global TDIR
    old = TDIR
    TDIR = tempfile.mkdtemp()
    try:
        ds = now().strftime("%Y-%m-%d")
        W = Writer(ds)

        def pkt(tok, ltp, vol, tbq, tsq):
            body = struct.pack(">I10I", tok, int(ltp * 100), 10, int(ltp * 100), vol, tbq, tsq, 1, 1, 1, 1)
            body += struct.pack(">II", 0, 0) + struct.pack(">III", 0, 0, int(time.time()))
            for k in range(10):
                body += struct.pack(">IIHH", 100 + k, int((ltp - 0.05 + 0.1 * (k >= 5)) * 100), 3, 0)
            assert len(body) == 184
            return body
        ms0 = int(time.time() * 1000)
        for i in range(50):
            ps = [pkt(738561, 1000 + i * 0.1, 1000 * i, 5000, 4000), pkt(256265, 25000 + i, 0, 0, 0)[:32],
                  struct.pack(">II", 3045121, 50050 + i)]                # a price-only (8-byte) update
            frame = struct.pack(">H", len(ps)) + b"".join(struct.pack(">H", len(p)) + p for p in ps)
            W.add(ms0 + i * 200, frame)
        W.flush()
        got = list(records(W.path))                                  # read while the file is still open
        W.close()
        got2 = list(records(W.path))
        d = parse(packets(got2[-1][1])[0])
        d8 = parse(packets(got2[-1][1])[2])
        ok = len(got) == 50 and len(got2) == 50 and abs(d["ltp"] - 1004.9) < 1e-6 and d["tbq"] == 5000 and \
            len(d["bids"]) == 5 and W.seen == {738561, 256265, 3045121} and abs(d8["ltp"] - 500.99) < 1e-6 and \
            W.last.get(3045121) == 50099 and W.last.get(738561) == 100490 and W.pclose.get(738561) == 1 and \
            3045121 not in W.pclose
        print("selftest:", "OK" if ok else f"FAILED ({len(got)} / {len(got2)} records, {d})")
        return ok
    finally:
        shutil.rmtree(TDIR, ignore_errors=True)
        TDIR = old


def main():
    a = sys.argv[1:]
    cmd = a[0] if a else "status"
    if cmd == "run":
        try:
            os.nice(max(0, 10 - os.nice(0)))
        except Exception:
            pass
        run()
    elif cmd == "status":
        status(a[1] if len(a) > 1 else None)
    elif cmd == "show" and len(a) >= 2:
        step, ds = 1, None
        if "--step" in a:
            step = max(1, int(a[a.index("--step") + 1]))
            del a[a.index("--step"):a.index("--step") + 2]
        if "--date" in a:
            ds = a[a.index("--date") + 1]
            del a[a.index("--date"):a.index("--date") + 2]
        show(a[1], a[2] if len(a) > 2 else None, a[3] if len(a) > 3 else None, step, ds)
    elif cmd == "selftest":
        sys.exit(0 if selftest() else 1)
    elif cmd == "universe":
        t = now()
        if t.weekday() < 5 and at(t, 8, 45) <= t < at(t, 15, 30):
            print("not in market hours (today's volume is not a whole day yet) - run it after 15:30")
            sys.exit(1)
        try:
            os.nice(max(0, 10 - os.nice(0)))
        except Exception:
            pass
        sys.exit(0 if universe() else 1)
    elif cmd == "version":
        print(VERSION)
    else:
        print(__doc__)


if __name__ == "__main__":
    main()
