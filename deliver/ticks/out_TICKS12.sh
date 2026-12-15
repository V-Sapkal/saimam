# TICKS 1.2 + COPIES - recorder: 15 sector indices, stock futures (with OI) and the WIDER LIST (about 1,300 stocks: full 8:59-9:30, then quote mode; 3% movers back to full). Copies the Nov pre-open recordings for the cloud lab. After 15:35 only (or NOW=1)
bash <<'TK12'
cd /root/sai || exit 1
H=$(TZ=Asia/Kolkata date +%u%H%M); D=${H:0:1}; M=$((10#${H:1:2}*60+10#${H:3:2}))
if [ "$D" -le 5 ] && [ "$M" -ge 495 ] && [ "$M" -lt 935 ] && [ -z "$NOW" ]; then echo "NOT NOW - the recorder is working (weekday 8:15-15:35 IST). Nothing changed."; exit 0; fi
mkdir -p up/ticks
curl -fsSL --max-time 90 "https://raw.githubusercontent.com/V-Sapkal/saimam/17376bca5dd53f8be4f6abacfe7c6f0e433b377f/tools/tick_rec.py" -o up/ticks/tick_rec.py || { echo "STOP: could not download it from GitHub - nothing changed"; exit 1; }
python3 - <<'PY' || exit 1
import hashlib, os, py_compile, shutil, time
n, w = "tick_rec.py", "16454817e750"
h = hashlib.sha256(open(f"up/ticks/{n}", "rb").read()).hexdigest()[:12]
if not h == w:
    raise SystemExit(f"STOP: {n} is not the tested file (sha {h}) - nothing changed")
py_compile.compile(f"up/ticks/{n}", doraise=True)
if hashlib.sha256(open(n, "rb").read()).hexdigest()[:12] == w:
    print(f"{n}: already 1.2")
else:
    os.makedirs("backups", exist_ok=True)
    shutil.copy2(n, time.strftime("backups/tick_rec_%Y%m%d_%H%M%S.py"))
    os.replace(f"up/ticks/{n}", n)
    print(f"INSTALLED {n} 1.2 (sha {w})")
PY
/usr/bin/python3 tick_rec.py selftest || exit 1
echo "making the wider list (Kite: 1 instrument list + about 6 price calls, no orders)..."
timeout 300 nice -n 10 /usr/bin/python3 tick_rec.py universe 2>&1 | tail -2
/usr/bin/python3 tick_rec.py status 2>&1 | tail -1
C=data/lab/copies; mkdir -p $C/openwatch $C/openpaper $C/money/replay
nice -n 10 cp -pn data/openwatch/ow_*.jsonl.gz $C/openwatch/ 2>/dev/null
nice -n 10 cp -pn data/openpaper/morning_*_early.csv.gz $C/openpaper/ 2>/dev/null
nice -n 10 cp -p data/money/picks_*.json $C/money/ 2>/dev/null
nice -n 10 cp -p data/money/replay/picks_*.json $C/money/replay/ 2>/dev/null
echo "copies for the cloud lab: pre-open days $(ls $C/openwatch | wc -l), 9:06 lists $(ls $C/openpaper | wc -l), money AI lists $(ls $C/money/*.json 2>/dev/null | wc -l) + $(ls $C/money/replay | wc -l) replayed, size $(du -sh $C | cut -f1)"
echo "END - from tomorrow 8:59 it records about 1,700 instruments (the schedule line stays the same)"
TK12
