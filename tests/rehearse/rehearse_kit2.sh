#!/bin/bash
# paste a kit's blocks into a fake server (build sandbox only), whatever the real clock says:
#   rehearse_kit2.sh <kit> <K> [out|sent] ; KEYS=<grep regex of the kit's cron keys> ; ML_SRC=<dir with fake candle files>
R=$(cd "$(dirname "$0")/../.." && pwd); KIT=$1; K=$2; P=${3:-out}; D=$R/deliver/$KIT; M=$R/tests/rehearse/mkfake_tools.sh
export PATH=/tmp/fakebin:$PATH
paste_block() { (cd /root && bash -i < "$1" 2>/dev/null | grep -a -v "^root@\|^exit$\|^> "); }
say() { echo; echo "######## $*"; }
clock() { printf '#!/bin/bash\nif [ "$1" = "+%%u%%H%%M" ]; then echo %s; else /bin/date "$@"; fi\n' "$1" > /tmp/fakebin/date; chmod +x /tmp/fakebin/date; }
N=$(ls $D/${P}_${K}_[0-9]*.sh | wc -l)
extra() {
  cp $R/server/open_paper.py /root/sai/; mkdir -p /root/sai/ml_data /root/sai/data/openpaper
  if [ -n "$ML_SRC" ]; then cp $ML_SRC/NIFTYBEES.csv /root/sai/ml_data/; cp $ML_SRC/S0001.csv /root/sai/ml_data/RELIANCE.csv
  else printf 'ts,o,h,l,c,v\n' > /root/sai/ml_data/AAA.csv; fi
  clock 11630
}
say "1. normal install (Monday 16:30 IST)"
$M >/dev/null; extra
for k in $(seq 1 $N); do paste_block $D/${P}_${K}_$k.sh; done
paste_block $D/${P}_${K}_RUN.sh
echo "cron lines: $(grep -c '' /tmp/fakecron.txt) (was 26)"
diff <(grep -v "$KEYS" /tmp/fakecron.txt) <({ cat $R/server/cron.txt; echo '0,20,30 3 * * 1-5 cd /root/sai && /usr/bin/python3 live_trader.py morning >> logs/live_morning.log 2>&1'; }) >/dev/null && echo "the 26 old cron lines are unchanged"
grep "$KEYS" /tmp/fakecron.txt
say "2. the install block pasted again"
paste_block $D/${P}_${K}_RUN.sh | grep -v "^ml_data\|^RELIANCE\|^Price\|^RSI\|^ATR\|^Nifty\|^SCORE\|^Paper\|^What"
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
$M >/dev/null; extra; clock 11030
for k in $(seq 1 $N); do paste_block $D/${P}_${K}_$k.sh >/dev/null; done
paste_block $D/${P}_${K}_RUN.sh; ls /root/sai/*.py | tr '\n' ' '; echo
say "6. Monday 10:30 IST with export NOW=1 (the user said do it now)"
(cd /root && { echo "export NOW=1"; cat $D/${P}_${K}_RUN.sh; } | bash -i 2>/dev/null | grep -a -v "^root@\|^exit$\|^> " | head -4)
rm -f /tmp/fakebin/date
