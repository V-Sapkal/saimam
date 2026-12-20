"""Lead 1: can we get a bigger order filled? (the user: "Anything we can do to increase order books per order")
The book is other traders' orders, so there are only three ways to get more than the best price holds:
  (a) sweep: take the next price levels too (real 5-level book from the raw Kite frames, at entry and at exit);
  (b) split: 3 slices at +0 / +10 / +30 s, each taking what the best price holds then (optimistic: it assumes our
      earlier slices did not move the price or use up those orders);
  (c) wait: a limit order at our own side's best price (buy at the bid / sell at the ask) for up to 30 s, filled
      only if the price trades through it (optimistic: then the whole order counts as filled).
Same moves as e_momo's main rule (1.5% in 60 s, stock spread <= 0.10%, out after 15 min). The exit always sweeps the
visible book for the amount filled. Angel One charges at each size. On 4 recorded days: a first look, not a proof.
Usage: python3 e_fill.py MIRROR"""
import json
import os
import sys
from datetime import datetime

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "tools"))
import tick_rec as TR  # noqa: E402
import e_ticks as ET  # noqa: E402
import panel  # noqa: E402

RES = "/home/claude/results"
SIZES = (10_000, 20_000, 30_000, 50_000, 100_000)
HOLD = 900


def books(lab, ds, toks):
    """raw full packets of these tokens -> {tok: (secs [n], bid p/q [n,5], ask p/q [n,5], ltp [n])}"""
    day0 = int(datetime.strptime(ds, "%Y-%m-%d").replace(tzinfo=ET.IST).timestamp())
    want = {int(t).to_bytes(4, "big") for t in toks}
    pk, ms = [], []
    for h in ("09", "10", "11", "12", "13", "14", "15"):
        f = f"{lab}/ticks/{ds}/ticks_{h}.bin.gz"
        if not os.path.exists(f):
            continue
        for m, fr in TR.records(f):
            for p in TR.packets(fr):
                if len(p) == 184 and p[:4] in want:
                    pk.append(p)
                    ms.append(m)
    out = {}
    if not pk:
        return out
    a = np.frombuffer(b"".join(pk), ET.FULL)
    sec = np.array(ms, np.int64) // 1000 - day0 - ET.T0
    for t in toks:
        k = np.flatnonzero(a["tok"] == t)
        if not len(k):
            continue
        k = k[np.argsort(sec[k], kind="stable")]
        d = a["d"][k]
        out[int(t)] = (sec[k], d["p"][:, :5] / 100.0, d["q"][:, :5].astype(float), d["p"][:, 5:] / 100.0,
                       d["q"][:, 5:].astype(float), a["ltp"][k] / 100.0)
    return out


def at(B, s):
    """the last book at or before second s (and not older than 5 s)"""
    secs = B[0]
    i = np.searchsorted(secs, s, side="right") - 1
    if i < 0 or s - secs[i] > 5:
        return None
    return B[1][i], B[2][i], B[3][i], B[4][i]


def sweep(prices, qtys, rupees):
    """walk the levels best first -> (average price, rupees filled)"""
    left, cost, shares = rupees, 0.0, 0.0
    for p, q in zip(prices, qtys):
        if not (p > 0 and q > 0):
            continue
        take = min(q, left / p)
        cost += take * p
        shares += take
        left -= take * p
        if left <= 1e-6:
            break
    return (cost / shares if shares else np.nan), rupees - max(left, 0.0)


