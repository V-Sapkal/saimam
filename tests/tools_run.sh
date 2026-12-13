#!/bin/bash
# the tools' tests, each in its own process; prints PASS / FAIL lines
cd "$(dirname "$0")/.."
for s in wb1 wb2 ap1 ap2 ap3 ap4 ap5 ap6 d1 d2 d3 d4 d5 d6 d7 d8 d9; do
  timeout 900 ${PY:-python3} tests/tools_test.py $s 2>&1 | tail -30 | grep -E "^(PASS|FAIL)|Error|error" | head -5 || echo "FAIL $s (crashed or timed out)"
done
timeout 300 ${PY:-python3} tests/catchup_test.py 2>&1 | grep -E "^(PASS|FAIL)" || echo "FAIL catchup (crashed)"
