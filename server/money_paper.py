#!/usr/bin/env python3
"""money_paper.py v1.2 (2026-12-07) - PAPER ONLY, it never places an order and never calls Kite or Angel One: THE MONEY
AI (the 3-year real-money lab, round 3) forward on paper. User 1 Dec: "Let's start with 26k first", "Test and prepare
this bot for every scenario".
  morning  cron 9:05 IST Mon-Fri: waits for the paper bot's 9:06 rows (data/openpaper/morning_<date>_early.csv.gz,
           written by open_paper at ~9:06:10 from the pre-open's indicative prices), scores every +0.5..+8% gap-up with
           the money AI (5 regressors averaged; each forecasts a short's net % at target 2% / stop 5%), skips stocks
           Angel One blocks for the bot (data/live/blocked.json), under Rs20, or with the NSE price band nearer than
           5.5%, takes the best k (default 2) -> data/money/picks_<date>.json (+ one Telegram line unless quiet)
  evening  cron 19:20 IST Mon-Fri: settles every unsettled pick day on the 5-min candles: the 9:06 limit (5% under the
           9:06 price) fills at the 9:15 open; target 2% (a resting order: no spread), stop 5%, out 15:10; Rs65,000 a
           trade (setting) with Angel One charges -> data/money/journal.csv (+ one Telegram line unless quiet); also
           saves NSE's band list for the next morning
  train    the 5 money AIs on 9:06-like prices from data/aifade/rows_*.zip + extra.zip (the 3-year data, to 30 Nov
           2026) -> data/money/models.pkl, and the same on days before 2026-11-01 -> models_replay.pkl
  replay   every recorded 9:06 morning from 2026-11-01 with the replay models (they never saw those days) -> journal
  status | test (self-checks) | set k <n> | set size <rupees> | quiet on | quiet off
v1.2 (7 Dec): the 9:06 list the live bot goes down is 40 long (was 15) - live_trader v5.8 (Safe TOM) takes up to 20
legs, and more once the money is past Rs7.8 lakh"""
import fcntl, glob, gzip, io, json, os, pickle, sys, time, zipfile
from datetime import date, datetime, timedelta
import numpy as np
import pandas as pd

VERSION = "v1.2"
SAI = os.environ.get("SAI", "/root/sai")
sys.path.insert(0, SAI)
import setup_lab as SL                                         # noqa: E402  (Telegram, IST, lab guard)
import open_paper as OP                                        # noqa: E402  (candles, exit engine, holidays, blocked)

GR = OP.GR
IST = SL.IST
OUT = f"{SAI}/data/money"
SETF, JOURF, MODF, REPF = f"{OUT}/settings.json", f"{OUT}/journal.csv", f"{OUT}/models.pkl", f"{OUT}/models_replay.pkl"
AF, NSED = f"{SAI}/data/aifade", f"{SAI}/data/aifade_nse"
DEF = dict(k=2, size=65000.0, quiet=True, stop=5.0, target=2.0, min_price=20.0, gap_lo=0.5, gap_hi=8.0, limit_pct=5.0,
           risk_max=0.25, list_n=40)
FEATS = ['gap_real', 'gap_atr', 'atr20', 'prev_ret', 'prev_rng', 'ret5', 'ret20', 'dhi', 'dlo', 'prev_cpos',
         'prev_vr', 'room', 'mkt_gap', 'mkt_up', 'mkt_dn', 'nifty_prev', 'log_price', 'log_turn', 'dow',
         'dsince', 'fno', 'cnt_up', 'cnt_dn', 'lav']
BANDS = (0.02, 0.05, 0.10, 0.20)
BASE, LABEL_SIZE, REPLAY_FROM = 0.0005, 43000.0, "2026-11-01"
JCOLS = ["date", "src", "rank", "sym", "gap906", "px906", "pred", "open", "filled", "exit", "why", "exit_bar", "net_pct",
         "rs", "size", "note"]
