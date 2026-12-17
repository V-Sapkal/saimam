"""Opening auction study from the tick files (one day at a time).
For every instrument subscribed before 9:00: the pre-open path (indicative open = Kite's 'o' field, buy/sell totals)
and the first post-auction snapshot (unmatched book after the 9:08 match); for late adds (9:09 money AI list) only the
post-auction snapshot. Outcome: return from the 9:15 open to 9:16 / 9:20 / 9:30 / 10:00 / 11:00 (last price).
Usage: python3 e_auction.py TICKDIR/2026-12-15 [--out file.csv]"""
import sys, os, json, datetime as dt, collections
import numpy as np
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "tools"))
import tick_rec as T

IST = dt.timezone(dt.timedelta(hours=5, minutes=30))
CPS = (9 * 3600 + 16 * 60, 9 * 3600 + 20 * 60, 9 * 3600 + 30 * 60, 10 * 3600, 11 * 3600, 14 * 3600)


def sec(ms):
    t = dt.datetime.fromtimestamp(ms / 1000, IST)
    return t.hour * 3600 + t.minute * 60 + t.second + (ms % 1000) / 1000


def collect(D, upto=14 * 3600 + 5):
    meta = json.load(open(os.path.join(D, "meta.json")))
    tok = {int(k): v for k, v in meta["tokens"].items()}
    pre = collections.defaultdict(list)      # tok -> [(s, o, vol, tbq, tsq)] 9:00-9:09:30
    post = {}                                # tok -> first snapshot 9:09:30-9:14:59 (dict)
    px = collections.defaultdict(list)       # tok -> [(checkpoint s, last price)] (light: 6 checkpoints, not every tick)
    first_open = {}
    latest, cps, ci = {}, list(CPS), 0
    for h in ("08", "09", "10", "11", "12", "13", "14"):
        fn = os.path.join(D, f"ticks_{h}.bin.gz")
        if not os.path.exists(fn):
            continue
        for ms, frame in T.records(fn):
            s = sec(ms)
            if s > upto:
                break
            for p in T.packets(frame):
                d = T.parse(p)
                if d is None or "o" not in d:
                    continue
                k = d["tok"]
                if 9 * 3600 <= s < 9 * 3600 + 9 * 60 + 30:
                    pre[k].append((s, d["o"], d.get("vol", 0), d.get("tbq", 0), d.get("tsq", 0), d.get("c", 0)))
                elif 9 * 3600 + 9 * 60 + 30 <= s < 9 * 3600 + 15 * 60 and k not in post and "bids" in d:
                    post[k] = d
                elif s >= 9 * 3600 + 15 * 60:
                    while ci < len(cps) and s > cps[ci]:              # time passed a checkpoint: keep the last prices
                        for kk, v in latest.items():
                            px[kk].append((cps[ci], v))
                        ci += 1
                    latest[k] = d["ltp"]
                    if k not in first_open and d.get("o"):
                        first_open[k] = d["o"]
    while ci < len(cps):                                             # checkpoints after the last update read
        for kk, v in latest.items():
            px[kk].append((cps[ci], v))
        ci += 1
    return tok, pre, post, px, first_open


def at(series, s):
    """last price at or before second s"""
    best = None
    for t, v in series:
        if t <= s:
            best = v
        else:
            break
    return best


def rows(D):
    tok, pre, post, px, fo = collect(D)
    out = []
    for k, name in tok.items():
        if k not in fo or k not in px:
            continue
        op = fo[k]
        P = pre.get(k, [])
        r = dict(sym=name, open=op)
        c = None
        if P:
            c = P[-1][5]
            def o_at(s):
                v = None
                for t, o, *_ in P:
                    if t <= s and o > 0:
                        v = o
                return v
            o906, o905, o9075 = o_at(9 * 3600 + 6 * 60), o_at(9 * 3600 + 5 * 60), o_at(9 * 3600 + 7 * 60 + 30)
            last = P[-1]
            q906 = [x for x in P if x[0] <= 9 * 3600 + 6 * 60]
            r.update(iep906=o906, iep_slope=((o9075 - o905) / c * 100) if (o9075 and o905 and c) else np.nan,
                     pre_imb=(last[3] - last[4]) / max(last[3] + last[4], 1), pre_vol=last[2],
                     imb906=((q906[-1][3] - q906[-1][4]) / max(q906[-1][3] + q906[-1][4], 1)) if q906 else np.nan)
        q = post.get(k)
        if q:
            c = c or q.get("c")
            bq = sum(x[1] for x in q["bids"]); aq = sum(x[1] for x in q["asks"])
            r.update(post_imb=(q["tbq"] - q["tsq"]) / max(q["tbq"] + q["tsq"], 1),
                     book5_imb=(bq - aq) / max(bq + aq, 1), auc_vol=q.get("vol", 0))
        if not c:
            continue
        r["gap"] = (op / c - 1) * 100
        for lab, s in (("r916", 9 * 3600 + 16 * 60), ("r920", 9 * 3600 + 20 * 60), ("r930", 9 * 3600 + 30 * 60),
                       ("r1000", 10 * 3600), ("r1100", 11 * 3600), ("r1400", 14 * 3600)):
            v = at(px[k], s)
            r[lab] = (v / op - 1) * 100 if v else np.nan
        out.append(r)
    return out


def spearman(x, y):
    m = ~(np.isnan(x) | np.isnan(y))
    if m.sum() < 8:
        return np.nan, int(m.sum())
    a = np.argsort(np.argsort(x[m])); b = np.argsort(np.argsort(y[m]))
    return float(np.corrcoef(a, b)[0, 1]), int(m.sum())


if __name__ == "__main__":
    D = sys.argv[1]
    R = rows(D)
    import pandas as pd
    df = pd.DataFrame(R)
    if "--out" in sys.argv:
        df.to_csv(sys.argv[sys.argv.index("--out") + 1], index=False)
    st = df[df.sym.str.startswith("NSE:") & ~df.sym.str.contains("NIFTY|SENSEX")]
    print(f"{os.path.basename(D)}: {len(st)} stocks with an open; with pre-open path {st.iep906.notna().sum() if 'iep906' in st else 0}; "
          f"with post-auction book {st.post_imb.notna().sum()}")
    for sub, lab in ((st, "all stocks"), (st[st.gap > 0.5], "gap-ups > 0.5%"), (st[st.gap < -0.5], "gap-downs < -0.5%")):
        print(f"\n{lab}: n {len(sub)}; avg move from the open: " + ", ".join(
            f"{c} {sub[c].mean():+.2f}%" for c in ("r916", "r920", "r930", "r1000", "r1100", "r1400")))
        for f in ("gap", "iep_slope", "imb906", "pre_imb", "post_imb", "book5_imb"):
            if f not in sub:
                continue
            ics = [spearman(sub[f].values.astype(float), sub[c].values.astype(float)) for c in ("r916", "r920", "r930", "r1000", "r1100", "r1400")]
            print(f"  {f:10s} rank link with the move to 9:16/9:20/9:30/10:00/11:00/14:00: " +
                  " ".join(f"{ic:+.2f}" if ic == ic else "  nan" for ic, n in ics) + f"  (n {ics[0][1]})")
