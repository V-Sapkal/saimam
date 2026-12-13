#!/usr/bin/env python3
"""week_backup.py v1.0 (2026-12-14) - the week's saved data as one zip to your Telegram (cron: Saturday 10:30 IST).
In the zip: the paper bot's 9:06 / 9:11 rows and picks (data/openpaper), the money picks (data/money), NSE's watch-list
and band files (data/aifade_nse), the live bot's day files and journals (data/live), the Angel One pre-open records
(data/angelpre) and the catch-up notes (data/catchup) dated in the last 7 days, plus the running journals; a check of
every trading day of the week (9:06 file, money picks, Angel One record) in manifest.txt and the Telegram caption.
NEVER in the zip: live.json, telegram.json, or any file whose name or text looks like a key / token / password.
Keeps the newest 8 zips in data/backups; changes nothing else.
  python3 week_backup.py            make + send (the cron)
  python3 week_backup.py nosend     make only
  python3 week_backup.py days=14    a longer window"""
import datetime as dt
import fcntl
import glob
import gzip
import json
import os
import re
import sys
import urllib.parse
import urllib.request
import uuid
import zipfile

SAI = os.environ.get("SAI", "/root/sai")
BK = f"{SAI}/data/backups"
KEEP = 8
IST = dt.timezone(dt.timedelta(hours=5, minutes=30))
DATED = ["data/openpaper/morning_*", "data/openpaper/early_*.json", "data/money/picks_*.json",
         "data/aifade_nse/reg_*.csv.gz", "data/aifade_nse/band_*.csv.gz", "data/live/state_*.json",
         "data/live/money_2*.json", "data/live/steady_2*.json", "data/live/morning_*.json", "data/angelpre/*",
         "data/catchup/*"]
RUNNING = ["data/openpaper/journal.csv", "data/openpaper/early.csv", "data/openpaper/steady.csv",
           "data/money/journal.csv", "data/live/money_track.csv", "data/live/money_log.csv",
           "data/live/money_journal.csv", "data/live/live_journal.csv", "data/live/steady_journal.csv",
           "data/live/steady_log.csv", "data/live/preopen_log.csv", "data/live/pots.json", "data/live/peak.json",
           "data/live/blocked.json"]
DENY = re.compile(r"(?i)token|secret|passw|telegram|config|cred|session|\.env$|^live\.json$|\.lock$|\.tmp$|\.pkl$")
SEC = re.compile(r"(?i)[\"']?\b\w*(?:api_?key|secret|token|passw|totp|jwt|bearer|auth)\w*[\"']?\s*[:=]\s*[\"']"
                 r"[^\"'\s]{12,}[\"']|[\"']?\bpin[\"']?\s*[:=]\s*[\"']?\d{4,}|\b\d{6,12}:[\w-]{25,}"
                 r"|\bbearer\s+[\w.~+/-]{12,}|\beyJ[\w-]{10,}\.[\w-]{10,}|\beyJ[\w-]{30,}")
DATE = re.compile(r"(20\d\d)-?([01]\d)-?([0-3]\d)")


def now():
    if os.environ.get("WB_NOW"):                                   # tests: a fixed clock
        return dt.datetime.fromisoformat(os.environ["WB_NOW"]).replace(tzinfo=IST)
    return dt.datetime.now(IST)


def holidays():
    """the NSE holidays from live_trader.py (one list to keep up to date)"""
    try:
        m = re.search(r"^HOLIDAYS = \{([^}]*)\}", open(f"{SAI}/live_trader.py").read(), re.M)
        return set(re.findall(r"\d{4}-\d\d-\d\d", m.group(1))) if m else set()
    except Exception:
        return set()


def file_day(name):
    m = DATE.search(name)
    if not m:
        return None
    try:
        return dt.date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
    except ValueError:
        return None


def looks_secret(path):
    """True if the file's text (a .gz is read unpacked) has anything like a key, token or password"""
    try:
        if os.path.getsize(path) > 30_000_000:
            return True
        op = gzip.open if path.endswith(".gz") else open
        with op(path, "rt", errors="replace") as fh:
            return bool(SEC.search(fh.read()))
    except Exception:
        return True


