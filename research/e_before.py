"""What happens BEFORE a stock jumps or drops? (the user, 20 Dec 15:46: "Find the what happened before stocks shown jum and
drops for every stock we have at the that time of jump or drop and then compare that with other stocks and find the common
link like this thing happens every time of jumps or drops")
Tick recorder days (per-second panels). A jump / drop = the last price moves 1%+ within 60 s (with trades), 9:20-15:00, one
per stock per 10 min. The move's window starts at t0 = crossing - 60 s; every signal below uses data up to t0 only.
Part 1 - the common link: at t0 each signal of the event stock is ranked against ALL other stocks at the same second
  (0 = lowest, 1 = highest; signed signals are turned to the move's direction). A signal unrelated to moves gives an
  average rank of 0.50 and lands in the top 10% of stocks 10% of the time.
Part 2 - market-wide signals (the same for every stock at t0) against all other seconds of the day.
Part 3 - is it usable: every 15 s, the stocks in the top 1% / 10% of a signal -> how often a move starts within 5 min
  (vs all stocks), and for signed signals how often the move goes the signal's way. Chosen on nothing: all signals shown.
Signals:
  pre30 / pre60 / pre300 / pre900   the stock's own move over the last 30 s / 1 / 5 / 15 min (signed)
  daymove   move from its first price after 9:15 (signed)    rangepos  place in the day's range so far (signed)
  act60 / act300   shares traded in the last 1 / 5 min vs its average minute in the 30 min before
  bigprint  the biggest 1-second burst of shares in the last 5 min vs its average busy second in the 30 min before
  imb   (waiting buyers - sellers) / both, whole book (signed)    dimb300   its change over 5 min (signed)
  spread_x / depth_x / best_imb   full-book stocks only: spread vs its 30-min average, rupees in the 5 best levels vs its
        30-min average, best-level imbalance (signed)
  fut_lead30   the stock future's 30 s move minus the stock's (F&O stocks; signed)
  market: NIFTY future 60 s / 5 min move, breadth (share up - share down over 1 min), other stocks moving in the same minute
A GUESS until it holds on days it was not built on (4 days; 2 with the wider list).
Usage: python3 e_before.py MIRROR DATE [DATE ...]"""
import os
import re
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import e_ticks as ET  # noqa: E402

RES = "/home/claude/results"
FUT_RE = re.compile(r"^NFO:(.+?)\d{2}[A-Z]{3}FUT$")
START, END = 300, 15 * 3600 - ET.T0                       # crossings 9:20-15:00 (second index from 9:15:00)
SIGNED = ("pre30", "pre60", "pre300", "pre900", "daymove", "rangepos", "imb", "dimb300", "best_imb", "fut_lead30")
UNSIGNED = ("act60", "act300", "bigprint", "spread_x", "depth_x", "abs_pre60", "abs_pre300")


def csum(x):
    c = np.cumsum(np.nan_to_num(x), axis=1)
    return np.concatenate([np.zeros((x.shape[0], 1)), c], axis=1)          # c[:, t] = sum of x[:, :t]


def prep(lab, ds):
    P = ET.day_panel(lab, ds)
    syms = list(P["syms"])
    idx = [i for i, s in enumerate(syms) if s.startswith("NSE:") and not any(x in s for x in ("NIFTY", "SENSEX", "VIX"))]
    L = P["ltp"][idx].astype(np.float64)
    good = (np.isfinite(L).sum(1) > 3600) & (np.nanmedian(L, 1) >= 20)
    idx = np.array(idx)[good]
    D = {"syms": [syms[i][4:] for i in idx], "L": L[good]}
    D["V"] = P["vol"][idx].astype(np.float64)
    D["TB"], D["TS"] = P["tbq"][idx].astype(np.float64), P["tsq"][idx].astype(np.float64)
    B1, A1 = P["b1"][idx].astype(np.float64), P["a1"][idx].astype(np.float64)
    with np.errstate(all="ignore"):
        mid = (A1 + B1) / 2
        sp = np.where((B1 > 0) & (A1 >= B1), (A1 - B1) / mid, np.nan)
        dep = np.where(np.isfinite(sp), (P["bq5"][idx] + P["aq5"][idx]) * mid, np.nan)
        bim = np.where(np.isfinite(sp), (P["b1q"][idx] - P["a1q"][idx]) / (P["b1q"][idx] + P["a1q"][idx]), np.nan)
    D["SP"], D["DEP"], D["BIM"] = sp.astype(np.float32), dep.astype(np.float32), bim.astype(np.float32)
    D["CSP"], D["NSP"] = csum(sp), csum(np.isfinite(sp).astype(np.float64))
    D["CDP"] = csum(dep)
    nifty = next((i for i, s in enumerate(syms) if s.startswith("NFO:NIFTY") and FUT_RE.match(s)), None)
    D["NF"] = P["ltp"][nifty].astype(np.float64) if nifty is not None else None
    fut = {}
    for i, s in enumerate(syms):
        m = FUT_RE.match(s)
        if m and not m.group(1).startswith("NIFTY"):
            fut[m.group(1)] = i
    F = np.full_like(D["L"], np.nan)
    for k, s in enumerate(D["syms"]):
        if s in fut:
            F[k] = P["ltp"][fut[s]]
    D["FUT"] = F
    del P
    L = D["L"]
    D["open"] = L[np.arange(len(L)), np.argmax(np.isfinite(L), axis=1)]
    D["HI"] = np.fmax.accumulate(np.where(np.isfinite(L), L, -np.inf), axis=1)
    D["LO"] = np.fmin.accumulate(np.where(np.isfinite(L), L, np.inf), axis=1)
    dV = np.diff(np.nan_to_num(D["V"]), axis=1, prepend=np.nan_to_num(D["V"][:, :1]))
    dV[dV < 0] = 0
    D["dV"] = dV.astype(np.float32)
    D["CB"] = csum((dV > 0).astype(np.float64))
    D["CV"] = csum(dV)
    return D


