#!/usr/bin/env python3
"""tick_rec.py v1.1 (2026-12-15) - the second-by-second recorder (Kite's live data stream, read-only).
Records every update Kite streams (about one a second for a busy stock) in FULL mode - price, last trade size, average
price, volume, waiting buyers / sellers, the 5-level book - for the Nifty 200, NIFTY 50 / NIFTY BANK / INDIA VIX, the
NIFTY and BANKNIFTY futures and (from 9:09) the money AI's 9:06 list, 9:00-15:31 IST on trading days.
v1.1: + 15 sector / size indices (IT, Auto, Pharma, FMCG, Metal, Realty, Energy, Fin Service, Media, PSU Bank, Pvt Bank,
Infra, Midcap 100, Smallcap 100, Next 50) and the nearest-month future (with open interest) of every Nifty 200 stock in F&O.
Kite's frames are saved exactly as sent, each with its receive time, so nothing is lost:
  data/lab/ticks/<date>/ticks_<HH>.bin.gz   (one gzip file an hour; records: int64 ms, uint32 length, frame)
  data/lab/ticks/<date>/meta.json           (token -> symbol, kind; connects / reconnects)
No orders: it only opens Kite's market-data stream (no order, GTT or position call is anywhere in this file). Kite REST:
profile + one ltp call at ~8:59, one ltp call at 9:09:10 (clear of the bots' Kite seconds). Low priority: run by cron
with nice 10 and CPU / memory caps; if free disk falls under 8 GB the oldest tick days are deleted (never today's), and
under 5 GB it stops recording, so the bot always has room.
  python3 tick_rec.py run                          cron every 10 min 8:30-15:29 IST on weekdays (flock: one copy)
  python3 tick_rec.py status [date]                today's files, frames, instruments seen
  python3 tick_rec.py show SYM [HH:MM[:SS] [HH:MM[:SS]]] [--step N] [--date D]   second-by-second view of one stock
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

VERSION = "1.1"
SAI = os.environ.get("SAI", "/root/sai")
LAB = f"{SAI}/data/lab"
TDIR = f"{LAB}/ticks"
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
        j = 2
        for _ in range(cnt):
            if j + 6 > len(frame):
                break
            ln = struct.unpack_from(">H", frame, j)[0]
            self.seen.add(struct.unpack_from(">I", frame, j + 2)[0])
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
    M = {"version": VERSION, "tokens": {str(k): v for k, v in toks.items()}, "events": []}
    old = meta(ds)
    for k, v in (old.get("tokens") or {}).items():
        M["tokens"].setdefault(k, v)
    M["events"] = (old.get("events") or [])[-200:]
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

    def on_connect(ws, response):
        st["connects"] += 1
        ws.subscribe(sorted(subs))
        ws.set_mode(ws.MODE_FULL, sorted(subs))
        event(f"stream connected ({st['connects']}), {len(subs)} instruments in full mode")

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
    last_status, money_done, ok = time.time(), False, True
    try:
        while now() < end and not st["gave_up"]:
            time.sleep(1.0)
            while Q:
                W.add(*Q.popleft())
            if time.time() - W.last_flush >= 5:
                W.flush()
            t = now()
            if not money_done and t >= at(t, 9, 9, 10) and t < at(t, 9, 30):
                money_done = True
                ml = [s for s in money_list(ds)]
                new = tokens_for(K, [f"NSE:{s}" for s in ml]) if ml else {}
                add = [k for k in new if k not in subs]
                for k, v in new.items():
                    M["tokens"][str(k)] = v
                if add:
                    subs.update(add)

                    def _sub(a=add):
                        kt.subscribe(a)
                        kt.set_mode(kt.MODE_FULL, a)
                    try:
                        from twisted.internet import reactor
                        if reactor.running:                        # Kite's stream thread does the sending
                            reactor.callFromThread(_sub)
                        else:
                            _sub()
                    except Exception:
                        _sub()
                event(f"money AI list: {len(ml)} names, {len(add)} added to the stream")
            if time.time() - last_status >= 300:
                last_status = time.time()
                ok = disk_guard(ds)
                log(f"status: {W.frames:,} frames, {W.packets:,} updates, {len(W.seen)} of {len(subs)} instruments seen, "
                    f"{st['connects']} connects, {st['closes']} closes, {W.bytes / 2**20:,.0f} MB raw, free disk {free_gb():.1f} GB")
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
    os._exit(0)                                                     # Twisted's thread would keep the process alive


# ------------------------------------------------------------------ looking at the recordings
def status(ds=None):
    ds = ds or now().strftime("%Y-%m-%d")
    fs = day_files(ds)
    m = meta(ds)
    if not fs:
        print(f"{ds}: no tick files yet")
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
    for e in (m.get("events") or [])[-6:]:
        print(f"  {e}")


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
            ps = [pkt(738561, 1000 + i * 0.1, 1000 * i, 5000, 4000), pkt(256265, 25000 + i, 0, 0, 0)[:32]]
            frame = struct.pack(">H", len(ps)) + b"".join(struct.pack(">H", len(p)) + p for p in ps)
            W.add(ms0 + i * 200, frame)
        W.flush()
        got = list(records(W.path))                                  # read while the file is still open
        W.close()
        got2 = list(records(W.path))
        d = parse(packets(got2[-1][1])[0])
        ok = len(got) == 50 and len(got2) == 50 and abs(d["ltp"] - 1004.9) < 1e-6 and d["tbq"] == 5000 and \
            len(d["bids"]) == 5 and W.seen == {738561, 256265}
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
    elif cmd == "version":
        print(VERSION)
    else:
        print(__doc__)


if __name__ == "__main__":
    main()
