"""research/e_index.py - index ETF timing (NIFTYBEES, BANKBEES if present): cheap to trade (tiny spread), so a small edge
can survive costs where single stocks cannot.
  E1 intraday momentum (Gao-Han-Li-Zhou 2018): the morning's move -> trade the last half hour the same way
  E2 breadth / lead-lag model: what the ~200 big stocks did in the last 5-60 min -> the ETF's next 30 min
Every result is after Angel One charges + slippage, by year, with the last 40% of days never used to choose anything.
  python3 research/e_index.py /home/claude/mirror [ETF]"""
import sys

import numpy as np

import panel as PN

SIZE = 150_000          # Rs a trade (Rs30k x 5)
SLIP = 0.0001           # 0.01% a side for an index ETF (spread ~0.004%)


def years(P, ok):
    y = P.dates.astype("datetime64[Y]").astype(int) + 1970
    return {int(v): ok & (y == v) for v in np.unique(y)}


def report(name, r, P, ok, cost):
    """r: per-day gross return (NaN = no trade). prints net Rs/day on traded days, t, win %, by year"""
    net = r - cost
    tr = np.isfinite(r) & ok
    if tr.sum() < 20:
        print(f"{name:44s} n {int(tr.sum()):4d}  (too few trades to judge)")
        return None
    rs = net[tr] * SIZE
    by = {y: (np.nanmean(net[m & tr]) * SIZE if (m & tr).sum() >= 10 else np.nan) for y, m in years(P, ok).items()}
    row = dict(name=name, n=int(tr.sum()), gross=float(np.nanmean(r[tr]) * 100), net_rs=float(rs.mean()),
               t=PN.tstat(rs), win=float((rs > 0).mean() * 100), by_year=by)
    print(f"{name:44s} n {row['n']:4d}  gross {row['gross']:+.3f}%  net Rs{row['net_rs']:+7.0f}/trade  t {row['t']:+5.2f}  "
          f"win {row['win']:4.1f}%  " + " ".join(f"{y}:{v:+.0f}" for y, v in by.items() if np.isfinite(v)), flush=True)
    return row


def e1(P, etf, split):
    i = P.idx[etf]
    O, C = np.asarray(P.O[i], float), np.asarray(P.C[i], float)
    prev = np.r_[np.nan, C[:-1, -1]]                             # yesterday's last close
    cost = PN.cost_pct(SIZE, SLIP)
    print(f"\nE1 intraday momentum on {etf}: cost {cost * 100:.3f}% a round trip at Rs{SIZE:,}  (train = first 60% of days)")
    ok_tr = np.arange(len(P.days)) < split
    ok_te = ~ok_tr
    out = []
    for name, sig in (("prev close -> 9:45", C[:, 5] / prev - 1), ("prev close -> 10:15", C[:, 11] / prev - 1),
                      ("9:15 open -> 10:15", C[:, 11] / O[:, 0] - 1), ("prev close -> 12:00", C[:, 32] / prev - 1),
                      ("prev close -> 14:30", C[:, 62] / prev - 1)):
        for ent, ext in ((65, 70), (62, 70), (56, 70)):            # 14:40 / 14:25 / 13:55 open -> 15:10 close
            if ent * 5 + 555 <= {"9:45": 585, "10:15": 615, "12:00": 720, "14:30": 870}[name.split("-> ")[1]]:
                continue
            fwd = C[:, ext] / O[:, ent] - 1
            for thr in (0.0, 0.002, 0.005):
                r = np.where(np.abs(sig) > thr, np.sign(sig) * fwd, np.nan)
                lab = f"{name} |sig|>{thr * 100:.1f}% -> {ent * 5 // 60 + 9}:{(ent * 5 + 15) % 60:02d}-15:10"
                a = report("TRAIN " + lab, r, P, ok_tr, cost)
                if a and a["n"] >= 50:
                    out.append((a["t"], lab, r))
    out.sort(key=lambda x: -x[0])
    print("best 3 on the train days, judged on the unseen 40%:")
    for t, lab, r in out[:3]:
        report("TEST  " + lab, r, P, ok_te, cost)
    return out


