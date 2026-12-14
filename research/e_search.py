"""research/e_search.py - the big honest search: thousands of simple intraday rules on the most liquid stocks with a
realistic cost model, chosen on the first 60% of days and judged on the last 40% (never used to choose).
  python3 research/e_search.py /home/claude/mirror [spreads.csv] [--top 100] [--size 150000]
A rule = (decision time, signal, follow/fade, top k, minimum signal, exit). At the decision candle's close the stocks
are ranked by the signal (only data up to that close); in at the next candle's open; out at the stop (stop first; a gap
past it fills at the open) or at the exit time. Net = gross - Angel One charges at SIZE - half-spread x (2, +1 on stops).
Prints the 25 best rules on the train days and how the same rules did on the unseen days, plus how many of the top
rules stayed positive (by luck alone about half would)."""
import argparse
import itertools
import time

import numpy as np

import panel as PN
from e_cost import liquid

DEC = {"9:20": 1, "9:30": 3, "9:45": 5, "10:15": 11, "11:15": 23, "12:15": 35, "13:15": 47, "14:15": 59}
EXITS = {"15:10": 70, "+30m": 6, "+60m": 12}          # absolute bar, or bars after the entry
STOPS = (0.01, 0.02, 0.05)


def path_exit(O, H, L, C, e, x_abs, stop, side):
    """vectorized over [n, d]: in at O[:, :, e], out at the stop or at C[:, :, x_abs] -> (gross, stopped)"""
    E = O[:, :, e]
    Hs, Ls = H[:, :, e:x_abs + 1], L[:, :, e:x_abs + 1]
    Os = O[:, :, e:x_abs + 1]
    if side < 0:
        lvl = E * (1 + stop)
        hit = Hs >= lvl[:, :, None]
    else:
        lvl = E * (1 - stop)
        hit = Ls <= lvl[:, :, None]
    hit = np.where(np.isnan(Hs), False, hit)
    any_hit = hit.any(2)
    j = np.argmax(hit, axis=2)
    o_j = np.take_along_axis(Os, j[:, :, None], 2)[:, :, 0]
    if side < 0:
        stop_px = np.where(np.isfinite(o_j), np.maximum(o_j, lvl), lvl)
    else:
        stop_px = np.where(np.isfinite(o_j), np.minimum(o_j, lvl), lvl)
    cx = C[:, :, x_abs]
    if np.isnan(cx).any():                                   # a missing exit candle: the last close before it
        cc = C[:, :, e:x_abs + 1]
        fin = np.isfinite(cc)
        lb = np.where(fin.any(2), cc.shape[2] - 1 - np.argmax(fin[:, :, ::-1], axis=2), 0)
        cx = np.where(np.isfinite(cx), cx, np.take_along_axis(cc, lb[:, :, None], 2)[:, :, 0])
    X = np.where(any_hit, stop_px, cx)
    g = side * (X / E - 1)
    return g, any_hit


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("mirror", nargs="?", default="/home/claude/mirror")
    ap.add_argument("spreads", nargs="?", default="")
    ap.add_argument("--top", type=int, default=100)
    ap.add_argument("--size", type=float, default=150_000)
    ap.add_argument("--split", type=float, default=0.6)
    a = ap.parse_args()
    t0 = time.time()
    P = PN.load(a.mirror)
    stocks = np.array([k for k, s in enumerate(P.syms) if not any(x in s for x in ("BEES", "NIFTY", "ETF", "LIQUID"))])
    lq, tv = liquid(P, a.top, rows=stocks)
    sel = lq.any(1)
    rows = stocks[sel]
    lq = lq[sel]
    O, H, L, C, V = (np.asarray(getattr(P, k)[rows], np.float32) for k in "OHLCV")
    n, d = C.shape[:2]
    split = int(d * a.split)
    hs = np.full(n, 0.0003, np.float32)
    if a.spreads:
        import csv
        m = {r["sym"]: float(r["half_spread"]) for r in csv.DictReader(open(a.spreads))}
        hs = np.array([m.get(P.syms[k], 0.0005) for k in rows], np.float32)
    chg = float(PN.charges(a.size, a.size) / a.size)
    fin = np.isfinite(C)
    lastb = np.where(fin.any(2), 74 - np.argmax(fin[:, :, ::-1], axis=2), 0)
    dayc = np.where(fin.any(2), np.take_along_axis(C, lastb[:, :, None], 2)[:, :, 0], np.nan)
    prevc = np.concatenate([np.full((n, 1), np.nan, np.float32), dayc[:, :-1]], axis=1)
    cumv = np.nancumsum(V, axis=2)
    typ = (H + L + C) / 3
    vwap = np.nancumsum(typ * V, axis=2) / np.maximum(cumv, 1)
    # the same-bar cumulative volume, averaged over the 20 days before (no look-ahead)
    avgcv = np.full_like(cumv, np.nan)
    cs = np.cumsum(np.nan_to_num(cumv), axis=1)
    for dd in range(20, d):
        avgcv[:, dd] = (cs[:, dd - 1] - cs[:, dd - 21]) / 20
    nifty = P.idx.get("NIFTYBEES")
    nO = np.asarray(P.O[nifty], np.float32) if nifty is not None else None
    nC = np.asarray(P.C[nifty], np.float32) if nifty is not None else None
    print(f"{n} stocks (top {a.top} by turnover at some point), {d} days, unseen from {P.dates[split]}; charges "
          f"{chg * 100:.3f}% at Rs{a.size:,.0f} + half-spread (median {np.median(hs) * 100:.3f}%)", flush=True)
    results = []
    for (tn, b), (xn, xv) in itertools.product(DEC.items(), EXITS.items()):
        e = b + 1
        x_abs = 70 if xn == "15:10" else min(e + xv - 1, 70)
        if x_abs <= e:
            continue
        sig = {
            "ret_open": C[:, :, b] / O[:, :, 0] - 1,
            "gap": O[:, :, 0] / prevc - 1,
            "ret_15m": C[:, :, b] / C[:, :, max(b - 3, 0)] - 1,
            "ret_60m": C[:, :, b] / C[:, :, max(b - 12, 0)] - 1,
            "vwap_gap": C[:, :, b] / vwap[:, :, b] - 1,
            "vol_x": cumv[:, :, b] / avgcv[:, :, b] - 1,
            "range_pos": (C[:, :, b] - np.fmin.reduce(L[:, :, :b + 1], axis=2)) /
                         np.maximum(np.fmax.reduce(H[:, :, :b + 1], axis=2) - np.fmin.reduce(L[:, :, :b + 1], axis=2), 1e-6) - 0.5,
        }
        if nC is not None:
            nret = nC[:, b] / nO[:, 0] - 1
            sig["vs_nifty"] = sig["ret_open"] - nret[None, :]
        for side in (+1, -1):
            for stop in STOPS:
                g, stopped = path_exit(O, H, L, C, e, x_abs, stop, side)
                net = g - chg - hs[:, None] * (2 + stopped)
                ok = np.isfinite(net) & lq
                for sn, s in sig.items():
                    s = np.where(ok & np.isfinite(s), s, np.nan)
                    for direction in (+1, -1):                    # +1: the highest signal; -1: the lowest
                        z = direction * s
                        order = np.argsort(-np.nan_to_num(z, nan=-np.inf), axis=0)
                        for k in (1, 3, 5):
                            top = order[:k]
                            vals = np.take_along_axis(net, top, 0)
                            zt = np.take_along_axis(z, top, 0)
                            for q in (0.0, 0.5):                 # 0.5: only signals past the day's median of the top
                                thr = np.nanquantile(zt[:, :split], q) if q else -np.inf
                                use = np.isfinite(vals) & np.isfinite(zt) & (zt > thr)
                                dv = np.where(use, vals, 0).sum(0)
                                cnt = use.sum(0)
                                tr_days = np.arange(d) < split
                                r_tr = vals[:, tr_days][use[:, tr_days]]
                                r_te = vals[:, ~tr_days][use[:, ~tr_days]]
                                if len(r_tr) < 100 or len(r_te) < 50:
                                    continue
                                name = (f"{tn} {sn}{'+' if direction > 0 else '-'} {'follow' if side * direction > 0 else 'fade'}"
                                        f"{'(long)' if side > 0 else '(short)'} top{k} q{q:.1f} stop{stop:.0%} -> {xn}")
                                results.append((PN.tstat(r_tr), name, r_tr.mean() * a.size, len(r_tr),
                                                r_te.mean() * a.size, PN.tstat(r_te), len(r_te),
                                                dv[tr_days].sum() * a.size / tr_days.sum(),
                                                dv[~tr_days].sum() * a.size / (~tr_days).sum()))
        print(f"  {tn} exit {xn}: {len(results)} rules so far, {time.time() - t0:.0f} s", flush=True)
    results.sort(key=lambda r: -r[0])
    print(f"\n{len(results)} rules. The 25 best on the train days -> the same rules on the unseen days:")
    print(f"{'rule':72s} {'train Rs/tr':>11s} {'t':>6s} {'n':>5s} | {'UNSEEN Rs/tr':>12s} {'t':>6s} {'n':>5s} | Rs/day tr / unseen")
    for r in results[:25]:
        print(f"{r[1]:72s} {r[2]:+11.0f} {r[0]:+6.2f} {r[3]:5d} | {r[4]:+12.0f} {r[5]:+6.2f} {r[6]:5d} | {r[7]:+7.0f} / {r[8]:+7.0f}")
    top = results[:100]
    pos = sum(1 for r in top if r[4] > 0)
    t2 = sum(1 for r in top if r[5] > 2)
    print(f"\nof the top 100 train rules: {pos} positive on the unseen days, {t2} with unseen t > 2 "
          f"(no edge at all would give ~50 and ~2)")
    allpos_tr = sum(1 for r in results if r[2] > 0)
    print(f"all rules: {allpos_tr} of {len(results)} make money after costs on the train days; "
          f"{sum(1 for r in results if r[4] > 0)} on the unseen days; time {time.time() - t0:.0f} s")


if __name__ == "__main__":
    main()
