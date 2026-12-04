#!/usr/bin/env python3
"""boot4k-22.py PATCH... : UniXNU #249 verbatim (open, base 47657585): native 4 KiB bootstrap pool 16 -> 22 pages, so XNU can map
an owned window up to 9 GiB (fuxi: DRAM 0x8C0000000+3 GiB and 0x980000000+6 GiB are adjacent, 9 GiB contiguous). Edits the
two '+' lines of patches/xnu/native-4k-bootstrap-capacity.patch in place; hunk line counts unchanged. Idempotent."""
import sys
OLD_C = '+/* Native 4 KiB: two roots plus up to seven L2 pages per 6 GiB mapping.\n'
NEW_C = '+/* Native 4 KiB: two roots plus up to ten L2 pages per mapping of up to 9 GiB (a 7.75 GiB window on an 8 GiB device).\n'
OLD_S = '+#define BOOTSTRAP_TABLE_SIZE (ARM_PGBYTES * 16)\n'
NEW_S = '+#define BOOTSTRAP_TABLE_SIZE (ARM_PGBYTES * 22)\n'
n = 0
for p in sys.argv[1:]:
    s = open(p).read()
    if NEW_S in s:
        print(p, ': already 22 pages'); n += 1; continue
    assert s.count(OLD_S) == 1 and s.count(OLD_C) == 1, (p, s.count(OLD_S), s.count(OLD_C))
    open(p, 'w').write(s.replace(OLD_C, NEW_C).replace(OLD_S, NEW_S)); n += 1
    print(p, ': bootstrap pool 16 -> 22 pages (windows up to 9 GiB)')
assert n, 'no native-4k-bootstrap-capacity.patch given'
