"""Gap-ups at the open (1-8%, money AI kind of stock): does yesterday's last half hour (or the gap measured from the
official close instead of the last trade) tell which ones fade? Short at the open -> 10:00 / 14:00, by thirds.
Usage: python3 e_lastgap.py MIRROR"""
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import panel
import e_overnight as EO


def main():
    P = panel.load(sys.argv[1])
    F = EO.build(P)
    n, d = F["c"].shape
    C = np.asarray(P.C[:, :, 8], dtype=np.float32)          # 10:00
    C14 = np.asarray(P.C[:, :, 56], dtype=np.float32)       # 14:00
    with np.errstate(all="ignore"):
        pc = np.c_[np.full((n, 1), np.nan), F["c"][:, :-1]]
        pvw = np.c_[np.full((n, 1), np.nan), F["vwap30"][:, :-1]]
        p1500 = np.c_[np.full((n, 1), np.nan), F["c1500"][:, :-1]]
        o = F["o"]
        gap = (o / pc - 1) * 100
        gap_vw = (o / pvw - 1) * 100
        last30 = (pc / p1500 - 1) * 100
        s10 = (1 - C / o) * 100
        s14 = (1 - C14 / o) * 100
        v0avg = EO.roll_mean(F["v0"])
    U = (o >= 20) & (v0avg >= 19000) & (gap >= 1) & (gap <= 8) & ~np.isnan(s14)
    print(f"gap-ups 1-8% (money AI kind): {U.sum():,} stock-days; short open->10:00 {np.nanmean(s10[U]):+.2f}%, "
          f"->14:00 {np.nanmean(s14[U]):+.2f}%")
    cut = int(d * 0.6)
    for nm, f in (("yesterday's last 30 min", last30), ("gap from the official close", gap_vw),
                  ("official close minus last trade", gap - gap_vw), ("gap (last trade)", gap)):
        for lab, days in (("train", range(25, cut)), ("unseen", range(cut, d))):
            parts = []
            for out, y in (("10:00", s10), ("14:00", s14)):
                ics, th = [], {0: [], 1: [], 2: []}
                for j in days:
                    m = np.flatnonzero(U[:, j] & ~np.isnan(f[:, j]))
                    if len(m) < 9:
                        continue
                    r = np.argsort(np.argsort(f[m, j]))
                    a, b = r.astype(float), np.argsort(np.argsort(y[m, j])).astype(float)
                    ics.append(np.corrcoef(a, b)[0, 1])
                    q = (r * 3) // len(m)
                    for k in range(3):
                        th[k] += list(y[m[q == k], j])
                ics = np.array(ics)
                t = ics.mean() / (ics.std(ddof=1) / np.sqrt(len(ics)))
                parts.append(f"{out}: link {ics.mean():+.3f} (t {t:+.1f}), thirds low/mid/high "
                             + "/".join(f"{np.mean(th[k]):+.2f}" for k in range(3)))
            print(f"  {nm:32s} {lab:6s} " + " | ".join(parts))


if __name__ == "__main__":
    main()