WHY = {0: "15:10", 1: "stop", 2: "target", 3: "band", 4: "stuck"}
# 9:05 indicative-open error (% of the previous close) by liquidity tier x gap bucket, measured on 9,906 stock-days
# (4-27 Nov 2026): [share with a 9:05 price] + 41 quantiles 0..100%; -1 = all cells together
NQ = json.loads('{"0":[0.8409,-1.837,-1.564,-1.008,-0.756,-0.677,-0.515,-0.368,-0.331,-0.231,-0.129,-0.05,-0.028,-0.005,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.02,0.137,0.249,0.27,0.3,0.332,0.365,0.472,0.593,0.875,1.133,1.313,1.422,1.674,2.169,2.251,2.677],"10":[0.9806,-5.029,-1.789,-1.27,-0.881,-0.704,-0.565,-0.457,-0.357,-0.28,-0.212,-0.151,-0.089,-0.05,-0.021,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.013,0.027,0.074,0.155,0.234,0.319,0.407,0.546,0.622,0.727,0.91,1.277,1.9,7.358],"11":[0.9718,-1.949,-1.546,-1.132,-0.857,-0.629,-0.414,-0.305,-0.233,-0.18,-0.142,-0.088,-0.037,-0.013,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.005,0.04,0.083,0.173,0.255,0.304,0.339,0.386,0.467,0.526,0.58,0.764,0.851,1.005,1.127,1.294,1.379,1.502,1.858,2.807],"12":[0.9711,-2.666,-1.456,-1.094,-0.94,-0.813,-0.677,-0.478,-0.337,-0.124,-0.049,-0.003,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.005,0.04,0.089,0.126,0.151,0.167,0.231,0.287,0.362,0.399,0.436,0.556,0.667,0.719,0.798,0.95,1.032,1.227,1.379,1.613,2.059,3.75],"13":[0.9855,-2.817,-1.828,-1.324,-1.142,-0.916,-0.826,-0.705,-0.371,-0.161,0.0,0.0,0.0,0.0,0.0,0.0,0.001,0.011,0.093,0.101,0.113,0.201,0.269,0.346,0.392,0.45,0.486,0.52,0.719,0.892,0.941,0.997,1.074,1.181,1.281,1.369,1.53,1.784,2.012,2.227,2.326,4.814],"20":[0.9848,-7.281,-1.252,-0.818,-0.611,-0.465,-0.374,-0.284,-0.223,-0.167,-0.118,-0.072,-0.033,-0.012,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.024,0.048,0.071,0.115,0.15,0.191,0.232,0.296,0.348,0.411,0.474,0.565,0.667,0.809,1.038,1.506,6.1],"21":[0.9815,-3.562,-1.092,-0.852,-0.641,-0.52,-0.406,-0.323,-0.255,-0.207,-0.16,-0.1,-0.056,-0.019,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.009,0.023,0.058,0.09,0.134,0.16,0.213,0.255,0.273,0.302,0.331,0.396,0.467,0.527,0.632,0.749,0.869,1.09,1.324,1.728,4.682],"22":[0.9804,-4.095,-1.534,-1.085,-0.931,-0.725,-0.543,-0.448,-0.368,-0.312,-0.256,-0.198,-0.142,-0.057,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.008,0.033,0.068,0.135,0.174,0.209,0.248,0.309,0.397,0.494,0.582,0.687,0.735,0.849,0.921,1.083,1.357,1.608,1.878,2.21,5.653],"23":[0.9932,-5.195,-2.421,-1.671,-1.392,-1.029,-0.832,-0.756,-0.549,-0.469,-0.344,-0.28,-0.234,-0.111,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.033,0.11,0.19,0.353,0.446,0.545,0.628,0.662,0.898,1.017,1.051,1.17,1.27,1.35,1.659,1.992,2.113,2.323,2.726,14.302],"30":[0.9864,-8.734,-0.945,-0.586,-0.46,-0.358,-0.283,-0.22,-0.162,-0.114,-0.076,-0.043,-0.015,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.012,0.035,0.056,0.082,0.112,0.147,0.178,0.211,0.239,0.275,0.308,0.351,0.402,0.46,0.513,0.576,0.662,0.79,0.929,1.21,8.981],"31":[0.983,-3.017,-1.027,-0.73,-0.622,-0.523,-0.405,-0.347,-0.299,-0.26,-0.223,-0.175,-0.134,-0.097,-0.043,-0.003,0.0,0.0,0.0,0.0,0.0,0.0,0.022,0.052,0.078,0.114,0.155,0.193,0.252,0.289,0.329,0.376,0.432,0.495,0.56,0.625,0.713,0.829,1.003,1.201,1.47,6.058],"32":[0.9906,-13.637,-1.177,-0.958,-0.833,-0.759,-0.688,-0.607,-0.548,-0.471,-0.415,-0.362,-0.279,-0.247,-0.205,-0.169,-0.105,-0.059,-0.033,0.0,0.0,0.0,0.0,0.0,0.04,0.084,0.131,0.179,0.21,0.259,0.304,0.403,0.497,0.646,0.773,0.853,0.966,1.064,1.259,1.42,1.969,4.2],"33":[0.9892,-2.867,-1.849,-1.371,-1.083,-0.966,-0.851,-0.769,-0.683,-0.631,-0.56,-0.485,-0.395,-0.295,-0.24,-0.157,-0.126,-0.021,0.0,0.0,0.0,0.0,0.0,0.037,0.063,0.114,0.178,0.238,0.345,0.405,0.436,0.469,0.506,0.602,0.789,0.907,1.063,1.444,1.802,1.984,2.627,4.618],"-1":[0.98,-13.637,-1.27,-0.871,-0.66,-0.523,-0.413,-0.33,-0.263,-0.203,-0.151,-0.103,-0.056,-0.021,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.019,0.047,0.077,0.116,0.155,0.195,0.235,0.279,0.324,0.38,0.442,0.514,0.599,0.702,0.821,0.987,1.252,1.694,14.302]}')
_T0 = time.time()


def now():
    if os.environ.get("MP_NOW"):                                     # tests: a fake clock that runs on
        return datetime.fromisoformat(os.environ["MP_NOW"]).replace(tzinfo=IST) + timedelta(seconds=time.time() - _T0)
    return datetime.now(IST)


def log(s):
    print(f"{now():%H:%M:%S} {s}", flush=True)


