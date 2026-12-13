#!/usr/bin/env python3
"""angel_pre.py v1.0 (2026-12-14) - the Angel One vs Kite pre-open data check (before Angel One may replace Kite for the
9:06 prices). Quotes only: it never places an order and never logs in again - a login error just ends the day's
record, so the live bot's Angel One session is never touched.
  record   (cron 9:04 IST Mon-Fri) Angel One FULL quotes at 9:05:56 (pre-open, next to Kite's 9:06:00) and 9:10:30
           (after the auction) for the 150 stocks seen most often in the paper bot's last 10 mornings of 9:06 rows: 3
           calls of 50, 1.1 s apart (Angel One allows 1 price call a second for the whole account), so each round is done
           in 3 s and away from every other job's price calls (the live bot's at 9:06+, the 5-minute jobs at 9:06 /
           9:11, the practice watch from 9:15) -> data/angelpre/angel_<date>_0906 / _0911.csv.gz + angel_<date>.json.
           Not on weekends or NSE holidays, and not while money mode is real money.
  compare [days=20]  Angel One vs Kite's saved rows (data/openpaper/morning_<date>_early / _main) per stock: the price
           difference (Angel One's open and last price vs Kite's), how many within 0.05% / 0.2% / 1%, the previous
           close, the same top-10 gap-ups or not; read-only, no Angel One call
  status   the days recorded so far"""
import csv
import fcntl
import glob
import gzip
import json
import os
import sys
from datetime import timedelta

SAI = os.environ.get("SAI", "/root/sai")
sys.path.insert(0, SAI)
import live_trader as LT                                            # noqa: E402  (the bot's clock, login, holidays)

AP = f"{SAI}/data/angelpre"
OPX = f"{SAI}/data/openpaper"
SNAPS = (("0906", (9, 5, 56)), ("0911", (9, 10, 30)))
FIELDS = ["ltp", "open", "high", "low", "close", "avgPrice", "tradeVolume", "totBuyQuan", "totSellQuan",
          "upperCircuit", "lowerCircuit", "netChange", "percentChange", "exchFeedTime", "exchTradeTime"]
COLS = ["t", "sym", "tok"] + FIELDS + ["bid1", "bidq1", "ask1", "askq1"]
MAXN, BATCH, GAP_S = 150, 50, 1.1


def fnum(x):
    try:
        v = float(x)
        return v if v == v else 0.0
    except (TypeError, ValueError):
        return 0.0


def symbols():
    """the 150 stocks seen most often in the last 10 mornings' 9:06 rows"""
    fs = sorted(glob.glob(f"{OPX}/morning_*_early.csv.gz"))[-10:]
    cnt = {}
    for f in fs:
        try:
            with gzip.open(f, "rt", newline="") as fh:
                for r in csv.DictReader(fh):
                    s = (r.get("sym") or "").strip()
                    if s:
                        cnt[s] = cnt.get(s, 0) + 1
        except Exception as e:
            LT.log(f"  ({os.path.basename(f)} not readable: {type(e).__name__})")
    return sorted(cnt, key=lambda s: (-cnt[s], s))[:MAXN], len(fs)


def tokens(syms):
    """sym -> Angel One token from the bot's saved list (never downloads anything)"""
    m = {}
    try:
        with open(f"{SAI}/data/live/scrip_nse.json") as fh:
            m = json.load(fh).get("map") or {}
    except Exception:
        pass
    if len(m) < 1000:
        try:
            with open(f"{SAI}/all_nse_tokens.json") as fh:
                m = {s: [str(t), 0.0] for s, t in json.load(fh).items()}
        except Exception:
            pass
    return {s: str(m[s][0]) for s in syms if m.get(s)}


def row_of(ts, sym, f):
    dep = f.get("depth") or {}

    def top(side, k):
        return ((dep.get(side) or [{}])[0] or {}).get(k, "")
    return dict(t=ts, sym=sym, tok=str(f.get("symbolToken") or f.get("symboltoken") or ""),
                **{k: f.get(k, "") for k in FIELDS}, bid1=top("buy", "price"), bidq1=top("buy", "quantity"),
                ask1=top("sell", "price"), askq1=top("sell", "quantity"))


