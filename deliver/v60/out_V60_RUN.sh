# BLOCK 8 of 8 - INSTALL live_trader v6.0 (it checks everything first; v5.9 is kept as a backup)
bash <<'V60RUN'
cd /root/sai || exit 1
H=$(TZ=Asia/Kolkata date +%u%H%M); D=${H:0:1}; M=$((10#${H:1:2}*60+10#${H:3:2}))
if [ -z "$NOW" ] && [ "$D" -le 5 ] && { { [ $M -ge 495 ] && [ $M -lt 975 ]; } || { [ $M -ge 1045 ] && [ $M -lt 1145 ]; }; }; then
  echo "NOT NOW - weekday 8:15-16:15 or 17:25-19:05 IST (the bot or its data jobs may be working). Nothing changed."; exit 1
fi
RUNNING=$(ps -eo pid=,args= | awk '$3 == "live_trader.py" || $3 == "open_paper.py" || $3 == "money_paper.py" {print $1, $3, $4}')
if [ -n "$RUNNING" ]; then echo "WAIT - running now: $RUNNING - paste this block again when it has finished. Nothing changed."; exit 1; fi
HAVE=$(sha256sum live_trader.py | cut -c1-12)
if [ "$HAVE" = "c3c1083a60ef" ]; then echo "v6.0 is already installed (sha c3c1083a60ef) - nothing to do"; exit 0; fi
[ "$HAVE" = "9b0f030d63a8" ] || { echo "STOP: live_trader.py is not the v5.9 these blocks were made for (sha $HAVE). Nothing changed - send me this line."; exit 1; }
for i in 01 02 03 04 05 06 07; do [ -s up/v60/p$i.b64 ] || { echo "STOP: block $((10#$i)) is missing - paste it again, then this block. Nothing changed."; exit 1; }; done
cat up/v60/p01.b64 up/v60/p02.b64 up/v60/p03.b64 up/v60/p04.b64 up/v60/p05.b64 up/v60/p06.b64 up/v60/p07.b64 > up/v60/all.b64
GOT=$(md5sum < up/v60/all.b64 | cut -c1-8)
[ "$GOT" = "b35afd12" ] || { echo "STOP: the data blocks do not match ($GOT, want b35afd12) - send me the BLOCK n SAVED lines. Nothing changed."; exit 1; }
python3 - <<'PY' || exit 1
import base64, hashlib, json, lzma, py_compile
a = open("live_trader.py", encoding="utf-8").read()
A = a.splitlines(True)
ops = json.loads(lzma.decompress(base64.b64decode(open("up/v60/all.b64").read())))
out, pos = [], 0
for i1, i2, new in ops:
    out.append("".join(A[pos:i1]))
    out.append(new)
    pos = i2
out.append("".join(A[pos:]))
b = "".join(out)
h = hashlib.sha256(b.encode()).hexdigest()[:12]
if h == "c3c1083a60ef":
    open("live_trader.py.v60new", "w", encoding="utf-8").write(b)
    py_compile.compile("live_trader.py.v60new", doraise=True)
    print("v6.0 made and checked: sha", h, len(b.encode()), "bytes")
else:
    raise SystemExit("STOP: the result is not the tested v6.0 (sha " + h + ") - nothing changed")
PY
mkdir -p backups && cp -p live_trader.py "backups/live_trader_v5.9_$(date +%Y%m%d_%H%M).py" || exit 1
mv live_trader.py.v60new live_trader.py && echo "INSTALLED live_trader v6.0 (sha $(sha256sum live_trader.py | cut -c1-12)); v5.9 saved in backups/"
python3 live_trader.py setup60 2>&1 | tail -1 | cut -c1-400
LINE='0,20,30 3 * * 1-5 cd /root/sai && /usr/bin/python3 live_trader.py morning >> logs/live_morning.log 2>&1'
crontab -l > up/v60/cron_before.txt 2>/dev/null
if grep -qF 'live_trader.py morning' up/v60/cron_before.txt; then echo "schedule: the morning checks are already there"
else
  { cat up/v60/cron_before.txt; [ -n "$(tail -c1 up/v60/cron_before.txt)" ] && echo; echo "$LINE"; } > up/v60/cron_new.txt
  N0=$(grep -c "" up/v60/cron_before.txt); crontab up/v60/cron_new.txt
  N1=$(crontab -l 2>/dev/null | grep -c ""); K=$(crontab -l 2>/dev/null | grep -cF 'live_trader.py morning')
  if [ "$K" = "1" ] && [ "$N1" -ge $((N0 + 1)) ]; then echo "schedule: added the morning checks (8:30 / 8:50 / 9:00 IST) - all $N0 old lines kept"
  else echo "SCHEDULE PROBLEM ($N0 lines before, $N1 now) - put it back with: crontab /root/sai/up/v60/cron_before.txt"; fi
fi
echo "--- check (read-only) ---"
python3 live_trader.py check 2>&1 | grep -v -i -E "smartconnect|headers|bearer|jwt|token|privatekey|internet address" | cut -c1-220
echo "--- money mode ---"
python3 live_trader.py status 2>&1 | grep -A9 "MONEY MODE" | grep -v -i -E "token|bearer|jwt" | cut -c1-220
echo "DONE - v6.0 is in, money mode unchanged (practice)."
V60RUN
