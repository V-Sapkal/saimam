#!/bin/bash
# rehearse TICKS 1.2 on a fake server that has tick_rec 1.0 (1.1 was never sent): market hours -> NOT NOW; evening ->
# installs + makes the wider list; again -> already; no Kite login -> installs, old list stays; Saturday; GitHub down
R=$(cd "$(dirname "$0")/../.." && pwd); P=${1:-out}; T=$R/deliver/ticks; X=/tmp/rt12
rm -rf $X && mkdir -p $X/sai/data/lab $X/bin
git -C $R show ce5c19e:tools/tick_rec.py > $X/sai/tick_rec.py
printf 'Symbol,Series\nSBIN,EQ\n' > $X/sai/data/lab/nifty200.csv
python3 - "$R/tests/tick_test.py" "$X/sai/kite_auth.py" <<'PY'
import sys, textwrap
s = open(sys.argv[1]).read()
a = s.index("FAKE_AUTH = textwrap.dedent('''") + len("FAKE_AUTH = textwrap.dedent('''")
b = s.index("''')", a)
code = textwrap.dedent(s[a:b]).replace('"\\\\n"', '"\\n"')
code = code.replace("def get_kite():", "def get_kite():\n    import os\n    if os.environ.get('NOKITE'):\n        return None")
open(sys.argv[2], "w").write(code)
PY
printf 'SBIN\nRELIANCE\nW01\nW02\nCHEAP\nTHIN\nNIFTYBEES\nABC-BE\n' > $X/sai/fake_eq.txt
mkdir -p $X/sai/data/openwatch $X/sai/data/openpaper $X/sai/data/money
for d in 04 05 06; do echo x | gzip > $X/sai/data/openwatch/ow_2026-11-$d.jsonl.gz; done; echo x > $X/sai/data/openwatch/ow_2026-11-07.jsonl.gz.part
for d in 01 02; do echo x | gzip > $X/sai/data/openpaper/morning_2026-12-${d}_early.csv.gz; echo x | gzip > $X/sai/data/openpaper/morning_2026-12-${d}_main.csv.gz; echo '{}' > $X/sai/data/money/picks_2026-12-$d.json; done; mkdir -p $X/sai/data/money/replay; for d in 04 05 06 07; do echo '{}' > $X/sai/data/money/replay/picks_2026-11-$d.json; done
export SAI=$X/sai FAKE_LOG=$X/fake.log
run() { sed "s#cd /root/sai#cd $X/sai#" $T/${P}_TICKS12.sh > $X/b.sh; (export PATH=$X/bin:$PATH; bash -i < $X/b.sh 2>/dev/null | grep -a -v "^root@\|^exit$\|^> \|^\$ "); }
clock() { printf '#!/bin/bash\nif [ "$2" = "+%%u%%H%%M" ] || [ "$1" = "+%%u%%H%%M" ]; then echo %s; else /bin/date "$@"; fi\n' "$1" > $X/bin/date; chmod +x $X/bin/date; }
echo "## A. Tue 11:40 (market hours)"; clock 21140; run
echo "## B. Tue 15:40"; clock 21540; TR_NOW="2026-12-15 15:40:00" run
echo "sha now: $(sha256sum $X/sai/tick_rec.py | cut -c1-12); backups: $(ls $X/sai/backups | wc -l); Kite calls: $(tr '\n' ' ' < $X/fake.log)"
echo "## C. again"; : > $X/fake.log; TR_NOW="2026-12-15 15:50:00" run
echo "## D. no Kite login (another evening)"; rm -f $X/sai/data/lab/ticks/universe.json; TR_TEST=1 NOKITE=1 TR_NOW="2026-12-16 16:00:00" run
echo "## E. Sat 11:00"; clock 61100; TR_NOW="2026-12-19 11:00:00" run | head -3
echo "## F. GitHub cannot be reached"; clock 21540; printf '#!/bin/bash\nexit 22\n' > $X/bin/curl; chmod +x $X/bin/curl; run | head -2; rm -f $X/bin/curl
echo "## G. NOW=1 in market hours: installs, the list waits for the evening"; clock 21140; git -C $R show ce5c19e:tools/tick_rec.py > $X/sai/tick_rec.py; NOW=1 TR_NOW="2026-12-15 11:40:00" run
