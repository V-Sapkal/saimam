#!/usr/bin/env python3
"""pull_data.py (Claude's cloud workspace only) - copy the VPS's candles and lab files through a connector data link.
  python3 pull_data.py LINK [--dest DIR] [--only ml|lab|all] [--workers 6] [--tail BYTES]
LINK is the https://<web name>/dl/<random>/ line of the data_link tool. Files already here with the same size and
modified time are skipped, so it resumes. --tail copies only the last BYTES of each candle file (quick daily updates
of a fresh workspace need the whole file; tail is for quick looks). Progress goes to DEST/pull.log."""
import argparse
import concurrent.futures as cf
import os
import subprocess
import sys
import time


def fetch(url, out, tail=None):
    tmp = out + ".part"
    cmd = ["curl", "-fsS", "--compressed", "--retry", "3", "--retry-delay", "2", "--max-time", "600", "-o", tmp, url]
    if tail:
        cmd[1:1] = ["-H", f"Range: bytes=-{tail}"]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode:
        return r.stderr.strip()[:200] or f"curl {r.returncode}"
    os.replace(tmp, out)
    return ""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("link")
    ap.add_argument("--dest", default="/home/claude/mirror")
    ap.add_argument("--only", default="all", choices=("ml", "lab", "all"))
    ap.add_argument("--workers", type=int, default=6)
    ap.add_argument("--tail", type=int, default=0)
    a = ap.parse_args()
    link = a.link.rstrip("/") + "/"
    os.makedirs(a.dest, exist_ok=True)
    log = open(f"{a.dest}/pull.log", "a")
    idx = f"{a.dest}/index.txt"
    err = fetch(link + "index.txt", idx)
    if err:
        sys.exit(f"index: {err}")
    rows = []
    for ln in open(idx):
        p, n, m = ln.rstrip("\n").split("\t")
        if (a.only == "ml" and not p.startswith("ml_data/")) or (a.only == "lab" and not p.startswith("data/lab/")):
            continue
        rows.append((p, int(n), int(m)))
    todo = []
    for p, n, m in rows:
        out = f"{a.dest}/{p}"
        if not a.tail and os.path.exists(out) and os.path.getsize(out) == n and int(os.path.getmtime(out)) == m:
            continue
        todo.append((p, n, m))
    t0, done, bad, got = time.time(), 0, [], 0
    print(f"{len(rows)} files in the index, {len(todo)} to copy ({sum(x[1] for x in todo) / 2**30:.2f} GB)", flush=True)

    def one(x):
        p, n, m = x
        out = f"{a.dest}/{p}"
        os.makedirs(os.path.dirname(out), exist_ok=True)
        e = fetch(link + "f/" + p, out, a.tail if (a.tail and p.startswith("ml_data/")) else None)
        if not e and not a.tail and os.path.getsize(out) != n:
            e = f"size {os.path.getsize(out)} not {n} (the file changed while copying?)"
        if not e:
            os.utime(out, (m, m))
        return p, e

    with cf.ThreadPoolExecutor(a.workers) as ex:
        for p, e in ex.map(one, todo):
            done += 1
            if e:
                bad.append((p, e))
            else:
                got += os.path.getsize(f"{a.dest}/{p}")
            if done % 250 == 0 or done == len(todo):
                el = time.time() - t0
                msg = f"{done}/{len(todo)} files, {got / 2**20:,.0f} MB in {el:.0f} s ({got / 2**20 / max(el, 1):.1f} MB/s), {len(bad)} failed"
                print(msg, flush=True)
                log.write(time.strftime("%H:%M:%S ") + msg + "\n")
                log.flush()
    for p, e in bad[:10]:
        print("FAILED", p, e)
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
