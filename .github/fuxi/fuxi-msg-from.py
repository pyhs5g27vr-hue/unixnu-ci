#!/usr/bin/env python3
"""Gemini 2026-11-28 (bb17): fuxi-msg-from.py PATCH : extend Kerfand's zz-msg-probe.patch in-line
(zero hunk line-count change) so boot-arg fuxi-msg-from=<process> (e.g. fuxi-msg-from=Preferences)
logs up to 300 Mach messages sent by that process with receiver name, pid, and XPC service name.
Without the boot-arg, behaves identically to upstream (locationd msgh_id == 1203). Idempotent."""
import sys

p = sys.argv[1]
s = open(p).read()
OLD = '+\t\tif (hdr->msgh_id == 1203 && unixnu_msg_left > 0 && sender && !strcmp(sender, "locationd")) {'
NEW = ('+\t\tstatic char fmf[32]; static int fmfs; if (!fmfs) { extern boolean_t PE_parse_boot_argn(const char *, void *, int); '
       'fmfs = (PE_parse_boot_argn("fuxi-msg-from", fmf, sizeof(fmf) - 1) && fmf[0]) ? 2 : 1; if (fmfs == 2) unixnu_msg_left = 300; } '
       'if (unixnu_msg_left > 0 && sender && (fmfs == 2 ? !strcmp(sender, fmf) : (hdr->msgh_id == 1203 && !strcmp(sender, "locationd")))) {')

if 'fuxi-msg-from' in s:
    print('fuxi-msg-from: already', p)
    sys.exit(0)
assert s.count(OLD) == 1, f'{p}: anchor count={s.count(OLD)}'
s = s.replace(OLD, NEW, 1)
open(p, 'w').write(s)
print('fuxi-msg-from: patched', p)
