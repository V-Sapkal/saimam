#!/usr/bin/env python3
"""lab_rec.py v1.0 (2026-12-14) - THE LIVE LAB'S RECORDER. Reading only: Kite quotes through the bot's own saved
login (kite_auth), never an order, never a login, never a Kite call in the paper bot's 9:06:00 / 9:11:15 seconds.
  run     cron every 30 min 8:35-15:05 IST Mon-Fri (one copy at a time; a run that finds one going just stops):
          - 8:40: the day's lists - Nifty 200 (NSE's list, kept a week) and each stock's normal day from the last 10
            days of its 5-minute candles (ml_data): day volume, first-15-minute volume, day range, yesterday's high / low
          - 9:07:30 and 9:08:30: pre-open snapshots (Nifty 200 + Nifty 50, Bank Nifty, India VIX, sector indices)
          - 9:09: THE PRE-OPEN REPORT on Telegram (+ data/lab/pre_<date>.txt)
          - 9:18:30 to 15:28:30, every 5 minutes at minutes 3 and 8: a snapshot with the order book (5 levels)
          - 9:30:20: a snapshot, then THE OPENING REPORT on Telegram for the watchlist (the pre-open's top gap stocks +
            data/lab/watchlist.txt, one symbol a line)
          -> data/lab/rec_<date>.csv.gz (one line per stock and snapshot) + lists_<date>.json
  report  the day's two reports again (read-only)     status   the recorded days
Paper research only. Scores are GUESSES until the evening tests show they hold on days they were not built on."""
import csv
import fcntl
import glob
import gzip
import json
import math
import os
import re
import sys
import time
import urllib.parse
import urllib.request
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

SAI = os.environ.get("SAI", "/root/sai")
sys.path.insert(0, SAI)
IST = ZoneInfo("Asia/Kolkata")
LAB = f"{SAI}/data/lab"
ML = f"{SAI}/ml_data"
N200_URLS = ("https://nsearchives.nseindia.com/content/indices/ind_nifty200list.csv",
             "https://archives.nseindia.com/content/indices/ind_nifty200list.csv",
             "https://www.niftyindices.com/IndexConstituent/ind_nifty200list.csv")
INDICES = ["NIFTY 50", "NIFTY BANK", "INDIA VIX", "NIFTY IT", "NIFTY AUTO", "NIFTY PHARMA", "NIFTY FMCG", "NIFTY METAL",
           "NIFTY REALTY", "NIFTY ENERGY", "NIFTY FIN SERVICE", "NIFTY MEDIA", "NIFTY PSU BANK", "NIFTY PVT BANK",
           "NIFTY INFRA"]
COLS = ["t", "sym", "ltp", "open", "high", "low", "prev", "volume", "vwap", "buy_qty", "sell_qty", "bid1", "bidq1", "ask1",
        "askq1", "bidq5", "askq5", "uc", "lc", "ltt"]
HOL = None


def now():
    return datetime.now(IST)


def nap(sec):
    time.sleep(max(0.0, sec))


def at(h, m, s=0):
    return now().replace(hour=h, minute=m, second=s, microsecond=0)


def log(s):
    print(f"{now():%H:%M:%S} {s}", flush=True)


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


def get_kite():
    try:
        import kite_auth
        k = kite_auth.get_kite()
        return k if k is not None and k.profile() else None
    except BaseException:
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


