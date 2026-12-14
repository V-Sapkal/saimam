# FIX - connector 2.0.1: it looks up the web name in public DNS (this server maps its own name to itself), then installs
bash <<'CNFIX'
cd /root/sai || exit 1
/usr/bin/python3 - <<'PY' || exit 1
import hashlib, os, shutil, time
p = "sai_connector.py"
s = open(p).read()
sha = lambda x: hashlib.sha256(x.encode()).hexdigest()[:12]
if sha(s) == "83a6a78d64e8":
    raise SystemExit(print("sai_connector.py: already 2.0.1") or 0)
if not sha(s) == "2c9f8a1214bc":
    raise SystemExit(f"STOP: sai_connector.py is not 2.0 (sha {sha(s)}) - nothing changed")
F = '''def public_ips(name):
    """v2.0.1: the name's addresses in public DNS (DNS over HTTPS) - /etc/hosts often maps a VPS's own name to
    127.0.1.1"""
    out = set()
    for base in ("https://dns.google/resolve", "https://cloudflare-dns.com/dns-query"):
        for t in ("A", "AAAA"):
            try:
                req = urllib.request.Request(f"{base}?name={name}&type={t}", headers={"accept": "application/dns-json"})
                d = json.loads(urllib.request.urlopen(req, timeout=8).read())
                out |= {a.get("data") for a in d.get("Answer", []) if a.get("type") in (1, 28)}
            except Exception:
                pass
        if out:
            break
    return out


'''
L = "-o DPkg::Lock::Timeout=300 "
E = [("sai_connector.py v2.0 (", "sai_connector.py v2.0.1 ("), ('VERSION = "2.0"', 'VERSION = "2.0.1"'),
     ("def web_name():", F + "def web_name():"), ("apt-get update -qq", "apt-get " + L + "update -qq"),
     ("apt-get install -y", "apt-get " + L + "install -y"),
     ("            continue\n        if got & mine:", "            got = set()\n        if got & mine or public_ips(c) & mine:")]
for a, b in E:
    if not s.count(a) == 1:
        raise SystemExit("STOP: the file is not as expected - nothing changed")
    s = s.replace(a, b)
if not sha(s) == "83a6a78d64e8":
    raise SystemExit(f"STOP: the fix did not give the tested file ({sha(s)}) - nothing changed")
compile(s, p, "exec")
os.makedirs("backups", exist_ok=True)
shutil.copy2(p, time.strftime("backups/sai_connector_%Y%m%d_%H%M.py"))
open(p + ".new", "w").write(s)
os.replace(p + ".new", p)
print("INSTALLED sai_connector.py 2.0.1 (sha 83a6a78d64e8)")
PY
/usr/bin/python3 - <<'PY'
import socket, sai_connector as C
h = socket.gethostname().split(".")[0] + ".hstgr.cloud"
m, pub = C.my_ips(), C.public_ips(h)
try:
    loc = {a[4][0] for a in socket.getaddrinfo(h, 443)}
except OSError:
    loc = set()
lb = bool(loc) and all(x.startswith("127.") or x == "::1" for x in loc)
print("public DNS:", h, "->", "THIS server" if pub & m else ("another server" if pub else "no answer"))
print("the server's own lookup ->", "itself" if loc & m else ("loopback (fine)" if lb else "another address"))
PY
echo "--- setting up HTTPS and the service (1-3 min) ---"
f() { grep -v -i -E "smartconnect|headers|bearer|jwt|token|privatekey|internet address" | sed -E 's/[0-9]{1,3}([-.][0-9]{1,3}){3}/<address>/g' | cut -c1-230; }
nice -n 15 ionice -c 3 -t /usr/bin/python3 -u sai_connector.py install </dev/null 2>&1 | f
echo "END - ALL SET above? Then run: python3 sai_connector.py url (keep it private). Else send me the lines."
CNFIX