def main():
    import pandas as pd
    lab = f"{sys.argv[1]}/data/lab"
    M = pd.read_csv(f"{RES}/momo_rows.csv")
    M = M[(M.thr == 1.5) & (M.W == 60) & (M.spread <= 0.10) & M.n900.notna()].copy()
    rows = []
    for ds, g in M.groupby("day"):
        meta = json.load(open(f"{lab}/ticks/{ds}/meta.json"))
        tok_of = {v[4:]: int(k) for k, v in meta["tokens"].items() if v.startswith("NSE:")}
        toks = sorted({tok_of[s] for s in g.sym if s in tok_of})
        BK = books(lab, ds, toks)
        for r in g.itertuples():
            B = BK.get(tok_of.get(r.sym, -1))
            if B is None:
                continue
            e, x, sg = int(r.t) + 2, int(r.t) + 2 + HOLD, int(r.sgn)
            E0, X0 = at(B, e), at(B, x)
            if E0 is None or X0 is None:
                continue
            bp, bq, ap, aq = E0
            xbp, xbq, xap, xaq = X0
            take_p, take_q = (ap, aq) if sg > 0 else (bp, bq)          # entry takes the other side
            out_p, out_q = (xbp, xbq) if sg > 0 else (xap, xaq)        # exit takes the other side then
            for S in SIZES:
                row = dict(day=ds, sym=r.sym, size=S)
                # (a) sweep at once
                pin, fin = sweep(take_p, take_q, S)
                # (b) 3 slices: +0 / +10 / +30 s at that second's best price and quantity
                got, cost = 0.0, 0.0
                for dt in (0, 10, 30):
                    Bt = at(B, e + dt)
                    if Bt is None:
                        continue
                    p1, q1 = (Bt[2][0], Bt[3][0]) if sg > 0 else (Bt[0][0], Bt[1][0])
                    if p1 > 0 and q1 > 0 and got < S:
                        t_rs = min(S - got, p1 * q1)
                        cost += t_rs
                        got += t_rs
                        row.setdefault("p_split_sh", 0.0)
                        row["p_split_sh"] += t_rs / p1
                # (c) wait at our own best price for 30 s
                lim = bp[0] if sg > 0 else ap[0]
                secs, ltp = B[0], B[5]
                w = (secs > e) & (secs <= e + 30)
                filled_c = bool(lim > 0 and w.any() and ((ltp[w] <= lim).any() if sg > 0 else (ltp[w] >= lim).any()))
                for lab_m, price, filled in (("sweep", pin, fin),
                                             ("split", (cost / row["p_split_sh"]) if row.get("p_split_sh") else np.nan, got),
                                             ("wait", lim if filled_c else np.nan, S if filled_c else 0.0)):
                    if not (np.isfinite(price) and filled > 0):
                        row[f"{lab_m}_fill"] = 0.0
                        continue
                    pout, fout = sweep(out_p, out_q, filled)
                    row[f"{lab_m}_fill"] = filled / S
                    if np.isfinite(pout) and fout >= filled * 0.999:
                        ch = float(panel.charges(filled, filled)) / filled * 100
                        row[f"{lab_m}_net"] = sg * (pout / price - 1) * 100 - ch
                        row[f"{lab_m}_rs"] = row[f"{lab_m}_net"] / 100 * filled
                rows.append(row)
        print(f"{ds}: {len(g)} moves, books for {len(BK)} stocks", flush=True)
    R = pd.DataFrame(rows)
    R.to_csv(f"{RES}/fill_rows.csv", index=False)
    print("\nper size: how much of the order fills and the result after charges (filled trades only; exit sweeps the book)")
    for S, G in R.groupby("size"):
        parts = []
        for m in ("sweep", "split", "wait"):
            fullfill = G[f"{m}_fill"] >= 0.999
            net = G.loc[fullfill, f"{m}_net"].dropna() if f"{m}_net" in G else pd.Series(dtype=float)
            allnet = G[f"{m}_net"].dropna() if f"{m}_net" in G else pd.Series(dtype=float)
            rs = G[f"{m}_rs"].dropna().mean() if f"{m}_rs" in G else np.nan
            parts.append(f"{m}: full fill {100 * fullfill.mean():.0f}%, net {net.mean():+.2f}% (n {len(net)}), "
                         f"any fill {allnet.mean():+.2f}% Rs{rs:+.0f}")
        print(f"  Rs{S:>7,} | " + " | ".join(parts))


if __name__ == "__main__":
    main()
