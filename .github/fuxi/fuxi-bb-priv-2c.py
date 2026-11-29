#!/usr/bin/env python3
"""fuxi-bb-priv-2c.py ROOT... : add `|| service == 0x2c` to cbq_private_service() in coachz_bb_qmux.h so the
Mav16-only QMI service 0x2c is answered locally instead of with CBQ_ERR_INVALID_SERVICE_TYPE (0x1f), which
makes CommCenter throw std::out_of_range: map::at and take the Cellular settings page down with it.
Idempotent. Kept separate from fuxi-bb-data-and-ind.py so its existing anchors stay untouched."""
import pathlib
import sys

OLD = 'static inline int cbq_private_service(uint32_t service) { return service >= 0xe1u && service <= 0xeau; }'
NEW = ('/* deepseek bb28: 0x2c is a Mav16-only QMI service; the modem has none, and the 0x1f answer made\n'
       '   CommCenter throw std::out_of_range. Answer it locally like the other private services. */\n'
       'static inline int cbq_private_service(uint32_t service) { return (service >= 0xe1u && service <= 0xeau) || service == 0x2cu; }')

n = 0
for root in sys.argv[1:]:
    for p in sorted(pathlib.Path(root).rglob('coachz_bb_qmux.h')):
        s = p.read_text()
        if 'service == 0x2cu' in s:
            print('bb-priv-2c: already', p); n += 1; continue
        if s.count(OLD) != 1:
            print('bb-priv-2c: skip', p, 'anchor', s.count(OLD)); continue
        p.write_text(s.replace(OLD, NEW, 1)); n += 1
        print('bb-priv-2c:', p)
assert n >= 1, 'no coachz_bb_qmux.h patched'
