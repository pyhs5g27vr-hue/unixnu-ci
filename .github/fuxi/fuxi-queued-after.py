#!/usr/bin/env python3
"""fuxi-queued-after.py ROOT... : Claude 12-02 (bb107). GopFramebuffer 96c18349 walks the pending swap queue with
queuedAfter(r) (NativeLegacyDisplay.cpp:607), which the fuxi generator of OriginalLegacyFramebufferABI.h
(build-native-legacy-display.py) does not emit -> "use of undeclared identifier 'queuedAfter'" (bb105 run 46818154936).
Ported verbatim from UniXNU/UniXNU-sheng scripts/build-gop-legacy-display-27.py, with fuxi's request next offset 2960
(the same offset activateOnlyPendingSwap reads). Exits 1 if no generator was patched."""
import sys
from pathlib import Path
anchor = (' const OriginalLegacySwapRequest *pendingSwapRequest() const {\n'
          '  const OriginalLegacySwapRequest *request=nullptr;\n'
          '  memcpy(&request,reinterpret_cast<const unsigned char *>(this)+5480,sizeof(request));return request;\n'
          ' }\n')
add = (' // claude 12-02: ported from UniXNU-sheng build-gop-legacy-display-27.py (Gop 96c18349 walks the queue with it)\n'
       ' const OriginalLegacySwapRequest *queuedAfter(const OriginalLegacySwapRequest *request) const {\n'
       '  if(!request)return nullptr;\n'
       '  const OriginalLegacySwapRequest *next=nullptr;\n'
       '  memcpy(&next,reinterpret_cast<const unsigned char *>(request)+2960,sizeof(next));return next;\n'
       ' }\n')
n = 0
seen = set()
for root in sys.argv[1:]:
    for p in sorted(Path(root).rglob('build-native-legacy-display.py')):
        rp = p.resolve()
        if rp in seen: continue
        seen.add(rp)
        s = p.read_text()
        if 'queuedAfter' in s: print('queued-after: already', p); n += 1; continue
        if s.count(anchor) != 1: print('queued-after: anchor count', s.count(anchor), p); continue
        assert 'memcpy(&next,bytes+2960,8)' in s, ('next offset 2960 not confirmed', p)
        p.write_text(s.replace(anchor, anchor + add, 1)); n += 1; print('queued-after: patched', p)
if not n: sys.exit('queued-after: no generator patched')