def sett():
    try:
        d = json.load(open(SETF))
    except Exception:
        d = {}
    return {**DEF, **{k: v for k, v in d.items() if k in DEF}}


def put(path, obj):
    with open(path + ".tmp", "w") as fh:
        json.dump(obj, fh, indent=1)
    os.replace(path + ".tmp", path)


def tell(text):
    if sett()["quiet"]:
        return log("(quiet: Telegram not sent) " + text)
    if os.environ.get("MP_TEST"):
        return log("TELEGRAM >>> " + text)
    SL.tg(text)


# ---------------------------------------------------------------- costs (the lab's: Angel One + slippage + spread)
def charges(bv, sv):
    bv, sv = np.asarray(bv, float), np.asarray(sv, float)
    brk = np.clip(0.001 * bv, 5.0, 20.0) + np.clip(0.001 * sv, 5.0, 20.0)
    txn, sebi = 0.000030699 * (bv + sv), 1e-6 * (bv + sv)
    return brk + 0.00025 * sv + txn + sebi + 0.00003 * bv + 0.18 * (brk + txn + sebi)


def spread(turn):
    t = np.asarray(turn, float)
    return np.where(t >= 5e8, 0.0005, np.where(t >= 1e8, 0.0010, np.where(t >= 2e7, 0.0020, 0.0040)))


def short_net(x, w, turn, size):
    """net % of a SHORT at the open: exit/entry price ratio x, why w (0 time 1 stop 2 target 3 band 4 stuck), daily
    turnover (spread), trade size in rupees; the target is a resting order (no spread)"""
    x, w = np.asarray(x, float), np.asarray(w)
    spr = spread(turn)
    xs = np.where(w == 2, 0.0, np.where((w == 1) | (w == 3), 2 * BASE + spr, BASE + spr))
    ef = 1 - BASE
    xf = x * (1 + xs)
    xf = np.where(w == 4, xf * 1.05, xf)
    g = (ef - xf) / ef * 100
    return g - charges(size / ef * xf, size) / size * 100


# ---------------------------------------------------------------- training (the lab's pipeline, without rng20)
def rows_all():
    fs = sorted(glob.glob(f"{AF}/rows_*.zip"))
    if not fs:
        raise SystemExit(f"no {AF}/rows_*.zip (the AI Fade data job's files) - nothing to train on")
    parts = []
    for f in fs:
        z = zipfile.ZipFile(f)
        parts.append(pd.read_csv(io.BytesIO(z.read(z.namelist()[0]))))
    R = pd.concat(parts, ignore_index=True).sort_values(["day", "sym"]).reset_index(drop=True)
    z = zipfile.ZipFile(f"{AF}/extra.zip")
    D = pd.read_csv(io.BytesIO(z.read("days.csv")), index_col=0)
    fno = set(z.read("fno.txt").decode().split())
    for c in ["mkt_gap", "mkt_up", "mkt_dn", "nifty_gap", "nifty_prev", "cnt_up", "cnt_dn"]:
        R[c] = R.day.map(D[c]).astype(float).values
    for c in ["mkt_gap", "mkt_up", "mkt_dn"]:
        R[c] = R[c].fillna(0.0)
    R["gap_real"] = R.gap
    R["gap_atr"] = R.gap / R.atr20.replace(0, np.nan)
    R["log_price"] = np.log(R.ep)
    R["log_turn"] = np.log(R.avg * R.pc)
    R["dow"] = (R.day + 3) % 7
    R["fno"] = R.sym.isin(fno).astype(float)
    R["lav"] = np.log1p(R.avg)
    return R, fno


def cells(turn, gap):
    TB, GB = [0, 2e7, 1e8, 5e8, np.inf], [-np.inf, 0.5, 1, 2, 4, np.inf]
    return (np.clip(np.searchsorted(TB, turn, side='right') - 1, 0, 3) * 10
            + np.clip(np.searchsorted(GB, gap, side='right') - 1, 0, 4))


def noise(R, seed):
    """a 9:05-like price error (%) for every row from the measured table; no 9:05 price -> 0 (the open)"""
    rng = np.random.default_rng(seed)
    c = cells(R.turn20.values, R.gap.values)
    e = np.zeros(len(R))
    Q = np.linspace(0, 1, 41)
    for k in np.unique(c):
        ii = np.flatnonzero(c == k)
        t = NQ.get(str(int(k))) or NQ["-1"]
        x = np.interp(rng.random(len(ii)), Q, np.array(t[1:], float))
        x[rng.random(len(ii)) > t[0]] = 0.0
        e[ii] = x
    return e


