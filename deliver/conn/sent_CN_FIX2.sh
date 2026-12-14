# FIX 2 - connector 2.0.2: Caddy could not read its settings file (root-only); now root:caddy 640. Then install again
bash <<'CNFIX2'
cd /root/sai || exit 1
/usr/bin/python3 - <<'PY' || exit 1
import hashlib, os, shutil, time
p = "sai_connector.py"
s = open(p).read()
sha = lambda x: hashlib.sha256(x.encode()).hexdigest()[:12]
if sha(s) == "da2e405432ef":
    raise SystemExit(print("sai_connector.py: already 2.0.2") or 0)
if not sha(s) == "83a6a78d64e8":
    raise SystemExit(f"STOP: sai_connector.py is not 2.0.1 (sha {sha(s)}) - nothing changed")
C = '''    os.chmod(cf, 0o640)
    try:
        shutil.chown(cf, group="caddy")            # v2.0.2: Caddy runs as user caddy and must read this file
    except (LookupError, OSError):
        os.chmod(cf, 0o644)
'''
R = '''    sh(["systemctl", "restart", "caddy"])
    time.sleep(2)
    rc, t = sh(["systemctl", "is-active", "caddy"])
    if not t.strip() == "active":
        rc, j = sh(["journalctl", "-u", "caddy", "-n", "20", "-o", "cat", "--no-pager"])
        e = [x for x in j.splitlines() if "rror" in x][-1:]
        return print("PROBLEM: Caddy did not start: " + clean(" ".join(e))[-250:] + " - send me these lines")
'''
E = [("sai_connector.py v2.0.1 (", "sai_connector.py v2.0.2 ("), ('VERSION = "2.0.1"', 'VERSION = "2.0.2"'),
     ("    os.chmod(cf, 0o640)\n", C), ('    sh(["systemctl", "restart", "caddy"])\n    time.sleep(2)\n', R)]
for a, b in E:
    if not s.count(a) == 1:
        raise SystemExit("STOP: the file is not as expected - nothing changed")
    s = s.replace(a, b)
if not sha(s) == "da2e405432ef":
    raise SystemExit(f"STOP: the fix did not give the tested file ({sha(s)}) - nothing changed")
compile(s, p, "exec")
os.makedirs("backups", exist_ok=True)
shutil.copy2(p, time.strftime("backups/sai_connector_%Y%m%d_%H%M%S.py"))
open(p + ".new", "w").write(s)
os.replace(p + ".new", p)
print("INSTALLED sai_connector.py 2.0.2 (sha da2e405432ef)")
PY
echo "--- setting up HTTPS again (1-3 min) ---"
f() { grep -v -i -E "smartconnect|headers|bearer|jwt|token|privatekey|internet address" | sed -E 's/[0-9]{1,3}([-.][0-9]{1,3}){3}/<address>/g' | cut -c1-230; }
nice -n 15 ionice -c 3 -t /usr/bin/python3 -u sai_connector.py install </dev/null 2>&1 | f
echo "Caddy settings file: $(stat -c '%U:%G %a' /etc/caddy/Caddyfile)"
echo "END - ALL SET above? Then run: python3 sai_connector.py url (keep it private). Else send me the lines."
CNFIX2
