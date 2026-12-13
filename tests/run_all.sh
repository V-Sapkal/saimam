#!/bin/bash
# all v6.0 scenarios, each in its own process; prints PASS / FAIL lines
cd "$(dirname "$0")/.."
for s in p1 p2 p3 p4 p5 p6 p6b p7 p7b p8 p8b p9 r1 r2 r3 r4 r5 r7 r8 r9 r10 r11 r12 r13 r14 l1 l2 c1; do
  timeout 600 ${PY:-python3} tests/scen.py $s || echo "FAIL $s (crashed or timed out)"
done
