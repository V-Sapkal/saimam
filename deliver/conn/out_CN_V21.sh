# CONNECTOR 2.1 - adds data_link (a private 1-6 h download link for the candles and lab files only) - from GitHub, sha checked
bash <<'CNV21'
cd /root/sai || exit 1
mkdir -p up/conn
U=https://raw.githubusercontent.com/V-Sapkal/saimam/12321f2135fd94876a7e874e851c4a3ce373cbdb/tools/sai_connector.py
curl -fsSL --max-time 90 "$U" -o up/conn/sai_connector.py || { echo "STOP: could not download it from GitHub - nothing changed"; exit 1; }
python3 - <<'PY' || exit 1
import hashlib, os, py_compile, shutil, time
n, want = "sai_connector.py", "f67bd6515dd8"
h = hashlib.sha256(open(f"up/conn/{n}", "rb").read()).hexdigest()[:12]
if not h == want:
    raise SystemExit(f"STOP: the download is not the tested file (sha {h}) - nothing changed")
py_compile.compile(f"up/conn/{n}", doraise=True)
if hashlib.sha256(open(n, "rb").read()).hexdigest()[:12] == want:
    print(f"{n}: already 2.1")
else:
    os.makedirs("backups", exist_ok=True)
    shutil.copy2(n, time.strftime("backups/sai_connector_%Y%m%d_%H%M%S.py"))
    os.replace(f"up/conn/{n}", n)
    print(f"INSTALLED {n} 2.1 (sha {want})")
PY
echo "--- updating HTTPS and the service (about 1 min) ---"
f() { grep -v -i -E "smartconnect|headers|bearer|jwt|token|privatekey|internet address" | sed -E 's/[0-9]{1,3}([-.][0-9]{1,3}){3}/<address>/g' | cut -c1-230; }
nice -n 15 ionice -c 3 -t /usr/bin/python3 -u sai_connector.py install </dev/null 2>&1 | f
echo "download route in Caddy: $(grep -c 'handle /dl/' /etc/caddy/Caddyfile)"
echo "END - ALL SET above? Then tell Claude: done"
CNV21
