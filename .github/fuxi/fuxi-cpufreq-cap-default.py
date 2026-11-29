#!/usr/bin/env python3
"""fuxi-cpufreq-cap-default.py ROOT... : default `sheng-cpufreq-cap` to 1600 MHz in CpuFreqProbe.cpp.
Matches the single line `unsigned mode = 0, capMHz = 0;` with a regex so indentation does not matter
(bb26b failed with a three-line anchor). Our CpuFreqProbe has no load governor, so mode 3 otherwise leaves
all three clusters at 2016/2803/2956 and L3 at 1804 permanently. `sheng-cpufreq-cap=<MHz>` still overrides.
Idempotent."""
import pathlib
import re
import sys

PAT = re.compile(r'(?P<indent>[ \t]*)unsigned mode = 0, capMHz = 0;')
NEW = ('\\g<indent>unsigned mode = 0, capMHz = 1600;   /* deepseek bb26c: cap default; no idle-time governor here */')

n = 0
for root in sys.argv[1:]:
    for p in sorted(pathlib.Path(root).rglob('CpuFreqProbe.cpp')):
        s = p.read_text()
        if 'deepseek bb26c' in s:
            print('cpufreq-cap-default: already', p); n += 1; continue
        m = PAT.search(s)
        if not m:
            print('cpufreq-cap-default: skip (no match)', p); continue
        if len(PAT.findall(s)) != 1:
            print('cpufreq-cap-default: skip (multiple matches)', p); continue
        p.write_text(PAT.sub(NEW, s, count=1))
        n += 1
        print('cpufreq-cap-default:', p, 'indent=%r' % m.group('indent'))
assert n >= 1, 'no CpuFreqProbe.cpp patched'
