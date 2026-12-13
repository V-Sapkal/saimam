#!/usr/bin/env python3
"""pack_v60.py - the paste blocks for live_trader v6.0: the change list (v5.9 lines -> v6.0) compressed, in base64
blocks of at most 3.9 KB, plus the install block. Writes deliver/out_V60_<n>.sh and deliver/out_V60_RUN.sh."""
import base64
import difflib
import hashlib
import json
import lzma
import os
import sys

W = "/home/claude/work/v60b"
OLD, NEW = f"{W}/live_trader.py", f"{W}/out/live_trader.py"
DL = f"{W}/deliver"
os.makedirs(DL, exist_ok=True)
a = open(OLD, encoding="utf-8").read()
b = open(NEW, encoding="utf-8").read()
sha = lambda s: hashlib.sha256(s.encode()).hexdigest()[:12]
assert sha(a) == "9b0f030d63a8"
A, Bl = a.splitlines(True), b.splitlines(True)
ops = [[i1, i2, "".join(Bl[j1:j2])] for tag, i1, i2, j1, j2 in
       difflib.SequenceMatcher(None, A, Bl, autojunk=False).get_opcodes() if tag != "equal"]
out, pos = [], 0                                   # the same apply as on the server
for i1, i2, new in ops:
    out.append("".join(A[pos:i1]))
    out.append(new)
    pos = i2
out.append("".join(A[pos:]))
assert "".join(out) == b
raw = json.dumps(ops, ensure_ascii=True).encode()
x = lzma.compress(raw, preset=9 | lzma.PRESET_EXTREME)
s64 = base64.b64encode(x).decode()
lines = [s64[i:i + 76] for i in range(0, len(s64), 76)]
PER = 48
parts = [lines[i:i + PER] for i in range(0, len(lines), PER)]
n = len(parts)
md5 = lambda t: hashlib.md5(t.encode()).hexdigest()[:8]
info = dict(new_sha=sha(b), new_bytes=len(b.encode()), parts=n, all_md5=md5("".join(l + "\n" for l in lines)),
            xz=len(x), ops=len(ops))
for k, p in enumerate(parts, 1):
    body = "".join(l + "\n" for l in p)
    info[f"md5_{k}"] = md5(body)
    blk = (f"# BLOCK {k} of {n + 1} - v6.0 data\n"
           f"mkdir -p /root/sai/up/v60 && cat > /root/sai/up/v60/p{k:02d}.b64 <<'V60EOF'\n" + body + "V60EOF\n"
           f"echo \"BLOCK {k} SAVED $(md5sum < /root/sai/up/v60/p{k:02d}.b64 | cut -c1-8)\"\n")
    open(f"{DL}/out_V60_{k}.sh", "w").write(blk)
RUN = r'''# BLOCK __N1__ of __N1__ - INSTALL live_trader v6.0 (it checks everything first; v5.9 is kept as a backup)
bash <<'V60RUN'
cd /root/sai || exit 1
H=$(TZ=Asia/Kolkata date +%u%H%M); D=${H:0:1}; M=$((10#${H:1:2}*60+10#${H:3:2}))
if [ -z "$NOW" ] && [ "$D" -le 5 ] && { { [ $M -ge 495 ] && [ $M -lt 975 ]; } || { [ $M -ge 1045 ] && [ $M -lt 1145 ]; }; }; then
  echo "NOT NOW - weekday 8:15-16:15 or 17:25-19:05 IST (the bot or its data jobs may be working). Nothing changed."; exit 1
fi
RUNNING=$(ps -eo pid=,args= | awk '$3 == "live_trader.py" || $3 == "open_paper.py" || $3 == "money_paper.py" {print $1, $3, $4}')
if [ -n "$RUNNING" ]; then echo "WAIT - running now: $RUNNING - paste this block again when it has finished. Nothing changed."; exit 1; fi
HAVE=$(sha256sum live_trader.py | cut -c1-12)
if [ "$HAVE" = "__NEW__" ]; then echo "v6.0 is already installed (sha __NEW__) - nothing to do"; exit 0; fi
[ "$HAVE" = "9b0f030d63a8" ] || { echo "STOP: live_trader.py is not the v5.9 these blocks were made for (sha $HAVE). Nothing changed - send me this line."; exit 1; }
for i in __LIST__; do [ -s up/v60/p$i.b64 ] || { echo "STOP: block $((10#$i)) is missing - paste it again, then this block. Nothing changed."; exit 1; }; done
cat __FILES__ > up/v60/all.b64
GOT=$(md5sum < up/v60/all.b64 | cut -c1-8)
[ "$GOT" = "__MD5__" ] || { echo "STOP: the data blocks do not match ($GOT, want __MD5__) - send me the BLOCK n SAVED lines. Nothing changed."; exit 1; }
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
if h == "__NEW__":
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
'''
RUN = (RUN.replace("__N1__", str(n + 1)).replace("__LIST__", " ".join(f"{k:02d}" for k in range(1, n + 1))).replace("__FILES__", " ".join(f"up/v60/p{k:02d}.b64" for k in range(1, n + 1))).replace("__NEW__", info["new_sha"])
       .replace("__MD5__", info["all_md5"]))
open(f"{DL}/out_V60_RUN.sh", "w").write(RUN)
json.dump(info, open(f"{DL}/info.json", "w"), indent=1)
for f in sorted(os.listdir(DL)):
    if f.startswith("out_"):
        t = open(f"{DL}/{f}").read()
        assert "!" not in t, f"{f} has a '!'"
        assert len(t.encode()) <= 3900, f"{f} is {len(t.encode())} bytes"
        print(f"{f}: {len(t.encode()):,} bytes" + (f", md5 {info.get('md5_' + f[7:-3], '')}" if f[7:-3].isdigit() else ""))
print(json.dumps(info))
