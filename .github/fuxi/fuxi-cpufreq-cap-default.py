#!/usr/bin/env python3
"""fuxi-cpufreq-cap-default.py ROOT... : default `sheng-cpufreq-cap` to 1600 MHz instead of 0 in
CpuFreqProbe.cpp, so mode 3 votes the highest non-turbo level at or below 1600 for all three clusters and
L3. Our CpuFreqProbe has no load governor at all (155 lines, fixed vote only), so without a cap the
clusters sit at 2016/2803/2956 permanently. `sheng-cpufreq-cap=<MHz>` still overrides. Idempotent."""
import pathlib
import sys

OLD = '''    unsigned mode = 0, capMHz = 0;
    PE_parse_boot_argn("sheng-cpufreq", &mode, sizeof(mode));
    PE_parse_boot_argn("sheng-cpufreq-cap", &capMHz, sizeof(capMHz));'''

NEW = '''    /* deepseek bb26: default the cap to 1600 MHz. This CpuFreqProbe is the simplified fixed-vote version
       (no scheduler idle-time governor), so without a cap mode 3 leaves all three clusters at their highest
       non-turbo level (2016/2803/2956) permanently. sheng-cpufreq-cap=<MHz> overrides, sheng-cpufreq=0 off. */
    unsigned mode = 0, capMHz = 1600;
    PE_parse_boot_argn("sheng-cpufreq", &mode, sizeof(mode));
    PE_parse_boot_argn("sheng-cpufreq-cap", &capMHz, sizeof(capMHz));'''

n = 0
for root in sys.argv[1:]:
    for p in sorted(pathlib.Path(root).rglob('CpuFreqProbe.cpp')):
        s = p.read_text()
        if 'deepseek bb26' in s:
            print('cpufreq-cap-default: already', p); n += 1; continue
        if s.count(OLD) != 1:
            print('cpufreq-cap-default: skip', p, 'anchor', s.count(OLD)); continue
        p.write_text(s.replace(OLD, NEW, 1)); n += 1
        print('cpufreq-cap-default:', p)
assert n >= 1, 'no CpuFreqProbe.cpp patched'
