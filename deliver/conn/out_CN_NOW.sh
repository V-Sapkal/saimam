export NOW=1
# BLOCK 6 of 6 - INSTALL the Sai bot connector (read-only) (it checks everything first)
bash <<'CNRUN'
cd /root/sai || exit 1
H=$(TZ=Asia/Kolkata date +%u%H%M); D=${H:0:1}; M=$((10#${H:1:2}*60+10#${H:3:2}))
if [ -z "$NOW" ] && [ "$D" -le 5 ] && { { [ $M -ge 495 ] && [ $M -lt 975 ]; } || { [ $M -ge 1045 ] && [ $M -lt 1145 ]; }; }; then
  echo "NOT NOW - weekday 8:15-16:15 or 17:25-19:05 IST. Nothing changed."; exit 1
fi
for i in 01 02 03 04 05; do [ -s up/conn/p$i.b64 ] || { echo "STOP: block $((10#$i)) is missing - paste it again, then this block. Nothing changed."; exit 1; }; done
cat up/conn/p01.b64 up/conn/p02.b64 up/conn/p03.b64 up/conn/p04.b64 up/conn/p05.b64 > up/conn/all.b64
GOT=$(md5sum < up/conn/all.b64 | cut -c1-8)
[ "$GOT" = "1b9656c5" ] || { echo "STOP: the data blocks do not match ($GOT, want 1b9656c5) - send me the BLOCK n SAVED lines. Nothing changed."; exit 1; }
python3 - <<'PY' || exit 1
import base64, hashlib, json, lzma, os, py_compile, shutil, time
F = json.loads(lzma.decompress(base64.b64decode(open("up/conn/all.b64").read())))
WANT = {"sai_connector.py": "2c9f8a1214bc"}
if not set(F) == set(WANT):
    raise SystemExit("STOP: not the tested files - nothing changed")
for n, txt in sorted(F.items()):
    h = hashlib.sha256(txt.encode()).hexdigest()[:12]
    if not h == WANT[n]:
        raise SystemExit(f"STOP: {n} is not the tested file (sha {h}) - nothing changed")
    open(f"up/conn/{n}", "w", encoding="utf-8").write(txt)
    py_compile.compile(f"up/conn/{n}", doraise=True)
os.makedirs("backups", exist_ok=True)
st = time.strftime("%Y%m%d_%H%M")
for n in sorted(F):
    if os.path.exists(n):
        if hashlib.sha256(open(n, "rb").read()).hexdigest()[:12] == WANT[n]:
            print(f"{n}: already this version (sha {WANT[n]})")
            continue
        shutil.copy2(n, f"backups/{n[:-3]}_{st}.py")
    os.replace(f"up/conn/{n}", n)
    print(f"INSTALLED {n} (sha {WANT[n]})")
PY
echo "--- setting up HTTPS and the service (1-3 min) ---"
f() { grep -v -i -E "smartconnect|headers|bearer|jwt|token|privatekey|internet address" | cut -c1-230; }
/usr/bin/python3 -u sai_connector.py install 2>&1 | f
echo "END - ALL SET above? Then run: python3 sai_connector.py url (keep it private). Else send me the lines."
CNRUN
