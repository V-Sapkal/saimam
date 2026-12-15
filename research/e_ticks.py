"""research/e_ticks.py - the seconds before every jump and drop, from the tick recorder (Kite's live stream).
  python3 research/e_ticks.py /home/claude/mirror [YYYY-MM-DD ...]
1. A per-second panel per instrument, 9:15:00-15:30:00: mid price, traded quantity, waiting buyers / sellers, top-5
   book, best bid / ask with their quantities, the biggest trade, updates. Read straight from the raw Kite frames.
2. Jumps and drops: the mid price moves >= 0.5% within 60 s (first crossing; then 10 min quiet for that stock).
   For each one, what the order book, the trades, the stock's own move and the NIFTY future did in the 5-120 s
   BEFORE the move started, signed by the move's direction, against the same numbers at every other second.
3. Can it be traded: every 5 s, each signal -> in 2 s later crossing the spread (buy at the ask / sell at the bid),
   out 30 / 60 / 300 s later crossing it again, minus Angel One charges at SIZE. Thresholds are chosen on the
   morning (to 12:30) and judged on the afternoon; with more days, on days never used to choose.
A GUESS until it holds on days it was not built on."""
import glob
import json
import os
import sys
from datetime import datetime, timedelta, timezone

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "tools"))
import tick_rec as TR  # noqa: E402
import panel as PN  # noqa: E402

IST = timezone(timedelta(hours=5, minutes=30))
SIZE = 150_000
T0, NS = 9 * 3600 + 15 * 60, 22_500                     # 9:15:00 .. 15:30:00, one slot a second
DEPTH = np.dtype([("q", ">u4"), ("p", ">u4"), ("n", ">u2"), ("x", ">u2")])
FULL = np.dtype([("tok", ">u4"), ("ltp", ">u4"), ("ltq", ">u4"), ("atp", ">u4"), ("vol", ">u4"), ("tbq", ">u4"),
                 ("tsq", ">u4"), ("o", ">u4"), ("h", ">u4"), ("l", ">u4"), ("c", ">u4"), ("ltt", ">u4"),
                 ("oi", ">u4"), ("oih", ">u4"), ("oil", ">u4"), ("ext", ">u4"), ("d", DEPTH, (10,))])
assert FULL.itemsize == 184
FIELDS = ("ltp", "mid", "vol", "tbq", "tsq", "b1", "a1", "b1q", "a1q", "bq5", "aq5", "maxq", "upd")


QUOTE = np.dtype([("tok", ">u4"), ("ltp", ">u4"), ("ltq", ">u4"), ("atp", ">u4"), ("vol", ">u4"), ("tbq", ">u4"),
                  ("tsq", ">u4"), ("o", ">u4"), ("h", ">u4"), ("l", ">u4"), ("c", ">u4")])
assert QUOTE.itemsize == 44
BOOK = ("b1", "a1", "b1q", "a1q", "bq5", "aq5")


