#!/usr/bin/env python3
"""catchup.py v1.0 (2026-12-14) - re-does a failed evening prep (the data for the next morning's 9:06 picks).
Why: the 15:45 data job (nse_fill + kite_history) needs that day's Kite login; without it open_paper's 17:45 evening
run makes nothing and the next morning has no 9:06 picks - each missed login cost 2 trading days (3-4 and 9-10 Dec).
  evening  cron 18:45 / 19:45 / 20:45 / 21:45 IST Mon-Fri: tomorrow not ready (open_paper's ready.pkl) and no data job
           running -> Kite logged in: the same chain as the cron (nse_fill --days 7, kite_history --daily, nice
           open_paper evening, nice money_paper evening; each into its own log) - at most twice an evening - then one
           Telegram line; Kite not logged in: one Telegram line an evening asking for the login.
  morning  cron 8:00 / 8:10 / 8:20 IST Mon-Fri: today not ready (yesterday had no Kite login) -> Kite logged in by
           8:26: nse_fill --days 7 + nice open_paper evening (~29 min: nse_fill waits 0.34 s a stock for Kite's limit),
           stopped at 8:58:30 if not done, so nothing heavy runs next to the bot from 9:00; not logged in at 8:00: one
           Telegram line ("log in before 8:25 to save today's 9:06 picks").
  status   the last catch-ups (data/catchup/catchup_<date>.json)
It never touches live_trader or its files, one run at a time; by hand only outside 8:15-16:15 on weekdays."""
import datetime as dt
import fcntl
import glob
import json
import os
import re
import subprocess
import sys
import time
import urllib.parse
import urllib.request

SAI = os.environ.get("SAI", "/root/sai")
CU = f"{SAI}/data/catchup"
READY = f"{SAI}/data/openpaper/ready.pkl"
IST = dt.timezone(dt.timedelta(hours=5, minutes=30))
JOBS = ("nse_fill.py", "kite_history.py", "open_paper.py", "money_paper.py", "paper_trader.py", "add_all.py",
        "fast_ai.py", "deep_lab.py", "combo_history.py")
PY = os.environ.get("CU_PY", "python3")
CHAIN = [("nse_fill", [PY, "nse_fill.py", "--days", "7"], "logs/nse_fill.log", 3600),
         ("kite_history", [PY, "kite_history.py", "--daily"], "logs/kite_history_daily.log", 5400),
         ("open_paper", ["nice", "-n", "10", PY, "open_paper.py", "evening"], "logs/open_paper.log", 5400),
         ("money_paper", ["nice", "-n", "10", PY, "money_paper.py", "evening"], "logs/money_paper.log", 3600)]
MAX_RUNS = 2
if os.environ.get("CU_LIMIT"):                                     # tests: short step limits
    CHAIN = [(n, c, lg, int(os.environ["CU_LIMIT"])) for n, c, lg, _ in CHAIN]
MORNING = [c for c in CHAIN if c[0] in ("nse_fill", "open_paper")]


def now():
    if os.environ.get("CU_NOW"):                                   # tests: a clock that starts at CU_NOW
        return dt.datetime.fromisoformat(os.environ["CU_NOW"]).replace(tzinfo=IST) + dt.timedelta(
            seconds=time.time() - T0)
    return dt.datetime.now(IST)


T0 = time.time()


def log(s):
    print(f"{now():%Y-%m-%d %H:%M:%S} {s}", flush=True)


def holidays():
    """the NSE holidays in live_trader.py and open_paper.py (the paper bot decides 'ready' with its own list)"""
    out = set()
    for f in ("live_trader.py", "open_paper.py"):
        try:
            m = re.search(r"^HOLIDAYS = \{([^}]*)\}", open(f"{SAI}/{f}").read(), re.M)
            out |= set(re.findall(r"\d{4}-\d\d-\d\d", m.group(1))) if m else set()
        except Exception:
            pass
    return out


HOL = holidays()


def trading(d):
    return d.weekday() < 5 and f"{d}" not in HOL


def next_trading(d):
    d += dt.timedelta(days=1)
    while not trading(d):
        d += dt.timedelta(days=1)
    return d


def ready_day():
    """the day open_paper's ready.pkl was made for (its first bytes name it), or None"""
    try:
        with open(READY, "rb") as fh:
            m = re.search(rb"\x8c\x03day\x94\x8c\x0a(\d{4}-\d\d-\d\d)", fh.read(800))
        return m.group(1).decode() if m else None
    except Exception:
        return None


