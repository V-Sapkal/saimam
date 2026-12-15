#!/bin/bash
# after the TICKS 1.2 paste: pull the lab copies + today's full tick day into the mirror, then run the studies.
#   bash research/evening.sh YYYY-MM-DD     (the data link is read from /home/claude/.dl_link, never printed)
set -u
DS=${1:-$(TZ=Asia/Kolkata date +%F)}
R=/home/claude/saimam; M=/home/claude/mirror; O=/home/claude/results
cd $R/research || exit 1
python3 $R/tools/pull_data.py "$(cat /home/claude/.dl_link)" --dest $M --only lab --workers 6 2>&1 | tail -3
echo "copies: $(ls $M/data/lab/copies/openwatch 2>/dev/null | wc -l) pre-open days, $(ls $M/data/lab/copies/money/replay 2>/dev/null | wc -l) replayed lists"
ls $M/data/lab/ticks/$DS/
nice -n 5 python3 e_ow.py $M/data/lab/copies/openwatch $M $M/data/lab/copies/money/replay > $O/e_ow.txt 2>&1; tail -40 $O/e_ow.txt
nice -n 5 python3 e_auction.py $M/data/lab/ticks/$DS --out $O/auction_$DS.csv > $O/e_auction_$DS.txt 2>&1; tail -22 $O/e_auction_$DS.txt
nice -n 5 python3 e_money_recent.py $M $M/data/lab/copies/money/replay $M/data/lab/copies/money > $O/e_money_recent.txt 2>&1; tail -9 $O/e_money_recent.txt
