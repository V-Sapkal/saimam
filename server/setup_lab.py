#!/usr/bin/env python3
"""setup_lab.py v1 (2026-11-18) - READ-ONLY research: it places no order and changes no bot, file or setting.
User 2026-11-18: "the bot gets free after 10 - what if we line up these setups one after one" ... "go god mode and
find one". One honest search for a better day plan than Steady, with the AI the bots really use (open_paper's own
walk-forward AI) and open_paper's own maths (exits_st, nets, the 5-min-close book of steady_day):
A) MORNING setups at the 9:15 open (one round): 2 sells + 1 buy, 2 sells, 3 + 1, 2 + 2, 1 + 1, 3 sells, 1 sell x stop
   / target 5-3, 5-5, 3-2, 5-1 x day lock 0.25% / 0.5% / 1% / none x out 15:10 / 10:15 x day stop none / -1.5%.
   Holds the daily lab's 3 (Steady; Steady with lock 0.5%; 2 sells out 10:15 with day stop -Rs1,500).
B) ROUNDS after the lock: Steady first; once its lock closes the day, a new round starts (the same stocks again, or the
   AI's next-best ones) at the next 5-min mark or 15 min later, with its own stop / target and lock, a floor that
   protects the morning (close when the day falls to 0 / to half the morning / no floor), up to 2, 3 or any number of
   rounds (none starts after 14:30).
HONEST PICK: chosen on the first 2/3 of the days only (most Rs a day while green days stay within 2 points of Steady's
and the worst day at most 30% worse), then it must ALSO beat Steady clearly on the last 1/3 (never used to choose: by
Rs50 a day and 10% or more, green days within 2 points), in both halves, and with at least one of 2 other AIs (other
model settings). Otherwise: nothing better than Steady.
python3 setup_lab.py   weekends any time; weekdays only before 8:15, 16:15-17:30 or after 19:00. Refuses while a data
job, the paper bot or another lab runs. Writes only data/setuplab/ (report.txt, days.csv) + one Telegram summary."""
import json, os, pickle, subprocess, sys, time, warnings
from datetime import datetime
from zoneinfo import ZoneInfo
import numpy as np
import pandas as pd

warnings.filterwarnings("ignore")
VERSION = "v1"
SAI = os.environ.get("SAI", "/root/sai")
OUTD = f"{SAI}/data/setuplab"
IST = ZoneInfo("Asia/Kolkata")
T0 = time.time()
LINES = []
SHORT, BUY = ("short", "normal"), ("buy", "normal")
GROSS = 1e5
G = np.arange(71)                                   # the 5-min closes 9:20 (0) .. 15:10 (70)
T1015, T1430 = 11, 62
BUSY = ("nse_fill.py", "kite_history.py", "open_paper.py", "wide_paper.py", "spike_watch.py", "daily_lab.py",
        "max_lab.py", "hunt.py", "ai_paper.py", "strat_lab.py", "strat_scan.py", "exit_lab.py", "factor_lab.py",
        "more_lab.py", "open_lab.py", "target_lab.py", "combo_history.py", "cycle_lab.py", "situation_lab.py",
        "setup_lab.py")
AI2 = dict(max_iter=100, learning_rate=0.08, max_leaf_nodes=31, min_samples_leaf=50, l2_regularization=0.5)
AI3 = dict(max_iter=200, learning_rate=0.03, max_leaf_nodes=7, min_samples_leaf=200, l2_regularization=2.0)


def say(s=""):
    print(s, flush=True)
    LINES.append(s)


def note(s):
    print(f"{datetime.now(IST):%H:%M:%S} {s}", flush=True)


def busy():
    for x in subprocess.run(["ps", "-eo", "pid=,args="], capture_output=True, text=True).stdout.splitlines():
        w = x.split()
        if len(w) < 2 or not w[0].isdigit() or int(w[0]) == os.getpid():
            continue
        if not os.path.basename(w[1]).startswith("python"):
            continue
        py = [os.path.basename(a) for a in w[2:] if a.endswith(".py")]
        if py and (py[0] in BUSY or (py[0] == "paper_trader.py" and "live" not in w)):
            return py[0]
    return None


