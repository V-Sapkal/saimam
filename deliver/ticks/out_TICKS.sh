# TICKS - the second-by-second recorder (tick_rec.py 1.0) + connector 2.2 (ticks tool) - from GitHub, sha checked
bash <<'TICKS'
cd /root/sai || exit 1
mkdir -p up/ticks logs
C=ce5c19e229f37ffef94b59bf374ba89da71fc8e8
for f in tick_rec.py sai_connector.py; do
  curl -fsSL --max-time 90 "https://raw.githubusercontent.com/V-Sapkal/saimam/$C/tools/$f" -o "up/ticks/$f" || { echo "STOP: could not download $f from GitHub - nothing changed"; exit 1; }
done
python3 - <<'PY' || exit 1
import hashlib, os, py_compile, shutil, time
want = {"tick_rec.py": "d66377caddc8", "sai_connector.py": "f644609603d6"}
for n, w in want.items():
    h = hashlib.sha256(open(f"up/ticks/{n}", "rb").read()).hexdigest()[:12]
    if not h == w:
        raise SystemExit(f"STOP: {n} is not the tested file (sha {h}) - nothing changed")
    py_compile.compile(f"up/ticks/{n}", doraise=True)
os.makedirs("backups", exist_ok=True)
for n, w in want.items():
    if os.path.exists(n) and hashlib.sha256(open(n, "rb").read()).hexdigest()[:12] == w:
        print(f"{n}: already this version")
        continue
    if os.path.exists(n):
        shutil.copy2(n, time.strftime(f"backups/{n[:-3]}_%Y%m%d_%H%M%S.py"))
    os.replace(f"up/ticks/{n}", n)
    print(f"INSTALLED {n} (sha {w})")
PY
python3 -c "from kiteconnect import KiteTicker" 2>/dev/null && echo "Kite stream library: OK" || { echo "STOP: kiteconnect here has no KiteTicker - send me this line"; exit 1; }
python3 tick_rec.py selftest || exit 1
if systemd-run --scope --quiet -p CPUQuota=30% -p MemoryMax=400M true 2>/dev/null; then CAP='systemd-run --scope --quiet -p CPUQuota=30\% -p MemoryMax=400M '; echo "caps: CPU 30%, memory 400 MB"; else CAP=''; echo "caps: nice 10 only"; fi
LINE="*/10 3-9 * * 1-5 cd /root/sai && flock -n /tmp/tick_rec.lock ${CAP}nice -n 10 /usr/bin/python3 tick_rec.py run >> logs/tick_rec.log 2>&1"
crontab -l > up/ticks/cron_before.txt 2>/dev/null
if grep -qF 'tick_rec.py run' up/ticks/cron_before.txt; then echo "schedule: already there"
else
  cp up/ticks/cron_before.txt up/ticks/cron_new.txt
  [ -n "$(tail -c1 up/ticks/cron_new.txt)" ] && echo >> up/ticks/cron_new.txt
  echo "$LINE" >> up/ticks/cron_new.txt
  N0=$(grep -c "" up/ticks/cron_before.txt); crontab up/ticks/cron_new.txt; N1=$(crontab -l | grep -c "")
  if [ "$N1" -ge "$((N0 + 1))" ] && [ "$(crontab -l | grep -cF 'tick_rec.py run')" = 1 ]; then echo "schedule: added (it records 9:00-15:31 IST on weekdays), all $N0 old lines kept"
  else echo "SCHEDULE PROBLEM - put it back: crontab /root/sai/up/ticks/cron_before.txt"; fi
fi
echo "--- connector 2.2: restarting (about 1 min) ---"
f() { grep -v -i -E "smartconnect|headers|bearer|jwt|token|privatekey|internet address" | sed -E 's/[0-9]{1,3}([-.][0-9]{1,3}){3}/<address>/g' | cut -c1-230; }
nice -n 15 ionice -c 3 -t /usr/bin/python3 -u sai_connector.py install </dev/null 2>&1 | f
echo "END - send me the lines (the first recording starts at 9:00)"
TICKS
