"""The gap-up short on BIG stocks (top 100-500 by turnover): Angel One rarely refuses these (no caution lists), so it
could run when the money AI's small-cap picks are refused. Short at the 9:15 auction price (a pre-open order),
grid of exits, honest split: choose on the first 60% of days, judge on the last 40% (never chosen on).
Costs at Rs1.5 lakh in total (Rs30k x 5, shared by the day's k legs): Angel One charges + the stock's measured
half-spread on market exits (time exit 1x, stop 2x), a resting target pays none but must trade 0.02% through.
Usage: python3 e_t200.py MIRROR SPREADS.csv"""
import csv
import itertools
import sys

import numpy as np

import panel as PN
from e_cost import liquid

TOTAL = 150_000
STOPS, TGTS, OUTS = (0.015, 0.02, 0.03, 0.05), (0.0, 0.015, 0.02, 0.03), ((8, "10:00"), (20, "11:00"), (56, "14:00"), (70, "15:10"))


def paths(O, H, L, C, picks):
    """per pick: bars 0..70 of (H/e, L/e, C/e) and the bar opens / e (for gaps through a stop)"""
    out = []
    for d, s in picks:
        e = O[s, d, 0]
        out.append((d, s, e, O[s, d, :71] / e, H[s, d, :71] / e, L[s, d, :71] / e, C[s, d, :71] / e))
    return out


def trade(p, stop, tgt, last):
    """short: returns (gross move as a fraction, exit kind: 0 time, 1 stop, 2 target)"""
    d, s, e, o, h, l, c = p
    sp, tp = 1 + stop, 1 - tgt
    for b in range(last + 1):
        if not np.isfinite(h[b]):
            continue
        if h[b] >= sp:
            return 1 - max(o[b], sp) if np.isfinite(o[b]) else 1 - sp, 1
        if tgt > 0 and l[b] <= tp * (1 - 0.0002):
            return tgt, 2
    cc = c[:last + 1]
    x = cc[np.isfinite(cc)][-1] if np.isfinite(cc).any() else np.nan
    return 1 - x, 0


def evaluate(P, picks_by_day, k, hs, split, stop, tgt, last, cache):
    leg = TOTAL / k
    ch = PN.charges(leg, leg) / leg
    res = {"train": [], "test": []}
    for d, plist in picks_by_day.items():
        tot = 0.0
        for p in plist[:k]:
            key = (p[0], p[1], stop, tgt, last)
            if key not in cache:
                cache[key] = trade(p, stop, tgt, last)
            g, kind = cache[key]
            if not np.isfinite(g):
                continue
            cost = ch + hs[p[1]] * (1 if kind == 0 else 2 if kind == 1 else 0)
            tot += (g - cost) * leg
        res["train" if d < split else "test"].append((d, tot))
    return res


def stats(rows):
    if len(rows) < 20:
        return None
    v = np.array([x[1] for x in rows])
    return dict(n=len(v), mean=v.mean(), t=PN.tstat(v), win=(v > 0).mean())


def main():
    P = PN.load(sys.argv[1])
    stocks = np.array([k for k, s in enumerate(P.syms) if not any(x in s for x in ("BEES", "NIFTY", "ETF", "LIQUID", "GOLD"))])
    tops = (100, 200, 300, 500)
    liq_all, _ = liquid(P, max(tops), rows=stocks)
    sel = liq_all.any(1)
    keep = stocks[sel]
    O, H, L, C = (np.asarray(getattr(P, x)[keep], np.float32) for x in "OHLC")
    liqs = {t: liquid(P, t, rows=stocks)[0][sel] for t in tops}
    m = {r["sym"]: float(r["half_spread"]) for r in csv.DictReader(open(sys.argv[2]))}
    hs = np.array([m.get(P.syms[k], 0.0005) for k in keep])
    fin = np.isfinite(C)
    lastb = np.where(fin.any(2), 74 - np.argmax(fin[:, :, ::-1], axis=2), 0)
    dayc = np.where(fin.any(2), np.take_along_axis(C, lastb[:, :, None], 2)[:, :, 0], np.nan)
    prevc = np.concatenate([np.full((len(keep), 1), np.nan), dayc[:, :-1]], axis=1)
    gap = O[:, :, 0] / prevc - 1
    nd = len(P.days)
    split = int(nd * 0.6)
    print(f"{len(keep)} stocks ever in the top {max(tops)}; {nd} days; choose on {P.dates[1]}..{P.dates[split - 1]}, "
          f"judge on {P.dates[split]}..{P.dates[-1]}; Rs{TOTAL:,} a day shared by the legs")
    allres = []
    for top, thr, cap in itertools.product(tops, (0.02, 0.03, 0.04), (0.10,)):
        lq = liqs[top]
        pbd = {}
        for d in range(1, nd):
            g = np.where(lq[:, d] & (gap[:, d] > thr) & (gap[:, d] < cap) & np.isfinite(O[:, d, 0]), gap[:, d], -np.inf)
            idx = [s for s in np.argsort(-g)[:3] if np.isfinite(g[s])]
            if idx:
                pbd[d] = paths(O, H, L, C, [(d, s) for s in idx])
        cache = {}
        for k, stop, tgt, (last, lab) in itertools.product((1, 2, 3), STOPS, TGTS, OUTS):
            r = evaluate(P, pbd, k, hs, split, stop, tgt, last, cache)
            a, b = stats(r["train"]), stats(r["test"])
            if a and b:
                allres.append(dict(top=top, thr=thr, k=k, stop=stop, tgt=tgt, out=lab, tr=a, te=b, rows=r))
    print(f"{len(allres)} setups; positive on the choosing days: {sum(x['tr']['mean'] > 0 for x in allres)}; "
          f"on the judging days: {sum(x['te']['mean'] > 0 for x in allres)}")
    best = sorted(allres, key=lambda x: -x["tr"]["t"])[:15]
    print("\nthe 15 best by t on the choosing days -> the same on the judging days (Rs a trading day with a pick):")
    for x in best:
        print(f"  top{x['top']} gap>{x['thr']:.0%} k{x['k']} stop {x['stop']:.1%} target {x['tgt']:.1%} out {x['out']} | "
              f"choose n {x['tr']['n']} Rs{x['tr']['mean']:+.0f} t {x['tr']['t']:+.1f} win {x['tr']['win']:.0%} | "
              f"JUDGE n {x['te']['n']} Rs{x['te']['mean']:+.0f} t {x['te']['t']:+.1f} win {x['te']['win']:.0%}")
    te = np.array([x["te"]["mean"] for x in allres])
    print(f"\njudging days, all setups: median Rs{np.median(te):+.0f}, 25% Rs{np.percentile(te, 25):+.0f}, "
          f"75% Rs{np.percentile(te, 75):+.0f}; top-15-by-choosing median Rs{np.median([x['te']['mean'] for x in best]):+.0f}")
    for x in best[:3]:
        rows = x["rows"]["train"] + x["rows"]["test"]
        yrs = {}
        for d, v in rows:
            yrs.setdefault(str(P.dates[d])[:4], []).append(v)
        print(f"  by year, top{x['top']} gap>{x['thr']:.0%} k{x['k']} stop {x['stop']:.1%} tgt {x['tgt']:.1%} {x['out']}: " +
              ", ".join(f"{y} Rs{np.mean(v):+.0f} ({len(v)} days)" for y, v in sorted(yrs.items())))


if __name__ == "__main__":
    main()
