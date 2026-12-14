"""lab_sim tests: python3 tests/labsim_test.py  (needs numpy + pandas; makes fake servers under /tmp/lst)"""
import importlib
import json
import math
import os
import shutil
import subprocess
import sys
import time

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.join(os.path.dirname(HERE), "tools")
sys.path.insert(0, HERE)
import labsim_fake as FK  # noqa: E402
import tgcap  # noqa: E402

ROOT = "/tmp/lst"
PY = sys.executable
RES = []


def ok(name, cond, info=""):
    RES.append((name, bool(cond)))
    print(f"{'PASS' if cond else 'FAIL'} {name} {info}", flush=True)


def load(sai):
    os.environ["SAI"] = sai
    sys.path.insert(0, TOOLS)
    import lab_sim
    return importlib.reload(lab_sim)


def run(sai, args, now, tg_url=None, extra=None):
    env = dict(os.environ, SAI=sai, LS_NOW=now, LS_OFFLINE="1", TG_API=tg_url or "http://127.0.0.1:9")
    env.pop("LS_FORCE", None)
    env.update(extra or {})
    p = subprocess.run([PY, f"{TOOLS}/lab_sim.py"] + args, env=env, capture_output=True, text=True, timeout=1800)
    return p.stdout + p.stderr


# ------------------------------------------------------------------ unit tests
def t_features(L):
    rng = np.random.default_rng(5)
    n = 14
    C = 100 * np.exp(np.cumsum(rng.normal(0, 0.003, (n, 75)), 1) + np.arange(n)[:, None] * 0.001)
    O = C * (1 + rng.normal(0, 0.001, C.shape))
    H = np.maximum(O, C) * 1.002
    Lo = np.minimum(O, C) * 0.998
    V = rng.integers(1000, 5000, C.shape).astype(float)
    C[3, 10] = O[3, 10] = H[3, 10] = Lo[3, 10] = V[3, 10] = np.nan            # a missing candle
    days = np.arange(20000, 20000 + n)
    F = L.feats(days, np.stack([O, H, Lo, C, V]))
    c = C.ravel()[np.isfinite(C.ravel())]
    h = H.ravel()[np.isfinite(C.ravel())]
    lo = Lo.ravel()[np.isfinite(C.ravel())]
    e = [c[0]]
    for x in c[1:]:
        e.append(e[-1] + 0.2 * (x - e[-1]))
    ok("feat EMA 9 = textbook", np.allclose(F["e9"].ravel()[np.isfinite(C.ravel())], e))
    ag = al = None
    rs_ = [np.nan]
    for i in range(1, len(c)):
        d = c[i] - c[i - 1]
        g, l_ = max(d, 0), max(-d, 0)
        ag = g if ag is None else ag + (g - ag) / 14
        al = l_ if al is None else al + (l_ - al) / 14
        rs_.append(100 - 100 / (1 + ag / al) if al > 0 else 100.0)
    rs_ = np.array(rs_)
    rs_[:14] = np.nan
    ok("feat RSI 5m = Wilder", np.allclose(F["rsi5"].ravel()[np.isfinite(C.ravel())], rs_, equal_nan=True))
    tr = [h[0] - lo[0]] + [max(h[i] - lo[i], abs(h[i] - c[i - 1]), abs(lo[i] - c[i - 1])) for i in range(1, len(c))]
    a = [tr[0]]
    for x in tr[1:]:
        a.append(a[-1] + (x - a[-1]) / 14)
    a = np.array(a)
    a[:14] = np.nan
    ok("feat ATR = Wilder", np.allclose(F["atr"].ravel()[np.isfinite(C.ravel())], a, equal_nan=True))
    d = 12
    tp = (H[d] + Lo[d] + C[d]) / 3
    vw = np.cumsum(tp * V[d]) / np.cumsum(V[d])
    ok("feat VWAP", np.allclose(F["vwap"][d], vw))
    vn = np.nanmean(V[2:12], 0)
    ok("feat volume vs the 10 days before", np.allclose(F["volx"][d], V[d] / vn))
    turn = np.nansum(C * V, 1)
    ok("feat turnover average of the 10 days before", np.isclose(F["liq"][d], turn[2:12].mean()))
    ok("feat previous close", np.isclose(F["pc"][d], C[d - 1, -1]))
    ok("feat 15-min move", np.isclose(F["r15"][d, 20], C[d, 20] / C[d, 17] - 1))
    ok("feat 1-hour high before", np.isclose(F["hi12"][d, 30], H[d, 18:30].max()) and np.isnan(F["hi12"][d, 5]))
    r15c = C[:, 2::3].ravel()
    R = F["rsi15"][d]
    ok("feat RSI 15m counts a 15-min candle only once it closed",
       np.isfinite(R).all() and R[0] == R[1] and R[2] == R[3] == R[4] and R[5] == R[6] == R[7]
       and not R[1] == R[2] and not R[4] == R[5])