def guard():
    t = datetime.now(IST)
    hm = (t.hour, t.minute)
    if not os.environ.get("ANYTIME") and t.weekday() < 5 and ((8, 15) <= hm < (16, 15) or (17, 30) <= hm < (19, 0)):
        raise SystemExit("NOT NOW - on weekdays the bots run 8:15-16:15 and the data jobs 17:30-19:00. "
                         "Nothing was done.")
    b = busy()
    if b:
        raise SystemExit(f"{b} is running now - try again in 20 minutes. Nothing was done.")
    try:
        mb = int(open("/proc/meminfo").read().split("MemAvailable:")[1].split()[0]) // 1024
    except Exception:
        mb = 9999
    if mb < 1000:
        raise SystemExit(f"only {mb} MB of free memory - try again later. Nothing was done.")


def rsf(v):
    return ("-" if v < 0 else "+") + f"Rs{abs(v):,.0f}"


def fall(v):
    c = np.cumsum(v)
    return float((c - np.maximum.accumulate(np.r_[0.0, c])[1:]).min()) if len(v) else 0.0


def tg(text):
    """the Telegram of the bots' telegram.json (not the paper bot's quiet switch: this is the user's research result)"""
    try:
        import requests
        d = json.load(open(f"{SAI}/telegram.json"))
        flat = {}

        def walk(x):
            if isinstance(x, dict):
                for k, v in x.items():
                    walk(v) if isinstance(v, (dict, list)) else flat.setdefault(str(k).lower(), v)
            elif isinstance(x, list):
                for v in x:
                    walk(v)
        walk(d)
        tok = next((str(v) for k, v in flat.items() if "token" in k and ":" in str(v)), None)
        chat = next((v for k, v in flat.items() if "chat" in k and str(v).strip()), None)
        if tok and chat is not None:
            requests.post(f"https://api.telegram.org/bot{tok}/sendMessage", data={"chat_id": chat, "text": text[:3900]},
                          timeout=15)
    except Exception:
        pass


def load_scan(OP, GR):
    newest = max((e.stat().st_mtime for e in os.scandir(GR.SRC) if e.name.endswith(".csv")), default=0)
    if os.path.exists(OP.CACHE) and os.path.getmtime(OP.CACHE) >= newest:
        try:
            with open(OP.CACHE, "rb") as fh:
                return pickle.load(fh), "the paper bot's scan"
        except Exception:
            pass
    return OP.scan_all(), "a fresh scan (not saved)"


def junk_set(OP, C, d0):
    js = {s for s in set(C.sym.astype(str)) | set(d0.get("READY") or {}) if OP.junk(s)}
    try:
        with open(OP.READY, "rb") as fh:
            js |= set(pickle.load(fh).get("junk") or [])
    except Exception:
        pass
    return js


def walk_other(OP, GR, S, params):
    """another AI: the same month-by-month training, other model settings (no cut levels needed: no cut is used)"""
    from sklearn.ensemble import HistGradientBoostingClassifier as HGB
    n = len(S["day"])
    p = np.full(n, np.nan)
    ms = sorted(set(S["mon"]))
    y = (S["N"] > 0).astype(int)
    for mi in range(GR.MIN_MONTHS, len(ms)):
        M = ms[mi]
        te, tr = S["mon"] == M, S["mon"] < M
        if not te.any() or tr.sum() < 500 or y[tr].min() == y[tr].max():
            continue
        m = HGB(early_stopping=False, random_state=0, **params).fit(S["X"][tr], y[tr])
        p[te] = m.predict_proba(S["X"][te])[:, 1]
    return p


def ranked(OP, S, p, k, blk):
    """{day: [sym, ...]} the AI's k best of each day (no cut), blocked stocks passed over as the bot does"""
    out = {}
    for j in OP.picks(p, None, S["day"], 1.0, k + 6):
        out.setdefault(int(S["day"][j]), []).append(str(S["sym"][j]))
    return {d: [s for s in v if s not in blk(f"{OP.dt(d)}")][:k] for d, v in out.items()}