def snap(api, toks):
    """one round of quotes -> (rows, errors, calls, stopped for a login error)"""
    sym_of = {v: k for k, v in toks.items()}
    items = list(toks.values())
    rows, errs, calls, last = [], [], 0, None
    for i in range(0, len(items), BATCH):
        part = items[i:i + BATCH]
        for _ in range(2):
            if last is not None:
                w = GAP_S - (LT.now() - last).total_seconds()
                if w > 0:
                    LT.nap(w)
            last = LT.now()
            calls += 1
            try:
                r = api.getMarketData("FULL", {"NSE": part}) or {}
            except Exception as e:
                r = {"status": False, "message": f"{type(e).__name__}: {str(e)[:80]}"}
            if not isinstance(r, dict):
                r = {"status": False, "message": str(r)[:80]}
            if LT.is_auth(r) or LT.is_auth(str(r.get("message") or "")):
                errs.append("login error - stopped (no new login: the bot's session is left alone)")
                return rows, errs, calls, True
            data = r.get("data")
            if r.get("status") is False or not isinstance(data, dict):
                errs.append(str(r.get("message") or "no data")[:80])
                if "rate" in errs[-1].lower():
                    LT.nap(1.0)                             # someone else used this second: step back
                continue
            ts = f"{LT.now():%H:%M:%S.%f}"[:12]
            for f in data.get("fetched") or []:
                tk = str(f.get("symbolToken") or f.get("symboltoken") or "")
                if tk in sym_of:
                    rows.append(row_of(ts, sym_of[tk], f))
            break
    return rows, errs, calls, False


def save_rows(ds, tag, rows):
    f = f"{AP}/angel_{ds}_{tag}.csv.gz"
    with gzip.open(f + ".tmp", "wt", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=COLS)
        w.writeheader()
        w.writerows(rows)
    os.replace(f + ".tmp", f)


def save_sum(ds, S):
    f = f"{AP}/angel_{ds}.json"
    with open(f + ".tmp", "w") as fh:
        json.dump(S, fh, indent=1)
    os.replace(f + ".tmp", f)


