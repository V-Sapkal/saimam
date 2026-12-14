# BLOCK 10 of 10 - INSTALL the lab simulator (it checks everything first)
bash <<'SMRUN'
cd /root/sai || exit 1
H=$(TZ=Asia/Kolkata date +%u%H%M); D=${H:0:1}; M=$((10#${H:1:2}*60+10#${H:3:2}))
if [ -z "$NOW" ] && [ "$D" -le 5 ] && { { [ $M -ge 495 ] && [ $M -lt 975 ]; } || { [ $M -ge 1045 ] && [ $M -lt 1145 ]; }; }; then
  echo "NOT NOW - weekday 8:15-16:15 or 17:25-19:05 IST. Nothing changed."; exit 1
fi
for i in 01 02 03 04 05 06 07 08 09; do [ -s up/sim/p$i.b64 ] || { echo "STOP: block $((10#$i)) is missing - paste it again, then this block. Nothing changed."; exit 1; }; done
cat up/sim/p01.b64 up/sim/p02.b64 up/sim/p03.b64 up/sim/p04.b64 up/sim/p05.b64 up/sim/p06.b64 up/sim/p07.b64 up/sim/p08.b64 up/sim/p09.b64 > up/sim/all.b64
GOT=$(md5sum < up/sim/all.b64 | cut -c1-8)
[ "$GOT" = "42397034" ] || { echo "STOP: the data blocks do not match ($GOT, want 42397034) - send me the BLOCK n SAVED lines. Nothing changed."; exit 1; }
python3 - <<'PY' || exit 1
import base64, hashlib, json, lzma, os, py_compile, shutil, time
F = json.loads(lzma.decompress(base64.b64decode(open("up/sim/all.b64").read())))
WANT = {"lab_sim.py": "90d4167db318"}
if not set(F) == set(WANT):
    raise SystemExit("STOP: not the tested files - nothing changed")
for n, txt in sorted(F.items()):
    h = hashlib.sha256(txt.encode()).hexdigest()[:12]
    if not h == WANT[n]:
        raise SystemExit(f"STOP: {n} is not the tested file (sha {h}) - nothing changed")
    open(f"up/sim/{n}", "w", encoding="utf-8").write(txt)
    py_compile.compile(f"up/sim/{n}", doraise=True)
os.makedirs("backups", exist_ok=True)
st = time.strftime("%Y%m%d_%H%M")
for n in sorted(F):
    if os.path.exists(n):
        if hashlib.sha256(open(n, "rb").read()).hexdigest()[:12] == WANT[n]:
            print(f"{n}: already this version (sha {WANT[n]})")
            continue
        shutil.copy2(n, f"backups/{n[:-3]}_{st}.py")
    os.replace(f"up/sim/{n}", n)
    print(f"INSTALLED {n} (sha {WANT[n]})")
PY
crontab -l > up/sim/cron_before.txt 2>/dev/null
cp up/sim/cron_before.txt up/sim/cron_new.txt
[ -n "$(tail -c1 up/sim/cron_new.txt)" ] && echo >> up/sim/cron_new.txt
ADD=0
grep -qF 'lab_sim.py day' up/sim/cron_before.txt || { echo '20,50 11,14 * * 1-5 cd /root/sai && /usr/bin/python3 lab_sim.py day >> logs/lab_sim.log 2>&1' >> up/sim/cron_new.txt; ADD=$((ADD + 1)); }
grep -qF 'lab_sim.py history' up/sim/cron_before.txt || { echo '0 17 * * * cd /root/sai && /usr/bin/python3 lab_sim.py history >> logs/lab_sim.log 2>&1' >> up/sim/cron_new.txt; ADD=$((ADD + 1)); }
grep -qF 'lab_sim.py week' up/sim/cron_before.txt || { echo '30 5 * * 6 cd /root/sai && /usr/bin/python3 lab_sim.py week >> logs/lab_sim.log 2>&1' >> up/sim/cron_new.txt; ADD=$((ADD + 1)); }
if [ $ADD -gt 0 ]; then
  N0=$(grep -c "" up/sim/cron_before.txt); crontab up/sim/cron_new.txt
  N1=$(crontab -l | grep -c ""); OK=1
  [ "$(crontab -l | grep -cF 'lab_sim.py day')" = 1 ] || OK=0
  [ "$(crontab -l | grep -cF 'lab_sim.py history')" = 1 ] || OK=0
  [ "$(crontab -l | grep -cF 'lab_sim.py week')" = 1 ] || OK=0
  if [ $OK = 1 ] && [ "$N1" -ge $((N0 + ADD)) ]; then echo "schedule: $ADD line(s) added, all $N0 old kept"
  else echo "SCHEDULE PROBLEM ($N0 before, $N1 now) - put it back: crontab /root/sai/up/sim/cron_before.txt"; fi
else echo "schedule: already there"; fi
echo "schedule: evening review 16:50 / 17:20 / 19:50 / 20:20 IST (once a day); 3-year test 22:30 IST until done; ranking Saturday 11:00 IST"
echo "--- checks (read-only) ---"
f() { grep -v -i -E "smartconnect|headers|bearer|jwt|token|privatekey|internet address" | cut -c1-230; }
/usr/bin/python3 lab_sim.py status 2>&1 | f
/usr/bin/python3 lab_sim.py check RELIANCE 2026-12-11 10:40 2>&1 | f
echo "DONE - the live bot is not touched. First review 16:50 (or 19:50); the 3-year test 22:30."
SMRUN