def t_lookahead(L):
    rng = np.random.default_rng(9)
    n = 40
    C = 300 * np.exp(np.cumsum(rng.normal(0, 0.004, (n, 75)), 1) + np.cumsum(rng.normal(0, 0.01, n))[:, None])
    O = np.roll(C, 1, 1)
    O[:, 0] = C[:, 0] * 0.999
    H, Lo = np.maximum(O, C) * 1.003, np.minimum(O, C) * 0.997
    V = rng.integers(2e5, 6e5, C.shape).astype(float)
    days = np.arange(20500, 20500 + n)
    M1 = np.stack([O, H, Lo, C, V])
    M2 = M1.copy()
    d0, b0 = 30, 40
    M2[:, d0, b0 + 1:] *= rng.uniform(0.5, 1.5, M2[:, d0, b0 + 1:].shape)
    M2[:, d0 + 1:] *= rng.uniform(0.5, 1.5, M2[:, d0 + 1:].shape)
    nif = (days, rng.normal(0, 0.001, (n, 75)))
    F1, F2 = L.feats(days, M1, nif), L.feats(days, M2, nif)
    past = np.zeros((n, 75), bool)
    past[:d0] = True
    past[d0, :b0 + 1] = True
    bad = [k for k in L.FEATS if not np.allclose(np.where(past, F1[k], 0), np.where(past, F2[k], 0), equal_nan=True)]
    bad += [k for k in L.SCALS if not np.allclose(F1[k][:d0 + 1], F2[k][:d0 + 1], equal_nan=True)]
    ok("no look-ahead: every indicator up to a candle is the same when later candles change", not bad, str(bad))
    s1, s2 = L.score(F1), L.score(F2)
    ok("no look-ahead: the score", all(np.array_equal(np.where(past, a, 0), np.where(past, b, 0)) for a, b in zip(s1, s2)))
    g1, g2 = L.signals(F1, *s1), L.signals(F2, *s2)
    past2 = past.copy()
    past2[d0, b0] = False                                    # the signal candle needs the next candle to trade
    diff = [p for p in L.PL for i in (0, 1) if not np.array_equal(g1[p][i] & past2, g2[p][i] & past2)]
    ok("no look-ahead: the 7 patterns", not diff, str(diff))
    ok("patterns fire on random data", sum(int(g1[p][i].sum()) for p in L.PL for i in (0, 1)) > 20)


def mk(L, rows):
    """one-day F from a list of (bar, o, h, l, c) changes on a flat 100 day"""
    O, H, Lo, C = (np.full((1, 75), 100.0) for _ in range(4))
    H += 0.1
    Lo -= 0.1
    for b, o, h, l_, c in rows:
        O[0, b], H[0, b], Lo[0, b], C[0, b] = o, h, l_, c
    return dict(O=O, H=H, L=Lo, C=C)


