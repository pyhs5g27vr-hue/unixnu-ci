#!/usr/bin/env python3
"""fuxi-gpu-dcvs-safe.py ROOT... : make the GMU DVFS governor default-on but gentle, after bb25 showed the
stock one hangs the boot (133 frequency changes in 90 s, and it reads the CP ring pointers every 16 ms next
to live submissions). Changes, all in GpuPowerProbe.cpp gpuDcvsThread():
  - default on (bootArg default 1; sheng-gpu-dcvs=0 still disables)
  - sample every 50 ms instead of 16 ms
  - `active` no longer reads A740_CP_RB_RPTR/WPTR, only the busy counter
  - idle-to-floor threshold 80 ms -> 600 ms
Idempotent."""
import pathlib
import sys

EDITS = [
    ('if (bootArg("sheng-gpu-dcvs", 0)) startGpuDcvs();',
     '/* deepseek bb27: default ON, but with the gentle sampling/step-down below; sheng-gpu-dcvs=0 turns it off */\n'
     '        if (bootArg("sheng-gpu-dcvs", 1)) startGpuDcvs();'),
    ('        IOSleep(16);\n',
     '        IOSleep(50);   /* deepseek bb27: 16 ms -> 50 ms: a third of the MMIO traffic per second */\n'),
    ('        const bool active = busyNs > 0 || gpuRd(A740_CP_RB_RPTR) != gpuRd(A740_CP_RB_WPTR);\n',
     '        /* deepseek bb27: do not read the CP ring pointers from here; they race live submissions. */\n'
     '        const bool active = busyNs > 0;\n'),
    ('            if (idle >= 80000000ull) want = floor;\n',
     '            if (idle >= 600000000ull) want = floor;   /* deepseek bb27: 80 ms -> 600 ms; fewer HFI votes */\n'),
]

n = 0
for root in sys.argv[1:]:
    for p in sorted(pathlib.Path(root).rglob('GpuPowerProbe.cpp')):
        s = p.read_text()
        if 'deepseek bb27' in s:
            print('gpu-dcvs-safe: already', p); n += 1; continue
        ok = True
        for old, new in EDITS:
            if s.count(old) != 1:
                print('gpu-dcvs-safe: skip', p, 'anchor count', s.count(old), repr(old[:60]))
                ok = False
                break
        if not ok:
            continue
        for old, new in EDITS:
            s = s.replace(old, new, 1)
        p.write_text(s)
        n += 1
        print('gpu-dcvs-safe:', p)
assert n >= 1, 'no GpuPowerProbe.cpp patched'