def tg_send(path, caption):
    """the zip to Telegram (telegram.json, read the bot's way; never printed) -> (ok, why)"""
    flat = {}

    def walk(x):
        for k, v in (x.items() if isinstance(x, dict) else enumerate(x) if isinstance(x, list) else []):
            walk(v) if isinstance(v, (dict, list)) else flat.setdefault(str(k).lower(), v)
    try:
        walk(json.load(open(f"{SAI}/telegram.json")))
    except Exception:
        return False, "telegram.json not readable"
    tok = next((str(v) for k, v in flat.items() if "token" in k and ":" in str(v)), None)
    chat = next((v for k, v in flat.items() if "chat" in k and str(v).strip()), None)
    if not tok or not chat:
        return False, "no Telegram bot details"
    api = os.environ.get("TG_API", "https://api.telegram.org")
    try:
        if os.path.getsize(path) > 45_000_000:
            data = urllib.parse.urlencode({"chat_id": chat, "text": caption + f"\n(too big for Telegram - on the server: {path})"})
            req = urllib.request.Request(f"{api}/bot{tok}/sendMessage", data=data.encode())
        else:
            b = uuid.uuid4().hex
            body = b"".join(f"--{b}\r\nContent-Disposition: form-data; name=\"{k}\"\r\n\r\n{v}\r\n".encode()
                            for k, v in (("chat_id", chat), ("caption", caption[:1000])))
            body += (f"--{b}\r\nContent-Disposition: form-data; name=\"document\"; filename=\"{os.path.basename(path)}\"\r\n"
                     f"Content-Type: application/zip\r\n\r\n").encode() + open(path, "rb").read() + f"\r\n--{b}--\r\n".encode()
            req = urllib.request.Request(f"{api}/bot{tok}/sendDocument", data=body,
                                         headers={"Content-Type": f"multipart/form-data; boundary={b}"})
        r = json.loads(urllib.request.urlopen(req, timeout=120).read())
        return bool(r.get("ok")), str(r.get("description", ""))[:80]
    except Exception as e:
        return False, type(e).__name__


def main(argv):
    t = now()
    if t.weekday() < 5 and "0845" <= f"{t:%H%M}" < "0930":
        sys.exit("NOT NOW - the bot's busiest minutes (8:45-9:30). Nothing done.")
    days = next((int(a[5:]) for a in argv if a.startswith("days=") and a[5:].isdigit()), 7)
    os.makedirs(BK, exist_ok=True)
    lk = open(f"{BK}/.backup.lock", "w")
    try:
        fcntl.flock(lk, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        sys.exit("a backup is already running")
    today = t.date()
    first = today - dt.timedelta(days=days - 1)
    pick, skipped = [], []
    for pat in DATED:
        for p in sorted(glob.glob(f"{SAI}/{pat}")):
            d = file_day(os.path.basename(p))
            if os.path.isfile(p) and d is not None and first <= d <= today:
                pick.append(p)
    pick += [f"{SAI}/{p}" for p in RUNNING if os.path.isfile(f"{SAI}/{p}")]
    files = []
    for p in dict.fromkeys(pick):
        name = os.path.basename(p)
        if DENY.search(name):
            skipped.append(f"{os.path.relpath(p, SAI)} (name)")
        elif looks_secret(p):
            skipped.append(f"{os.path.relpath(p, SAI)} (looks like a key)")
        else:
            files.append(p)
    hol = holidays()
    days_txt, lost = [], []
    d = first
    while d <= today:
        if d.weekday() < 5 and f"{d}" not in hol and (d < today or t.hour >= 16):
            have = [os.path.exists(f"{SAI}/data/openpaper/morning_{d}_early.csv.gz"),
                    os.path.exists(f"{SAI}/data/money/picks_{d}.json"),
                    bool(glob.glob(f"{SAI}/data/angelpre/angel_{d}_0906.csv.gz"))]
            days_txt.append(f"{d:%a %d %b}: 9:06 file {'yes' if have[0] else 'MISSING'}, money picks "
                            f"{'yes' if have[1] else 'no'}, Angel One record {'yes' if have[2] else 'no'}")
            if not have[0]:
                lost.append(f"{d:%d %b}")
        d += dt.timedelta(days=1)
    zp = f"{BK}/week_{today}.zip"
    total = 0
    with zipfile.ZipFile(zp + ".tmp", "w") as z:
        for p in files:
            rel = os.path.relpath(p, SAI)
            z.write(p, rel, compress_type=zipfile.ZIP_STORED if p.endswith((".gz", ".zip")) else zipfile.ZIP_DEFLATED)
            total += os.path.getsize(p)
        z.writestr("manifest.txt", f"week backup {first} .. {today}, made {t:%Y-%m-%d %H:%M} IST\n"
                   + "\n".join(days_txt) + f"\n\n{len(files)} files ({total:,} bytes):\n"
                   + "\n".join(os.path.relpath(p, SAI) for p in files)
                   + ("\n\nleft out:\n" + "\n".join(skipped) if skipped else "") + "\n")
    os.replace(zp + ".tmp", zp)
    for old in sorted(glob.glob(f"{BK}/week_*.zip"))[:-KEEP]:
        os.remove(old)
    n906 = sum(1 for x in days_txt if "9:06 file yes" in x)
    cap = (f"Weekly backup {first:%d %b} - {today:%d %b}: {len(files)} files, {os.path.getsize(zp) / 1e6:.1f} MB. "
           f"9:06 files: {n906} of {len(days_txt)} trading days" + (f" (missing {', '.join(lost)})" if lost else "")
           + (f". Left out {len(skipped)} file(s) that looked like keys" if skipped else ""))
    print(cap)
    print(f"zip: {zp}")
    for x in days_txt:
        print("  " + x)
    for x in skipped:
        print(f"  left out: {x}")
    if "nosend" in argv:
        return print("not sent (nosend)")
    ok, why = tg_send(zp, cap)
    print("SENT to your Telegram" if ok else f"NOT SENT ({why}) - the zip is on the server")


if __name__ == "__main__":
    main(sys.argv[1:])
