#!/usr/bin/env python3
"""gop-pollcad.py GOPDIR : UniXNU/GopFramebuffer e711666625 "perf(display): tighten direct-scanout fence and latch poll cadence",
verbatim: while a direct-scanout flip waits, the GPU fence is polled every 100 us (was 200) and CTL_FLUSH latch every 200 us
(was 500, both places). A latch seen sooner retires the swap and flips the next frame sooner. Runs after fix-direct-scanout.py
(our Gop is 0003 + df4a905, the same lines e711666 changes). Asserts the exact counts so a different tree fails loudly.
(Claude 12-04, bb136)"""
import sys
from pathlib import Path

p = Path(sys.argv[1]) / 'NativeLegacyDisplay.cpp'
s = p.read_text()
rep = [('fenceTimer->setTimeoutUS(200);', 'fenceTimer->setTimeoutUS(100);', 1),
       ('latchTimer->setTimeoutUS(500);', 'latchTimer->setTimeoutUS(200);', 2)]
for old, new, n in rep:
    assert s.count(old) == n, (old, s.count(old), 'expected', n)
    s = s.replace(old, new)
p.write_text(s)
print(f'{p}: e711666 poll cadence: fence 100 us x1, latch 200 us x2')
