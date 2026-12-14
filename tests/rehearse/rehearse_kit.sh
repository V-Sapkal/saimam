#!/bin/bash
# paste a kit's blocks into a fake server in several situations (build sandbox only): rehearse_kit.sh <kit> <K> [out|sent]
R=$(cd "$(dirname "$0")/../.." && pwd); KIT=$1; K=$2; P=${3:-out}; D=$R/deliver/$KIT; M=$R/tests/rehearse/mkfake_tools.sh
export PATH=/tmp/fakebin:$PATH
paste_block() { (cd /root && bash -i < "$1" 2>/dev/null | grep -a -v "^root@\|^exit$\|^> "); }
say() { echo; echo "######## $*"; }
N=$(ls $D/${P}_${K}_[0-9]*.sh | wc -l)
extra() { cp $R/server/open_paper.py /root/sai/; mkdir -p /root/sai/ml_data /root/sai/data/openpaper; printf 'ts,o,h,l,c,v\n' > /root/sai/ml_data/AAA.csv; }
say "1. normal install (Monday early morning)"
$M >/dev/null; extra
for k in $(seq 1 $N); do paste_block $D/${P}_${K}_$k.sh; done
paste_block $D/${P}_${K}_RUN.sh
echo "cron lines: $(grep -c '' /tmp/fakecron.txt) (was 26)"
diff <(grep -v "lab_rec.py run\|catchup.py" /tmp/fakecron.txt) <({ cat $R/server/cron.txt; echo '0,20,30 3 * * 1-5 cd /root/sai && /usr/bin/python3 live_trader.py morning >> logs/live_morning.log 2>&1'; }) >/dev/null && echo "the 26 old cron lines are unchanged"
grep "lab_rec.py run\|catchup.py" /tmp/fakecron.txt
say "2. the install block pasted again"
paste_block $D/${P}_${K}_RUN.sh | head -6
say "3. block 2 never pasted"
$M >/dev/null; extra
for k in $(seq 1 $N); do [ $k = 2 ] || paste_block $D/${P}_${K}_$k.sh >/dev/null; done
paste_block $D/${P}_${K}_RUN.sh; ls /root/sai/*.py | tr '\n' ' '; echo
say "4. block 1 cut short"
$M >/dev/null; extra
for k in $(seq 2 $N); do paste_block $D/${P}_${K}_$k.sh >/dev/null; done
head -20 $D/${P}_${K}_1.sh > /tmp/cut1.sh; echo "${K}EOF" >> /tmp/cut1.sh; paste_block /tmp/cut1.sh
paste_block $D/${P}_${K}_RUN.sh; ls /root/sai/*.py | tr '\n' ' '; echo
say "5. Monday 10:30 IST (market hours)"
$M >/dev/null; extra
for k in $(seq 1 $N); do paste_block $D/${P}_${K}_$k.sh >/dev/null; done
printf '#!/bin/bash\nif [ "$1" = "+%%u%%H%%M" ]; then echo 11030; else /bin/date "$@"; fi\n' > /tmp/fakebin/date; chmod +x /tmp/fakebin/date
paste_block $D/${P}_${K}_RUN.sh; ls /root/sai/*.py | tr '\n' ' '; echo
rm -f /tmp/fakebin/date
