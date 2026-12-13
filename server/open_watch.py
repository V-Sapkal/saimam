#!/usr/bin/env python3
"""open_watch.py v1 (2026-11-03) - paper only, NO orders: records what Kite shows around the open, to build the 9:15
trade on facts. Runs from the schedule at 8:58 IST on weekdays (a run started after 9:12 waits for the next weekday),
waits for the day's Kite login (until 9:12), then:
  - every stock of ml_data (NSE) at 9:02, 9:05, 9:07:30, 9:10:30, 9:12 and 9:13:30: last price, open, previous close,
    volume, buy / sell quantity, best bid / ask, last trade time (what the pre-open shows, and when)
  - the stocks that open 0.5-8% up or down (up to 480, the 1-4% ones first): every second 9:14:58-9:15:40, then every
    5 s to 9:17 (how fast prices move in the first seconds, and at what price a 9:15:00 order would really fill)
It never calls Kite during the main bot's 9:14:40 snapshot. File: data/openwatch/ow_<date>.jsonl.gz; log
logs/open_watch.log. One run a day; `python3 open_watch.py status` shows the files."""
import glob, gzip, json, os, sys, time
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo
SAI = "/root/sai"
os.chdir(SAI)
sys.path.insert(0, SAI)
IST = ZoneInfo("Asia/Kolkata")
OUT = f"{SAI}/data/openwatch"
EXCL = ("-SM", "-ST", "-BE", "-BZ", "-XT")
TEST = os.environ.get("OW_TEST")                       # rehearsal: a compressed day starting now


def now():
    return datetime.now(IST)


def log(s):
    print(f"{now():%H:%M:%S} {s}", flush=True)


if len(sys.argv) > 1 and sys.argv[1] == "status":
    for f in sorted(glob.glob(f"{OUT}/ow_*.jsonl.gz")):
        n = sum(1 for _ in gzip.open(f, "rt"))
        print(f"{os.path.basename(f)}: {n} snapshots, {os.path.getsize(f) / 1e6:.1f} MB")
    sys.exit(0)
t = now()
D = t.date()
if TEST:
    T0 = t
    at = lambda h, m, s=0: T0 + timedelta(seconds=(h * 3600 + m * 60 + s - (8 * 3600 + 58 * 60)) / 60)
else:
    if t.weekday() >= 5 or (t.hour, t.minute) >= (9, 12):
        D += timedelta(days=1)
        while D.weekday() >= 5:
            D += timedelta(days=1)
    at = lambda h, m, s=0: datetime(D.year, D.month, D.day, h, m, s, tzinfo=IST)
os.makedirs(OUT, exist_ok=True)
import fcntl
_lock = open(f"{OUT}/.lock", "w")
try:
    fcntl.flock(_lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
except OSError:
    sys.exit("open watch is already running")
path = f"{OUT}/ow_{D:%Y-%m-%d}.jsonl.gz"
if os.path.exists(path) and not TEST:
    sys.exit(f"already recorded {D} ({path})")


def sleep_until(x):
    while True:
        d = (x - now()).total_seconds()
        if d <= 0:
            return
        time.sleep(min(d, 30.0))


log(f"open watch for {D}: waiting until {at(8, 58):%Y-%m-%d %H:%M:%S} IST (paper only, no orders)")
sleep_until(at(8, 58))
import kite_auth as KA
K = None
while now() < at(9, 12):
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
    sys.exit("no Kite login by 9:12 - nothing recorded today")
syms = sorted(os.path.basename(f)[:-4] for f in glob.glob(f"{SAI}/ml_data/*.csv"))
syms = [s for s in syms if not any(x in s for x in EXCL)]
try:
    eq = {str(i["tradingsymbol"]) for i in K.instruments("NSE") if i.get("instrument_type") == "EQ"}
    syms = [s for s in syms if s in eq]
except Exception as e:
    log(f"instrument list failed ({type(e).__name__}) - using every ml_data file")
keys = [f"NSE:{s}" for s in syms] + ["NSE:NIFTY 50"]
log(f"Kite OK - {len(keys):,} keys")
last_call = [0.0]


def quote(part):
    for attempt in range(3):
        w = 1.05 - (time.time() - last_call[0])
        if w > 0:
            time.sleep(w)
        last_call[0] = time.time()
        try:
            return K.quote(part) or {}
        except Exception as e:
            log(f"  quote failed ({type(e).__name__}: {str(e)[:60]})")
            time.sleep(1.5)
    return {}


def row(q):
    oh, dp = q.get("ohlc") or {}, q.get("depth") or {}
    b, s = ((dp.get("buy") or [{}])[0] or {}), ((dp.get("sell") or [{}])[0] or {})
    ltt = q.get("last_trade_time")
    return [q.get("last_price"), oh.get("open"), oh.get("close"), q.get("volume"), q.get("buy_quantity"),
            q.get("sell_quantity"), b.get("price"), b.get("quantity"), s.get("price"), s.get("quantity"),
            str(ltt)[11:19] if ltt else None]


fh = gzip.open(path + ".part", "wt")
n_snap = [0]


def take(kind, ks):
    t1 = now()
    raw = {}
    for i in range(0, len(ks), 500):
        raw.update(quote(ks[i:i + 500]))
    rec = {"t": f"{t1:%H:%M:%S.%f}"[:12], "t2": f"{now():%H:%M:%S.%f}"[:12], "kind": kind,
           "cols": ["last", "open", "prev_close", "volume", "buy_qty", "sell_qty", "bid", "bid_qty", "ask", "ask_qty",
                    "last_trade"],
           "rows": {k.split(":", 1)[1]: row(q) for k, q in raw.items()}}
    fh.write(json.dumps(rec, separators=(",", ":")) + "\n")
    fh.flush()
    n_snap[0] += 1
    return rec


last_full = None
for h, m, s in ((9, 2, 0), (9, 5, 0), (9, 7, 30), (9, 10, 30), (9, 12, 0), (9, 13, 30)):
    if now() > at(h, m, s) + timedelta(seconds=40):
        continue
    sleep_until(at(h, m, s))
    last_full = take("full", keys)
    ok = sum(1 for r in last_full["rows"].values() if r[0])
    log(f"full snapshot {h}:{m:02d}:{s:02d}: {len(last_full['rows']):,} stocks, {ok:,} with a price")
if last_full is None:
    last_full = take("full", keys)
cand = []
for sym, r in last_full["rows"].items():
    try:
        g = (float(r[1] or r[0]) / float(r[2]) - 1) * 100
    except Exception:
        continue
    if 0.5 <= abs(g) <= 8:
        cand.append((0 if 1 <= abs(g) <= 4 else 1, -abs(g), sym))
cand = [f"NSE:{c[2]}" for c in sorted(cand)[:480]] + ["NSE:NIFTY 50"]
step0 = 1
if len(cand) < 21:
    cand, step0 = keys, 7
    log("the 9:13 prices show no opening gaps - watching every stock, every ~7 s")
else:
    log(f"watching {len(cand) - 1} stocks that open 0.5-8% up or down")
x = at(9, 14, 58)
while now() < at(9, 17, 0):
    sleep_until(x)
    take("fast", cand)
    x = max(x + timedelta(seconds=step0 if x < at(9, 15, 40) else max(step0, 5)), now())
fh.close()
os.replace(path + ".part", path)
log(f"DONE - {n_snap[0]} snapshots in {path} ({os.path.getsize(path) / 1e6:.1f} MB)")