def feats(D, t):
    """every signal for every stock at second t (data up to t only) -> dict name -> [n]"""
    L, V = D["L"], D["V"]
    n = len(L)
    with np.errstate(all="ignore"):
        p = L[:, t]
        f = {}
        for k in (30, 60, 300, 900):
            f[f"pre{k}"] = (p / L[:, t - k] - 1) * 100 if t >= k else np.full(n, np.nan)
        f["abs_pre60"], f["abs_pre300"] = np.abs(f["pre60"]), np.abs(f["pre300"])
        f["daymove"] = (p / D["open"] - 1) * 100
        hi, lo = D["HI"][:, t], D["LO"][:, t]
        f["rangepos"] = np.where(hi > lo, (p - lo) / (hi - lo), np.nan) - 0.5
        b0 = max(0, t - 1860)
        mins = max((t - 60 - b0) / 60, 1)
        base = (D["CV"][:, t - 60] - D["CV"][:, b0]) / mins
        f["act60"] = np.where(base > 0, (D["CV"][:, t + 1] - D["CV"][:, t - 59]) / base, np.nan)
        f["act300"] = np.where(base > 0, (D["CV"][:, t + 1] - D["CV"][:, max(t - 299, 0)]) / (5 * base), np.nan)
        busy = D["CB"][:, max(t - 300, 0)] - D["CB"][:, b0]
        avg_busy = np.where(busy > 0, (D["CV"][:, max(t - 300, 0)] - D["CV"][:, b0]) / busy, np.nan)
        f["bigprint"] = D["dV"][:, max(t - 300, 0):t + 1].max(axis=1) / avg_busy
        tb, ts = D["TB"][:, t], D["TS"][:, t]
        f["imb"] = np.where(tb + ts > 0, (tb - ts) / (tb + ts), np.nan)
        tb0, ts0 = D["TB"][:, t - 300], D["TS"][:, t - 300]
        f["dimb300"] = f["imb"] - np.where(tb0 + ts0 > 0, (tb0 - ts0) / (tb0 + ts0), np.nan)
        nsp = D["NSP"][:, t - 60] - D["NSP"][:, b0]
        msp = np.where(nsp > 30, (D["CSP"][:, t - 60] - D["CSP"][:, b0]) / nsp, np.nan)
        mdp = np.where(nsp > 30, (D["CDP"][:, t - 60] - D["CDP"][:, b0]) / nsp, np.nan)
        f["spread_x"] = D["SP"][:, t] / msp
        f["depth_x"] = D["DEP"][:, t] / mdp
        f["best_imb"] = D["BIM"][:, t].astype(np.float64)
        Fu = D["FUT"]
        f["fut_lead30"] = ((Fu[:, t] / Fu[:, t - 30] - 1) - (p / L[:, t - 30] - 1)) * 100
    return f


def rank_of(x, i, sign=1.0):
    """percentile (0-1) of stock i's value among all stocks with a value; nan if i has none"""
    v = sign * x
    if not np.isfinite(v[i]):
        return np.nan
    ok = v[np.isfinite(v)]
    if len(ok) < 20:
        return np.nan
    return ((ok < v[i]).sum() + 0.5 * ((ok == v[i]).sum() - 1)) / (len(ok) - 1)


