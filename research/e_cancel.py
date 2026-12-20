"""Cancel rule for the 9:06 pre-open short: if the indicative auction price keeps rising after the pick, cancel before
NSE closes order entry (a random moment 9:07:00-9:08:00). Tested on the tick recorder's days with the pre-open of every
candidate (tick_rec 1.2: 17 Dec on; earlier days only the Nifty 200).
For every stock with a pre-open path: the indicative open (Kite's 'open' field 9:00-9:08) at 9:05:00, 9:06:00 and
9:06:50 (the last moment a cancel is safe), the final auction price (= the 9:15 open), and the short's result with the
live bot's exit, walked tick by tick from 9:15: 5% stop always; once 1% in profit a 3% target; out at 14:00 at the last
price; after 0.17% costs. Candidates: indicative gap at 9:06 of 0.5-8% from yesterday's close, Rs20+.
Usage: python3 e_cancel.py TICKDIR/<date> [TICKDIR/<date> ...] [--money picks.json ...]"""
import datetime as dt
import json
import os
import sys

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "tools"))
import tick_rec as T

IST = dt.timezone(dt.timedelta(hours=5, minutes=30))
COST = 0.17
S905, S906, S9065, S915, S1400 = 9 * 3600 + 300, 9 * 3600 + 360, 9 * 3600 + 410, 9 * 3600 + 900, 14 * 3600


def sec(ms):
    t = dt.datetime.fromtimestamp(ms / 1000, IST)
    return t.hour * 3600 + t.minute * 60 + t.second + (ms % 1000) / 1000


def day_rows(D):
    meta = json.load(open(os.path.join(D, "meta.json")))
    tok = {int(k): v for k, v in meta["tokens"].items()}
    iep = {}                                     # tok -> {905: v, 906: v, 9065: v}
    close = {}
    opened = {}
    state = {}                                   # tok -> [entry, armed, result, how]
    last_px = {}
    files = [os.path.join(D, f"ticks_{h}.bin.gz") for h in ("08", "09", "10", "11", "12", "13", "14")]
    for fn in files:
        if not os.path.exists(fn):
            continue
        for ms, frame in T.records(fn):
            s = sec(ms)
            if s > S1400:
                break
            for p in T.packets(frame):
                d = T.parse(p)
                if d is None:
                    continue
                k = d["tok"]
                if s < S915:
                    if "o" in d and d.get("o") and s >= 9 * 3600 and s < 9 * 3600 + 8 * 60:
                        e = iep.setdefault(k, {})
                        for mark, lim in ((902, 9 * 3600 + 120), (903, 9 * 3600 + 180), (904, 9 * 3600 + 240), (9063, 9 * 3600 + 390),
                                          (90715, 9 * 3600 + 435), (90730, 9 * 3600 + 450)):
                            if s <= lim:
                                e[mark] = d["o"]
                        if s <= S905:
                            e[905] = d["o"]
                        if s <= S906:
                            e[906] = d["o"]
                        if s <= S9065:
                            e[9065] = d["o"]
                        e["last"] = d["o"]
                    if d.get("c"):
                        close.setdefault(k, d["c"])
                    continue
                px = d["ltp"]
                if k not in opened:
                    opened[k] = d.get("o") or px
                    state[k] = [opened[k], False, None, None]
                st = state[k]
                last_px[k] = px
                if st[2] is not None:
                    continue
                e0 = st[0]
                if px >= e0 * 1.05:
                    st[2], st[3] = -5.0, "stop"
                elif not st[1] and px <= e0 * 0.99:
                    st[1] = True
                if st[2] is None and st[1] and px <= e0 * 0.97:
                    st[2], st[3] = 3.0, "target"
    rows = []
    for k, e in iep.items():
        c = close.get(k)
        if not c or k not in opened or 906 not in e:
            continue
        sym = tok.get(k, "?")
        if not sym.startswith("NSE:") or any(x in sym for x in ("NIFTY", "SENSEX", "VIX")):
            continue
        st = state[k]
        res, how = st[2], st[3]
        if res is None:
            res, how = (1 - last_px[k] / st[0]) * 100, "14:00"
        rows.append(dict(sym=sym[4:], close=c, iep905=e.get(905, np.nan), iep906=e[906], iep9065=e.get(9065, np.nan),
                         open=opened[k], gap906=(e[906] / c - 1) * 100, gap_open=(opened[k] / c - 1) * 100,
                         chg_cancel=(e.get(9065, e[906]) / e[906] - 1) * 100,
                         chg_905_9065=(e.get(9065, e[906]) / e[905] - 1) * 100 if e.get(905) else np.nan,
                         chg_902_9065=(e.get(9065, e[906]) / e[902] - 1) * 100 if e.get(902) else np.nan,
                         chg_903_9065=(e.get(9065, e[906]) / e[903] - 1) * 100 if e.get(903) else np.nan,
                         chg_904_9065=(e.get(9065, e[906]) / e[904] - 1) * 100 if e.get(904) else np.nan,
                         auction_vs_9065=(opened[k] / e.get(9065, e[906]) - 1) * 100,
                         chg_905_90715=(e.get(90715, e[906]) / e[905] - 1) * 100 if e.get(905) else np.nan,
                         chg_905_90730=(e.get(90730, e[906]) / e[905] - 1) * 100 if e.get(905) else np.nan,
                         chg_9065_90730=(e.get(90730, e[906]) / e.get(9065, e[906]) - 1) * 100,
                         trade=res - COST, how=how))
    return rows


