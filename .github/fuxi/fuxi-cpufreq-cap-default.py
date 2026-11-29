#!/usr/bin/env python3
"""fuxi-cpufreq-cap-default.py ROOT... : default `sheng-cpufreq-cap` to 1600 MHz in CpuFreqProbe.cpp.
This CpuFreqProbe is the 155-line simplified fixed-vote version with NO idle-time governor, so mode 3
otherwise leaves every cluster at its highest non-turbo level (2016/2803/2956, L3 1804) permanently.
`sheng-cpufreq-cap=<MHz>` still overrides, `sheng-cpufreq=0` disables the probe. Idempotent."""
import pathlib
import re
import sys

PAT = re.compile(r'capMHz = 0')
NEW = 'capMHz = 1600'

n = 0
for root in sys.argv[1:]:
    for p in sorted(pathlib.Path(root).rglob('CpuFreqProbe.cpp')):
        s = p.read_text()
        if 'capMHz = 1600' in s:
            print('cpufreq-cap-default: already', p); n += 1; continue
        if len(PAT.findall(s)) != 1:
            print('cpufreq-cap-default: skip', p, 'matches', len(PAT.findall(s))); continue
        p.write_text(PAT.sub(NEW, s, count=1))
        n += 1
        print('cpufreq-cap-default:', p)
assert n >= 1, 'no CpuFreqProbe.cpp patched'
