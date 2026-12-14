#!/bin/bash
# rehearse CONNECTOR 2.1 on a fake VPS in today's state (2.0 kit + FIX + FIX 2 = 2.0.2, Caddyfile root:caddy 640).
# The block downloads the real file from GitHub.   rehearse_v21.sh [out|sent]
R=$(cd "$(dirname "$0")/../.." && pwd); P=${1:-out}; D=$R/deliver/conn
source <(sed -n '/^getent group/,/^}$/p;/^vps_now()/,/^}$/p' $R/tests/rehearse/rehearse_fix2.sh)
export PATH=/tmp/fakebin:$PATH SC_ETC=/tmp/fakeetc SC_PORT=47999 SC_TEST_BASE=http://127.0.0.1:47999 PYTHONPATH=$R/tests/rehearse/fakepy
M=$R/tests/rehearse/mkfake_tools.sh
paste_block() { (cd /root && bash -i < "$1" 2>/dev/null | grep -a -v "^root@\|^exit$\|^> "); }
clock() { printf '#!/bin/bash\nif [ "$1" = "+%%u%%H%%M" ]; then echo %s; else /bin/date "$@"; fi\n' "$1" > /tmp/fakebin/date; chmod +x /tmp/fakebin/date; }
say() { echo; echo "######## $*"; }
say "A. today's VPS (2.0.2), CONNECTOR 2.1 pasted"
vps_now >/dev/null
paste_block $D/sent_CN_FIX2.sh | grep -a -E "INSTALLED|ALL SET -" | cut -c1-60
mkdir -p /root/sai/ml_data /root/sai/data/lab; printf 'ts,o,h,l,c,v\n1,2,3,1,2,100\n' > /root/sai/ml_data/SBIN.csv; echo PRE > /root/sai/data/lab/pre_2026-12-14.txt
paste_block $D/${P}_CN_V21.sh | tee /tmp/v21_out.txt
S=$(cat /root/sai/data/connector/secret); grep -q "$S" /tmp/v21_out.txt && echo "LEAK: the secret was printed" || echo "the secret was not printed"
echo "sha now: $(sha256sum /root/sai/sai_connector.py | cut -c1-12); fake Caddyfile: $(grep -c 'handle /dl/' /tmp/fakeetc/caddy/Caddyfile) download route, $(stat -c '%U:%G %a' /tmp/fakeetc/caddy/Caddyfile)"
L=$(curl -s -X POST -H 'Content-Type: application/json' -d '{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{"name":"data_link","arguments":{}}}' http://127.0.0.1:47999/$S/mcp | grep -o 'http://127.0.0.1:47999/dl/[A-Za-z0-9_-]*/' | head -1)
echo "data link works on the installed service: index $(curl -s ${L}index.txt | wc -l) files, SBIN $(curl -s ${L}f/ml_data/SBIN.csv | wc -c) bytes, secret file $(curl -s -o /dev/null -w '%{http_code}' ${L}f/data/connector/secret)"
say "B. pasted again"
paste_block $D/${P}_CN_V21.sh | grep -a -E "already|INSTALLED|ALL SET -|STOP" | cut -c1-80
pkill -f "sai_connector.py serve"; rm -f /tmp/fakebin/date /tmp/fakedoh.txt
