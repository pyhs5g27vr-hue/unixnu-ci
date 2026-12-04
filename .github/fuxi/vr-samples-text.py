#!/usr/bin/env python3
"""vr-samples-text.py SCRIPT... : make build-ios17-verified-root.py emit _verified_root_samples (16 KiB of raw OS sample
blocks, no pointers; read only by the opt-in offline-owner-root-check self-test) into __TEXT,__const instead of
__DATA_CONST,__const. The native __DATA_CONST has to fit ahead of AppleARMPlatform's retained constants (prelink
fileset_layout.validate), and the 22-page 4K bootstrap pool (UniXNU #249, 9 GiB) needs exactly these 16 KiB there.
Native __TEXT sits in a __PRELINK_TEXT hole with about 42 KiB to spare (bb132 kernelcache). Idempotent."""
import sys
OLD = ('.globl _verified_root_samples\n'
       '_verified_root_samples:\n'
       '.incbin "{samples}"\n'
       '.balign 8\n')
NEW = ('.section __TEXT,__const\n'
       '.balign 8\n'
       '.globl _verified_root_samples\n'
       '_verified_root_samples:\n'
       '.incbin "{samples}"\n'
       '.section __DATA_CONST,__const\n'
       '.balign 8\n')
n = 0
for p in sys.argv[1:]:
    s = open(p).read()
    if NEW in s:
        print(p, ': samples already in __TEXT,__const'); n += 1; continue
    assert s.count(OLD) == 1, (p, s.count(OLD))
    open(p, 'w').write(s.replace(OLD, NEW)); n += 1
    print(p, ': _verified_root_samples -> __TEXT,__const')
assert n, 'no build-ios17-verified-root.py given'