def t_trades(L):
    X1, X2 = L.EXITS

    def one(rows, side, ex, b=10):
        T = L.trades(mk(L, rows), [0], [b], [side], ex)
        return {k: (v[0] if len(v) else None) for k, v in T.items()}

    def exp_net(gross, slip, ratio, side):
        bv, sv = (50000, 50000 * ratio) if side > 0 else (50000 * ratio, 50000)
        return 50000 * (gross - slip) - float(L.charges(bv, sv))
    t = one([(13, 100.5, 101.6, 99.9, 101.0)], 1, X1)
    ok("trade: long target", t["why"] == 2 and t["xb"] == 13 and np.isclose(t["px"], 101.5)
       and np.isclose(t["net_rs"], exp_net(0.015, 0.001, 1.015, 1)), f"{t['net_rs']:.2f}")
    t = one([(12, 98.9, 99.0, 98.5, 98.8)], 1, X1)
    ok("trade: long stop, candle opens past it -> its open", t["why"] == 1 and np.isclose(t["px"], 98.9)
       and np.isclose(t["net_rs"], exp_net(-0.011, 0.003, 0.989, 1)), f"{t['net_rs']:.2f}")
    t = one([(12, 100.0, 101.6, 99.2, 100.0)], 1, X1)
    ok("trade: stop and target in one candle -> stop", t["why"] == 1 and np.isclose(t["px"], 99.25))
    t = one([(16, 100.2, 100.4, 100.1, 100.3)], 1, X1)
    ok("trade: 30m time exit at the 6th candle's close", t["why"] == 0 and t["xb"] == 16 and np.isclose(t["px"], 100.3)
       and np.isclose(t["net_rs"], exp_net(0.003, 0.002, 1.003, 1)))
    t = one([(13, 98.0, 98.2, 97.9, 98.1)], -1, X1)
    ok("trade: short target, gap past it -> its open", t["why"] == 2 and np.isclose(t["px"], 98.0)
       and np.isclose(t["net_rs"], exp_net(0.02, 0.001, 0.98, -1)), f"{t['net_rs']:.2f}")
    t = one([(70, 100.5, 100.6, 100.4, 100.5)], 1, X2)
    ok("trade: day exit at the 15:10 close", t["why"] == 0 and t["xb"] == 70 and np.isclose(t["px"], 100.5))
    t = one([(16, 100.3, 100.3, 100.3, 100.3)], 1, X1)
    ok("trade: a frozen exit candle costs 1% more", np.isclose(t["net_rs"], exp_net(0.003 - 0.01, 0.002, 1.003, 1)))
    t = one([(11, 100.0, 100.2, 99.1, 99.5)], 1, X1)
    ok("trade: stop inside the entry candle", t["why"] == 1 and t["xb"] == 11 and np.isclose(t["px"], 99.25))
    ok("charges = Angel One (Rs50k round trip)", np.isclose(float(L.charges(50000, 50000)), 65.0, atol=1.5),
       f"{float(L.charges(50000, 50000)):.2f}")


def t_bigmoves(L):
    C = np.full((1, 75), 100.0)
    C[0, 7:] = 102.0
    C[0, 8:] = 102.5
    C[0, 22:] = 102.5 * 0.98
    B = L.big_moves(C, np.array([True]))
    ok("big moves: 1.5% in 15 min, no overlap", B.shape[0] == 2 and list(B[:, 1].astype(int)) == [5, 20]
       and np.isclose(B[0, 2], 0.02) and np.isclose(B[1, 2], -0.02), str(B.tolist()))


