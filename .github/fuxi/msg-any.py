#!/usr/bin/env python3
"""msg-any.py PATCH : Kerfand's zz-msg-probe.patch -> boot-arg fuxi-oslog=<name> (same arg as oslog-any.py) also selects
the process for the "unixnu btmsg" Mach-message trace (every message it sends or receives, no sender filter) and the
"unixnu bt sys" failing-syscall trace. Without the boot-arg both stay on bluetoothd exactly as before. In-line
replacements only, so every hunk keeps its line count. (Claude 12-04: why wifid never auto-joins at boot.)"""
import sys
p = sys.argv[1]; s = open(p).read()
GET = ('static char fo[32]; static int fs; if (!fs) { extern boolean_t PE_parse_boot_argn(const char *, void *, int); '
       'fs = (PE_parse_boot_argn("fuxi-oslog", fo, sizeof(fo) - 1) && fo[0]) ? 2 : 1; }')
BT = ('!strcmp(bname, "bluetoothd") && strcmp(sender, "launchd") && strcmp(sender, "securityd") && strcmp(sender, "cfprefsd") && '
      'strcmp(sender, "notifyd") && strcmp(sender, "logd") && strcmp(sender, "configd")')
rep = [
 ('static int unixnu_btd_left = 400;', 'static int unixnu_btd_left = 1500;', 1),
 ('if (' + BT + ') {',
  'if (({ ' + GET + ' fs == 2 ? (!strcmp(sender, fo) || !strcmp(bname, fo)) : (' + BT + '); })) {', 1),
 ('if (error && unixnu_bt_sys_left > 0 && !strncmp(proc->p_comm, "bluetoothd", 10)) {',
  'if (error && unixnu_bt_sys_left > 0 && ({ ' + GET + ' !strncmp(proc->p_comm, fs == 2 ? fo : "bluetoothd", 16); })) {', 1),
]
for old, new, n in rep:
    assert s.count(old) == n, (old[:60], s.count(old))
    s = s.replace(old, new)
open(p, 'w').write(s)
print('msg-any: fuxi-oslog=<process> also selects the btmsg (both directions) and bt sys traces (default bluetoothd)')
