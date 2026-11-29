#!/usr/bin/env python3
"""fuxi-cp-none-exempt.py ROOT... : the zz-protection-class-none shim in XNU's bsd/kern/kern_descrip.c
rewrites every getattrlist dataprotect-class answer to 4 (class D/None) on volumes without content
protection. coreduetd asks repeatedly and gets its answer rewritten every time, spinning one core at 97%
("unixnu cp none: coreduetd get0 error 0 -> class D") plus kernel_task at 53%, which starves backboardd
(touch/keys feel dead) and makes Preferences hit 0x8badf00d. Exempt coreduetd and leave its own result
untouched; the shim stays for PosterBoard. Idempotent. Regex-based so indentation differences do not
matter (the first, exact-text version failed in CI with "no kern_descrip.c patched")."""
import pathlib
import re
import sys

PAT = re.compile(
    r'(?P<indent>[ \t]*)\*retval = 4;[^\n]*\n(?P=indent)error = 0;\n'
)

NEW = (
    '{indent}/* deepseek bb23: coreduetd asked for this class over and over and had its answer rewritten\n'
    '{indent} * from 0 to 4 each time, burning one core at 97% and starving backboardd. Leave its own\n'
    '{indent} * result alone; the shim stays on for PosterBoard (it needs class D for its data store). */\n'
    '{indent}{{\n'
    '{indent}\tchar bb23_name[MAXCOMLEN + 1];\n'
    '{indent}\tbb23_name[0] = 0;\n'
    '{indent}\tproc_selfname(bb23_name, sizeof bb23_name);\n'
    '{indent}\tif (strcmp(bb23_name, "coreduetd") != 0) {{\n'
    '{indent}\t\t*retval = 4;   /* PROTECTION_CLASS_D (None) */\n'
    '{indent}\t\terror = 0;\n'
    '{indent}\t}}\n'
    '{indent}}}\n'
)

n = 0
for root in sys.argv[1:]:
    for p in sorted(pathlib.Path(root).rglob('kern_descrip.c')):
        s = p.read_text()
        if 'deepseek bb23' in s:
            print('cp-none-exempt: already', p)
            n += 1
            continue
        m = PAT.search(s)
        if not m:
            print('cp-none-exempt: skip (no match)', p)
            continue
        s2 = PAT.sub(lambda mm: NEW.format(indent=mm.group('indent')), s, count=1)
        p.write_text(s2)
        n += 1
        print('cp-none-exempt:', p, 'indent=%r' % m.group('indent'))
assert n >= 1, 'no kern_descrip.c patched'