def view906(R, e):
    """the AI's numbers as seen at 9:06 when the gap is gap + e: gap, gap/atr, distance to the 20-day high / low,
    room to the band levels, log price"""
    g = R.gap.values + e
    p = R.pc.values * (1 + g / 100)
    ep = R.ep.values
    V = pd.DataFrame({f: R[f].values.astype(float) for f in FEATS})
    V["gap_real"] = g
    V["gap_atr"] = g / np.where(R.atr20.values == 0, np.nan, R.atr20.values)
    V["dhi"] = ((1 + R.dhi.values / 100) * p / ep - 1) * 100
    V["dlo"] = ((1 + R.dlo.values / 100) * p / ep - 1) * 100
    V["log_price"] = np.log(np.maximum(p, 1e-6))
    lv = R.pc.values[:, None] * (1 + np.array(BANDS)[None, :])
    rm = np.where(lv >= p[:, None] * (1 - 0.0005), (lv / p[:, None] - 1) * 100, np.inf)
    room = rm.min(1)
    V["room"] = np.where(np.isinf(room), np.nan, room)
    return V[FEATS].values.astype(float)


def model(kind):
    from sklearn.ensemble import HistGradientBoostingRegressor as HGR
    big = kind == "big"
    return HGR(max_depth=5 if big else 3, learning_rate=0.05, max_iter=300 if big else 200,
               min_samples_leaf=100 if big else 80, l2_regularization=1.0, random_state=0)


def train(cut=None):
    """the 5 money AIs on rows before `cut` (a date string; None = all) -> dict"""
    R, fno = rows_all()
    days = np.sort(R.day.unique())
    if cut:
        R = R[R.day < (date.fromisoformat(cut) - date(1970, 1, 1)).days].reset_index(drop=True)
    y = np.clip(short_net(R.x2.values, R.w2.values, R.turn20.values, LABEL_SIZE), -6.0, 4.0)
    up = R.gap.values >= 0.5
    last = np.sort(R.day.unique())[-250:]
    recent = R.day.isin(last).values
    Y7, Y8 = view906(R, noise(R, 7)), view906(R, noise(R, 8))
    out = []
    for name, Z, m in (("base", Y7, None), ("gap-ups", Y7, up), ("last 250 days", Y7, recent), ("2nd 9:06 view", Y8, None),
                       ("big", Y7, None)):
        t0 = time.time()
        mk = np.ones(len(R), bool) if m is None else m
        out.append(model("big" if name == "big" else "base").fit(Z[mk], y[mk]))
        log(f"   {name}: {mk.sum():,} rows, {time.time() - t0:.0f}s")
    t0 = time.time()
    from sklearn.ensemble import HistGradientBoostingClassifier as HGC
    yr = (short_net(R.x2.values, R.w2.values, R.turn20.values, LABEL_SIZE) <= -2.0).astype(int)
    risk = HGC(max_depth=3, learning_rate=0.05, max_iter=200, min_samples_leaf=80, l2_regularization=1.0,
               random_state=0).fit(Y7, yr)
    log(f"   stop-risk AI: {len(R):,} rows ({yr.mean():.1%} lose 2%+), {time.time() - t0:.0f}s")
    return dict(models=out, risk=risk, feats=FEATS, version=VERSION, until=str(OP.dt(int(R.day.max()))), rows=int(len(R)),
                first=str(OP.dt(int(days[0]))), fno=sorted(fno), made=f"{now():%Y-%m-%d %H:%M}")


def predict(M, X):
    return np.mean([m.predict(X) for m in M["models"]], 0)


def predict_risk(M, X):
    """chance the short loses 2% or more (target 2% / stop 5%); models without it -> 0"""
    return M["risk"].predict_proba(X)[:, 1] if M.get("risk") is not None else np.zeros(len(X))


# ---------------------------------------------------------------- the 9:06 picks
def bands_latest(ds):
    """{sym: band %} from the newest NSE sec_list file on or before day ds (0 = no band); missing stocks: 20"""
    fs = sorted(f for f in glob.glob(f"{NSED}/band_*.csv.gz") if os.path.basename(f)[5:13] <= ds.replace("-", ""))
    if not fs:
        return {}, None
    try:
        df = pd.read_csv(io.StringIO(gzip.decompress(open(fs[-1], "rb").read()).decode(errors="replace")), dtype=str)
        df.columns = [c.strip() for c in df.columns]
        df = df[df.Series.str.strip().isin(["EQ", "BE", "BZ"])]
        b = pd.to_numeric(df.Band.str.strip().replace({"No Band": "0"}), errors="coerce")
        return dict(zip(df.Symbol.str.strip(), b.fillna(20).values)), os.path.basename(fs[-1])[5:13]
    except Exception:
        return {}, None


def features(C, fno):
    """the money AI's numbers from the paper bot's morning rows (open_paper.live_rows at the 9:06 price)"""
    C = C.copy()
    C["fno"] = C.sym.astype(str).isin(set(fno)).astype(float)
    C["lav"] = np.log1p(C.avg_vol.astype(float))
    C["cnt_up"] = float((C.gap_real > 0).sum())
    C["cnt_dn"] = float((C.gap_real < 0).sum())
    for c in ("mkt_gap", "mkt_up", "mkt_dn"):
        C[c] = C[c].astype(float).fillna(0.0)
    return C[FEATS].values.astype(float)


