#!/usr/bin/env python3
"""boot4k-20.py PATCH... : like boot4k-18.py but 16 -> 20 pages: two roots plus up to nine L2 pages per mapping, so XNU can map
an owned window up to 8 GiB (0x200000000 from 0x8C0004000 spans 9 x 1 GiB blocks; DarwinBoot's own cap is 8 GiB).
Test of the prelink slack: 22 pages (+0x6000, bb131) broke fileset_layout validate, 18 (+0x2000, bb132) fit; 20 is +0x4000.
Edits the two '+' lines of patches/xnu/native-4k-bootstrap-capacity.patch in place; hunk line counts unchanged. Idempotent."""
import sys
OLD_C = '+/* Native 4 KiB: two roots plus up to seven L2 pages per 6 GiB mapping.\n'
NEW_C = '+/* Native 4 KiB: two roots plus up to nine L2 pages per mapping of up to 8 GiB.\n'
OLD_S = '+#define BOOTSTRAP_TABLE_SIZE (ARM_PGBYTES * 16)\n'
NEW_S = '+#define BOOTSTRAP_TABLE_SIZE (ARM_PGBYTES * 20)\n'
n = 0
for p in sys.argv[1:]:
    s = open(p).read()
    if NEW_S in s:
        print(p, ': already 20 pages'); n += 1; continue
    assert s.count(OLD_S) == 1 and s.count(OLD_C) == 1, (p, s.count(OLD_S), s.count(OLD_C))
    open(p, 'w').write(s.replace(OLD_C, NEW_C).replace(OLD_S, NEW_S)); n += 1
    print(p, ': bootstrap pool 16 -> 20 pages (windows up to 8 GiB)')
assert n, 'no native-4k-bootstrap-capacity.patch given'