def day_events(D):
    L, V = D["L"], D["V"]
    with np.errstate(all="ignore"):
        r60 = np.full_like(L, np.nan)
        r60[:, 60:] = L[:, 60:] / L[:, :-60] - 1
        dv60 = np.full_like(V, np.nan)
        dv60[:, 60:] = V[:, 60:] - V[:, :-60]
    ev = []
    for i in range(len(L)):
        cand = np.flatnonzero((np.abs(r60[i]) >= 0.01) & (dv60[i] > 0))
        cand = cand[(cand >= START) & (cand <= END)]
        last = -10 ** 9
        for t1 in cand:
            if t1 - last < 600:
                continue
            last = t1
            sg = 1.0 if r60[i, t1] > 0 else -1.0
            t0 = t1 - 60
            end = min(t1 + 300, L.shape[1] - 1)
            lasting = bool(np.isfinite(L[i, end]) and sg * (L[i, end] / L[i, t0] - 1) >= 0.005)
            ev.append((i, t0, t1, sg, lasting))
    return ev


def main():
    import pandas as pd
    mirror, days = sys.argv[1], sys.argv[2:]
    lab = f"{mirror}/data/lab"
    rng = np.random.default_rng(7)
    erows, mrows, grows = [], [], []
    for ds in days:
        D = prep(lab, ds)
        ev = day_events(D)
        n = len(D["L"])
        t1s = np.array([e[2] for e in ev])
        NF = D["NF"]
        # market signals at every second (for the 'all other seconds' comparison)
        with np.errstate(all="ignore"):
            nf60 = np.full(D["L"].shape[1], np.nan)
            nf300 = np.full(D["L"].shape[1], np.nan)
            if NF is not None:
                nf60[60:] = (NF[60:] / NF[:-60] - 1) * 100
                nf300[300:] = (NF[300:] / NF[:-300] - 1) * 100
        secs = np.arange(START - 60, END - 60, 5)
        with np.errstate(all="ignore"):
            r = D["L"][:, secs] / D["L"][:, secs - 60] - 1
        breadth_all = np.nanmean(r > 0, axis=0) - np.nanmean(r < 0, axis=0)
        for (i, t0, t1, sg, lasting) in ev:
            f = feats(D, t0)
            row = dict(day=ds, sym=D["syms"][i], t0=t0, sgn=sg, lasting=lasting)
            for k in SIGNED:
                row[k] = rank_of(f[k], i, sg)
            for k in UNSIGNED:
                row[k] = rank_of(f[k], i)
            j = rng.choice(np.delete(np.arange(n), i), size=3, replace=False)          # 3 random other stocks, same second
            for c, jj in enumerate(j):
                for k in ("act60", "act300", "bigprint", "abs_pre300"):
                    row[f"ctl{c}_{k}"] = rank_of(f[k], jj)
            with np.errstate(all="ignore"):
                rr = D["L"][:, t0] / D["L"][:, t0 - 60] - 1
            br = np.nanmean(rr > 0) - np.nanmean(rr < 0)
            row.update(nf60=sg * nf60[t0], nf300=sg * nf300[t0], breadth=sg * br,
                       abs_nf60_pct=float((np.abs(nf60[secs]) < abs(nf60[t0])).mean()) if np.isfinite(nf60[t0]) else np.nan,
                       others=int(((np.abs(t1s - t1) <= 60).sum()) - 1))
            erows.append(row)
        # Part 3 grid: every 15 s, all stocks -> a move starting within the next 5 min?
        ev_by = {}
        for (i, t0, t1, sg, lasting) in ev:
            ev_by.setdefault(i, []).append((t0, sg))
        for t in range(900, END - 300, 15):
            f = feats(D, t)
            y = np.zeros(n)
            ysg = np.zeros(n)
            for i, lst in ev_by.items():
                for (t0, sg) in lst:
                    if t < t0 <= t + 300:
                        y[i], ysg[i] = 1, sg
                        break
            g = {"day": np.full(n, ds), "t": np.full(n, t), "y": y, "ysg": ysg}
            for k in ("act60", "act300", "bigprint", "abs_pre60", "abs_pre300", "pre60", "pre300", "imb", "dimb300",
                      "fut_lead30", "daymove"):
                g[k] = f[k]
            grows.append(pd.DataFrame(g))
        print(f"{ds}: {n} stocks, {len(ev)} jumps / drops ({sum(e[3] > 0 for e in ev)} up), "
              f"{sum(e[4] for e in ev)} still 0.5%+ beyond the start 5 min later", flush=True)
        mrows.append(dict(day=ds, breadth_abs_mean=float(np.nanmean(np.abs(breadth_all)))))
        del D
    E = pd.DataFrame(erows)
    G = pd.concat(grows, ignore_index=True)
    E.to_csv(f"{RES}/before_events.csv", index=False)
    report(E, G)


