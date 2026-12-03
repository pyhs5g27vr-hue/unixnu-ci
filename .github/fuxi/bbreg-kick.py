#!/usr/bin/env python3
"""bbreg-kick.py ROOT... : bb125 baseband registration fix in every coachz_baseband.cpp that has the bridge's register loop.
The bridge asks the modem to register automatically (NAS 0x22) only during its first 30 polls (~60 s). CommCenter keeps the
modem in low power for longer and brings it online minutes later, so nobody asks any more: the modem camps (limited service)
and drops off. Fix: no 30-try cap while not registered (one ask per 10 s), and an immediate ask whenever a DMS 'set operating
mode online' request goes by (CommCenter or the bridge's post-online). Asserts at least one file patched and none half-patched."""
import os, re, sys
A = ('      printf("COACHZ dms: %s cid %u msg 0x%x request mode %d t %u\\n", dir, cid, message,\n'
     '             mode && mode_len >= 1u ? (int)mode[0] : -1, bb_now_ms());\n')
A_ADD = '      if (message == 0x2eu && mode && mode_len >= 1u && mode[0] == 0u) bb_reg_kick = 1;  // bb125: ask registration now\n'
B = '  if (bb_reg_tries >= 30 || now < bb_reg_next_ms) return;\n'
B_NEW = ('  if (bb_reg_kick) {  // bb125: radio asked online -> ask registration on this poll\n'
         '    bb_reg_kick = 0; bb_reg_tries = 4; bb_reg_next_ms = 0;\n'
         '    printf("COACHZ register: online asked, automatic registration asked again now\\n");\n'
         '  }\n'
         '  if (now < bb_reg_next_ms) return;  // bb125: no 30-try cap while not registered\n')
DECL = 'static volatile int bb_reg_kick;  // bb125\n'
done = bad = 0
for root in sys.argv[1:]:
    for d, _, files in os.walk(root):
        for f in files:
            if f != 'coachz_baseband.cpp':
                continue
            p = os.path.join(d, f); s = open(p, encoding='utf-8', errors='surrogateescape').read()
            if 'bb125' in s:
                print('already', p); done += 1; continue
            ca, cb = s.count(A), s.count(B)
            if ca == 0 and cb == 0:
                print('no register loop', p); continue
            if ca != 1 or cb != 1:
                print('HALF', p, ca, cb); bad += 1; continue
            m = re.search(r'^static ', s, re.M)
            if not m or m.start() > s.find(A):
                print('HALF no early static', p); bad += 1; continue
            s = s[:m.start()] + DECL + s[m.start():]
            s = s.replace(A, A + A_ADD, 1).replace(B, B_NEW, 1)
            open(p, 'w', encoding='utf-8', errors='surrogateescape').write(s)
            print('patched', p); done += 1
print('bbreg-kick: patched', done, 'bad', bad)
assert done >= 1 and not bad, (done, bad)