def pick_day(C, M, ds, s):
    """-> (picks [dict], counts) for day ds from its 9:06 rows C"""
    n = dict(rows=int(len(C)))
    if not len(C):
        return [], n
    C = C.copy()
    F = features(C, M["fno"])
    C["pred"] = predict(M, F)
    C["risk"] = predict_risk(M, F)
    m = (C.gap_real >= s["gap_lo"]) & (C.gap_real < s["gap_hi"])
    n["gap_ups"] = int(m.sum())
    if "frozen0" in C:
        m &= ~C.frozen0.astype(bool)
    blk = OP.blocked_on(ds)
    isb = C.sym.astype(str).isin(blk)
    n["blocked"] = int((m & isb).sum())
    cheap = C.entry.astype(float) < float(s["min_price"])
    n["cheap"] = int((m & ~isb & cheap).sum())
    band, bday = bands_latest(ds)
    b = C.sym.astype(str).map(lambda x: band.get(x, 20.0) if band else 20.0).astype(float).values
    room = (C.pc_real.values * (1 + b / 100) / C.entry.values - 1) * 100
    near = (b > 0) & (room < float(s["stop"]) + 0.5)
    n["band_near"] = int((m & ~isb & ~cheap & near).sum())
    n["band_file"] = bday
    A = C[(m & ~isb & ~cheap & ~near).values].sort_values("pred", ascending=False, kind="stable")
    n["risky"] = int((A.risk > float(s["risk_max"])).sum())

    def row(i, r):
        return dict(rank=i + 1, sym=str(r.sym), gap906=round(float(r.gap_real), 3), px906=round(float(r.entry), 2),
                    pred=round(float(r.pred), 4), risk=round(float(r.risk), 4),
                    band=float(band.get(str(r.sym), 20.0)) if band else None)
    lst = [row(i, r) for i, r in enumerate(A.head(int(s["list_n"])).itertuples())]
    n["list"] = lst                     # the real bot goes down this list (1 trade: risk <= risk_max; 2 trades: any)
    T = A.head(int(s["k"]))
    return [row(i, r) for i, r in enumerate(T.itertuples())], n


