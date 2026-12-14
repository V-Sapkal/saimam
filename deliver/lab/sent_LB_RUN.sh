# BLOCK 5 of 5 - INSTALL the live lab recorder + the data catch-up (it checks everything first)
bash <<'LBRUN'
cd /root/sai || exit 1
H=$(TZ=Asia/Kolkata date +%u%H%M); D=${H:0:1}; M=$((10#${H:1:2}*60+10#${H:3:2}))
if [ -z "$NOW" ] && [ "$D" -le 5 ] && { { [ $M -ge 495 ] && [ $M -lt 975 ]; } || { [ $M -ge 1045 ] && [ $M -lt 1145 ]; }; }; then
  echo "NOT NOW - weekday 8:15-16:15 or 17:25-19:05 IST. Nothing changed."; exit 1
fi
for i in 01 02 03 04; do [ -s up/lab/p$i.b64 ] || { echo "STOP: block $((10#$i)) is missing - paste it again, then this block. Nothing changed."; exit 1; }; done
cat up/lab/p01.b64 up/lab/p02.b64 up/lab/p03.b64 up/lab/p04.b64 > up/lab/all.b64
GOT=$(md5sum < up/lab/all.b64 | cut -c1-8)
[ "$GOT" = "338d6cb7" ] || { echo "STOP: the data blocks do not match ($GOT, want 338d6cb7) - send me the BLOCK n SAVED lines. Nothing changed."; exit 1; }
python3 - <<'PY' || exit 1
import base64, hashlib, json, lzma, os, py_compile, shutil, time
F = json.loads(lzma.decompress(base64.b64decode(open("up/lab/all.b64").read())))
WANT = {"lab_rec.py": "3d3a6339b260", "catchup.py": "99f9373064cc"}
if not set(F) == set(WANT):
    raise SystemExit("STOP: not the tested files - nothing changed")
for n, txt in sorted(F.items()):
    h = hashlib.sha256(txt.encode()).hexdigest()[:12]
    if not h == WANT[n]:
        raise SystemExit(f"STOP: {n} is not the tested file (sha {h}) - nothing changed")
    open(f"up/lab/{n}", "w", encoding="utf-8").write(txt)
    py_compile.compile(f"up/lab/{n}", doraise=True)
os.makedirs("backups", exist_ok=True)
st = time.strftime("%Y%m%d_%H%M")
for n in sorted(F):
    if os.path.exists(n):
        if hashlib.sha256(open(n, "rb").read()).hexdigest()[:12] == WANT[n]:
            print(f"{n}: already this version (sha {WANT[n]})")
            continue
        shutil.copy2(n, f"backups/{n[:-3]}_{st}.py")
    os.replace(f"up/lab/{n}", n)
    print(f"INSTALLED {n} (sha {WANT[n]})")
PY
crontab -l > up/lab/cron_before.txt 2>/dev/null
cp up/lab/cron_before.txt up/lab/cron_new.txt
[ -n "$(tail -c1 up/lab/cron_new.txt)" ] && echo >> up/lab/cron_new.txt
ADD=0
grep -qF 'lab_rec.py run' up/lab/cron_before.txt || { echo '5,35 3-9 * * 1-5 cd /root/sai && /usr/bin/python3 lab_rec.py run >> logs/lab_rec.log 2>&1' >> up/lab/cron_new.txt; ADD=$((ADD + 1)); }
grep -qF 'catchup.py evening' up/lab/cron_before.txt || { echo '15 13-16 * * 1-5 cd /root/sai && /usr/bin/python3 catchup.py evening >> logs/catchup.log 2>&1' >> up/lab/cron_new.txt; ADD=$((ADD + 1)); }
grep -qF 'catchup.py morning' up/lab/cron_before.txt || { echo '30,40,50 2 * * 1-5 cd /root/sai && /usr/bin/python3 catchup.py morning >> logs/catchup.log 2>&1' >> up/lab/cron_new.txt; ADD=$((ADD + 1)); }
if [ $ADD -gt 0 ]; then
  N0=$(grep -c "" up/lab/cron_before.txt); crontab up/lab/cron_new.txt
  N1=$(crontab -l | grep -c ""); OK=1
  [ "$(crontab -l | grep -cF 'lab_rec.py run')" = 1 ] || OK=0
  [ "$(crontab -l | grep -cF 'catchup.py evening')" = 1 ] || OK=0
  [ "$(crontab -l | grep -cF 'catchup.py morning')" = 1 ] || OK=0
  if [ $OK = 1 ] && [ "$N1" -ge $((N0 + ADD)) ]; then echo "schedule: $ADD line(s) added, all $N0 old kept"
  else echo "SCHEDULE PROBLEM ($N0 before, $N1 now) - put it back: crontab /root/sai/up/lab/cron_before.txt"; fi
else echo "schedule: already there"; fi
echo "schedule: the live lab recorder (8:35-15:30 IST Mon-Fri); the evening catch-up (18:45, 19:45, 20:45, 21:45 IST); the morning catch-up (8:00, 8:10, 8:20 IST)"
echo "--- checks (read-only) ---"
f() { grep -v -i -E "smartconnect|headers|bearer|jwt|token|privatekey|internet address" | cut -c1-230; }
/usr/bin/python3 catchup.py status 2>&1 | f
/usr/bin/python3 -c "import os, lab_rec as L; os.makedirs(L.LAB, exist_ok=True); print('Nifty 200 list:', len(L.nifty200()), 'stocks')" 2>&1 | f
echo "DONE - nothing in the live bot changed; the recorder starts at 8:35."
LBRUN