def report(E, G):
    import pandas as pd
    print(f"\n{len(E)} jumps / drops ({(E.sgn > 0).sum()} up, {(E.sgn < 0).sum()} down) in {E.sym.nunique()} stocks")
    print("\nPART 1 - the event stock against ALL stocks at the same second, just before the move (0.50 / 10% = no link)")
    print("  signal      | avg rank | in top 10% | jumps    | drops    | lasting moves | by day (avg rank)")
    for k in SIGNED + UNSIGNED:
        x = E[k].dropna()
        if len(x) < 30:
            continue
        up, dn, la = E[E.sgn > 0][k].dropna(), E[E.sgn < 0][k].dropna(), E[E.lasting][k].dropna()
        byday = " ".join(f"{d[5:]} {g[k].mean():.2f}" for d, g in E.groupby("day") if g[k].notna().sum() >= 10)
        print(f"  {k:<11} | {x.mean():.2f}     | {100 * (x >= 0.9).mean():4.0f}%      | {up.mean():.2f} {100 * (up >= 0.9).mean():3.0f}% | "
              f"{dn.mean():.2f} {100 * (dn >= 0.9).mean():3.0f}% | {la.mean():.2f} {100 * (la >= 0.9).mean():3.0f}%  | {byday}  (n {len(x)})")
    keys = ("act60", "act300", "bigprint", "abs_pre300")
    ev_any = (E[list(keys)] >= 0.9).any(axis=1)
    ctl_any = pd.concat([(E[[f"ctl{c}_{k}" for k in keys]].rename(columns=lambda s: s.split("_", 1)[1]) >= 0.9).any(axis=1)
                         for c in range(3)])
    print(f"\n  'every time?': event stock in the top 10% of at least one of {', '.join(keys)}: {100 * ev_any.mean():.0f}% of moves; "
          f"a random other stock at the same second: {100 * ctl_any.mean():.0f}%")
    print("\nPART 2 - market at the moment (same for all stocks), against every other second of the day")
    print(f"  NIFTY future's last minute went the move's way: {100 * (E.nf60 > 0).mean():.0f}% of moves (no link = ~50%); "
          f"its size was in the day's top 10% of minutes for {100 * (E.abs_nf60_pct >= 0.9).mean():.0f}% of moves (no link = 10%)")
    print(f"  NIFTY 5 min the move's way: {100 * (E.nf300 > 0).mean():.0f}% | breadth (more stocks rising than falling) the move's way: "
          f"{100 * (E.breadth > 0).mean():.0f}%")
    print(f"  other stocks moving 1%+ in the same minute: median {E.others.median():.0f}, mean {E.others.mean():.1f}; "
          f"alone (none): {100 * (E.others == 0).mean():.0f}%")
    print("\nPART 3 - usable? every 15 s: stocks in the top 1% / 10% of a signal at that moment -> a move starts within 5 min")
    base = G.groupby("day").y.mean()
    print("  base rate (any stock, any moment): " + " ".join(f"{d[5:]} {100 * b:.2f}%" for d, b in base.items()))
    for k in ("act60", "act300", "bigprint", "abs_pre60", "abs_pre300"):
        r = G.groupby(["day", "t"])[k].rank(pct=True)
        out = []
        for q in (0.99, 0.90):
            sel = r >= q
            hit = G.y[sel].mean()
            out.append(f"top {100 * (1 - q):.0f}%: {100 * hit:.1f}% ({hit / G.y.mean():.1f}x)")
        byday = " ".join(f"{d[5:]} {100 * G.y[(r >= 0.99) & (G.day == d)].mean():.1f}%" for d in sorted(G.day.unique()))
        print(f"  {k:<10} " + " | ".join(out) + f" | top 1% by day: {byday}")
    print("  which way? (moves that started within 5 min; share going the signal's way, no link = 50%)")
    M = G[G.y > 0]
    for k in ("pre60", "pre300", "imb", "dimb300", "fut_lead30", "daymove"):
        x = M[k]
        ok = x.notna() & (x != 0)
        if ok.sum() < 30:
            continue
        right = (np.sign(x[ok]) == M.ysg[ok]).mean()
        strong = ok & (x.abs() >= x[ok].abs().quantile(0.8))
        byday = " ".join(f"{d[5:]} {100 * (np.sign(x[ok & (M.day == d)]) == M.ysg[ok & (M.day == d)]).mean():.0f}%"
                         for d in sorted(M.day.unique()) if (ok & (M.day == d)).sum() >= 20)
        print(f"  {k:<10} same way {100 * right:.0f}% (n {ok.sum()}) | strongest 20%: {100 * (np.sign(x[strong]) == M.ysg[strong]).mean():.0f}% | {byday}")


if __name__ == "__main__":
    main()