# ------------------------------------------------------------------ the day engine (open_paper's steady_day, general)
class Day:
    """one day's candles of the candidate stocks + a cache of leg results"""

    def __init__(self, OP, bars, dn):
        self.OP, self.bars, self.dn, self.cache = OP, bars, dn, {}

    def leg(self, sym, side, e, stp, tgt, x, n):
        """a leg entered at the open of the first candle >= e (grid), its stop / target, out at the last candle <= x,
        Rs (gross / n) -> (rupees on the grid: 0 before the entry, the 5-min close minus the cost of closing while
        open, the net at its exit after it), entry grid, exit grid) or None"""
        key = (sym, side, e, stp, tgt, x, n)
        if key in self.cache:
            return self.cache[key]
        r = None
        a = self.bars.get((sym, self.dn))
        if a is not None:
            bb, oo, hh, ll, cc, pcr = a
            i0 = int(np.searchsorted(bb, e))
            j = int(np.searchsorted(bb, x, side="right")) - 1
            if i0 < len(bb) and j >= i0:
                OP, size = self.OP, GROSS / n
                ep = float(oo[i0])
                px, why, k = OP.exits_st(oo, hh, ll, cc, i0, j, len(bb), pcr, ep, side, stp, tgt)
                c0 = -float(OP.nets(side, np.array([ep]), np.array([ep]), np.zeros(1, np.int8), size)[0])
                nf = float(OP.nets(side, np.array([ep]), np.array([float(px)]), np.array([int(why)], np.int8), size)[0])
                mtm = side * (cc[np.searchsorted(bb, G, side="right") - 1] - ep) / ep * 100
                gi, go = int(bb[i0]), int(bb[i0 + k])
                V = np.where(G < go, mtm - c0, nf)
                V[G < gi] = 0.0
                r = (V * size / 100, gi, go)
        self.cache[key] = r
        return r


def run_round(D, legs, e, stp, tgt, x, lock, prev=0.0, floor=None, dstop=None):
    """one round: legs [(sym, side)] share Rs1 lakh at the open of grid e; the book at each 5-min close; closed at the
    first close where the round is up `lock` % (lock), the day is down `dstop` % (stop), or the day falls to `floor`
    rupees (floor); else when its last leg closes / at x. -> (rupees, end grid, how) or None (no leg could enter)"""
    R = [r for r in (D.leg(s, d, e, stp, tgt, x, len(legs)) for s, d in legs) if r is not None]
    if not R:
        return None
    if len(R) < len(legs):                       # a stock without candles: the others share the money (as steady_day)
        R = [r for r in (D.leg(s, d, e, stp, tgt, x, len(R)) for s, d in legs) if r is not None]
    P = np.sum([r[0] for r in R], axis=0)
    t0, end = min(r[1] for r in R), min(x, max(r[2] for r in R))
    if end < t0:
        return None
    w = P[t0:end + 1]
    hits = []
    if lock is not None:
        k = np.flatnonzero(w >= lock * GROSS / 100)
        hits += [(int(k[0]), "lock")] if len(k) else []
    if dstop is not None:
        k = np.flatnonzero(prev + w <= -dstop * GROSS / 100)
        hits += [(int(k[0]), "stop")] if len(k) else []
    if floor is not None:
        k = np.flatnonzero(prev + w <= floor)
        hits += [(int(k[0]), "floor")] if len(k) else []
    if hits:
        i, how = min(hits)
        return float(w[i]), t0 + i, how
    return float(w[-1]), end, "end"


def morning_setups():
    L = []
    for ns, nb in ((2, 1), (2, 0), (3, 1), (2, 2), (1, 1), (3, 0), (1, 0)):
        for stp, tgt in ((5.0, 3.0), (5.0, 5.0), (3.0, 2.0), (5.0, 1.0)):
            for lock in (0.25, 0.5, 1.0, None):
                for x in (70, T1015):
                    for dstop in (None, 1.5):
                        L.append(dict(kind="A", ns=ns, nb=nb, stp=stp, tgt=tgt, lock=lock, x=x, dstop=dstop))
    return L


def round_setups():
    L = []
    for same in (True, False):
        for ns, nb in ((2, 1), (2, 0)):
            for stp, tgt in ((5.0, 3.0), (3.0, 2.0), (2.0, 1.0)):
                for lock in (0.25, 0.5, None):
                    for floor in ("green", "half", None):
                        for rounds in (2, 3, 99):
                            for delay in (1, 3):
                                L.append(dict(kind="B", same=same, ns=ns, nb=nb, stp=stp, tgt=tgt, lock=lock,
                                              floor=floor, rounds=rounds, delay=delay))
    return L


STEADY = dict(kind="A", ns=2, nb=1, stp=5.0, tgt=3.0, lock=0.25, x=70, dstop=None)
LAB3 = [STEADY, dict(STEADY, lock=0.5), dict(kind="A", ns=2, nb=0, stp=5.0, tgt=3.0, lock=None, x=T1015, dstop=1.5)]