def t_first3(L):
    rng = np.random.default_rng(2)
    n = 4000
    A = np.c_[rng.integers(0, 4, n), rng.integers(0, 30, n), rng.integers(3, 67, n), -rng.uniform(0, 5, n),
              rng.integers(0, 50, n), rng.normal(0, 300, n), np.zeros(n)]
    F3 = L.first3([A[:2000], A[2000:]])
    import pandas as pd
    for code in (2, -1):
        sub = F3[F3[:, 0] == code]
        got = L.k_daily(pd.DataFrame(dict(day=sub[:, 1].astype(int), bar=sub[:, 2], nvx=sub[:, 3], sym=sub[:, 4],
                                          net_rs=sub[:, 5])), 1, list(range(30)))
        if code >= 0:
            src = A[A[:, 0] == code]
        else:
            src = A[(A[:, 0] // (2 * len(L.EXITS)) == 0) & (A[:, 0] % len(L.EXITS) == 0)]
        want = []
        for d in range(30):
            x = src[src[:, 1] == d]
            if not len(x):
                want.append(0.0)
                continue
            o = np.lexsort((x[:, 4], x[:, 3], x[:, 2]))
            want.append(x[o[0], 5])
        ok(f"first trade a day (set {code})", np.allclose(got, want))


# ------------------------------------------------------------------ end to end
def t_day(tg_url):
    sai = f"{ROOT}/rw"
    out = run(sai, ["day"], "2026-12-15 10:30", tg_url)
    ok("day: refuses in market hours", "not in market hours" in out and not os.path.exists(f"{sai}/data/lab/sim/day_2026-12-15.json"))
    t0 = time.time()
    out = run(sai, ["day"], "2026-12-16 16:50", tg_url)
    ok("day: reviews 14, 15, 16 Dec (forward days start 14 Dec)", all(f"2026-12-{d}: reviewed" in out for d in (14, 15, 16))
       and "2026-12-11" not in out, out[-300:])
    msgs = [json.loads(x) for x in open(f"{ROOT}/tg.jsonl")] if os.path.exists(f"{ROOT}/tg.jsonl") else []
    ok("day: one Telegram (the latest day), under 4,000 characters",
       len(msgs) == 1 and "LAB REVIEW Wed 16 Dec" in msgs[0]["text"] and len(msgs[0]["text"]) < 4000)
    a = open(f"{sai}/data/lab/sim/fwd/trades_2026-12-16.csv.gz", "rb").read()
    out = run(sai, ["day"], "2026-12-16 20:20", tg_url)
    ok("day: a second run changes nothing", "reviewed" not in out and len(open(f"{ROOT}/tg.jsonl").readlines()) == 1)
    out = run(sai, ["day", "2026-12-16"], "2026-12-16 20:21", tg_url, {"LS_FORCE": "1"})
    import gzip
    same = gzip.decompress(a) == gzip.decompress(open(f"{sai}/data/lab/sim/fwd/trades_2026-12-16.csv.gz", "rb").read())
    ok("day: a forced redo gives the same paper trades", same)
    out = run(sai, ["day", "2026-12-11"], "2026-12-16 20:22", tg_url)
    ok("day: no days before the patterns were fixed", "before the patterns were fixed" in out)
    # NIFTYBEES without the day: 3 of the 5 big stocks have it -> reviewed without Nifty; none -> not yet
    nb = f"{sai}/ml_data/NIFTYBEES.csv"
    keep = open(nb).read()
    lines = keep.rstrip("\n").split("\n")
    open(nb, "w").write("\n".join(lines[:-75]) + "\n")                   # drop 18 Dec from NIFTYBEES
    out = run(sai, ["day", "2026-12-18"], "2026-12-18 16:50", tg_url)
    ok("day: NIFTYBEES short and no big stocks -> not yet", "not in ml_data yet" in out, out[-200:])
    for i, s_ in enumerate(("RELIANCE", "HDFCBANK", "ICICIBANK")):
        shutil.copy(f"{sai}/ml_data/STK0{20 + i}.csv", f"{sai}/ml_data/{s_}.csv")
    out = run(sai, ["day", "2026-12-18"], "2026-12-18 16:51", tg_url)
    ok("day: NIFTYBEES short but 3 big stocks full -> reviewed without Nifty", "without Nifty" in out and "reviewed" in out,
       out[-300:])
    open(nb, "w").write(keep)
    for s_ in ("RELIANCE", "HDFCBANK", "ICICIBANK"):
        os.remove(f"{sai}/ml_data/{s_}.csv")
    os.remove(f"{sai}/data/lab/sim/day_2026-12-18.json")
    J = json.load(open(f"{sai}/data/lab/sim/day_2026-12-14.json"))
    ok("day: the recorder comparison is there", J["recorder"] and J["recorder"]["up_n"] + J["recorder"]["dn_n"] > 0,
       str(J["recorder"]))


def t_hist(tg_url):
    a, b = f"{ROOT}/rw", f"{ROOT}/rw2"
    shutil.rmtree(b, ignore_errors=True)
    shutil.copytree(a, b)
    shutil.rmtree(f"{b}/data/lab/sim", ignore_errors=True)
    out = run(a, ["history"], "2026-12-15 10:00", tg_url)
    ok("history: refuses on a weekday 7:30-16:15", "not now" in out)
    out = run(a, ["history"], "2026-12-15 22:30", tg_url, {"LS_STOP_AFTER": "17"})
    ok("history: pauses (for the morning) and keeps its place", "paused after 17" in out, out[-200:])
    t0 = time.time()
    out = run(a, ["history"], "2026-12-16 22:30", tg_url)
    ok("history: goes on the next night and finishes", "3-year test done" in out, out[-400:])
    el = time.time() - t0
    out2 = run(b, ["history"], "2026-12-19 10:00", tg_url)                # a Saturday morning: allowed
    s1, s2 = (json.load(open(f"{x}/data/lab/sim/hist/summary.json")) for x in (a, b))
    for s in (s1, s2):
        s.pop("made")

    def same(x, y):
        if isinstance(x, dict):
            return set(x) == set(y) and all(same(x[k], y[k]) for k in x)
        if isinstance(x, list):
            return len(x) == len(y) and all(same(u, v) for u, v in zip(x, y))
        if isinstance(x, float) and isinstance(y, float):
            return math.isclose(x, y, rel_tol=1e-9, abs_tol=1e-9)
        return x == y
    ok("history: paused + resumed = one go (every number, to 9 digits)", same(s1, s2))
    S = s1
    passed = [k for k, c in S["combos"].items() if c["k1"]["t"] >= 3 and c["k1"]["h1"] > 0 and c["k1"]["h2"] > 0]
    ok("history: random data -> no pattern passes", not passed, str(passed))
    ok("history: costs make random trading lose", np.mean([c["per_trade"]["avg"] for c in S["combos"].values()
                                                          if c["per_trade"]["trades"] > 30]) < 0)
    out = run(a, ["history"], "2026-12-17 22:30", tg_url)
    ok("history: done once, not again", "already" in out or "is done" in out)
    return el


def t_edge(tg_url):
    sai = f"{ROOT}/edge"
    out = run(sai, ["history"], "2026-12-19 10:00", tg_url)
    S = json.load(open(f"{sai}/data/lab/sim/hist/summary.json"))
    c = S["combos"]["VS both 30m"]
    ok("history: a planted edge is found (VS both, 30m)", c["per_trade"]["avg"] > 0.3 and c["per_trade"]["t"] > 3
       and c["k1"]["avg"] > 0, f"{c['per_trade']['avg']:.2f}% a trade, t {c['per_trade']['t']:.1f}, {c['k1']['avg']:.0f} Rs/day")
    out = run(sai, ["week"], "2026-12-19 11:00", tg_url)
    ok("week: the planted pattern shows as held up", "Held up" in out and "VS" in out.split("Best of the rest")[0], out[:900])
    out = run(sai, ["check", "STK010", "2026-12-15", "11:00"], "2026-12-19 11:30", tg_url)
    ok("check: a past time prints the score and its record", "SCORE" in out and "RSI 5m" in out and "3 years" in out, out)
    out = run(sai, ["status"], "2026-12-19 11:30", tg_url)
    ok("status", "3-year test: done" in out, out[:300])


def main():
    import pandas
    print(f"python {sys.version.split()[0]}, numpy {np.__version__}, pandas {pandas.__version__}")
    shutil.rmtree(ROOT, ignore_errors=True)
    os.makedirs(ROOT)
    syms, days = FK.make_sai(f"{ROOT}/rw", n=50, edge=False, seed=11)
    FK.make_rec(f"{ROOT}/rw", "2026-12-14", syms[10:25])
    FK.make_sai(f"{ROOT}/edge", n=50, edge=True, seed=12)
    L = load(f"{ROOT}/rw")
    t_features(L)
    t_lookahead(L)
    t_trades(L)
    t_bigmoves(L)
    t_first3(L)
    srv, url = tgcap.serve(f"{ROOT}/tg.jsonl")
    t_day(url)
    el = t_hist(url)
    print(f"(history on {len(syms)} fake stocks x {len(days)} days: {el:.1f} s)")
    t_edge(url)
    bad = [n for n, g in RES if not g]
    print(f"\n{len(RES) - len(bad)} of {len(RES)} passed" + (f"; FAILED: {bad}" if bad else ""))
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
