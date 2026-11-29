#!/usr/bin/env python3
"""fuxi-cp-none-exempt.py ROOT... : edit UniXNU/patches/xnu-10063-arm64e/zz-protection-class-none.patch so
that the class-D rewrite it applies to getattrlist skips coreduetd. coreduetd kept asking and had its
answer rewritten from 0 to 4 every time, spinning one core at 97% plus kernel_task 53% and starving
backboardd (touch/keys felt dead; Preferences hit 0x8badf00d). PosterBoard still gets class D.
Edits the patch text and its hunk count; the source tree does not exist yet at this stage. Idempotent."""
import pathlib
import re
import sys

OLD = (
    '+\t\tif (!(vfs_flags(vnode_mount(vp)) & MNT_CPROTECT)) {\n'
    '+\t\t\t/* the volume may also answer 0 without error: that is not class D either */\n'
    '+\t\t\tif (error || *retval != 4) {\n'
    '+\t\t\t\tunixnu_cp_none(error ? "get" : "get0", error ? error : (int)*retval);\n'
    '+\t\t\t}\n'
    '+\t\t\t*retval = 4;   /* PROTECTION_CLASS_D (None) */\n'
    '+\t\t\terror = 0;\n'
    '+\t\t}\n'
)

NEW = (
    '+\t\tif (!(vfs_flags(vnode_mount(vp)) & MNT_CPROTECT)) {\n'
    '+\t\t\t/* deepseek bb23c: leave coreduetd its own answer. It asked again and again and had its\n'
    '+\t\t\t * result rewritten from 0 to 4 every time, burning one core and starving backboardd. */\n'
    '+\t\t\tchar bb23_n[MAXCOMLEN + 1];\n'
    '+\t\t\tbb23_n[0] = 0;\n'
    '+\t\t\tproc_selfname(bb23_n, sizeof bb23_n);\n'
    '+\t\t\tif (strcmp(bb23_n, "coreduetd") != 0) {\n'
    '+\t\t\t/* the volume may also answer 0 without error: that is not class D either */\n'
    '+\t\t\tif (error || *retval != 4) {\n'
    '+\t\t\t\tunixnu_cp_none(error ? "get" : "get0", error ? error : (int)*retval);\n'
    '+\t\t\t}\n'
    '+\t\t\t*retval = 4;   /* PROTECTION_CLASS_D (None) */\n'
    '+\t\t\terror = 0;\n'
    '+\t\t\t}\n'
    '+\t\t}\n'
)
ADDED = NEW.count('\n') - OLD.count('\n')   # +6

HUNK = re.compile(r'^@@ -(\d+),(\d+) \+(\d+),(\d+) @@', re.M)

n = 0
for root in sys.argv[1:]:
    for p in sorted(pathlib.Path(root).rglob('zz-protection-class-none.patch')):
        s = p.read_text()
        if 'deepseek bb23c' in s:
            print('cp-none-exempt: already', p); n += 1; continue
        if s.count(OLD) != 1:
            print('cp-none-exempt: skip', p, 'anchor', s.count(OLD)); continue
        at = s.index(OLD)
        heads = list(HUNK.finditer(s[:at]))
        if not heads:
            print('cp-none-exempt: no hunk header before anchor in', p); continue
        h = heads[-1]
        s = s.replace(OLD, NEW, 1)
        # bump the +count of that hunk only (the '-' side is unchanged: we only add lines)
        new_head = '@@ -%s,%s +%s,%d @@' % (h.group(1), h.group(2), h.group(3), int(h.group(4)) + ADDED)
        s = s[:h.start()] + new_head + s[h.end():]
        p.write_text(s)
        n += 1
        print('cp-none-exempt:', p, 'hunk +%d' % ADDED)
assert n >= 1, 'no zz-protection-class-none.patch patched'