def e2(P, etf, split, horizon=6):
    """ridge on breadth / lead-lag features at 5-min decision points 9:45..14:30; trade the next `horizon` bars"""
    i = P.idx[etf]
    stocks = np.array([k for k, s in enumerate(P.syms) if "BEES" not in s and "NIFTY" not in s and "ETF" not in s])
    from e_cost import liquid
    lq, tvd = liquid(P, 300, rows=stocks)
    stocks = stocks[lq.any(1)]                                         # stocks ever in the top 300 by turnover
    C = np.asarray(P.C[stocks], np.float32)
    V = np.asarray(P.V[stocks], np.float32)
    H, L = np.asarray(P.H[stocks], np.float32), np.asarray(P.L[stocks], np.float32)
    tv = np.nanmean((C * V)[:, :, :], axis=2)                    # turnover proxy per stock-day
    liq = tv > np.nanpercentile(tv, 60, axis=0, keepdims=True)    # the top 40% by turnover each day
    E_O, E_C = np.asarray(P.O[i], float), np.asarray(P.C[i], float)
    vw = np.nancumsum((H + L + C) / 3 * V, axis=2) / np.nancumsum(V, axis=2)
    X, Y, D, T = [], [], [], []
    for b in range(6, 63):
        r5 = C[:, :, b] / C[:, :, b - 1] - 1
        r15 = C[:, :, b] / C[:, :, b - 3] - 1
        r60 = C[:, :, b] / C[:, :, max(b - 12, 0)] - 1
        w = liq & np.isfinite(r15)
        cnt = np.maximum(w.sum(0), 1)
        breadth_vw = ((C[:, :, b] > vw[:, :, b]) & w).sum(0) / cnt
        up15 = ((r15 > 0) & w).sum(0) / cnt
        mean5 = np.nansum(np.where(w, r5, 0), 0) / cnt
        mean15 = np.nansum(np.where(w, r15, 0), 0) / cnt
        mean60 = np.nansum(np.where(w, r60, 0), 0) / cnt
        disp = np.nanstd(np.where(w, r15, np.nan), 0)
        e5 = E_C[:, b] / E_C[:, b - 1] - 1
        e15 = E_C[:, b] / E_C[:, b - 3] - 1
        eday = E_C[:, b] / E_O[:, 0] - 1
        lead5 = mean5 - e5                                         # the stocks moved more than the ETF in 5 min
        lead15 = mean15 - e15
        x = np.c_[breadth_vw - 0.5, up15 - 0.5, mean5, mean15, mean60, disp, e5, e15, eday, lead5, lead15,
                  np.full(len(e5), b / 75)]
        y = E_C[:, min(b + horizon, 70)] / E_O[:, min(b + 1, 70)] - 1   # in at the next open, out `horizon` bars on
        X.append(x)
        Y.append(y)
        D.append(np.arange(len(e5)))
        T.append(np.full(len(e5), b))
    X, Y, D, T = np.vstack(X), np.concatenate(Y), np.concatenate(D), np.concatenate(T)
    ok = np.isfinite(X).all(1) & np.isfinite(Y)
    X, Y, D, T = X[ok], Y[ok], D[ok], T[ok]
    tr, te = D < split, D >= split
    mu, sd = X[tr].mean(0), X[tr].std(0) + 1e-12
    Z = (X - mu) / sd
    lam = 10.0
    A = Z[tr].T @ Z[tr] + lam * np.eye(Z.shape[1])
    w = np.linalg.solve(A, Z[tr].T @ (Y[tr] - Y[tr].mean()))
    pred = Z @ w + Y[tr].mean()
    ic_tr = np.corrcoef(pred[tr], Y[tr])[0, 1]
    ic_te = np.corrcoef(pred[te], Y[te])[0, 1]
    cost = PN.cost_pct(SIZE, SLIP)
    print(f"\nE2 breadth/lead-lag ridge on {etf}, next {horizon * 5} min: IC train {ic_tr:+.3f}, IC unseen {ic_te:+.3f}; "
          f"cost {cost * 100:.3f}%")
    names = ["breadth>VWAP", "up15", "mean5", "mean15", "mean60", "disp", "etf5", "etf15", "etf_day", "lead5", "lead15", "time"]
    print("weights: " + ", ".join(f"{n} {v * 1e4:+.1f}bp" for n, v in sorted(zip(names, w), key=lambda z: -abs(z[1]))))
    # trade: one trade a day max, the first decision point where |pred| > k * cost (chosen on train), in pred's direction
    best = None
    for k in (0.5, 1.0, 1.5, 2.0, 3.0):
        for part, m in (("TRAIN", tr), ("TEST ", te)):
            pick = m & (np.abs(pred) > k * cost)
            r = np.full(len(P.days), np.nan)
            seen = set()
            for j in np.where(pick)[0]:
                d = D[j]
                if d in seen:
                    continue
                seen.add(d)
                r[d] = np.sign(pred[j]) * Y[j]
            okd = np.zeros(len(P.days), bool)
            okd[np.unique(D[m])] = True
            a = report(f"{part} E2 |pred|>{k:.1f}x cost, 1 trade/day", r, P, okd, cost)
            if part == "TRAIN" and a and (best is None or a["t"] > best[0]):
                best = (a["t"], k)
    return ic_tr, ic_te, best


def main():
    mirror = sys.argv[1] if len(sys.argv) > 1 else "/home/claude/mirror"
    P = PN.load(mirror)
    etfs = [s for s in ("NIFTYBEES", "BANKBEES", "JUNIORBEES") if s in P.idx]
    if len(sys.argv) > 2 and not sys.argv[2].startswith("--"):
        etfs = [sys.argv[2]]
    split = int(len(P.days) * 0.6)
    print(f"panel {len(P.syms)} stocks x {len(P.days)} days ({P.dates[0]} .. {P.dates[-1]}); unseen from {P.dates[split]}")
    for etf in etfs:
        if "--e2" not in sys.argv:
            e1(P, etf, split)
        e2(P, etf, split)


if __name__ == "__main__":
    main()
