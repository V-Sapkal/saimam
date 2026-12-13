#!/bin/bash
# (the install rehearsal as run in the build sandbox: W = the build folder with the v5.9 file, the blocks in deliver/)
# paste the blocks into a fake server, as a person would, in several situations
D=/home/claude/work/v60b/deliver; R=/home/claude/work/v60b/rehearse
export PATH=/tmp/fakebin:$PATH
paste_block() { (cd /root && bash -i < "$1" 2>/dev/null | grep -a -v "^root@\|^exit$\|^> "); }
say() { echo; echo "######## $*"; }

say "1. normal install on Sunday evening"
$R/mkfake.sh >/dev/null
for k in 1 2 3 4 5 6 7; do paste_block $D/out_V60_$k.sh; done
paste_block $D/out_V60_RUN.sh | grep -v "^  schedule\|^  \(settings\|instrument\|Kite\|paper\|order\|pre-open\|STEADY\|cheap\|money AI\|9:15\|kill\|9:20\|pots\|MONEY\)\|^    \|^[0-9:]* (Angel"
echo "sha now: $(sha256sum /root/sai/live_trader.py | cut -c1-12) | cron lines: $(grep -c '' /tmp/fakecron.txt) (was 25) | morning line: $(grep -c 'live_trader.py morning' /tmp/fakecron.txt)"
diff <(grep -v "live_trader.py morning" /tmp/fakecron.txt) /home/claude/inbox/zip1/extracted/cron.txt >/dev/null && echo "the 25 old cron lines are unchanged"
python3 -c "import json; c=json.load(open('/root/sai/data/live/live.json')); print('live.json:', {k: c[k] for k in ('money','money_pots_split','money_pots_lev','money_daystop_pct','money_dual','money_watch','money_special','money_review','money_pots_warn_loss_pct','money_min_leg')})"

say "2. the install block pasted again"
paste_block $D/out_V60_RUN.sh

say "3. block 4 never pasted"
$R/mkfake.sh >/dev/null
for k in 1 2 3 5 6 7; do paste_block $D/out_V60_$k.sh >/dev/null; done
paste_block $D/out_V60_RUN.sh; echo "sha: $(sha256sum /root/sai/live_trader.py | cut -c1-12)"

say "4. block 3 cut short (a paste that lost its last lines)"
$R/mkfake.sh >/dev/null
for k in 1 2 4 5 6 7; do paste_block $D/out_V60_$k.sh >/dev/null; done
head -30 $D/out_V60_3.sh > /tmp/cut3.sh; echo "V60EOF" >> /tmp/cut3.sh; paste_block /tmp/cut3.sh >/dev/null
paste_block $D/out_V60_RUN.sh; echo "sha: $(sha256sum /root/sai/live_trader.py | cut -c1-12)"

say "5. a different live_trader.py on the server"
$R/mkfake.sh >/dev/null
echo "# changed" >> /root/sai/live_trader.py
for k in 1 2 3 4 5 6 7; do paste_block $D/out_V60_$k.sh >/dev/null; done
paste_block $D/out_V60_RUN.sh

say "6. Monday 10:30 IST (market hours)"
$R/mkfake.sh >/dev/null
for k in 1 2 3 4 5 6 7; do paste_block $D/out_V60_$k.sh >/dev/null; done
printf '#!/bin/bash\nif [ "$1" = "+%%u%%H%%M" ]; then echo 11030; else /bin/date "$@"; fi\n' > /tmp/fakebin/date; chmod +x /tmp/fakebin/date
paste_block $D/out_V60_RUN.sh; echo "sha: $(sha256sum /root/sai/live_trader.py | cut -c1-12)"
rm -f /tmp/fakebin/date

say "7. the live bot running"
mkdir -p /tmp/lt_run && printf 'import time\ntime.sleep(20)\n' > /tmp/lt_run/live_trader.py
(cd /tmp/lt_run && python3 live_trader.py live &) ; sleep 1
paste_block $D/out_V60_RUN.sh; echo "sha: $(sha256sum /root/sai/live_trader.py | cut -c1-12)"
pkill -f "/tmp/lt_run" 2>/dev/null; sleep 1
