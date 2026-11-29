#!/usr/bin/env python3
"""fuxi-gpu-dcvs-default.py ROOT... : make the GMU DVFS governor default-on in GpuPowerProbe.cpp, so the
GPU drops to its floor level after 80 ms without work and re-boosts on touch, without spending boot-arg
bytes we do not have. `sheng-gpu-dcvs=0` still disables it. Idempotent."""
import pathlib
import sys

OLD = 'if (bootArg("sheng-gpu-dcvs", 0)) startGpuDcvs();'
NEW = ('/* deepseek bb25: default ON -- the boot command line is at 993/1000 bytes and the governor is\n'
       '   what keeps the GPU at 348 MHz when nothing is drawing; sheng-gpu-dcvs=0 turns it off */\n'
       '        if (bootArg("sheng-gpu-dcvs", 1)) startGpuDcvs();')

n = 0
for root in sys.argv[1:]:
    for p in sorted(pathlib.Path(root).rglob('GpuPowerProbe.cpp')):
        s = p.read_text()
        if 'deepseek bb25' in s:
            print('gpu-dcvs-default: already', p); n += 1; continue
        if s.count(OLD) != 1:
            print('gpu-dcvs-default: skip', p, 'anchor', s.count(OLD)); continue
        p.write_text(s.replace(OLD, NEW, 1)); n += 1
        print('gpu-dcvs-default:', p)
assert n >= 1, 'no GpuPowerProbe.cpp patched'