def record():
    t = LT.now()
    ds = f"{t:%Y-%m-%d}"
    if t.weekday() >= 5 or ds in LT.HOLIDAYS:
        return LT.log(f"{ds}: weekend or NSE holiday - nothing recorded")
    mode, _ = LT.money_mode(LT.cfg())
    if mode == "real":
        return LT.log(f"{ds}: money mode is REAL money - no extra Angel One calls today, nothing recorded")
    if t > LT.at(9, 11, 30):
        return LT.log(f"{ds}: started after 9:11:30 - nothing recorded")
    os.makedirs(AP, exist_ok=True)
    lk = open(f"{AP}/.record.lock", "w")
    try:
        fcntl.flock(lk, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        sys.exit("angel_pre record is already running")
    syms, nf = symbols()
    toks = tokens(syms)
    LT.log(f"ANGEL PRE {ds}: {len(syms):,} stocks from {nf} mornings of 9:06 rows, {len(toks):,} with an Angel One token")
    if not toks:
        return LT.log("no stocks to ask for - nothing recorded")
    api = None
    while api is None:
        try:
            api = LT.get_api()
        except Exception as e:
            if LT.now() >= LT.at(9, 5, 40):
                return LT.log(f"Angel One not reachable ({str(e)[:80]}) - nothing recorded")
            LT.log(f"  Angel One not ready ({str(e)[:60]}) - trying again in 30 s")
            LT.nap(30)
    S = dict(date=ds, stocks=len(syms), tokens=len(toks), mornings=nf)
    for tag, (h, m, s) in SNAPS:
        when = LT.at(h, m, s)
        if LT.now() > when + timedelta(seconds=60):
            S[tag] = {"skipped": "too late"}
            continue
        while LT.now() < when:
            LT.nap(min(30.0, max(0.05, (when - LT.now()).total_seconds())))
        t0 = LT.now()
        rows, errs, calls, stop = snap(api, toks)
        secs = (LT.now() - t0).total_seconds()
        if rows:
            save_rows(ds, tag, rows)
        S[tag] = dict(at=f"{t0:%H:%M:%S}", secs=round(secs, 1), asked=len(toks), got=len(rows), calls=calls,
                      n_errors=len(errs), errors=errs[:5], ltp_set=sum(1 for r in rows if fnum(r["ltp"]) > 0),
                      open_set=sum(1 for r in rows if fnum(r["open"]) > 0))
        save_sum(ds, S)
        LT.log(f"  {tag}: {len(rows):,} of {len(toks):,} stocks in {secs:.0f} s ({calls} calls; open set for "
               f"{S[tag]['open_set']:,}, last price for {S[tag]['ltp_set']:,})" + (f"; {len(errs)} error(s): {errs[0]}" if errs else ""))
        if stop:
            break
    LT.log("ANGEL PRE done")


def kite_rows(ds, tag):
    f = f"{OPX}/morning_{ds}_{tag}.csv.gz"
    if not os.path.exists(f):
        return None
    out = {}
    with gzip.open(f, "rt", newline="") as fh:
        for r in csv.DictReader(fh):
            s = (r.get("sym") or "").strip()
            if s:
                out[s] = dict(px=fnum(r.get("entry")), pc=fnum(r.get("pc_real")), gap=fnum(r.get("gap_real")))
    return out


def angel_rows(ds, tag):
    f = f"{AP}/angel_{ds}_{tag}.csv.gz"
    if not os.path.exists(f):
        return None
    with gzip.open(f, "rt", newline="") as fh:
        return {r["sym"]: {k: fnum(r.get(k)) for k in ("ltp", "open", "close")} for r in csv.DictReader(fh)}


def q(v, p):
    v = sorted(v)
    return v[min(len(v) - 1, int(p * len(v)))] if v else float("nan")


def diff_line(d):
    if not d:
        return "no stock to compare"
    n = len(d)
    return (f"{n} stocks: within 0.05% {sum(x <= 0.05 for x in d) / n:.0%}, 0.2% {sum(x <= 0.2 for x in d) / n:.0%}, "
            f"1% {sum(x <= 1 for x in d) / n:.0%} | median {q(d, 0.5):.3f}%, 90% {q(d, 0.9):.3f}%, worst {max(d):.2f}%")


def top10(px, pc, syms):
    g = {s: (px[s] / pc[s] - 1) * 100 for s in syms if px.get(s, 0) > 0 and pc.get(s, 0) > 0}
    return [s for s, v in sorted(g.items(), key=lambda kv: -kv[1]) if 1.0 <= v <= 4.0][:10]


def compare(days=20):
    dates = sorted({os.path.basename(f)[6:16] for f in glob.glob(f"{AP}/angel_*_0906.csv.gz")})[-days:]
    if not dates:
        return print("nothing recorded yet (data/angelpre is empty)")
    pool = {}
    print(f"ANGEL ONE vs KITE - {len(dates)} day(s): {', '.join(dates)}")
    for ds in dates:
        print(f"\n{ds}")
        for atag, ktag, label in (("0906", "early", "9:06 pre-open"), ("0911", "main", "9:11 after the auction")):
            K, A = kite_rows(ds, ktag), angel_rows(ds, atag)
            if not K or not A:
                print(f"  {label}: " + ("no Kite rows (no Kite login that day?)" if not K else "no Angel One record"))
                continue
            both = [s for s in K if s in A and K[s]["px"] > 0]
            best, best_n = "open", -1
            for fld in ("open", "ltp"):
                d = [abs(A[s][fld] / K[s]["px"] - 1) * 100 for s in both if A[s][fld] > 0]
                pool.setdefault((label, fld), []).extend(d)
                near = sum(x <= 0.05 for x in d)
                if near > best_n:
                    best, best_n = fld, near
                print(f"  {label}, Angel One {fld} vs Kite: {diff_line(d)}" + (f" ({len(both) - len(d)} with no {fld})"
                                                                            if len(both) > len(d) else ""))
            pcs = [abs(A[s]["close"] / K[s]["pc"] - 1) * 100 for s in both if A[s]["close"] > 0 and K[s]["pc"] > 0]
            if atag == "0906" and pcs:
                print(f"  previous close, Angel One vs Kite: {sum(x <= 0.01 for x in pcs)} of {len(pcs)} equal (0.01%)")
            tk = top10({s: K[s]["px"] for s in both}, {s: K[s]["pc"] for s in both}, both)
            ta = top10({s: A[s][best] for s in both}, {s: K[s]["pc"] for s in both}, both)
            print(f"  top 10 gap-ups 1-4% (Angel One's {best}): {len(set(tk) & set(ta))} of {len(tk)} the same"
                  + (f"; Kite's best {tk[0]}, Angel One's best {ta[0] if ta else '-'}" if tk else ""))
    print("\nALL DAYS")
    for (label, fld), d in pool.items():
        print(f"  {label}, Angel One {fld}: {diff_line(d)}")


def status():
    fs = sorted(glob.glob(f"{AP}/angel_*.json"))
    if not fs:
        return print("angel_pre: nothing recorded yet")
    for f in fs[-15:]:
        try:
            S = json.load(open(f))
        except Exception:
            continue
        print(f"{S.get('date')}: " + " | ".join(
            f"{tag} " + (f"{x.get('got', 0)}/{x.get('asked', 0)} in {x.get('secs', 0):.0f}s, open {x.get('open_set', 0)}"
                         + (f", {x['n_errors']} err" if x.get("n_errors") else "") if "got" in x else x.get("skipped", "-"))
            for tag, x in ((t, S.get(t) or {}) for t, _ in SNAPS)))


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "status"
    if cmd == "record":
        record()
    elif cmd == "compare":
        compare(next((int(a[5:]) for a in sys.argv[2:] if a.startswith("days=") and a[5:].isdigit()), 20))
    else:
        status()
