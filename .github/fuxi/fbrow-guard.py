#!/usr/bin/env python3
"""bb123 (Gemini G18 + Claude 12-03): FuxiCpuFreqLog.cpp fbRow() maps MDP VIG0's address as PHYSICAL memory
(IODeviceMemory::withRange(a0, ...)). With direct scanout (sheng-dpu-scanout=2) VIG0 holds an SMMU IOVA (0x12/0x14/0x16000000);
reading those "physical" addresses either aborts (bb112 085942: Kernel data abort, x24=x28=0x14000000, x20=0x1200) or hangs the
bus with no panic (bb119/120/121: every early hang's COM3 log ends at "fuxi cpu top"/"fuxi frames", the rows logged right before
fbRow()). Only read VIG0 when it is a DRAM physical address (>= 0x80000000, e.g. the boot framebuffer 0xb8000000).
Usage: fbrow-guard.py ROOT...   (patches every FuxiCpuFreqLog.cpp under the given roots; fails if none was patched)"""
import sys
from pathlib import Path

OLD = 'if (a0 && s0 >= width * 4 && (fbPa != a0 || fbBytes != bytes)) {'
NEW = 'if (a0 >= 0x80000000U && s0 >= width * 4 && (fbPa != a0 || fbBytes != bytes)) {  // bb123: VIG0 may hold an SMMU IOVA'
# a later IOVA must also drop a mapping made for an earlier physical frame (otherwise fbMap keeps reading a stale buffer: harmless,
# but the sum would lie); keep it simple: only the guard above, the old map stays valid DRAM.
done = 0; bad = []
for root in sys.argv[1:]:
    for p in sorted(Path(root).rglob('FuxiCpuFreqLog.cpp')):
        if '.git' in p.parts or p.is_symlink():
            print('fbrow guard: skip %s (link or .git)' % p)
            continue
        s = p.read_text()
        if NEW in s:
            print('fbrow guard: %s already guarded' % p); done += 1; continue
        n = s.count(OLD)
        if n != 1:
            print('fbrow guard: %s has %d anchors, NOT patched' % (p, n)); bad.append(str(p)); continue
        p.write_text(s.replace(OLD, NEW, 1))
        print('fbrow guard: patched %s' % p); done += 1
print('fbrow guard: %d file(s) guarded' % done)
assert done >= 1 and not bad, ('fbrow guard failed', done, bad)
