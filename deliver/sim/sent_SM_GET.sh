# SIMULATOR - one paste instead of blocks 1-10: lab_sim.py from GitHub (the same tested file, sha 90d4167db318)
bash <<'SMGET'
cd /root/sai || exit 1
mkdir -p up/sim logs
U=https://raw.githubusercontent.com/V-Sapkal/saimam/6090e61fe656f02df7ac17d6b02f7583859e1b8d/tools/lab_sim.py
curl -fsSL --max-time 90 "$U" -o up/sim/lab_sim.py || { echo "STOP: could not download it from GitHub - nothing changed"; exit 1; }
python3 - <<'PY' || exit 1
import hashlib, os, py_compile, shutil, time
n, want = "lab_sim.py", "90d4167db318"
h = hashlib.sha256(open(f"up/sim/{n}", "rb").read()).hexdigest()[:12]
if not h == want:
    raise SystemExit(f"STOP: the download is not the tested file (sha {h}) - nothing changed")
py_compile.compile(f"up/sim/{n}", doraise=True)
if os.path.exists(n) and hashlib.sha256(open(n, "rb").read()).hexdigest()[:12] == want:
    print(f"{n}: already this version (sha {want})")
else:
    if os.path.exists(n):
        os.makedirs("backups", exist_ok=True)
        shutil.copy2(n, time.strftime("backups/lab_sim_%Y%m%d_%H%M.py"))
    os.replace(f"up/sim/{n}", n)
    print(f"INSTALLED {n} (sha {want})")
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
f() { grep -v -i -E "smartconnect|headers|bearer|jwt|token|privatekey|internet address" | cut -c1-230; }
/usr/bin/python3 lab_sim.py status 2>&1 | f
echo "DONE - the live bot is not touched. First review 16:50 (or 19:50); the 3-year test 22:30."
SMGET
