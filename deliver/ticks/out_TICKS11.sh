# TICKS 1.1 - the recorder also records 15 sector indices + the stock futures (with OI). After 15:35 only (or NOW=1)
bash <<'TK11'
cd /root/sai || exit 1
H=$(TZ=Asia/Kolkata date +%u%H%M); D=${H:0:1}; M=$((10#${H:1:2}*60+10#${H:3:2}))
if [ "$D" -le 5 ] && [ "$M" -ge 495 ] && [ "$M" -lt 935 ] && [ -z "$NOW" ]; then echo "NOT NOW - the recorder is working (weekday 8:15-15:35 IST). Nothing changed."; exit 0; fi
mkdir -p up/ticks
curl -fsSL --max-time 90 "https://raw.githubusercontent.com/V-Sapkal/saimam/87f5313a83f7fa5a4f7fd747a6bdf07c3525d02c/tools/tick_rec.py" -o up/ticks/tick_rec.py || { echo "STOP: could not download it from GitHub - nothing changed"; exit 1; }
python3 - <<'PY' || exit 1
import hashlib, os, py_compile, shutil, time
n, w = "tick_rec.py", "c96b6e09b39b"
h = hashlib.sha256(open(f"up/ticks/{n}", "rb").read()).hexdigest()[:12]
if not h == w:
    raise SystemExit(f"STOP: {n} is not the tested file (sha {h}) - nothing changed")
py_compile.compile(f"up/ticks/{n}", doraise=True)
if hashlib.sha256(open(n, "rb").read()).hexdigest()[:12] == w:
    print(f"{n}: already 1.1")
else:
    os.makedirs("backups", exist_ok=True)
    shutil.copy2(n, time.strftime("backups/tick_rec_%Y%m%d_%H%M%S.py"))
    os.replace(f"up/ticks/{n}", n)
    print(f"INSTALLED {n} 1.1 (sha {w})")
PY
/usr/bin/python3 tick_rec.py selftest || exit 1
/usr/bin/python3 tick_rec.py status | head -3
echo "END - from tomorrow 8:59 it records ~430 instruments (the schedule line stays the same)"
TK11
