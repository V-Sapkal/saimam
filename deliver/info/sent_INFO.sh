# INFO (read-only) - files + timings to Telegram
cd /root/sai && python3 - << 'PYEOF' 2>&1 | grep -viE "smartconnect|headers|bearer|jwt|token|privatekey|internet address"
import datetime as dt, hashlib, json, os, re, subprocess, urllib.request, uuid, zipfile
t = dt.datetime.now(dt.timezone.utc) + dt.timedelta(hours=5, minutes=30)
if t.weekday() < 5 and "0845" <= t.strftime("%H%M") < "0930":
    raise SystemExit("NOT NOW - the bot's busiest minutes. Paste again after 9:30.")
SEC = re.compile(r"(?i)\w*(key|secret|token|passw|totp|pin)\w*\s*[:=]\s*[\"'][^\"'\s]{12,}[\"']|\d{6,12}:[\w-]{25,}|eyJ[\w-]{20,}")
BAD = re.compile(r"(?i)token|secret|passw|bearer|jwt|api_?key|totp|privatekey|internet address")
man, ok = [], []
for f in ["kite_history.py", "nse_fill.py", "tg_bot.py", "aifade_pack.py"]:
    if not os.path.exists(f):
        man.append(f"{f}: not on this server")
        continue
    b = open(f, "rb").read()
    if SEC.search(b.decode("utf-8", "replace")):
        man.append(f"{f}: SKIPPED (looks like it has a key)")
        continue
    ok.append(f)
    man.append(f"{f}: {len(b):,} bytes, sha {hashlib.sha256(b).hexdigest()[:12]}")
tails = {}
for lg in ("logs/nse_fill.log", "logs/kite_history_daily.log", "logs/open_paper.log"):
    try:
        L = open(lg, errors="replace").read().splitlines()[-400:]
        tails[lg] = "\n".join(x for x in L if not BAD.search(x))
        m = dt.datetime.fromtimestamp(os.path.getmtime(lg), dt.timezone.utc) + dt.timedelta(hours=5, minutes=30)
        man.append(f"{lg}: last written {m:%a %d %b %H:%M} IST")
    except Exception as e:
        man.append(f"{lg}: not readable ({type(e).__name__})")
for c in (["free", "-m"], ["nproc"]):
    man.append(" ".join(c) + ": " + subprocess.run(c, capture_output=True, text=True).stdout.strip().replace("\n", " | "))
os.makedirs("up", exist_ok=True)
zp = f"up/claude_info_{t:%Y%m%d_%H%M}.zip"
with zipfile.ZipFile(zp, "w", zipfile.ZIP_DEFLATED) as z:
    for f in ok:
        z.write(f, f)
    for lg, txt in tails.items():
        z.writestr("tail_" + os.path.basename(lg), txt + "\n")
    z.writestr("manifest.txt", f"made {t:%Y-%m-%d %H:%M} IST\n" + "\n".join(man) + "\n")
print("\n".join(man) + f"\nzip: {zp} ({os.path.getsize(zp):,} bytes)")
flat = {}
def walk(x):
    for k, v in (x.items() if isinstance(x, dict) else enumerate(x) if isinstance(x, list) else []):
        walk(v) if isinstance(v, (dict, list)) else flat.setdefault(str(k).lower(), v)
try:
    walk(json.load(open("telegram.json")))
except Exception as e:
    raise SystemExit(f"telegram.json not readable - the zip is in {zp}")
tok = next((str(v) for k, v in flat.items() if "token" in k and ":" in str(v)), None)
chat = next((v for k, v in flat.items() if "chat" in k and str(v).strip()), None)
if not tok or not chat:
    raise SystemExit(f"no Telegram bot details found - the zip is in {zp}")
b = uuid.uuid4().hex
body = b"".join([f"--{b}\r\nContent-Disposition: form-data; name=\"{k}\"\r\n\r\n{v}\r\n".encode() for k, v in
                 (("chat_id", chat), ("caption", "For Claude - upload this zip in the chat"))]
                + [f"--{b}\r\nContent-Disposition: form-data; name=\"document\"; filename=\"{os.path.basename(zp)}\"\r\n"
                   f"Content-Type: application/zip\r\n\r\n".encode() + open(zp, "rb").read() + f"\r\n--{b}--\r\n".encode()])
try:
    req = urllib.request.Request(f"{os.environ.get('TG_API', 'https://api.telegram.org')}/bot{tok}/sendDocument", data=body,
                                 headers={"Content-Type": f"multipart/form-data; boundary={b}"})
    r = json.loads(urllib.request.urlopen(req, timeout=90).read())
    print("SENT to your Telegram - upload the zip in the chat" if r.get("ok") else
          f"Telegram said no ({str(r.get('description', ''))[:80]}) - zip: {zp}")
except Exception as e:
    print(f"NOT SENT ({type(e).__name__}) - zip: {zp}")
PYEOF
