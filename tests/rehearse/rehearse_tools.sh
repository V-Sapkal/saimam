#!/bin/bash
# paste the tools blocks into a fake server, as a person would, in several situations (build sandbox only)
R=$(cd "$(dirname "$0")/../.." && pwd); D=$R/deliver/tools; M=$R/tests/rehearse/mkfake_tools.sh
P=${P:-out}
export PATH=/tmp/fakebin:$PATH
paste_block() { (cd /root && bash -i < "$1" 2>/dev/null | grep -a -v "^root@\|^exit$\|^> "); }
say() { echo; echo "######## $*"; }
N=$(ls $D/${P}_TL_[0-9]*.sh | wc -l)

say "1. normal install (Monday early morning)"
$M >/dev/null
for k in $(seq 1 $N); do paste_block $D/${P}_TL_$k.sh; done
paste_block $D/${P}_TL_RUN.sh
echo "files: $(cd /root/sai && sha256sum week_backup.py angel_pre.py dual_test.py | cut -c1-12 | tr '\n' ' ')"
echo "cron lines: $(grep -c '' /tmp/fakecron.txt) (was 26)"
diff <(grep -v "angel_pre.py record\|week_backup.py" /tmp/fakecron.txt) <({ cat $R/server/cron.txt; echo '0,20,30 3 * * 1-5 cd /root/sai && /usr/bin/python3 live_trader.py morning >> logs/live_morning.log 2>&1'; }) >/dev/null && echo "the 26 old cron lines are unchanged"
grep "angel_pre.py record\|week_backup.py" /tmp/fakecron.txt

say "2. the install block pasted again"
paste_block $D/${P}_TL_RUN.sh | head -8

say "3. block 3 never pasted"
$M >/dev/null
for k in $(seq 1 $N); do [ $k = 3 ] || paste_block $D/${P}_TL_$k.sh >/dev/null; done
paste_block $D/${P}_TL_RUN.sh; ls /root/sai/*.py | tr '\n' ' '; echo; echo "cron lines: $(grep -c '' /tmp/fakecron.txt)"

say "4. block 2 cut short (a paste that lost its last lines)"
$M >/dev/null
for k in $(seq 1 $N); do [ $k = 2 ] || paste_block $D/${P}_TL_$k.sh >/dev/null; done
head -30 $D/${P}_TL_2.sh > /tmp/cut2.sh; echo "TLEOF" >> /tmp/cut2.sh; paste_block /tmp/cut2.sh
paste_block $D/${P}_TL_RUN.sh; ls /root/sai/*.py | tr '\n' ' '; echo

say "5. Monday 10:30 IST (market hours)"
$M >/dev/null
for k in $(seq 1 $N); do paste_block $D/${P}_TL_$k.sh >/dev/null; done
printf '#!/bin/bash\nif [ "$1" = "+%%u%%H%%M" ]; then echo 11030; else /bin/date "$@"; fi\n' > /tmp/fakebin/date; chmod +x /tmp/fakebin/date
paste_block $D/${P}_TL_RUN.sh; ls /root/sai/*.py | tr '\n' ' '; echo
rm -f /tmp/fakebin/date

say "6. an older week_backup.py already there + no crontab at all"
$M >/dev/null
echo "# old" > /root/sai/week_backup.py; rm -f /tmp/fakecron.txt
for k in $(seq 1 $N); do paste_block $D/${P}_TL_$k.sh >/dev/null; done
paste_block $D/${P}_TL_RUN.sh | head -9
ls /root/sai/backups/; echo "cron now:"; cat /tmp/fakecron.txt