def morning():
    t = now()
    ds = f"{t.date()}"
    if not OP.trading_day(t.date()):
        return log(f"{ds} is not a trading day")
    os.makedirs(OUT, exist_ok=True)
    lk = open(f"{OUT}/.morning.lock", "w")
    try:
        fcntl.flock(lk, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        return log("money_paper morning is already running")
    s = sett()
    pf = f"{OUT}/picks_{ds}.json"
    if os.path.exists(pf):
        return log(f"picks for {ds} already made")
    try:
        M = pickle.load(open(MODF, "rb"))
    except Exception:
        tell(f"MONEY paper {t:%a %d %b}: no AI models (run 'python3 money_paper.py train') - no picks today")
        return log("no models")
    src = f"{SAI}/data/openpaper/morning_{ds}_early.csv.gz"
    end = t.replace(hour=9, minute=9, second=30) if not os.environ.get("MP_FAST") else now() + timedelta(seconds=3)
    while not os.path.exists(src) and now() < end:
        time.sleep(1 if os.environ.get("MP_FAST") else 2)
    if not os.path.exists(src):
        put(pf, dict(date=ds, made=f"{now():%H:%M:%S}", picks=[], note="no 9:06 rows from the paper bot (Kite login?)"))
        tell(f"MONEY paper {t:%a %d %b}: no 9:06 prices from the paper bot - no picks today")
        return log("no 9:06 rows by 9:09:30")
    time.sleep(0.5)
    try:
        C = pd.read_csv(src)
    except Exception as e:
        put(pf, dict(date=ds, made=f"{now():%H:%M:%S}", picks=[], note=f"9:06 rows unreadable ({type(e).__name__})"))
        return log(f"9:06 rows unreadable: {type(e).__name__}")
    pk, n = pick_day(C, M, ds, s)
    lst = n.pop("list", [])
    put(pf, dict(date=ds, made=f"{now():%H:%M:%S}", src_made=f"{datetime.fromtimestamp(os.path.getmtime(src), IST):%H:%M:%S}",
                 settings=s, models_until=M["until"], counts=n, picks=pk, list=lst))
    log(f"{ds}: {n} -> " + (", ".join(f"{p['sym']} (gap {p['gap906']:+.1f}%, forecast {p['pred']:+.2f}%)" for p in pk) or "no picks"))
    tell(f"MONEY paper {t:%a %d %b}: " + (", ".join(f"SHORT {p['sym']}" for p in pk) or "no picks")
         + f" at the 9:15 open (target {s['target']:g}%, stop {s['stop']:g}%) - paper only")


# ---------------------------------------------------------------- settle on the 5-min candles
def settle_one(sym, ds, px906, s):
    """-> dict(open, filled, exit, why, exit_bar, net_pct, rs, note) for a SHORT of `sym` on day ds"""
    p = f"{GR.SRC}/{sym}.csv"
    if not os.path.exists(p):
        return dict(note="no candle file")
    day, bar, o, h, l, c, v = GR.read_bars(p)
    dn = (date.fromisoformat(ds) - date(1970, 1, 1)).days
    ii = np.flatnonzero(day == dn)
    if not len(ii) or bar[ii[0]] != 0 or ii[0] == 0:
        return dict(note="no 9:15 candle that day")
    i0, e = int(ii[0]), int(ii[-1]) + 1
    pcr, ep = float(c[i0 - 1]), float(o[i0])
    if ep < px906 * (1 - s["limit_pct"] / 100):
        return dict(open=ep, filled=False, note=f"open {ep:.2f} more than {s['limit_pct']:g}% under the 9:06 price: no fill")
    j70 = i0 + int(np.searchsorted(bar[i0:e], 70, side="right")) - 1
    px, why, kk = OP.exits_st(o, h, l, c, i0, j70, e, pcr, ep, -1, float(s["stop"]), float(s["target"]))
    st = np.flatnonzero(np.r_[True, day[1:] != day[:-1]])
    dpos = int(np.searchsorted(st, i0))
    tv = np.add.reduceat(c.astype(float) * v.astype(float), st)
    turn = float(np.mean(tv[max(0, dpos - 20):dpos])) if dpos >= 5 else 0.0
    net = float(short_net([float(px) / ep], [int(why)], [turn], float(s["size"]))[0])
    return dict(open=round(ep, 2), filled=True, exit=round(float(px), 2), why=WHY.get(int(why), str(why)),
                exit_bar=int(kk), net_pct=round(net, 3), rs=round(net / 100 * float(s["size"]), 0), note="")


def journal():
    try:
        return pd.read_csv(JOURF, dtype={"date": str})
    except Exception:
        return pd.DataFrame(columns=JCOLS)


def settle_days(src="live", only=None):
    """settle every picks_<date>.json not in the journal yet (dates before today, or today after 15:30)"""
    J = journal()
    done = set(zip(J.date.astype(str), J.src.astype(str)))
    t = now()
    new = []
    for f in sorted(glob.glob(f"{OUT}/picks_*.json" if src == "live" else f"{OUT}/replay/picks_*.json")):
        d = json.load(open(f))
        ds = d["date"]
        if (ds, src) in done or (only and ds not in only):
            continue
        if ds == f"{t.date()}" and t.hour * 60 + t.minute < 15 * 60 + 35:
            continue
        s = {**sett(), **{k: v for k, v in (d.get("settings") or {}).items() if k in DEF}}
        if not d.get("picks"):
            new.append(dict(date=ds, src=src, rank=0, sym="-", note=d.get("note") or "no picks", size=s["size"]))
            continue
        for p in d["picks"]:
            r = settle_one(p["sym"], ds, float(p["px906"]), s)
            if r.get("note") == "no 9:15 candle that day" and ds >= f"{t.date() - timedelta(days=3)}":
                r["note"] = "no 9:15 candle yet (data job?) - settle again tomorrow"
                r["_retry"] = True
            new.append(dict(date=ds, src=src, rank=p["rank"], sym=p["sym"], gap906=p["gap906"], px906=p["px906"],
                            pred=p["pred"], size=s["size"], **r))
    if any(x.get("_retry") for x in new):
        keep = {x["date"] for x in new if x.get("_retry")}
        new = [x for x in new if x["date"] not in keep]
    if new:
        J2 = pd.concat([J, pd.DataFrame(new).reindex(columns=JCOLS)], ignore_index=True)
        J2.to_csv(JOURF + ".tmp", index=False)
        os.replace(JOURF + ".tmp", JOURF)
    return pd.DataFrame(new).reindex(columns=JCOLS) if new else pd.DataFrame(columns=JCOLS)


def summary(J, src):
    x = J[(J.src == src)]
    x = x[x.sym != "-"]
    if not len(x):
        return "no trades yet"
    f = x[x.filled.astype(str).isin(["True", "1", "1.0"])]
    days = x.date.nunique()
    rs = pd.to_numeric(f.rs, errors="coerce").fillna(0)
    by = rs.groupby(f.date).sum()
    return (f"{days} days, {len(f)} trades, {(rs > 0).mean():.0%} won, {OP.inr(rs.sum(), True)} "
            f"({OP.inr(rs.sum() / max(days, 1), True)} a day), worst day {OP.inr(by.min() if len(by) else 0, True)}")


def fetch_band(ds):
    """NSE's sec_list for day ds into data/aifade_nse (the next morning's band check); never stops the run"""
    try:
        import requests
        d = date.fromisoformat(ds)
        f = f"{NSED}/band_{d:%Y%m%d}.csv.gz"
        if os.path.exists(f):
            return "have"
        r = requests.get(f"https://nsearchives.nseindia.com/content/equities/sec_list_{d:%d%m%Y}.csv",
                         headers={"User-Agent": "Mozilla/5.0"}, timeout=15)
        if r.status_code == 200 and "symbol" in r.text[:400].lower():
            os.makedirs(NSED, exist_ok=True)
            with gzip.open(f + ".tmp", "wt") as fh:
                fh.write(r.text)
            os.replace(f + ".tmp", f)
            return "saved"
        return f"not served ({r.status_code})"
    except Exception as e:
        return f"failed ({type(e).__name__})"


def evening():
    t = now()
    ds = f"{t.date()}"
    os.makedirs(OUT, exist_ok=True)
    lk = open(f"{OUT}/.evening.lock", "w")
    try:
        fcntl.flock(lk, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        return log("money_paper evening is already running")
    for i in range(30):
        b = OP.busy()
        if not b:
            break
        log(f"{b} is running - waiting 1 minute")
        time.sleep(1 if os.environ.get("MP_FAST") else 60)
    if OP.trading_day(t.date()):
        log(f"NSE band list for {ds}: {fetch_band(ds)}")
    N = settle_days("live")
    if not len(N):
        return log("nothing new to settle")
    J = journal()
    for d0, g in N.groupby("date"):
        tr = g[g.sym != "-"]
        if not len(tr):
            line = f"MONEY paper {date.fromisoformat(d0):%a %d %b}: {g.note.iloc[0]}"
        else:
            parts = []
            for r in tr.itertuples():
                if str(r.filled) not in ("True", "1", "1.0"):
                    parts.append(f"{r.sym} {r.note or 'not filled'}")
                else:
                    parts.append(f"{r.sym} {r.why} {OP.inr(r.rs, True)}")
            day_rs = pd.to_numeric(tr.rs, errors="coerce").fillna(0).sum()
            line = f"MONEY paper {date.fromisoformat(d0):%a %d %b}: " + ", ".join(parts) + f" = {OP.inr(day_rs, True)}"
        log(line)
        tell(line + f"\nSo far: {summary(J, 'live')}")


# ---------------------------------------------------------------- replay of the recorded mornings
def replay():
    try:
        M = pickle.load(open(REPF, "rb"))
    except Exception:
        raise SystemExit("no replay models - run 'python3 money_paper.py train' first")
    s = sett()
    os.makedirs(f"{OUT}/replay", exist_ok=True)
    fs = sorted(glob.glob(f"{SAI}/data/openpaper/morning_*_early.csv.gz"))
    today = f"{now().date()}"
    made = 0
    for f in fs:
        ds = os.path.basename(f)[8:18]
        if ds < REPLAY_FROM or ds >= today or os.path.exists(f"{OUT}/replay/picks_{ds}.json"):
            continue
        try:
            C = pd.read_csv(f)
        except Exception:
            continue
        pk, n = pick_day(C, M, ds, s)
        lst = n.pop("list", [])
        put(f"{OUT}/replay/picks_{ds}.json", dict(date=ds, made="replay", settings=s, models_until=M["until"], counts=n, picks=pk,
                                                 list=lst))
        made += 1
    N = settle_days("replay")
    J = journal()
    txt = f"MONEY replay of the recorded 9:06 mornings ({made} new days; AI trained only on days before {REPLAY_FROM}): {summary(J, 'replay')}"
    log(txt)
    for d0, g in N.groupby("date"):
        tr = g[g.sym != "-"]
        log(f"  {d0}: " + (", ".join(f"{r.sym} {r.why if str(r.filled) in ('True', '1', '1.0') else r.note} "
                                     f"{OP.inr(r.rs, True) if str(r.filled) in ('True', '1', '1.0') else ''}".strip()
                                     for r in tr.itertuples()) or g.note.iloc[0]))
    if made:
        tell(txt)


# ---------------------------------------------------------------- self-checks
EXPECT = {"2024-06-14": ["SPCENET", "SAKHTISUG", "MBLINFRA", "DIGISPICE", "RANASUG"],      # the build's own training
          "2025-03-12": ["NACLIND", "MSPL", "OMINFRAL", "HIMATSEIDE", "DEEDEV"],             # (sklearn 1.9.1): top 5
          "2026-02-18": ["NELCAST", "JNKINDIA", "FAZE3Q", "JAYBARMARU", "SIGACHI"],         # on the open prices
          "2026-11-27": ["NITYAS", "WELSPLSOL", "TCC", "PATELENG", "ONEPOINT"]}


def selftest():
    ok, L = 0, []
    try:
        M = pickle.load(open(MODF, "rb"))
        R, fno = rows_all()
        good = 0
        for ds, want in EXPECT.items():
            dn = (date.fromisoformat(ds) - date(1970, 1, 1)).days
            X = R[(R.day == dn) & (R.gap >= 0.5) & (R.gap < 8.0)]
            V = view906(X.reset_index(drop=True), np.zeros(len(X)))
            top = list(X.sym.values[np.argsort(-predict(M, V), kind="stable")[:5]])
            same = len(set(top) & set(want))
            good += same >= 4
            L.append(f"  AI check {ds}: {same}/5 of the expected top 5 ({', '.join(top)})")
        ok += good == len(EXPECT)
        L.append(f"  stop-risk AI: {'in the models' if M.get('risk') is not None else 'MISSING - train again'}")
        ok += M.get("risk") is not None
    except Exception as e:
        L.append(f"  AI check failed: {type(e).__name__}: {str(e)[:80]}")
    try:
        R, fno = rows_all()
        fs = sorted(glob.glob(f"{SAI}/data/openpaper/morning_*_early.csv.gz"))[-12:]
        nm, nn = 0, 0
        for f in fs:
            ds = os.path.basename(f)[8:18]
            dn = (date.fromisoformat(ds) - date(1970, 1, 1)).days
            C = pd.read_csv(f)
            X = R[R.day == dn].set_index("sym")
            if not len(X):
                continue
            for r in C.itertuples():
                if r.sym in X.index:
                    x = X.loc[r.sym]
                    nn += 1
                    nm += all(np.isclose(float(getattr(r, a)), float(x[b]), rtol=1e-6, atol=1e-6, equal_nan=True)
                              for a, b in (("prev_ret", "prev_ret"), ("ret5", "ret5"), ("ret20", "ret20"),
                                           ("atr20", "atr20"), ("prev_cpos", "prev_cpos"), ("prev_vr", "prev_vr"),
                                           ("avg_vol", "avg"), ("pc_real", "pc")))
        ok += nn > 0 and nm >= 0.99 * nn
        L.append(f"  9:06 rows vs the 3-year rows (same stock-days): {nm:,} of {nn:,} equal on 8 numbers")
    except Exception as e:
        L.append(f"  9:06 rows check failed: {type(e).__name__}: {str(e)[:80]}")
    try:
        R, fno = rows_all()
        last = np.sort(R.day.unique())[-3:]
        X = R[R.day.isin(last) & (R.gap >= 0.5)].head(60)
        s = {**sett(), "size": LABEL_SIZE}
        nm, nn = 0, 0
        for r in X.itertuples():
            ds = f"{OP.dt(int(r.day))}"
            got = settle_one(r.sym, ds, r.ep, s)
            if not got.get("filled"):
                continue
            nn += 1
            nm += abs(got["exit"] / r.ep - r.x2) < 2e-4 and WHY.get(int(r.w2)) == got["why"]
        ok += nn > 0 and nm >= 0.98 * nn
        L.append(f"  settle on the candles vs the 3-year rows (target 2% / stop 5%): {nm} of {nn} trades equal")
    except Exception as e:
        L.append(f"  settle check failed: {type(e).__name__}: {str(e)[:80]}")
    head = f"money_paper {VERSION} self-test: {ok}/4 " + ("ALL GOOD" if ok == 4 else "PROBLEM")
    print(head + "\n" + "\n".join(L))
    return ok == 4


def status():
    s = sett()
    print(f"money_paper {VERSION} | settings: {s}")
    for f, nm in ((MODF, "models"), (REPF, "replay models")):
        try:
            M = pickle.load(open(f, "rb"))
            print(f"{nm}: trained {M['made']} on {M['rows']:,} rows {M['first']}..{M['until']}")
        except Exception:
            print(f"{nm}: none")
    pf = sorted(glob.glob(f"{OUT}/picks_*.json"))
    if pf:
        d = json.load(open(pf[-1]))
        print(f"last picks {d['date']} (made {d.get('made')}): " + (", ".join(p["sym"] for p in d.get("picks") or []) or d.get("note", "none")))
    J = journal()
    print("paper (live): " + summary(J, "live"))
    print("replay: " + summary(J, "replay"))


def main():
    a = sys.argv[1:]
    cmd = a[0] if a else "status"
    if cmd == "morning":
        return morning()
    if cmd == "evening":
        return evening()
    if cmd == "status":
        return status()
    if cmd == "test":
        return selftest()
    if cmd == "replay":
        return replay()
    if cmd == "train":
        if not os.environ.get("ANYTIME"):
            t = now()
            if t.weekday() < 5 and ((8, 15) <= (t.hour, t.minute) < (16, 15) or (17, 30) <= (t.hour, t.minute) < (19, 0)):
                raise SystemExit("NOT NOW - train after 7 pm (the bots run 8:15-16:15, the data jobs 17:30-19:00)")
        b = OP.busy()
        if b:
            raise SystemExit(f"{b} is running now - try again in 20 minutes. Nothing was done.")
        os.makedirs(OUT, exist_ok=True)
        log("training the replay AIs (days before 2026-11-01) ...")
        M = train(REPLAY_FROM)
        pickle.dump(M, open(REPF + ".tmp", "wb"))
        os.replace(REPF + ".tmp", REPF)
        log("training the AIs on all days ...")
        M = train(None)
        pickle.dump(M, open(MODF + ".tmp", "wb"))
        os.replace(MODF + ".tmp", MODF)
        return log(f"TRAINED: {M['rows']:,} rows {M['first']}..{M['until']}")
    if cmd == "set" and len(a) == 3 and a[1] in ("k", "size"):
        d = {k: v for k, v in sett().items()}
        v = float(a[2])
        if (a[1] == "k" and not 1 <= v <= 10) or (a[1] == "size" and not 1000 <= v <= 2000000):
            raise SystemExit("out of range")
        d[a[1]] = int(v) if a[1] == "k" else v
        os.makedirs(OUT, exist_ok=True)
        put(SETF, {k: d[k] for k in ("k", "size", "quiet")})
        return print(f"set {a[1]} = {d[a[1]]}")
    if cmd == "quiet" and len(a) == 2 and a[1] in ("on", "off"):
        d = sett()
        d["quiet"] = a[1] == "on"
        os.makedirs(OUT, exist_ok=True)
        put(SETF, {k: d[k] for k in ("k", "size", "quiet")})
        return print(f"quiet {a[1]}")
    raise SystemExit(__doc__)


if __name__ == "__main__":
    main()