def label(s):
    if s["kind"] == "A":
        legs = f"{s['ns']} sell{'s' if s['ns'] > 1 else ''}" + (f" + {s['nb']} buy{'s' if s['nb'] > 1 else ''}"
                                                                 if s["nb"] else "")
        return (f"{legs} at 9:15, stop {s['stp']:g}% target {s['tgt']:g}%, "
                + (f"lock +{s['lock']:g}%" if s["lock"] else "no lock") + f", out {'15:10' if s['x'] == 70 else '10:15'}"
                + (f", day stop -{s['dstop']:g}%" if s["dstop"] else ""))
    legs = f"{s['ns']} sells" + (" + 1 buy" if s["nb"] else "")
    return (f"Steady, then after its lock {'the same stocks' if s['same'] else 'the next-best stocks'} again ({legs}), "
            f"stop {s['stp']:g}% target {s['tgt']:g}%, " + (f"lock +{s['lock']:g}%" if s["lock"] else "no lock")
            + ", " + {"green": "keep the day green", "half": "keep half the morning", None: "no floor"}[s["floor"]]
            + f", up to {'any number of' if s['rounds'] > 9 else s['rounds']} rounds"
            + (", 15 min later" if s["delay"] > 1 else ""))


def day_result(D, s, sh, by, r1=None):
    """the day's rupees for setup s (sh, by: the AI's ranked sells / buys of the day)"""
    if s["kind"] == "A":
        legs = [(x, -1) for x in sh[:s["ns"]]] + [(x, 1) for x in by[:s["nb"]]]
        if not legs:
            return 0.0
        r = run_round(D, legs, 0, s["stp"], s["tgt"], s["x"], s["lock"], dstop=s["dstop"])
        return r[0] if r else 0.0
    if r1 is None:
        return 0.0
    tot, t_end, how = r1
    if how != "lock":
        return tot
    base = [(x, -1) for x in sh[:2]] + [(x, 1) for x in by[:1]]
    ps, pb, n = 2, 1, 1
    morning = tot
    while n < s["rounds"]:
        e = t_end + s["delay"]
        if e > T1430:
            break
        if s["same"]:
            legs = [(x, d) for x, d in base if (d < 0 and s["ns"]) or (d > 0 and s["nb"])]
        else:
            legs = [(x, -1) for x in sh[ps:ps + s["ns"]]] + [(x, 1) for x in by[pb:pb + s["nb"]]]
            ps, pb = ps + s["ns"], pb + s["nb"]
        if not legs:
            break
        fl = {"green": 0.0, "half": 0.5 * morning, None: None}[s["floor"]]
        r = run_round(D, legs, e, s["stp"], s["tgt"], 70, s["lock"], prev=tot, floor=fl)
        if r is None:
            break
        tot += r[0]
        n += 1
        t_end, how = r[1], r[2]
        if how != "lock":
            break
    return tot


def stats(v, dates):
    v = np.asarray(v, float)
    n = len(v)
    h = n // 2
    yrs = pd.to_datetime(pd.Series(dates)).dt.year.values
    return dict(green=float((v > 0).mean() * 100), red=int((v < 0).sum()), rs=float(v.mean()), worst=float(v.min()),
                fall=fall(v), h1=float(v[:h].mean()), h2=float(v[h:].mean()),
                years={int(y): float(v[yrs == y].mean()) for y in sorted(set(yrs)) if (yrs == y).sum() >= 40})


