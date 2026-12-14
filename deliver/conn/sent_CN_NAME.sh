cd /root/sai && python3 - <<'PY'
import os, re, socket, subprocess
t = subprocess.run(["ip", "-o", "addr", "show", "scope", "global"], capture_output=True, text=True).stdout
mine = {w.split("/")[0] for w in t.split() if "/" in w and (w.count(".") == 3 or ":" in w)}
def fwd(n):
    try:
        return {a[4][0] for a in socket.getaddrinfo(n, 443)}
    except Exception:
        return set()
def show(n):
    return "(a name with the address in it)" if re.search(r"\d{1,3}[-.]\d{1,3}[-.]\d{1,3}[-.]\d{1,3}", n) else n
print("this server:", len(mine), "public address(es)")
h = socket.gethostname().split(".")[0] + ".hstgr.cloud"
g = fwd(h)
print("Hostinger name", h, ":", "points here" if g & mine else ("points to another server" if g else "does not exist"))
found = [h] if g & mine else []
for ip in sorted(mine):
    try:
        n = socket.gethostbyaddr(ip)[0]
    except Exception:
        print("reverse name: none for one address")
        continue
    ok = bool(fwd(n) & mine)
    print("reverse name", show(n), ":", "points here" if ok else "does not point here")
    if ok:
        found.append(n)
if found:
    os.makedirs("data/connector", exist_ok=True)
    open("data/connector/host", "w").write(found[0])
    print("WEB NAME FOUND:", show(found[0]), "- installing now")
else:
    print("NO WEB NAME - we use DuckDNS (free): send me these lines")
PY
[ -s data/connector/host ] && /usr/bin/python3 -u sai_connector.py install 2>&1 | grep -v -i -E "token|bearer|jwt|privatekey|smartconnect|headers|internet address" | sed -E 's/[0-9]{1,3}([-.][0-9]{1,3}){3}/<address>/g' | cut -c1-230
