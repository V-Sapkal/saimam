#!/bin/bash
# rehearse the connector 2.0.1 FIX block on a fake server that is in today's VPS state (2.0 installed, no web name):
# /etc/hosts maps the Hostinger name to 127.0.1.1 (fake), public DNS from /tmp/fakedoh.txt.  rehearse_fix.sh [out|sent]
R=$(cd "$(dirname "$0")/../.." && pwd); P=${1:-out}; D=$R/deliver/conn; M=$R/tests/rehearse/mkfake_tools.sh
export PATH=/tmp/fakebin:$PATH SC_ETC=/tmp/fakeetc SC_PORT=47999 SC_TEST_BASE=http://127.0.0.1:47999 PYTHONPATH=$R/tests/rehearse/fakepy
paste_block() { (cd /root && bash -i < "$1" 2>/dev/null | grep -a -v "^root@\|^exit$\|^> "); }
say() { echo; echo "######## $*"; }
clock() { printf '#!/bin/bash\nif [ "$1" = "+%%u%%H%%M" ]; then echo %s; else /bin/date "$@"; fi\n' "$1" > /tmp/fakebin/date; chmod +x /tmp/fakebin/date; }
fakes() {
  w() { printf '#!/bin/bash\n%s\n' "$2" > /tmp/fakebin/$1; chmod +x /tmp/fakebin/$1; }
  w ip 'echo "2: eth0    inet 127.0.0.1/8 scope global eth0"'
  w ss 'true'
  w apt-get 'echo "apt $*" >> /tmp/fakesys.log; printf "#!/bin/bash\necho caddy \$* >> /tmp/fakesys.log\n" > /tmp/fakebin/caddy; chmod +x /tmp/fakebin/caddy'
  w ufw 'echo "ufw $*" >> /tmp/fakesys.log; true'
  w systemctl 'echo "systemctl $*" >> /tmp/fakesys.log
if [[ "$*" == *sai-connector* ]] && [[ "$*" == *restart* || "$*" == *--now* ]]; then
  pkill -f "sai_connector.py serve"; sleep 0.3; cd /root/sai
  SAI=/root/sai SC_PORT=47999 /usr/bin/python3 /root/sai/sai_connector.py serve </dev/null >/dev/null 2>&1 &
  sleep 0.8
fi
true'
}
vps_now() {   # today's VPS: the 2.0 kit installed with NOW=1 at 09:44 -> NEED A WEB NAME
  rm -rf /tmp/fakeetc /tmp/fakesys.log /tmp/fakebin/caddy /tmp/fakedoh.txt; pkill -f "sai_connector.py serve"
  $M >/dev/null; fakes; clock 10944
  for k in 1 2 3 4 5; do paste_block $D/sent_CN_$k.sh >/dev/null; done
  paste_block $D/sent_CN_NOW.sh | grep -a -E "INSTALLED|NEED A WEB NAME" | cut -c1-60
}
say "A. public DNS points here (the likely case)"
vps_now; echo 127.0.0.1 > /tmp/fakedoh.txt
paste_block $D/${P}_CN_FIX.sh | tee /tmp/fix_out1.txt
S=$(cat /root/sai/data/connector/secret); grep -q "$S" /tmp/fix_out1.txt && echo "LEAK: the secret was printed" || echo "the secret was not printed"
echo "sha now: $(sha256sum /root/sai/sai_connector.py | cut -c1-12); backups: $(ls /root/sai/backups | grep -c sai_connector_)"
grep -o "^[a-z0-9.-]*hstgr.cloud {" /tmp/fakeetc/caddy/Caddyfile; grep -c "handle /$S/" /tmp/fakeetc/caddy/Caddyfile
echo "fake system calls: $(tr '\n' ';' < /tmp/fakesys.log | cut -c1-200)"
say "A2. the same block pasted again"
paste_block $D/${P}_CN_FIX.sh | tail -5
[ "$(cat /root/sai/data/connector/secret)" = "$S" ] && echo "the secret is the same"
say "B. public DNS points to another server"
vps_now; echo 203.0.113.9 > /tmp/fakedoh.txt
paste_block $D/${P}_CN_FIX.sh | tail -6
say "C. public DNS cannot be reached"
vps_now
paste_block $D/${P}_CN_FIX.sh | tail -6
say "D. sai_connector.py is some other version"
vps_now; echo "# changed" >> /root/sai/sai_connector.py; echo 127.0.0.1 > /tmp/fakedoh.txt
paste_block $D/${P}_CN_FIX.sh; ls /tmp/fakeetc/caddy/Caddyfile 2>&1 | cut -c1-70
pkill -f "sai_connector.py serve"; rm -f /tmp/fakebin/date /tmp/fakedoh.txt
