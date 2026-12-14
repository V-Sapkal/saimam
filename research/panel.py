"""research/panel.py - Claude's cloud lab: all ml_data candle files -> one aligned panel (numpy), cached.
  P = load(mirror)  ->  P.syms (n), P.days (d, epoch days IST), P.O/H/L/C/V  float32 [n, d, 75]  (9:15 = bar 0)
Uses lab_sim's own reader (the same cleaning as the VPS lab), so numbers match the VPS runs."""
import glob
import os
import sys
import time
from concurrent.futures import ProcessPoolExecutor

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "tools"))


def _one(path):
    import lab_sim as LS
    b = LS.read_file(path)
    if b is None:
        return os.path.basename(path)[:-4], None, None
    days, M = LS.mats(*b)
    return os.path.basename(path)[:-4], days, M.astype(np.float32)


class Panel:
    pass


def build(mirror, out=None, workers=2, only=None, chunk=64):
    """reads every ml_data file once, in chunks, straight into on-disk arrays (RAM stays small for ~4,000 files)"""
    files = sorted(glob.glob(f"{mirror}/ml_data/*.csv"))
    if only:
        keep = set(only)
        files = [f for f in files if os.path.basename(f)[:-4] in keep]
    t0 = time.time()
    out = out or f"{mirror}/panel"
    os.makedirs(out, exist_ok=True)
    cal = set()                                             # the trading calendar: days the big names traded
    for s in ("NIFTYBEES", "RELIANCE", "HDFCBANK", "INFY", "TCS", "ICICIBANK", "SBIN"):
        f = f"{mirror}/ml_data/{s}.csv"
        if os.path.exists(f):
            r = _one(f)
            if r[1] is not None:
                cal |= set(r[1].tolist())
    if not cal:                                              # no big names (tests): the union of the first 50 files
        for f in files[:50]:
            r = _one(f)
            if r[1] is not None:
                cal |= set(r[1].tolist())
    alld = np.array(sorted(cal), np.int64)
    n, d = len(files), len(alld)
    mm = {nm: np.lib.format.open_memmap(f"{out}/{nm}.tmp.npy", "w+", np.float32, (n, d, 75)) for nm in "OHLCV"}
    for nm in mm:
        mm[nm][:] = np.nan
    syms, keep = [], []
    with ProcessPoolExecutor(workers) as ex:
        for k0 in range(0, n, chunk):
            for j, (s, days, M) in enumerate(ex.map(_one, files[k0:k0 + chunk], chunksize=4)):
                i = k0 + j
                syms.append(s)
                if days is None or len(days) < 5:
                    continue
                m = np.isin(days, alld)
                pos = np.searchsorted(alld, days[m])
                for kk, nm in enumerate("OHLCV"):
                    mm[nm][i, pos, :] = M[kk][m]
                keep.append(i)
            print(f"  panel: {min(k0 + chunk, n)}/{n} files, {time.time() - t0:.0f} s", flush=True)
    keep = np.array(keep)
    for nm in "OHLCV":                                       # drop files that had no usable candles
        mm[nm].flush()
        if len(keep) == n:
            os.replace(f"{out}/{nm}.tmp.npy", f"{out}/{nm}.npy")
        else:
            src = np.load(f"{out}/{nm}.tmp.npy", mmap_mode="r")
            dst = np.lib.format.open_memmap(f"{out}/{nm}.npy", "w+", np.float32, (len(keep), d, 75))
            for k0 in range(0, len(keep), 256):
                dst[k0:k0 + 256] = src[keep[k0:k0 + 256]]
            dst.flush()
            del src, dst
            os.remove(f"{out}/{nm}.tmp.npy")
    del mm
    np.save(f"{out}/syms.npy", np.array(syms)[keep])
    np.save(f"{out}/days.npy", alld)
    print(f"panel: {len(keep)} stocks x {d} days in {time.time() - t0:.0f} s -> {out}", flush=True)
    return load(mirror, out)


def load(mirror, out=None, mmap=True):
    out = out or f"{mirror}/panel"
    if not os.path.exists(f"{out}/C.npy"):
        return build(mirror, out)
    P = Panel()
    P.syms = np.load(f"{out}/syms.npy")
    P.days = np.load(f"{out}/days.npy")
    for nm in "OHLCV":
        setattr(P, nm, np.load(f"{out}/{nm}.npy", mmap_mode="r" if mmap else None))
    P.idx = {s: i for i, s in enumerate(P.syms)}
    P.dates = np.array([np.datetime64(int(x), "D") for x in P.days])
    return P


def charges(bv, sv):
    """Angel One equity intraday (lab_sim / live_trader formula)"""
    bv, sv = np.asarray(bv, float), np.asarray(sv, float)
    brk = np.clip(0.001 * bv, 5.0, 20.0) + np.clip(0.001 * sv, 5.0, 20.0)
    txn, sebi = 0.000030699 * (bv + sv), 1e-6 * (bv + sv)
    return brk + 0.00025 * sv + txn + sebi + 0.00003 * bv + 0.18 * (brk + txn + sebi)


def cost_pct(rs, slip_each_side=0.0010):
    """round-trip cost as a fraction of the trade size: charges + slippage on both sides"""
    return float(charges(rs, rs)) / rs + 2 * slip_each_side


def tstat(x):
    x = np.asarray(x, float)
    x = x[np.isfinite(x)]
    if len(x) < 3 or x.std() == 0:
        return 0.0
    return float(x.mean() / x.std(ddof=1) * np.sqrt(len(x)))