def main():
    args = sys.argv[1:]
    money = {}
    if "--money" in args:
        i = args.index("--money")
        for f in args[i + 1:]:
            J = json.load(open(f))
            money[J["date"]] = [str(x["sym"]) for x in J.get("list") or []]
        args = args[:i]
    import pandas as pd
    allr = []
    for D in args:
        ds = os.path.basename(D.rstrip("/"))
        r = day_rows(D)
        for x in r:
            x["day"] = ds
            ml = money.get(ds) or []
            x["money_rank"] = ml.index(x["sym"]) + 1 if x["sym"] in ml else np.nan
        print(f"{ds}: {len(r)} stocks with a pre-open path and a 9:15 open", flush=True)
        allr += r
    R = pd.DataFrame(allr)
    R.to_csv("/home/claude/results/cancel_rows.csv", index=False)
    C = R[(R.gap906 >= 0.5) & (R.gap906 <= 8) & (R.iep906 >= 20)].copy()
    print(f"\ncandidates (9:06 gap 0.5-8%, Rs20+): {len(C)} on {C.day.nunique()} days; the short with the bot's exit after "
          f"0.17%: {C.trade.mean():+.2f}% a trade, win {(C.trade > 0).mean():.0%}")
    print("by day: " + ", ".join(f"{d} {g.trade.mean():+.2f}% (n {len(g)})" for d, g in C.groupby("day")))
    print("\nthe indicative price from 9:06:00 to 9:06:50 (the cancel window), thirds within each day:")
    C["q"] = C.groupby("day").chg_cancel.transform(lambda s: pd.qcut(s.rank(method="first"), 3, labels=False))
    for q, lab in ((0, "fell / least"), (1, "middle"), (2, "rose most")):
        g = C[C.q == q]
        print(f"  {lab:13s} {g.trade.mean():+.2f}% a trade (n {len(g)}, win {(g.trade > 0).mean():.0%}, "
              f"change {g.chg_cancel.median():+.2f}%) | by day " + ", ".join(f"{d} {h.trade.mean():+.2f}" for d, h in g.groupby("day")))
    for thr in (0.0, 0.25, 0.5, 1.0):
        keep, drop = C[~(C.chg_cancel > thr)], C[C.chg_cancel > thr]
        print(f"  cancel when it rose more than {thr:.2f}%: kept {keep.trade.mean():+.2f}% (n {len(keep)}), "
              f"cancelled {drop.trade.mean():+.2f}% (n {len(drop)})")
    M = C[C.money_rank.notna()]
    if len(M):
        print("\nthe money AI's own list (ranks 1-5): ")
        for k in (2, 5):
            T5 = M[M.money_rank <= k]
            keep = T5[~(T5.chg_cancel > 0.25)]
            print(f"  top {k}: {T5.trade.mean():+.2f}% (n {len(T5)}) | with the cancel rule (>0.25%): {keep.trade.mean():+.2f}% "
                  f"(n {len(keep)}); cancelled ones {T5[T5.chg_cancel > 0.25].trade.mean():+.2f}%")


if __name__ == "__main__":
    main()
