"""research/spreads.py - each stock's typical half-spread from the recorder's 5-min snapshots (bid1 / ask1)
  python3 research/spreads.py /home/claude/mirror  ->  mirror/spreads.csv (sym, half_spread, snapshots)"""
import glob
import sys

import numpy as np
import pandas as pd

mirror = sys.argv[1] if len(sys.argv) > 1 else "/home/claude/mirror"
fs = sorted(glob.glob(f"{mirror}/data/lab/rec_*.csv.gz"))
if not fs:
    sys.exit("no recorder files")
df = pd.concat([pd.read_csv(f, usecols=["t", "sym", "bid1", "ask1"]) for f in fs], ignore_index=True)
df = df[(df.bid1 > 0) & (df.ask1 > df.bid1)]
df["hs"] = (df.ask1 - df.bid1) / (df.ask1 + df.bid1)            # half-spread as a fraction of the mid
g = df.groupby("sym").hs.agg(["median", "count"]).reset_index()
g.columns = ["sym", "half_spread", "snapshots"]
g = g[g.snapshots >= 5]
g.to_csv(f"{mirror}/spreads.csv", index=False)
q = g.half_spread.quantile([0.1, 0.5, 0.9]).values * 100
print(f"{len(g)} stocks from {len(fs)} recorder day(s): half-spread 10% {q[0]:.3f}%, median {q[1]:.3f}%, 90% {q[2]:.3f}%")