def busy():
    """a data job / paper bot evening / lab running now -> its name (exact ps parsing, never pgrep -f)"""
    for x in subprocess.run(["ps", "-eo", "pid=,args="], capture_output=True, text=True).stdout.splitlines():
        w = x.split()
        if len(w) > 2 and os.path.basename(w[1]).startswith("python") and int(w[0]) != os.getpid():
            py = [os.path.basename(a) for a in w[2:] if a.endswith(".py")]
            if py and py[0] in JOBS and not (py[0] in ("open_paper.py", "money_paper.py") and "morning" in w) \
                    and not (py[0] == "paper_trader.py" and "live" in w):
                return py[0]
    return None


def kite_ok():
    try:
        sys.path.insert(0, SAI)
        import kite_auth
        k = kite_auth.get_kite()
        return k is not None and bool(k.profile())
    except BaseException:
        return False


def tg(text):
    """one Telegram line (telegram.json read the bot's way, never printed); never stops the run"""
    flat = {}

    def walk(x):
        for k, v in (x.items() if isinstance(x, dict) else enumerate(x) if isinstance(x, list) else []):
            walk(v) if isinstance(v, (dict, list)) else flat.setdefault(str(k).lower(), v)
    try:
        walk(json.load(open(f"{SAI}/telegram.json")))
        tok = next((str(v) for k, v in flat.items() if "token" in k and ":" in str(v)), None)
        chat = next((v for k, v in flat.items() if "chat" in k and str(v).strip()), None)
        if tok and chat:
            api = os.environ.get("TG_API", "https://api.telegram.org")
            data = urllib.parse.urlencode({"chat_id": chat, "text": text[:4000]}).encode()
            urllib.request.urlopen(urllib.request.Request(f"{api}/bot{tok}/sendMessage", data=data), timeout=20).read()
    except Exception as e:
        log(f"(Telegram not sent: {type(e).__name__})")


def sload(ds):
    try:
        return json.load(open(f"{CU}/catchup_{ds}.json"))
    except Exception:
        return {"date": ds, "runs": [], "alerts": []}


def ssave(ds, S):
    with open(f"{CU}/catchup_{ds}.json.tmp", "w") as fh:
        json.dump(S, fh, indent=1)
    os.replace(f"{CU}/catchup_{ds}.json.tmp", f"{CU}/catchup_{ds}.json")


def run_chain(why, deadline=None, steps=None):
    """the cron's chain, step by step, each into its own log -> [(step, seconds, exit code or 'timeout')]"""
    out = []
    for name, cmd, lg, limit in (steps or CHAIN):
        t0 = time.time()
        if deadline is not None:
            limit = min(limit, max(1, (deadline - now()).total_seconds()))
        with open(f"{SAI}/{lg}", "a") as fh:
            fh.write(f"\n--- catchup.py {why} {now():%Y-%m-%d %H:%M:%S}: {' '.join(cmd)}\n")
            fh.flush()
            p = subprocess.Popen(cmd, cwd=SAI, stdout=fh, stderr=subprocess.STDOUT)
            try:
                rc = p.wait(timeout=limit)
            except subprocess.TimeoutExpired:
                p.terminate()
                try:
                    p.wait(timeout=30)
                except subprocess.TimeoutExpired:
                    p.kill()
                rc = "timeout"
        out.append([name, round(time.time() - t0), rc])
        log(f"  {name}: {out[-1][1]} s, exit {rc}")
        if rc == "timeout":
            break
    return out