# ---------------------------------------------------------------- the day's lists (before 9:00, no Kite)
def nifty200():
    """{symbol: industry} from NSE's Nifty 200 list (downloaded at most once a week; the saved copy if NSE fails; with
    neither, the 200 busiest stocks of ml_data by the last 10 days' turnover, sector 'Other')"""
    f = f"{LAB}/nifty200.csv"
    old = os.path.exists(f) and time.time() - os.path.getmtime(f) < 7 * 86400
    for url in (() if old else N200_URLS):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0", "Accept": "text/csv,*/*"})
            txt = urllib.request.urlopen(req, timeout=15).read().decode("utf-8", "replace")
            if "symbol" in txt[:300].lower() and txt.count("\n") > 150:
                with open(f + ".tmp", "w") as fh:
                    fh.write(txt)
                os.replace(f + ".tmp", f)
                break
        except Exception as e:
            log(f"  (Nifty 200 list not downloaded from {url.split('/')[2]}: {type(e).__name__})")
    out = {}
    try:
        for r in csv.DictReader(open(f)):
            r = {k.strip().lower(): (v or "").strip() for k, v in r.items() if k}
            if r.get("symbol") and r.get("series", "EQ") == "EQ":
                out[r["symbol"]] = r.get("industry") or "Other"
    except Exception:
        pass
    if not out and quiet_now():
        tv = []
        for p in glob.glob(f"{ML}/*.csv"):
            s = os.path.basename(p)[:-4]
            if "-" in s or s.endswith(("BEES", "ETF")):
                continue
            T = tail_days(s)
            if len(T) >= 3:
                tv.append((sum(x[1] * x[5] for x in T) / len(T), s))
        out = {s: "Other" for _, s in sorted(tv, reverse=True)[:200]}
        log(f"  no Nifty 200 list - the {len(out)} busiest stocks of ml_data instead")
    return out


def tail_days(sym, ndays=10):
    """the last complete days of a stock's 5-minute candles (ml_data/<sym>.csv, only its end is read) ->
    [(day, day volume, first 3 bars' volume, high, low, close, first open)]"""
    p = f"{ML}/{sym}.csv"
    try:
        with open(p, "rb") as fh:
            head = fh.readline().decode("utf-8", "replace")
            fh.seek(0, 2)
            size = fh.tell()
            fh.seek(max(0, size - 70000))
            raw = fh.read().decode("utf-8", "replace").splitlines()[1:]
    except Exception:
        return []
    skip = 1 if head.split(",")[0].strip() in ("", "Unnamed: 0") else 0
    days = {}
    for ln in raw:
        w = ln.split(",")[skip:skip + 6]
        try:
            ts, o, h, l, c, v = (float(x) for x in w)
        except (ValueError, TypeError):
            continue
        sec = int(ts) + 19800
        mins = (sec % 86400) // 60
        if not 555 <= mins < 930 or c <= 0:
            continue
        d = days.setdefault(sec // 86400, [0.0, 0.0, -1e18, 1e18, 0.0, -1, 0.0, 10 ** 9])
        d[0] += v
        if mins < 570:
            d[1] += v
        d[2], d[3] = max(d[2], h), min(d[3], l)
        if mins > d[5]:
            d[4], d[5] = c, mins
        if mins < d[7]:
            d[6], d[7] = o, mins
    keys = sorted(days)[-ndays:]
    return [(k, *days[k][:5], days[k][6]) for k in keys]


def quiet_now():
    """False in the bot's pre-open minutes (9:03-9:12), when no file reading is done"""
    return not "0903" <= f"{now():%H%M}" < "0912"


def day_lists(ds):
    """Nifty 200 + each stock's normal day -> data/lab/lists_<date>.json (made once a day, before the open; in
    9:03-9:12 only the list - the normal days follow after 9:12)"""
    f = f"{LAB}/lists_{ds}.json"
    try:
        L = json.load(open(f))
        if L.get("norm") or not quiet_now():
            return L
        n200 = L["n200"]
    except Exception:
        n200 = nifty200()
    norm = {}
    for s in (n200 if quiet_now() else []):
        T = [x for x in tail_days(s) if x[1] > 0]
        if len(T) < 3:
            continue
        norm[s] = dict(vol=round(sum(x[1] for x in T) / len(T)), v15=round(sum(x[2] for x in T) / len(T)),
                       rng=round(100 * sum((x[3] - x[4]) / x[5] for x in T) / len(T), 3), yh=T[-1][3], yl=T[-1][4],
                       yc=T[-1][5], yo=T[-1][6], last=str(date(1970, 1, 1) + timedelta(days=int(T[-1][0]))))
    L = dict(date=ds, n200=n200, norm=norm, made=f"{now():%H:%M:%S}")
    os.makedirs(LAB, exist_ok=True)
    with open(f + ".tmp", "w") as fh:
        json.dump(L, fh)
    os.replace(f + ".tmp", f)
    log(f"lists: Nifty 200 {len(n200)} stocks, normal days for {len(norm)}")
    return L


# ---------------------------------------------------------------- snapshots
def fnum(x):
    try:
        v = float(x)
        return v if math.isfinite(v) else 0.0
    except (TypeError, ValueError):
        return 0.0


def snapshot(K, syms, tag):
    """one Kite quote call for the stocks + indices -> rows (an error is logged and gives no rows)"""
    keys = [f"NSE:{s}" for s in INDICES] + [f"NSE:{s}" for s in syms]
    try:
        Q = K.quote(keys[:500]) or {}
    except Exception as e:
        log(f"  {tag}: Kite quote failed ({type(e).__name__}: {str(e)[:60]})")
        return []
    t = f"{now():%H:%M:%S}"
    rows = []
    for k, q in Q.items():
        s = k.split(":", 1)[1]
        oh, dep = q.get("ohlc") or {}, q.get("depth") or {}
        b, a = dep.get("buy") or [], dep.get("sell") or []
        rows.append(dict(t=t, sym=s, ltp=fnum(q.get("last_price")), open=fnum(oh.get("open")), high=fnum(oh.get("high")),
                         low=fnum(oh.get("low")), prev=fnum(oh.get("close")), volume=int(fnum(q.get("volume"))),
                         vwap=fnum(q.get("average_price")), buy_qty=int(fnum(q.get("buy_quantity"))),
                         sell_qty=int(fnum(q.get("sell_quantity"))), bid1=fnum((b[:1] or [{}])[0].get("price")),
                         bidq1=int(fnum((b[:1] or [{}])[0].get("quantity"))), ask1=fnum((a[:1] or [{}])[0].get("price")),
                         askq1=int(fnum((a[:1] or [{}])[0].get("quantity"))),
                         bidq5=int(sum(fnum(x.get("quantity")) for x in b[:5])),
                         askq5=int(sum(fnum(x.get("quantity")) for x in a[:5])),
                         uc=fnum(q.get("upper_circuit_limit")), lc=fnum(q.get("lower_circuit_limit")),
                         ltt=str(q.get("last_trade_time") or "")[:19]))
    return rows


def save(ds, rows):
    if not rows:
        return
    f = f"{LAB}/rec_{ds}.csv.gz"
    new = not os.path.exists(f)
    with gzip.open(f, "at", newline="") as fh:                 # one gzip member a snapshot (read as one file)
        w = csv.DictWriter(fh, fieldnames=COLS)
        if new:
            w.writeheader()
        w.writerows(rows)


# ---------------------------------------------------------------- the reports
def pct(a, b):
    return (a / b - 1) * 100 if a > 0 and b > 0 else None


def pre_report(ds, rows, L):
    """the 9:09 pre-open report from the 9:08:30 snapshot (numbers, reasons; the ranking is a GUESS)"""
    R = {r["sym"]: r for r in rows}
    n200, norm = L["n200"], L["norm"]

    def ix(name):
        r = R.get(name) or {}
        px = r.get("open") or r.get("ltp") or 0
        return pct(px, r.get("prev") or 0) if px and abs(px - (r.get("prev") or 0)) > 1e-9 else None
    nifty, bank = ix("NIFTY 50"), ix("NIFTY BANK")
    vix = R.get("INDIA VIX") or {}
    G = []
    for s in n200:
        r, nm = R.get(s), norm.get(s) or {}
        if not r:
            continue
        px = 0.0                                               # in the pre-open Kite's last price is yesterday's:
        if r["open"] > 0 and (nm.get("yo") is None or abs(r["open"] - nm["yo"]) > 1e-9):
            px = r["open"]                                     # the open while it is not yesterday's open
        elif r["ltt"][:10] == ds and r["ltp"] > 0:
            px = r["ltp"]                                      # or a trade made today
        g = pct(px, r["prev"])
        if g is None:
            continue
        vr = 100 * r["volume"] / nm["vol"] if nm.get("vol") else None
        G.append(dict(sym=s, gap=g, vr=vr, rng=nm.get("rng"), ind=n200.get(s, "Other")))
    med = sorted(x["gap"] for x in G)[len(G) // 2] if G else None
    bias = ("no pre-open prices" if med is None else "UP" if med >= 0.3 else "DOWN" if med <= -0.3 else "FLAT")
    sect = {}
    for x in G:
        sect.setdefault(x["ind"], []).append(x["gap"])
    S = sorted(((k, sum(v) / len(v), len(v)) for k, v in sect.items() if len(v) >= 3), key=lambda z: -z[1])
    up = sorted((x for x in G if x["gap"] > 0), key=lambda x: -x["gap"])[:10]
    dn = sorted((x for x in G if x["gap"] < 0), key=lambda x: x["gap"])[:10]
    for x in G:
        x["score"] = abs(x["gap"]) / x["rng"] if x.get("rng") else 0.0
    big = sorted(G, key=lambda x: (-x["score"], -(x["vr"] or 0)))[:5]

    def line(x):
        return f"{x['sym']} {x['gap']:+.1f}%" + (f" (vol {x['vr']:.1f}% of a day)" if x["vr"] else "")

    def sg(v):
        return "-" if v is None else f"{v:+.2f}%"
    vtxt = (f"VIX {vix['ltp']:.1f} ({pct(vix['ltp'], vix['prev']):+.1f}%)" if vix.get("ltp") and vix.get("prev") else "VIX -")
    txt = (f"PRE-OPEN {datetime.strptime(ds, '%Y-%m-%d'):%a %d %b} {rows[0]['t'][:5]} - Nifty 200, Kite, reading only\n"
           f"Kite shows Nifty {sg(nifty)}, Bank Nifty {sg(bank)}, {vtxt} | middle stock {sg(med)} -> bias {bias} "
           f"(rule: the middle stock's gap over +-0.3%; {len(G)} stocks priced)\n"
           + ("Strong sectors: " + ", ".join(f"{k} {v:+.1f}%" for k, v, n in S[:3]) + " | Weak: "
              + ", ".join(f"{k} {v:+.1f}%" for k, v, n in S[-3:][::-1]) + "\n" if len(S) >= 6 else "")
           + "Gap-ups: " + (", ".join(line(x) for x in up) or "-") + "\n"
           + "Gap-downs: " + (", ".join(line(x) for x in dn) or "-") + "\n"
           + "Likeliest big movers (GUESS - untested: gap measured in its normal day's range, then pre-open volume): "
           + (", ".join(f"{x['sym']} {x['gap']:+.1f}% = {x['score']:.1f}x its normal range" for x in big if x["score"]) or "-"))
    return txt, dict(nifty=nifty, bank=bank, vix=vix.get("ltp"), bias=bias, med=med, up=[x["sym"] for x in up],
                     dn=[x["sym"] for x in dn], big=[x["sym"] for x in big], sectors=[[k, round(v, 3), n] for k, v, n in S])


def watchlist(P):
    out = list(dict.fromkeys((P.get("up") or [])[:5] + (P.get("dn") or [])[:5]))
    try:
        for ln in open(f"{LAB}/watchlist.txt"):
            s = ln.strip().upper()
            if re.fullmatch(r"[A-Z0-9&\-]{1,20}", s) and s not in out:
                out.append(s)
    except FileNotFoundError:
        pass
    return out[:30]


def open_report(ds, rows, L, W):
    """the 9:30 opening report for the watchlist: 9:15-9:30 high / low, VWAP, volume vs normal, order book; breaks of
    yesterday's high / low with volume = 'real', without = 'weak' (a GUESS until tested)"""
    R, norm = {r["sym"]: r for r in rows}, L["norm"]
    lines = []
    for s in W:
        r, nm = R.get(s), norm.get(s) or {}
        if not r or not r["ltp"]:
            lines.append(f"{s}: no price")
            continue
        vv = r["volume"] / nm["v15"] if nm.get("v15") else None
        ob = r["buy_qty"] / r["sell_qty"] if r["sell_qty"] else None
        side = "above" if r["ltp"] >= r["vwap"] else "below"
        brk = ""
        if nm.get("yh") and r["high"] > nm["yh"]:
            brk = " | broke yesterday's high " + ("WITH volume (real?)" if (vv or 0) >= 1.5 else "on thin volume (weak?)")
        elif nm.get("yl") and r["low"] < nm["yl"]:
            brk = " | broke yesterday's low " + ("WITH volume (real?)" if (vv or 0) >= 1.5 else "on thin volume (weak?)")
        lines.append(f"{s} {r['ltp']:.2f} ({pct(r['ltp'], r['prev']):+.1f}%): 9:15-9:30 {r['low']:.2f}-{r['high']:.2f}, "
                     f"{side} VWAP {r['vwap']:.2f}, volume {('%.1fx normal' % vv) if vv is not None else '-'}, "
                     f"buyers/sellers {('%.2f' % ob) if ob is not None else '-'}{brk}")
    return (f"OPENING 9:15-9:30 {datetime.strptime(ds, '%Y-%m-%d'):%a %d %b} - watchlist, reading only "
            f"(real / weak = GUESS until tested)\n" + "\n".join(lines))


# ---------------------------------------------------------------- the day
def slots(day_now):
    """the snapshot times of a day: 9:07:30, 9:08:30, 9:30:20 and every 5 minutes at minutes 3 / 8 (second 30)"""
    base = day_now.replace(hour=9, minute=0, second=0, microsecond=0)
    T = [(base.replace(minute=7, second=30), "pre1"), (base.replace(minute=8, second=30), "pre2"),
         (base.replace(minute=30, second=20), "open")]
    t = base.replace(minute=18, second=30)
    while t <= base.replace(hour=15, minute=28, second=30):
        T.append((t, "snap"))
        t += timedelta(minutes=5)
    return sorted(T)


def run():
    t = now()
    ds = f"{t:%Y-%m-%d}"
    if not trading(t.date()):
        return log(f"{ds}: weekend or NSE holiday")
    if not "0835" <= f"{t:%H%M}" <= "1530":
        return log("outside 8:35-15:30 - nothing to do")
    os.makedirs(LAB, exist_ok=True)
    lk = open(f"{LAB}/.rec.lock", "w")
    try:
        fcntl.flock(lk, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        return                                                 # one copy already records the day
    L = day_lists(ds)
    syms = sorted(L["n200"])
    P = {}
    try:
        P = json.load(open(f"{LAB}/pre_{ds}.json"))
    except Exception:
        pass
    K = None
    for when, tag in slots(t):
        if now() > when + timedelta(seconds=40):
            continue
        while now() < when:
            nap(min(30.0, max(0.05, (when - now()).total_seconds())))
        if not L.get("norm") and quiet_now():
            L = day_lists(ds)                                  # the normal days, after the pre-open minutes
        if K is None:
            K = get_kite()
            if K is None:
                log(f"  {tag} {when:%H:%M:%S}: Kite not logged in - skipped")
                continue
        W = watchlist(P) if tag == "open" else []
        rows = snapshot(K, list(dict.fromkeys(syms + W)), tag)
        if not rows:
            K = None                                           # a fresh login object next time (never a new login)
            continue
        save(ds, rows)
        log(f"  {tag} {when:%H:%M:%S}: {len(rows)} prices saved")
        if tag == "pre2":
            txt, P = pre_report(ds, rows, L)
            open(f"{LAB}/pre_{ds}.txt", "w").write(txt + "\n")
            json.dump(P, open(f"{LAB}/pre_{ds}.json", "w"))
            tg(txt)
        elif tag == "open":
            txt = open_report(ds, rows, L, W)
            open(f"{LAB}/open_{ds}.txt", "w").write(txt + "\n")
            tg(txt)
    log("day done")


def status():
    fs = sorted(glob.glob(f"{LAB}/rec_*.csv.gz"))[-10:]
    if not fs:
        return print("lab_rec: nothing recorded yet")
    for f in fs:
        try:
            with gzip.open(f, "rt") as fh:
                ts = [r["t"] for r in csv.DictReader(fh)]
            print(f"{os.path.basename(f)}: {len(set(ts))} snapshots, {len(ts):,} lines, {os.path.getsize(f) / 1e6:.1f} MB")
        except Exception as e:
            print(f"{os.path.basename(f)}: not readable ({type(e).__name__})")


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "status"
    if cmd == "run":
        run()
    elif cmd == "report":
        ds = f"{now():%Y-%m-%d}"
        for k in ("pre", "open"):
            try:
                print(open(f"{LAB}/{k}_{ds}.txt").read())
            except FileNotFoundError:
                print(f"no {k} report for {ds} yet")
    else:
        status()
