#!/bin/bash
# rehearse TICKS on a fake VPS in tonight's state (2.0 kit + FIX + FIX 2 + 2.1). The block downloads the real files from
# GitHub.   rehearse_ticks.sh [out|sent]
R=$(cd "$(dirname "$0")/../.." && pwd); P=${1:-out}; D=$R/deliver/conn; T=$R/deliver/ticks
source <(sed -n '/^getent group/,/^}$/p;/^vps_now()/,/^}$/p' $R/tests/rehearse/rehearse_fix2.sh)
export PATH=/tmp/fakebin:$PATH SC_ETC=/tmp/fakeetc SC_PORT=47999 SC_TEST_BASE=http://127.0.0.1:47999 PYTHONPATH=$R/tests/rehearse/fakepy
M=$R/tests/rehearse/mkfake_tools.sh
paste_block() { (cd /root && bash -i < "$1" 2>/dev/null | grep -a -v "^root@\|^exit$\|^> "); }
clock() { printf '#!/bin/bash\nif [ "$1" = "+%%u%%H%%M" ]; then echo %s; else /bin/date "$@"; fi\n' "$1" > /tmp/fakebin/date; chmod +x /tmp/fakebin/date; }
say() { echo; echo "######## $*"; }
say "A. tonight's VPS (connector 2.1), TICKS pasted"
vps_now >/dev/null
paste_block $D/sent_CN_FIX2.sh >/dev/null
paste_block $D/sent_CN_V21.sh | grep -a -E "INSTALLED|ALL SET -" | cut -c1-60
N0=$(crontab -l | grep -c "")
paste_block $T/${P}_TICKS.sh | tee /tmp/ticks_out.txt
echo "cron: $N0 -> $(crontab -l | grep -c "") lines; the new one:"; crontab -l | grep tick_rec | cut -c1-200
echo "files: $(cd /root/sai && sha256sum tick_rec.py sai_connector.py | cut -c1-12 | tr '\n' ' ')"
S=$(cat /root/sai/data/connector/secret); grep -q "$S" /tmp/ticks_out.txt && echo "LEAK: the secret was printed" || echo "the secret was not printed"
TL=$(curl -s -X POST -H 'Content-Type: application/json' -d '{"jsonrpc":"2.0","id":1,"method":"tools/list"}' http://127.0.0.1:47999/$S/mcp | grep -o '"name": *"ticks"' | head -1)
echo "the restarted connector lists: $TL"
say "B. pasted again"
paste_block $T/${P}_TICKS.sh | grep -a -E "already|INSTALLED|schedule|ALL SET -|STOP" | cut -c1-90
echo "cron lines with tick_rec: $(crontab -l | grep -c tick_rec)"
say "C. GitHub cannot be reached"
printf '#!/bin/bash\nexit 22\n' > /tmp/fakebin/curl; chmod +x /tmp/fakebin/curl
paste_block $T/${P}_TICKS.sh | head -3
rm -f /tmp/fakebin/curl
pkill -f "sai_connector.py serve"; rm -f /tmp/fakebin/date /tmp/fakedoh.txt
