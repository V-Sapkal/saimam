#!/bin/bash
# paste the connector kit into a fake server (build sandbox only): fake ip / ss / apt-get / systemctl / ufw / caddy,
# /etc -> /tmp/fakeetc, the web name -> localhost, "HTTPS" -> the local port.   rehearse_conn.sh [out|sent]
R=$(cd "$(dirname "$0")/../.." && pwd); P=${1:-out}; D=$R/deliver/conn; M=$R/tests/rehearse/mkfake_tools.sh
export PATH=/tmp/fakebin:$PATH SC_ETC=/tmp/fakeetc SC_PORT=47999 SC_TEST_BASE=http://127.0.0.1:47999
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
extra() { rm -rf /tmp/fakeetc /tmp/fakesys.log /tmp/fakebin/caddy; pkill -f "sai_connector.py serve"; fakes
  mkdir -p /root/sai/data/connector; echo localhost > /root/sai/data/connector/host; clock 11630; }
N=$(ls $D/${P}_CN_[0-9]*.sh | wc -l)
say "1. normal install (Monday 16:30 IST)"
$M >/dev/null; extra
for k in $(seq 1 $N); do paste_block $D/${P}_CN_$k.sh; done
paste_block $D/${P}_CN_RUN.sh | tee /tmp/conn_out1.txt
S=$(cat /root/sai/data/connector/secret); grep -q "$S" /tmp/conn_out1.txt && echo "LEAK: the secret was printed" || echo "the secret was not printed"
grep -q "handle /$S/" /tmp/fakeetc/caddy/Caddyfile && echo "Caddyfile: only the secret path is forwarded"
echo "fake system calls: $(tr '\n' ';' < /tmp/fakesys.log | cut -c1-300)"
say "2. the install block pasted again"
paste_block $D/${P}_CN_RUN.sh | tail -6
[ "$(cat /root/sai/data/connector/secret)" = "$S" ] && echo "the secret is the same (the address in Claude keeps working)"
say "3. block 3 never pasted"
$M >/dev/null; extra
for k in $(seq 1 $N); do [ $k = 3 ] || paste_block $D/${P}_CN_$k.sh >/dev/null; done
paste_block $D/${P}_CN_RUN.sh; ls /root/sai/sai_connector.py 2>&1 | cut -c1-80
say "4. Monday 10:30 IST (market hours)"
$M >/dev/null; extra; clock 11030
for k in $(seq 1 $N); do paste_block $D/${P}_CN_$k.sh >/dev/null; done
paste_block $D/${P}_CN_RUN.sh; ls /root/sai/sai_connector.py 2>&1 | cut -c1-80
say "5. Monday 10:30 IST with export NOW=1"
(cd /root && { echo "export NOW=1"; cat $D/${P}_CN_RUN.sh; } | bash -i 2>/dev/null | grep -a -v "^root@\|^exit$\|^> " | tail -4)
pkill -f "sai_connector.py serve"; rm -f /tmp/fakebin/date
