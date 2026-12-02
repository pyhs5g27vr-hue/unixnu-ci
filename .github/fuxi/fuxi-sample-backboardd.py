#!/usr/bin/env python3
"""fuxi-sample-backboardd.py ROOT... : FuxiButtons.cpp samples backboardd (not bluetoothd) every 3000 polls. Exits 1 if no file changed."""
import pathlib, sys
OLD = 'if((rounds+1)%15000==0 && unixnu_sample_task)unixnu_sample_task("bluetoothd");'
NEW = 'if((rounds+1)%3000==0 && unixnu_sample_task)unixnu_sample_task("backboardd"); /* bb114: input-dead hunt */'
n = 0
for root in sys.argv[1:]:
    for p in pathlib.Path(root).rglob('FuxiButtons.cpp'):
        s = p.read_text(encoding='utf-8')
        if OLD in s:
            p.write_text(s.replace(OLD, NEW, 1), encoding='utf-8'); n += 1; print('bb114: sampler -> backboardd in', p)
        elif NEW in s:
            n += 1; print('bb114: already patched', p)
        else:
            print('bb114: anchor missing in', p)
print('bb114: files patched', n)
sys.exit(0 if n else 1)