def evening():
    t = now()
    today = t.date()
    ds = f"{today}"
    if not trading(today):
        return log(f"{ds}: weekend or NSE holiday - nothing to catch up")
    if f"{t:%H%M}" < "1800":
        return log("too early - the regular evening run is at 17:45")
    want = f"{next_trading(today)}"
    rd = ready_day()
    if rd == want:
        return log(f"ready for {want} - nothing to do")
    b = busy()
    if b:
        return log(f"{b} is running - the next try is at the next catch-up time")
    os.makedirs(CU, exist_ok=True)
    lk = open(f"{CU}/.lock", "w")
    try:
        fcntl.flock(lk, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        return log("a catch-up is already running")
    S = sload(ds)
    if len(S["runs"]) >= MAX_RUNS:
        return log(f"tried {len(S['runs'])} times tonight already - not again (ready.pkl is for {rd or 'nothing'})")
    if not kite_ok():
        log(f"not ready for {want} (ready.pkl: {rd or 'nothing'}) and Kite is not logged in")
        if not S["alerts"]:
            tg(f"⚠️ Tomorrow's 9:06 picks need today's data, and Kite is not logged in. Please log in to Kite now "
               f"(your usual login link) - the prep runs again at 19:45, 20:45 and 21:45.")
            S["alerts"].append(f"{now():%H:%M:%S}")
            ssave(ds, S)
        return
    log(f"not ready for {want} (ready.pkl: {rd or 'nothing'}), Kite logged in - running the evening chain")
    R = {"mode": "evening", "start": f"{now():%H:%M:%S}", "before": rd}
    S["runs"].append(R)
    ssave(ds, S)
    R["steps"] = run_chain("evening")
    R["end"], R["after"] = f"{now():%H:%M:%S}", ready_day()
    ssave(ds, S)
    if R["after"] == want:
        txt = f"✅ Catch-up done: the data for {dt.date.fromisoformat(want):%a %d %b} is ready (9:06 picks on)."
    else:
        txt = (f"⚠️ Catch-up ran but {dt.date.fromisoformat(want):%a %d %b} is still not ready "
               f"({', '.join(f'{n} {rc}' for n, s, rc in R['steps'])}) - send me the end of logs/open_paper.log.")
    log(txt)
    tg(txt)


def morning():
    t = now()
    today = t.date()
    ds = f"{today}"
    if not trading(today):
        return log(f"{ds}: weekend or NSE holiday")
    if not "0755" <= f"{t:%H%M}" < "0830":
        return log("the morning catch-up starts only 7:55-8:30")
    rd = ready_day()
    if rd == ds:
        return log(f"ready for {ds} - nothing to do")
    b = busy()
    if b:
        return log(f"{b} is running - not now")
    os.makedirs(CU, exist_ok=True)
    lk = open(f"{CU}/.lock", "w")
    try:
        fcntl.flock(lk, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        return log("a catch-up is already running")
    S = sload(ds)
    if any(r.get("mode") == "morning" for r in S["runs"]):
        return log("the morning catch-up ran already today")
    if not kite_ok():
        log(f"not ready for {ds} (ready.pkl: {rd or 'nothing'}) and Kite is not logged in")
        if not S["alerts"]:
            tg(f"\u26A0\uFE0F Today's 9:06 picks need yesterday's data, which is missing (no Kite login yesterday). Log in to "
               f"Kite before 8:25 and I can still make it before 9:00 (it takes about 30 minutes).")
            S["alerts"].append(f"{now():%H:%M:%S}")
            ssave(ds, S)
        return
    if f"{now():%H%M}" > "0826":
        log("Kite is logged in but it is past 8:26 - not enough time before 9:00 (about 30 minutes needed)")
        if S["alerts"]:
            tg("Too late for this morning's catch-up (it needs about 30 minutes before 9:00) - no 9:06 picks today. "
               "Tonight's prep makes tomorrow ready.")
            S["alerts"].append(f"{now():%H:%M:%S} late")
            ssave(ds, S)
        return
    log(f"not ready for {ds} (ready.pkl: {rd or 'nothing'}), Kite logged in - the morning chain, stopped at 8:58:30")
    R = {"mode": "morning", "start": f"{now():%H:%M:%S}", "before": rd}
    S["runs"].append(R)
    ssave(ds, S)
    R["steps"] = run_chain("morning", deadline=now().replace(hour=8, minute=58, second=30, microsecond=0), steps=MORNING)
    R["end"], R["after"] = f"{now():%H:%M:%S}", ready_day()
    ssave(ds, S)
    txt = ("\u2705 Morning catch-up done: today's data is ready - the 9:06 picks can run." if R["after"] == ds else
           "\u26A0\uFE0F The morning catch-up could not finish before 9:00 (" +
           ", ".join(f"{n} {rc}" for n, s, rc in R["steps"]) + ") - no 9:06 picks today; tonight's prep runs as usual.")
    log(txt)
    tg(txt)


def status():
    fs = sorted(glob.glob(f"{CU}/catchup_*.json"))[-10:]
    print(f"ready.pkl is for {ready_day() or 'nothing'}")
    if not fs:
        return print("catchup: nothing has been needed yet")
    for f in fs:
        S = json.load(open(f))
        print(f"{S.get('date')}: alerts {', '.join(S.get('alerts') or []) or '-'}; " + "; ".join(
            f"{r.get('mode')} {r.get('start')}-{r.get('end', '?')} " + " ".join(f"{n} {s}s/{rc}" for n, s, rc in
                                                                             r.get("steps") or []) +
            f" -> {r.get('after')}" for r in S.get("runs") or []))


def main(argv):
    cmd = argv[0] if argv else "status"
    t = now()
    if cmd == "evening" and t.weekday() < 5 and "0815" <= f"{t:%H%M}" < "1615":
        sys.exit("NOT NOW - 8:15-16:15 on a weekday (the bot's hours). Nothing done.")
    if cmd == "evening":
        evening()
    elif cmd == "morning":
        morning()
    else:
        status()


if __name__ == "__main__":
    main(sys.argv[1:])
