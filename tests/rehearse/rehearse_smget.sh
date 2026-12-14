#!/bin/bash
# rehearse the one-paste simulator install (download from GitHub at the pinned commit) on a fake server
R=$(cd "$(dirname "$0")/../.." && pwd); P=${1:-out}; D=$R/deliver/sim; M=$R/tests/rehearse/mkfake_tools.sh
export PATH=/tmp/fakebin:$PATH
paste_block() { (cd /root && bash -i < "$1" 2>/dev/null | grep -a -v "^root@\|^exit$\|^> "); }
say() { echo; echo "######## $*"; }
say "A. fresh server"
$M >/dev/null; N0=$(crontab -l | grep -c "")
paste_block $D/${P}_SM_GET.sh
echo "sha: $(sha256sum /root/sai/lab_sim.py | cut -c1-12); cron lines $N0 -> $(crontab -l | grep -c ""); lab_sim lines: $(crontab -l | grep -c lab_sim.py)"
say "B. pasted again"
paste_block $D/${P}_SM_GET.sh | head -3
echo "cron lines now $(crontab -l | grep -c ""); lab_sim lines: $(crontab -l | grep -c lab_sim.py)"
say "C. a bad download"
$M >/dev/null
printf '#!/bin/bash\nwhile [ $# -gt 0 ]; do [ "$1" = -o ] && { echo "print(1)" > "$2"; }; shift; done\n' > /tmp/fakebin/curl; chmod +x /tmp/fakebin/curl
(cd /root && bash $D/${P}_SM_GET.sh 2>&1 | head -3); ls /root/sai/lab_sim.py 2>&1 | cut -c1-60; echo "lab_sim cron lines: $(crontab -l | grep -c lab_sim.py)"
rm -f /tmp/fakebin/curl
