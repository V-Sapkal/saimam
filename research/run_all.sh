#!/bin/bash
# run_all.sh LINK - Claude's cloud lab: copy the data, build the panel, run every experiment; results in ~/results
set -u
L=$1; M=/home/claude/mirror; R=/home/claude/results; H=$(cd "$(dirname "$0")" && pwd)
mkdir -p $R
python3 $H/../tools/pull_data.py "$L" --dest $M > $R/pull.txt 2>&1 || { echo "pull failed - see $R/pull.txt"; tail -3 $R/pull.txt; exit 1; }
tail -2 $R/pull.txt
python3 $H/spreads.py $M > $R/spreads.txt 2>&1; cat $R/spreads.txt
cd $H && python3 -c "import panel as PN; PN.build('$M')" > $R/panel.txt 2>&1; tail -1 $R/panel.txt
(cd $H/.. && SAI=$M LS_NOW="2026-12-19 10:00" LS_OFFLINE=1 nice -n 10 python3 tools/lab_sim.py history > $R/labsim_history.txt 2>&1) &
python3 $H/e_index.py $M > $R/e_index.txt 2>&1
python3 $H/e_cost.py $M $M/spreads.csv > $R/e_cost.txt 2>&1
wait
echo "done: $(ls $R)"
