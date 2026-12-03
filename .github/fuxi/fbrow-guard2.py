#!/usr/bin/env python3
"""fbrow-guard2.py ROOT... : second half of the fbRow() fix (run after fbrow-guard.py).
bb123's guard stops remapping VIG0 when it holds an SMMU IOVA, but the read loop still used the old mapping with the NEW stride
(s0 from VIG0), so row*s0 ran past the old map -> Kernel data abort (J1-nobb 12-03 15:12, x24=x28=0x16000000).
Read only when the live mapping matches the current scanout address and size."""
import pathlib, sys
OLD = '    if (fbMap) {\n        const volatile uint8_t *fb = '
NEW = '    if (fbMap && fbPa == a0 && fbBytes == bytes) {  // bb125: read only the mapping that matches VIG0 now\n        const volatile uint8_t *fb = '
done = bad = 0
for root in sys.argv[1:]:
    for p in sorted(pathlib.Path(root).rglob('FuxiCpuFreqLog.cpp')):
        s = p.read_text(errors='surrogateescape')
        if 'bb125: read only the mapping' in s:
            print('already', p); done += 1; continue
        c = s.count(OLD)
        if c == 0:
            print('no fbRow read loop', p); continue
        if c != 1 or 'bb123: VIG0 may hold an SMMU IOVA' not in s:
            print('BAD', p, c); bad += 1; continue
        p.write_text(s.replace(OLD, NEW, 1), errors='surrogateescape'); print('patched', p); done += 1
print('fbrow-guard2: patched', done, 'bad', bad)
assert done >= 1 and not bad, (done, bad)
