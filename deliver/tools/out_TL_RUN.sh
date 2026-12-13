# BLOCK 6 of 6 - INSTALL the tools: weekly backup, Angel One 9:06 recorder, 1-share test (it checks everything first)
bash <<'TLRUN'
cd /root/sai || exit 1
H=$(TZ=Asia/Kolkata date +%u%H%M); D=${H:0:1}; M=$((10#${H:1:2}*60+10#${H:3:2}))
if [ -z "$NOW" ] && [ "$D" -le 5 ] && { { [ $M -ge 495 ] && [ $M -lt 975 ]; } || { [ $M -ge 1045 ] && [ $M -lt 1145 ]; }; }; then
  echo "NOT NOW - weekday 8:15-16:15 or 17:25-19:05 IST. Nothing changed."; exit 1
fi
for i in 01 02 03 04 05; do [ -s up/tools/p$i.b64 ] || { echo "STOP: block $((10#$i)) is missing - paste it again, then this block. Nothing changed."; exit 1; }; done
cat up/tools/p01.b64 up/tools/p02.b64 up/tools/p03.b64 up/tools/p04.b64 up/tools/p05.b64 > up/tools/all.b64
GOT=$(md5sum < up/tools/all.b64 | cut -c1-8)
[ "$GOT" = "5b85a1e7" ] || { echo "STOP: the data blocks do not match ($GOT, want 5b85a1e7) - send me the BLOCK n SAVED lines. Nothing changed."; exit 1; }
python3 - <<'PY' || exit 1
import base64, hashlib, json, lzma, os, py_compile, shutil, time
F = json.loads(lzma.decompress(base64.b64decode(open("up/tools/all.b64").read())))
WANT = {"week_backup.py": "08384b4baafe", "angel_pre.py": "c6c14e04c68e", "dual_test.py": "45e206341c2b"}
if not set(F) == set(WANT):
    raise SystemExit("STOP: not the tested files - nothing changed")
for n, txt in sorted(F.items()):
    h = hashlib.sha256(txt.encode()).hexdigest()[:12]
    if not h == WANT[n]:
        raise SystemExit(f"STOP: {n} is not the tested file (sha {h}) - nothing changed")
    open(f"up/tools/{n}", "w", encoding="utf-8").write(txt)
    py_compile.compile(f"up/tools/{n}", doraise=True)
os.makedirs("backups", exist_ok=True)
st = time.strftime("%Y%m%d_%H%M")
for n in sorted(F):
    if os.path.exists(n):
        if hashlib.sha256(open(n, "rb").read()).hexdigest()[:12] == WANT[n]:
            print(f"{n}: already this version (sha {WANT[n]})")
            continue
        shutil.copy2(n, f"backups/{n[:-3]}_{st}.py")
    os.replace(f"up/tools/{n}", n)
    print(f"INSTALLED {n} (sha {WANT[n]})")
PY
crontab -l > up/tools/cron_before.txt 2>/dev/null
cp up/tools/cron_before.txt up/tools/cron_new.txt
[ -n "$(tail -c1 up/tools/cron_new.txt)" ] && echo >> up/tools/cron_new.txt
ADD=0
grep -qF 'angel_pre.py record' up/tools/cron_before.txt || { echo '34 3 * * 1-5 cd /root/sai && /usr/bin/python3 angel_pre.py record >> logs/angel_pre.log 2>&1' >> up/tools/cron_new.txt; ADD=$((ADD + 1)); }
grep -qF 'week_backup.py' up/tools/cron_before.txt || { echo '0 5 * * 6 cd /root/sai && /usr/bin/python3 week_backup.py >> logs/week_backup.log 2>&1' >> up/tools/cron_new.txt; ADD=$((ADD + 1)); }
if [ $ADD -gt 0 ]; then
  N0=$(grep -c "" up/tools/cron_before.txt); crontab up/tools/cron_new.txt
  N1=$(crontab -l | grep -c ""); OK=1
  [ "$(crontab -l | grep -cF 'angel_pre.py record')" = 1 ] || OK=0
  [ "$(crontab -l | grep -cF 'week_backup.py')" = 1 ] || OK=0
  if [ $OK = 1 ] && [ "$N1" -ge $((N0 + ADD)) ]; then echo "schedule: $ADD line(s) added, all $N0 old kept"
  else echo "SCHEDULE PROBLEM ($N0 before, $N1 now) - put it back: crontab /root/sai/up/tools/cron_before.txt"; fi
else echo "schedule: already there"; fi
echo "schedule: the Angel One 9:06 recorder (9:04 IST Mon-Fri); the weekly backup (Saturday 10:30 IST)"
echo "--- checks (read-only) ---"
f() { grep -v -i -E "smartconnect|headers|bearer|jwt|token|privatekey|internet address" | cut -c1-230; }
/usr/bin/python3 angel_pre.py status 2>&1 | f
/usr/bin/python3 week_backup.py nosend 2>&1 | f
/usr/bin/python3 -c "import dual_test; print('dual_test.py ready - runs only with: python3 dual_test.py yes')" 2>&1 | f
echo "DONE - nothing in the live bot changed."
TLRUN
