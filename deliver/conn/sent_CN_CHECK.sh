# CHECK - why HTTPS does not answer yet (read-only: it changes nothing)
cd /root/sai && /usr/bin/python3 - <<'PY' 2>&1 | grep -v -i -E "smartconnect|headers|bearer|jwt|token|privatekey|internet address" | cut -c1-300
import glob, json, re, subprocess, time
V4 = re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b")
V6 = re.compile(r"\b(?=[0-9a-fA-F:]*(?:[a-fA-F]|::))(?:[0-9a-fA-F]{0,4}:){2,7}[0-9a-fA-F]{0,4}\b")
LONG = re.compile(r"[A-Za-z0-9_-]{32,}")
def m(x):
    return LONG.sub("<code>", V6.sub("<address>", V4.sub("<address>", x)))
def run(*c):
    try:
        return subprocess.run(c, capture_output=True, text=True, timeout=60).stdout
    except Exception:
        return ""
print("1) Caddy log, last 40 min (IST):")
keep = []
for ln in run("journalctl", "-u", "caddy", "--since=-40min", "-o", "cat", "--no-pager").splitlines():
    try:
        d = json.loads(ln)
    except ValueError:
        if re.search(r"(?i)error|fail", ln):
            keep.append(ln)
        continue
    err = d.get("error") or (d.get("problem") or {}).get("detail") or ""
    s = f'{d.get("level", "")} {d.get("msg", "")} {d.get("challenge_type", "")} {err}'
    if re.search(r"(?i)obtain|challenge|certif|error|fail|rate", s):
        keep.append(time.strftime("%H.%M.%S ", time.gmtime(d.get("ts", 0) + 19800)) + s)
print("\n".join("   " + m(k)[:280] for k in keep[-14:]) or "   no certificate lines")
ls = sorted(set(re.findall(r':(80|443) .*?users:\(\("([^"]+)"', run("ss", "-ltnp"))))
print("2) listening on 80/443:", ls or "nothing")
print("3) certificate file:", "YES" if glob.glob("/var/lib/caddy/.local/share/caddy/certificates/*/*/*.crt") else "not yet")
u = run("ufw", "status").splitlines()
print("4) ufw:", u[0] if u else "not installed")
ip = run("iptables", "-S", "INPUT").splitlines()
print("   iptables INPUT:", ip[0] if ip else "-", "|", sum(1 for x in ip if "DROP" in x or "REJECT" in x), "drop rules")
PY
echo "5) status:"
/usr/bin/python3 sai_connector.py status 2>&1 | grep -v -i -E "smartconnect|headers|bearer|jwt|token|privatekey|internet address" | sed -E 's/[0-9]{1,3}([-.][0-9]{1,3}){3}/<address>/g' | cut -c1-230
