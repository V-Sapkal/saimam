#!/bin/bash
# rehearse TICKS 1.1 on a fake server that has tick_rec 1.0: market hours -> NOT NOW; evening -> installs; again -> already
R=$(cd "$(dirname "$0")/../.." && pwd); P=${1:-out}; T=$R/deliver/ticks
rm -rf /tmp/rt11 && mkdir -p /tmp/rt11/sai/data/lab /tmp/rt11/bin
git -C $R show ce5c19e:tools/tick_rec.py > /tmp/rt11/sai/tick_rec.py
printf 'Symbol,Series\nSBIN,EQ\n' > /tmp/rt11/sai/data/lab/nifty200.csv
run() { sed "s#cd /root/sai#cd /tmp/rt11/sai#" $T/${P}_TICKS11.sh > /tmp/rt11/b.sh; (export PATH=/tmp/rt11/bin:$PATH; bash -i < /tmp/rt11/b.sh 2>/dev/null | grep -a -v "^root@\|^exit$\|^> \|^\$ "); }
clock() { printf '#!/bin/bash\nif [ "$2" = "+%%u%%H%%M" ] || [ "$1" = "+%%u%%H%%M" ]; then echo %s; else /bin/date "$@"; fi\n' "$1" > /tmp/rt11/bin/date; chmod +x /tmp/rt11/bin/date; }
echo "## A. Tue 11:40 (market hours)"; clock 21140; run
echo "## B. Tue 15:40"; clock 21540; run
echo "sha now: $(sha256sum /tmp/rt11/sai/tick_rec.py | cut -c1-12); backups: $(ls /tmp/rt11/sai/backups | wc -l)"
echo "## C. again"; run | head -2
echo "## D. Sat 11:00"; clock 61100; run | head -1
