#!/usr/bin/env python3
"""fuxi-cp-none-exempt.py ROOT... : in XNU's bsd/kern/kern_descrip.c, the zz-protection-class-none shim
rewrites every getattrlist dataprotect-class answer to 4 (class D/None) on volumes without content
protection. coreduetd asks repeatedly and gets its answer rewritten every time, spinning one core at 97%
("unixnu cp none: coreduetd get0 error 0 -> class D"), which starves backboardd and stalls touch/keys.
Exempt coreduetd: leave its result untouched, keep the shim for everyone else (PosterBoard needs class D).
Idempotent."""
import pathlib
import sys

OLD = '''\t\tif (!(vfs_flags(vnode_mount(vp)) & MNT_CPROTECT)) {
\t\t\t/* the volume may also answer 0 without error: that is not class D either */
\t\t\tif (error || *retval != 4) {
\t\t\t\tunixnu_cp_none(error ? "get" : "get0", error ? error : (int)*retval);
\t\t\t}
\t\t\t*retval = 4;   /* PROTECTION_CLASS_D (None) */
\t\t\terror = 0;
\t\t}
'''

NEW = '''\t\tif (!(vfs_flags(vnode_mount(vp)) & MNT_CPROTECT)) {
\t\t\t/* deepseek bb23: coreduetd asked for this class over and over and had its answer rewritten
\t\t\t * from 0 to 4 every time, which burns one core at 97% and starves backboardd (touch and keys
\t\t\t * then feel dead). Leave coreduetd's own result alone; the shim stays on for PosterBoard. */
\t\t\tchar bb23_name[MAXCOMLEN + 1];
\t\t\tbb23_name[0] = 0;
\t\t\tproc_selfname(bb23_name, sizeof bb23_name);
\t\t\tif (strcmp(bb23_name, "coreduetd") != 0) {
\t\t\t\tif (error || *retval != 4) {
\t\t\t\t\tunixnu_cp_none(error ? "get" : "get0", error ? error : (int)*retval);
\t\t\t\t}
\t\t\t\t*retval = 4;   /* PROTECTION_CLASS_D (None) */
\t\t\t\terror = 0;
\t\t\t}
\t\t}
'''

n = 0
for root in sys.argv[1:]:
    for p in sorted(pathlib.Path(root).rglob('kern_descrip.c')):
        s = p.read_text()
        if 'deepseek bb23' in s:
            print('cp-none-exempt: already', p); n += 1; continue
        if s.count(OLD) != 1:
            print('cp-none-exempt: skip', p, 'anchor', s.count(OLD)); continue
        p.write_text(s.replace(OLD, NEW, 1)); n += 1
        print('cp-none-exempt:', p)
assert n >= 1, 'no kern_descrip.c patched'