def main():
    guard()
    os.makedirs(OUTD, exist_ok=True)
    sys.path.insert(0, SAI)
    import open_paper as OP
    GR = OP.GR
    d0, src = load_scan(OP, GR)
    C = OP.add_feats(d0["C"])
    note(f"{len(C):,} opening gaps from {src}; data {OP.dt(C.day.min())}..{OP.dt(C.day.max())}")
    JS = junk_set(OP, C, d0)
    U = OP.universes(C, JS)
    PX, WH = d0["PX"], d0["WHY"]
    blk = getattr(OP, "blocked_on", lambda ds: set())
    for key in (SHORT, BUY):
        S = U[key]
        S["N"] = OP.nets(S["d"], S["ep"], PX[S["I"]], WH[S["I"]])
    Ss, Sb = U[SHORT], U[BUY]
    AIS = {}
    for nm, fn in (("the bots' AI", lambda S: OP.walk(S)[0]), ("AI 2", lambda S: walk_other(OP, GR, S, AI2)),
                   ("AI 3", lambda S: walk_other(OP, GR, S, AI3))):
        note(f"{nm}: month by month ...")
        AIS[nm] = (ranked(OP, Ss, fn(Ss), 10, blk), ranked(OP, Sb, fn(Sb), 5, blk))
    ps = AIS["the bots' AI"][0]
    first = min(ps) if ps else None
    if first is None:
        raise SystemExit("the AI has no test months yet (too little data) - nothing to show")
    days = np.array(sorted(int(x) for x in set(C.day.values) if x >= first))
    dates = [f"{OP.dt(d)}" for d in days]
    need = {}
    for sh_, by_ in AIS.values():
        for d in days:
            for s_ in sh_.get(int(d), []) + by_.get(int(d), []):
                need.setdefault(s_, set()).add(int(d))
    note(f"{len(days)} days; reading the candles of {len(need):,} stocks ...")
    bars = {}
    for i, (sym, dset) in enumerate(sorted(need.items()), 1):
        try:
            day, bar, o, h, l, c, v = GR.read_bars(f"{GR.SRC}/{sym}.csv")
        except Exception:
            continue
        for dn in dset:
            a, b = int(np.searchsorted(day, dn)), int(np.searchsorted(day, dn, side="right"))
            if b > a and a > 0 and bar[a] == 0 and o[a] > 0:
                bars[(sym, dn)] = (bar[a:b], o[a:b], h[a:b], l[a:b], c[a:b], float(c[a - 1]))
        if i % 500 == 0:
            note(f"   {i:,}/{len(need):,} stocks")
    SET = morning_setups() + round_setups()
    si = {json.dumps(s, sort_keys=True): i for i, s in enumerate(SET)}
    iS = si[json.dumps(STEADY, sort_keys=True)]
    note(f"{len(SET):,} setups x {len(days)} days with the bots' AI ...")
    sh_all, by_all = AIS["the bots' AI"]
    M = np.zeros((len(SET), len(days)))
    for n_, dn in enumerate(days):
        D = Day(OP, bars, int(dn))
        sh, by = sh_all.get(int(dn), []), by_all.get(int(dn), [])
        legs1 = [(x, -1) for x in sh[:2]] + [(x, 1) for x in by[:1]]
        r1 = run_round(D, legs1, 0, 5.0, 3.0, 70, 0.25) if legs1 else None
        for k, s in enumerate(SET):
            M[k, n_] = day_result(D, s, sh, by, r1)
        if (n_ + 1) % 100 == 0:
            note(f"   {n_ + 1}/{len(days)} days")
    nt = int(len(days) * 2 / 3)
    tr, te = slice(0, nt), slice(nt, len(days))
    base = {p: stats(M[iS, sl], dates[sl]) for p, sl in (("all", slice(None)), ("tr", tr), ("te", te))}
    ok = []
    for k in range(len(SET)):
        if k == iS:
            continue
        a = stats(M[k, tr], dates[tr])
        if a["green"] >= base["tr"]["green"] - 2 and a["worst"] >= 1.3 * min(base["tr"]["worst"], -1.0):
            ok.append((a["rs"], k))
    ok.sort(reverse=True)
    cand = [k for rs_, k in ok[:10] if rs_ > base["tr"]["rs"]]
    other = {}

    def ai_check(k):
        res = []
        for nm in ("AI 2", "AI 3"):
            sh2, by2 = AIS[nm]
            vk, vb = [], []
            for dn in days:
                D = Day(OP, bars, int(dn))
                sh, by = sh2.get(int(dn), []), by2.get(int(dn), [])
                legs1 = [(x, -1) for x in sh[:2]] + [(x, 1) for x in by[:1]]
                r1 = run_round(D, legs1, 0, 5.0, 3.0, 70, 0.25) if legs1 else None
                vk.append(day_result(D, SET[k], sh, by, r1))
                vb.append(day_result(D, STEADY, sh, by, r1))
            a, b = stats(vk, dates), stats(vb, dates)
            other[(nm, k)] = (a, b)
            res.append(a["rs"] > b["rs"] and a["green"] >= b["green"] - 2)
        return res
    found, tried = None, []
    for k in cand:
        t, f_ = stats(M[k, te], dates[te]), stats(M[k], dates)
        pt = (t["rs"] - base["te"]["rs"] >= max(50.0, 0.1 * abs(base["te"]["rs"])) and t["green"] >= base["te"]["green"] - 2
              and f_["h1"] > base["all"]["h1"] and f_["h2"] > base["all"]["h2"])
        pa = ai_check(k) if pt else [False, False]
        tried.append((k, t, pt, pa))
        if pt and any(pa):
            found = k
            break
    # ------------------------------------------------------------------ report
    tm = datetime.now(IST)
    A = base["all"]
    say(f"SETUP LAB {VERSION} - {tm:%a %d %b %H:%M} IST (read-only, {(time.time() - T0) / 60:.1f} min)")
    say(f"{len(days)} days {dates[0]}..{dates[-1]}, the bots' AI, Rs1 lakh a day after costs; "
        f"{len(SET):,} setups ({sum(s['kind'] == 'A' for s in SET)} morning, {sum(s['kind'] == 'B' for s in SET)} with rounds)")
    say("")
    say("1) THE DAILY LAB'S 3, RE-CHECKED WITH THE BOTS' AI      green  red  Rs a day   worst day   deepest fall")
    for nm, s in zip(("Steady (what the bot trades)", "Steady, lock at +0.5%", "2 sells, out 10:15, day stop"), LAB3):
        a = stats(M[si[json.dumps(s, sort_keys=True)]], dates)
        say(f"   {nm:<50}{a['green']:>5.0f}%{a['red']:>5}{rsf(a['rs']):>10}{rsf(a['worst']):>12}{rsf(a['fall']):>14}")
    say("")
    say(f"2) THE SEARCH: chosen on the first {nt} days only, proven on the last {len(days) - nt} (never used to choose)")
    say(f"   Steady on the first {nt}: {base['tr']['green']:.0f}% green, {rsf(base['tr']['rs'])} a day | on the last "
        f"{len(days) - nt}: {base['te']['green']:.0f}% green, {rsf(base['te']['rs'])} a day")
    if not cand:
        say("   no setup made more Rs a day than Steady on the first days without losing green days")
    for n_, (k, t, pt, pa) in enumerate(tried, 1):
        a = stats(M[k, tr], dates[tr])
        say(f" {n_} {label(SET[k])}")
        say(f"   first days {a['green']:.0f}% green {rsf(a['rs'])} a day | last days {t['green']:.0f}% green "
            f"{rsf(t['rs'])} a day -> " + ("beats Steady" if pt else "NOT clearly better than Steady")
            + ("" if not pt else " | other AIs: " + " ".join("yes" if x else "no" for x in pa)))
        if n_ >= 5 and found is None:
            if len(cand) > n_:
                say(f"   ... {len(cand) - n_} more tried, none clearly better")
            break
    say("")
    if found is not None:
        a, b = stats(M[found], dates), A
        say("FOUND ONE: " + label(SET[found]))
        say(f"   all {len(days)} days: {a['green']:.0f}% green ({b['green']:.0f}% Steady), {rsf(a['rs'])} a day "
            f"({rsf(b['rs'])}), red days {a['red']} ({b['red']}), worst day {rsf(a['worst'])} ({rsf(b['worst'])}), "
            f"deepest fall {rsf(a['fall'])} ({rsf(b['fall'])})")
        say("   halves " + f"{rsf(a['h1'])} {rsf(a['h2'])} (Steady {rsf(b['h1'])} {rsf(b['h2'])}) | years "
            + " ".join(f"{y} {rsf(v)}" for y, v in a["years"].items()))
        for nm in ("AI 2", "AI 3"):
            if (nm, found) in other:
                x, y = other[(nm, found)]
                say(f"   {nm}: {x['green']:.0f}% green {rsf(x['rs'])} a day (its Steady {y['green']:.0f}% {rsf(y['rs'])})")
        verdict = "FOUND ONE: " + label(SET[found]) + f" - {rsf(a['rs'])} a day, {a['green']:.0f}% green"
    else:
        verdict = "NOTHING BEATS STEADY on the days it was not chosen on - keep Steady as it is"
        say(verdict)
    pd.DataFrame({"date": dates, "steady": M[iS], **({"found": M[found]} if found is not None else {})}).to_csv(
        f"{OUTD}/days.csv", index=False)
    say("")
    say("SUMMARY")
    for nm, s in zip(("Steady", "Steady lock 0.5%", "2 sells out 10:15"), LAB3):
        a = stats(M[si[json.dumps(s, sort_keys=True)]], dates)
        say(f"- {nm}: {a['green']:.0f}% green, {rsf(a['rs'])} a day, worst {rsf(a['worst'])}")
    say("- " + verdict)
    with open(f"{OUTD}/report.txt.tmp", "w") as fh:
        fh.write("\n".join(LINES) + "\n")
    os.replace(f"{OUTD}/report.txt.tmp", f"{OUTD}/report.txt")
    tg("\n".join(["Setup lab done"] + LINES[LINES.index("SUMMARY") + 1:]))


if __name__ == "__main__":
    main()
