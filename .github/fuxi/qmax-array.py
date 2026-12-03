#!/usr/bin/env python3
"""qmax-array.py ROOT... : BatteryData.Qmax as an OSArray (one cell), like Apple's batteries.
PowerLog's PLBatteryAgent enumerates BatteryData.Qmax; ShengBattery published a number, so PerfPowerService died with
'-[__NSCFNumber enumerateObjectsUsingBlock:]: unrecognized selector' 55 times in J1's logs (crash loop + ReportCrash CPU)."""
import pathlib, sys
OLD = '            if (s.full_mah > 0) put("Qmax", s.full_mah);\n'
NEW = ('            if (s.full_mah > 0) {  // bb126: Qmax is an array on Apple batteries (PowerLog enumerates it)\n'
       '                OSNumber *q = OSNumber::withNumber((unsigned long long)s.full_mah, 32);\n'
       '                OSArray *qa = q ? OSArray::withObjects((const OSObject **)&q, 1, 1) : nullptr;\n'
       '                if (qa) {data->setObject("Qmax", qa); qa->release();}\n'
       '                OSSafeReleaseNULL(q);\n'
       '            }\n')
done = bad = 0
for root in sys.argv[1:]:
    for p in sorted(pathlib.Path(root).rglob('ShengBattery.cpp')):
        s = p.read_text(errors='surrogateescape')
        if 'bb126: Qmax is an array' in s:
            print('already', p); done += 1; continue
        c = s.count(OLD)
        if c == 0:
            print('no Qmax number', p); continue
        if c != 1:
            print('BAD', p, c); bad += 1; continue
        p.write_text(s.replace(OLD, NEW, 1), errors='surrogateescape'); print('patched', p); done += 1
print('qmax-array: patched', done, 'bad', bad)
assert done >= 1 and not bad, (done, bad)