def day_panel(lab, ds, cache=None, only=None):
    """-> dict field -> float32 [n, NS], plus 'syms' (n), 'toks' (n). Cached as an .npz next to the tick files.
    Full (184-byte) updates fill every field; quote-mode (44-byte, tick_rec 1.2's wider list after 9:30) updates fill
    price / volume / buyers / sellers and leave the book empty (not carried over from an older full update).
    only: a set of tokens (fewer instruments, less memory; then not cached)."""
    cache = cache or (f"{lab}/ticks/{ds}/panel_1s.npz" if only is None else None)
    files = sorted(glob.glob(f"{lab}/ticks/{ds}/ticks_*.bin.gz"))
    if cache and os.path.exists(cache) and os.path.getmtime(cache) > max(os.path.getmtime(f) for f in files):
        z = np.load(cache, allow_pickle=False)
        return {k: z[k] for k in z.files}
    meta = json.load(open(f"{lab}/ticks/{ds}/meta.json"))
    toks = np.array(sorted(int(k) for k in meta["tokens"] if only is None or int(k) in only), np.int64)
    row = {t: i for i, t in enumerate(toks)}
    n = len(toks)
    day0 = datetime.strptime(ds, "%Y-%m-%d").replace(tzinfo=IST).timestamp()
    P = {f: np.full((n, NS), np.nan, np.float32) for f in FIELDS}
    P["upd"][:] = 0
    P["maxq"][:] = 0
    for f in files:
        full, fms, idx, ims, quo, qms = [], [], [], [], [], []
        for ms, frame in TR.records(f):
            for p in TR.packets(frame):
                if len(p) == 184:
                    full.append(p)
                    fms.append(ms)
                elif len(p) == 44:
                    quo.append(p)
                    qms.append(ms)
                elif len(p) in (28, 32):
                    idx.append(p[:28])
                    ims.append(ms)
        if quo:                                                          # quote mode: no book (-1 = none, made NaN below)
            a = np.frombuffer(b"".join(quo), QUOTE)
            ms = np.array(qms, np.int64)
            sec = (ms // 1000 - int(day0)) - T0
            ok = (sec >= 0) & (sec < NS) & np.isin(a["tok"].astype(np.int64), toks)
            a, sec = a[ok], sec[ok]
            if len(a):
                r = np.array([row[int(t)] for t in a["tok"]], np.int64)
                key = r * NS + sec
                order = np.argsort(key, kind="stable")
                key, a, r, sec = key[order], a[order], r[order], sec[order]
                last = np.r_[key[1:] != key[:-1], True]
                first = np.r_[True, key[1:] != key[:-1]]
                grp = np.cumsum(first) - 1
                cnt = np.bincount(grp)
                mq = np.zeros(cnt.size)
                np.maximum.at(mq, grp, a["ltq"].astype(np.float64))
                Lq = a[last]
                rr, ss = r[last], sec[last]
                for k, v in {"ltp": Lq["ltp"] / 100.0, "mid": Lq["ltp"] / 100.0, "vol": Lq["vol"], "tbq": Lq["tbq"],
                             "tsq": Lq["tsq"], "maxq": mq, "upd": cnt}.items():
                    P[k][rr, ss] = v
                for k in BOOK:
                    P[k][rr, ss] = -1.0
        if full:
            a = np.frombuffer(b"".join(full), FULL)
            ms = np.array(fms, np.int64)
            sec = (ms // 1000 - int(day0)) - T0
            ok = (sec >= 0) & (sec < NS) & np.isin(a["tok"].astype(np.int64), toks)
            a, sec = a[ok], sec[ok]
            if not len(a):
                full = []
        if full:
            r = np.array([row[int(t)] for t in a["tok"]], np.int64)
            key = r * NS + sec
            order = np.argsort(key, kind="stable")
            key, a, r, sec = key[order], a[order], r[order], sec[order]
            last = np.r_[key[1:] != key[:-1], True]                   # the last update of each (instrument, second)
            first = np.r_[True, key[1:] != key[:-1]]
            grp = np.cumsum(first) - 1
            cnt = np.bincount(grp)
            mq = np.zeros(cnt.size)
            np.maximum.at(mq, grp, a["ltq"].astype(np.float64))
            L = a[last]
            rr, ss = r[last], sec[last]
            b1, a1 = L["d"]["p"][:, 0] / 100.0, L["d"]["p"][:, 5] / 100.0
            mid = np.where((b1 > 0) & (a1 > 0) & (a1 >= b1), (b1 + a1) / 2, L["ltp"] / 100.0)
            vals = {"ltp": L["ltp"] / 100.0, "mid": mid, "vol": L["vol"], "tbq": L["tbq"], "tsq": L["tsq"],
                    "b1": b1, "a1": a1, "b1q": L["d"]["q"][:, 0], "a1q": L["d"]["q"][:, 5],
                    "bq5": L["d"]["q"][:, :5].sum(1), "aq5": L["d"]["q"][:, 5:].sum(1), "maxq": mq, "upd": cnt}
            for k, v in vals.items():
                P[k][rr, ss] = v
        if idx:
            b = np.frombuffer(b"".join(idx), np.dtype([("tok", ">u4"), ("ltp", ">u4"), ("h", ">u4"), ("l", ">u4"),
                                                       ("o", ">u4"), ("c", ">u4"), ("chg", ">u4")]))
            ms = np.array(ims, np.int64)
            sec = (ms // 1000 - int(day0)) - T0
            ok = (sec >= 0) & (sec < NS) & np.isin(b["tok"].astype(np.int64), toks)
            for t, s, px in zip(b["tok"][ok], sec[ok], b["ltp"][ok]):
                i = row[int(t)]
                P["ltp"][i, s] = P["mid"][i, s] = px / 100.0
                P["upd"][i, s] += 1
    for k in FIELDS:                                                       # carry the last value forward
        if k in ("upd", "maxq"):
            continue
        v = P[k]
        m = np.isfinite(v)
        ix = np.where(m, np.arange(NS)[None, :], 0)
        np.maximum.accumulate(ix, axis=1, out=ix)
        P[k] = np.where(np.arange(NS)[None, :] >= np.argmax(m, axis=1)[:, None], v[np.arange(v.shape[0])[:, None], ix], np.nan)
    for k in BOOK:                                                         # quote-mode seconds: no book
        P[k][P[k] < 0] = np.nan
    P["syms"] = np.array([meta["tokens"][str(t)] for t in toks])
    P["toks"] = toks
    if cache:
        np.savez(cache, **P)
    return P


def events(mid, move=0.005, win=60, quiet=600, start=300, end=NS - 300):
    """first second each stock's mid has moved >= move vs `win` s earlier; then `quiet` s skipped. -> [(i, t0, t1, sign)]"""
    out = []
    r = mid[:, win:] / mid[:, :-win] - 1
    for i in range(mid.shape[0]):
        t = start
        x = r[i]
        while True:
            hit = np.where(np.abs(x[t - win if t - win > 0 else 0:end - win]) >= move)[0]
            if not hit.size:
                break
            t1 = hit[0] + (t - win if t - win > 0 else 0) + win          # the second the threshold is crossed
            if t1 >= end:
                break
            sgn = np.sign(x[t1 - win])
            t0 = t1 - win                                              # the window's start: no look at the path
            out.append((i, t0, t1, int(sgn)))
            t = t1 + quiet
            if t >= end:
                break
    return out


def features(P, nifty_row):
    """features at every second, using data up to that second only. -> dict name -> [n, NS] float32"""
    mid = P["mid"].astype(np.float64)
    F = {}
    for k in (5, 15, 30, 60, 120):
        F[f"ret_{k}s"] = (mid / np.roll(mid, k, axis=1) - 1).astype(np.float32)
        F[f"ret_{k}s"][:, :k] = np.nan
    if nifty_row is not None:
        for k in (5, 15, 30, 60):
            F[f"nifty_{k}s"] = np.broadcast_to(F[f"ret_{k}s"][nifty_row], mid.shape).astype(np.float32)
    tbq, tsq = P["tbq"].astype(np.float64), P["tsq"].astype(np.float64)
    F["queue"] = np.log((tbq + 1) / (tsq + 1)).astype(np.float32)
    for k in (15, 60):
        F[f"queue_chg_{k}s"] = (F["queue"] - np.roll(F["queue"], k, axis=1)).astype(np.float32)
    F["book5"] = np.log((P["bq5"] + 1.0) / (P["aq5"] + 1.0)).astype(np.float32)
    F["book5_30s"] = rolling_mean(F["book5"], 30)
    F["best"] = ((P["b1q"] - P["a1q"]) / (P["b1q"] + P["a1q"] + 1.0)).astype(np.float32)
    # order-flow imbalance at the best level (Cont-Kukanov-Stoikov), per second, summed over k s, / typical depth
    b1, a1, bq, aq = P["b1"], P["a1"], P["b1q"].astype(np.float64), P["a1q"].astype(np.float64)
    pb, pa, pbq, paq = (np.roll(x, 1, axis=1) for x in (b1, a1, bq, aq))
    e = np.where(b1 >= pb, bq, 0) - np.where(b1 <= pb, pbq, 0) - np.where(a1 <= pa, aq, 0) + np.where(a1 >= pa, paq, 0)
    e[:, 0] = 0
    e = np.nan_to_num(e)
    depth = np.nanmedian(np.where(bq + aq > 0, (bq + aq) / 2, np.nan), axis=1, keepdims=True) + 1
    for k in (5, 30):
        F[f"ofi_{k}s"] = (rolling_sum(e, k) / depth).astype(np.float32)
    vol = P["vol"].astype(np.float64)
    trd = np.diff(np.nan_to_num(vol), axis=1, prepend=np.nan_to_num(vol[:, :1]))
    trd[trd < 0] = 0
    base = np.nanmedian(np.where(trd > 0, trd, np.nan), axis=1, keepdims=True) + 1
    for k in (10, 60):
        F[f"traded_{k}s"] = (rolling_sum(trd, k) / (base * k)).astype(np.float32)
    F["big_trade_30s"] = (rolling_max(P["maxq"].astype(np.float64), 30) / base).astype(np.float32)
    # signed trade flow: a second's traded quantity counts as buying if the last trade was at or above the previous ask,
    # selling if at or below the previous bid, else by the tick test against the previous mid
    ltp, pmid = P["ltp"].astype(np.float64), np.roll(P["mid"].astype(np.float64), 1, axis=1)
    sgn = np.where(ltp >= pa, 1.0, np.where(ltp <= pb, -1.0, np.sign(ltp - pmid)))
    flow = np.nan_to_num(trd * sgn)
    for k in (10, 60):
        F[f"flow_{k}s"] = (rolling_sum(flow, k) / (base * k)).astype(np.float32)
    F["spread"] = ((P["a1"] - P["b1"]) / P["mid"]).astype(np.float32)
    F["updates_30s"] = rolling_sum(P["upd"].astype(np.float64), 30).astype(np.float32)
    return F


def rolling_sum(x, k):
    c = np.cumsum(np.nan_to_num(x), axis=1)
    out = c - np.concatenate([np.zeros((x.shape[0], k)), c[:, :-k]], axis=1)
    return out


def rolling_mean(x, k):
    return (rolling_sum(x, k) / k).astype(np.float32)


def rolling_max(x, k):
    out = np.copy(x)
    for j in range(1, k):
        out[:, j:] = np.fmax(out[:, j:], x[:, :-j])
    return out


DIRECTIONAL = ("ret_5s", "ret_15s", "ret_30s", "ret_60s", "ret_120s", "nifty_5s", "nifty_15s", "nifty_30s", "nifty_60s",
               "queue", "queue_chg_15s", "queue_chg_60s", "book5", "book5_30s", "best", "ofi_5s", "ofi_30s",
               "flow_10s", "flow_60s")
UNSIGNED = ("traded_10s", "traded_60s", "big_trade_30s", "spread", "updates_30s")


def study(P, F, ev, stocks, out, last=NS):
    """what each feature looked like 5-120 s before the moves started, against all other seconds"""
    rng = np.random.default_rng(0)
    pr = lambda s: out.write(s + "\n") or print(s, flush=True)
    pr(f"\n{len(ev)} jumps / drops of 0.5% in 60 s (features at the 60-s window's start, minus the lag) ({sum(1 for e in ev if e[3] > 0)} up, {sum(1 for e in ev if e[3] < 0)} down) "
       f"in {len(stocks)} stocks")
    ctl_i = rng.choice(stocks, 20000)
    ctl_t = rng.integers(400, max(last - 400, 401), 20000)
    for lag in (5, 30, 120):
        pr(f"  {lag:3d} s before the move started (feature x the move's direction; z = how unusual vs all seconds):")
        rows = []
        for nm in DIRECTIONAL + UNSIGNED:
            if nm not in F:
                continue
            f = F[nm]
            ev_v = np.array([f[i, t0 - lag] * (s if nm in DIRECTIONAL else 1) for i, t0, t1, s in ev if t0 - lag >= 0])
            ctl = f[ctl_i, ctl_t]
            ctl = ctl[np.isfinite(ctl)]
            ev_v = ev_v[np.isfinite(ev_v)]
            if len(ev_v) < 10 or not len(ctl):
                continue
            if nm in DIRECTIONAL:                                       # vs random signs: mean 0
                z = ev_v.mean() / (np.abs(ctl).std() / np.sqrt(len(ev_v)) + 1e-12)
                agree = (ev_v > 0).mean() * 100
                rows.append((abs(z), f"    {nm:14s} z {z:+6.2f}  points the move's way {agree:4.1f}% of the time"))
            else:
                z = (ev_v.mean() - ctl.mean()) / (ctl.std() / np.sqrt(len(ev_v)) + 1e-12)
                rows.append((abs(z), f"    {nm:14s} z {z:+6.2f}  median {np.median(ev_v):.4g} vs {np.median(ctl):.4g} usually"))
        for _, s in sorted(rows, reverse=True):
            pr(s)


def tradable(P, F, stocks, out, split_sec=(12 * 3600 + 30 * 60) - T0, lat=2, last=NS):
    """every 5 s: in at t+lat crossing the spread, out at t+lat+h crossing it; net after charges. Train morning, judge afternoon."""
    pr = lambda s: out.write(s + "\n") or print(s, flush=True)
    chg = float(PN.charges(SIZE, SIZE) / SIZE)
    ts = np.arange(300, last - 400, 5)
    if split_sec >= ts[-1]:                                            # a part day: train on the first 60%
        split_sec = ts[int(len(ts) * 0.6)]
    b1, a1 = P["b1"].astype(np.float64), P["a1"].astype(np.float64)
    pr(f"\ncan it be traded (in {lat} s after the signal crossing the spread, out crossing it again, charges {chg * 100:.3f}% at Rs{SIZE:,}):")
    for h in (30, 60, 300):
        ti, tx = ts + lat, ts + lat + h
        long_r = b1[np.ix_(stocks, tx)] / a1[np.ix_(stocks, ti)] - 1 - chg        # buy the ask, sell the bid later
        short_r = 1 - a1[np.ix_(stocks, tx)] / b1[np.ix_(stocks, ti)] - chg
        mid_r = P["mid"][np.ix_(stocks, tx)] / P["mid"][np.ix_(stocks, ti)] - 1
        morning = ts < split_sec
        res = []
        for nm in DIRECTIONAL:
            if nm not in F:
                continue
            x = F[nm][np.ix_(stocks, ts)]
            ok = np.isfinite(x) & np.isfinite(long_r) & np.isfinite(short_r)
            for side in (+1, -1):                                          # follow the feature, or fade it
                z = side * x
                for q in (0.95, 0.99):
                    thr = np.nanquantile(np.abs(z[:, morning]), q)
                    for part, m in (("morning", morning), ("afternoon", ~morning)):
                        go_l = ok & (z >= thr) & m[None, :]
                        go_s = ok & (z <= -thr) & m[None, :]
                        r = np.r_[long_r[go_l], short_r[go_s]]
                        g = np.r_[mid_r[go_l], -mid_r[go_s]]
                        if part == "morning":
                            tr = (r.mean() if len(r) else np.nan, len(r), g.mean() if len(g) else np.nan)
                        else:
                            res.append((tr[0], nm, side, q, tr, (r.mean() if len(r) else np.nan, len(r),
                                                                 g.mean() if len(g) else np.nan, PN.tstat(r))))
        res.sort(key=lambda z: -np.nan_to_num(z[0], nan=-9))
        pr(f"  hold {h} s: best 6 on the morning -> the afternoon (net % a trade; gross = mid to mid):")
        for _, nm, side, q, tr, te in res[:6]:
            pr(f"    {'follow' if side > 0 else 'fade  '} {nm:14s} top {100 - q * 100:.0f}%: morning net {tr[0] * 100:+.3f}% "
               f"(gross {tr[2] * 100:+.3f}%, {tr[1]}) | afternoon net {te[0] * 100:+.3f}% (gross {te[2] * 100:+.3f}%, "
               f"{te[1]}, t {te[3]:+.1f})")
        best_gross = max((abs(np.nan_to_num(z[5][2])) for z in res), default=0)
        pr(f"  hold {h} s: the biggest afternoon gross move of any signal: {best_gross * 100:.3f}% a trade "
           f"(the round trip costs {chg * 100:.3f}% + the spread twice)")


def main():
    mirror = sys.argv[1] if len(sys.argv) > 1 else "/home/claude/mirror"
    lab = f"{mirror}/data/lab"
    days = sys.argv[2:] or sorted(os.path.basename(d) for d in glob.glob(f"{lab}/ticks/20*"))
    os.makedirs("/home/claude/results", exist_ok=True)
    out = open("/home/claude/results/e_ticks.txt", "a")
    for ds in days:
        P = day_panel(lab, ds)
        syms = list(P["syms"])
        nifty = next((i for i, s in enumerate(syms) if s.startswith("NFO:NIFTY") and "BANK" not in s and "DEC" in s), None)
        stocks = np.array([i for i, s in enumerate(syms) if s.startswith("NSE:") and s not in TR.INDICES
                           and np.isfinite(P["mid"][i]).sum() > 3600])
        upd = P["upd"][stocks].sum(0)
        last = int(np.where(upd > 0)[0].max()) if (upd > 0).any() else 0
        out.write(f"\n===== {ds}: {len(stocks)} stocks, seconds recorded to {T0 // 3600 + (T0 % 3600 + last) // 3600}:"
                  f"{(T0 % 3600 + last) // 60 % 60:02d}\n")
        print(f"===== {ds}: {len(stocks)} stocks with ticks, data to second {last} after 9:15", flush=True)
        F = features(P, nifty)
        ev = [e for e in events(P["mid"][stocks].astype(np.float64), end=min(NS - 300, last - 120))]
        ev = [(stocks[i], t0, t1, s) for i, t0, t1, s in ev]
        study(P, F, ev, stocks, out, last)
        tradable(P, F, stocks, out, last=last)


if __name__ == "__main__":
    main()
