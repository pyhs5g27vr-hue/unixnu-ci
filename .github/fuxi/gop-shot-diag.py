#!/usr/bin/env python3
"""gop-shot-diag.py ROOT... : say why snapshot() returns without copying (bb137: USB shots under direct scanout still showed the
stale boot menu / black). The first 6 calls print every guard value: scaled, directOn, directBoot, shownSlot, bootMapping, shownStride,
then source, PE_current_console's answer, console base vs bootMapping's physical address, console vs display dimensions.
Diagnostic only, no behaviour change. Runs after gop-shot-direct.py. (Claude 12-04, bb138)"""
import re, sys
from pathlib import Path

G1 = '+        if(gScaled || !directOn || directBoot || shownSlot<0 || !bootMapping || !shownStride)return;\n'
G1N = ('+        static unsigned shotTold;const bool shotSay=shotTold<6;if(shotSay)shotTold++;  // fuxi 12-04 (bb138) diagnostic\n'
       '+        if(shotSay)printf("fuxi shot: scaled %d on %d boot %d shown %d map %d stride %u\\n",int(gScaled),int(directOn),int(directBoot),int(shownSlot),bootMapping?1:0,unsigned(shownStride));\n'
       + G1)
G2 = '         if(!source || PE_current_console(&video) || video.v_baseAddr!=bootMapping->getPhysicalAddress() || video.v_width!=width || video.v_height!=height)return;\n'
G2N = ('-' + G2[1:] +
       '+        const int shotCon=PE_current_console(&video);\n'
       '+        if(shotSay)printf("fuxi shot: source %d console %d base 0x%llx map 0x%llx console %lux%lu row %lu display %ux%u\\n",source?1:0,shotCon,\n'
       '+            (unsigned long long)video.v_baseAddr,(unsigned long long)bootMapping->getPhysicalAddress(),(unsigned long)video.v_width,(unsigned long)video.v_height,\n'
       '+            (unsigned long)video.v_rowBytes,width,height);\n'
       '+        if(!source || shotCon || video.v_baseAddr!=bootMapping->getPhysicalAddress() || video.v_width!=width || video.v_height!=height)return;\n'
       # trailing context: without it git apply anchors the hunk at end of file
       '         uint8_t *out=reinterpret_cast<uint8_t *>(bootMapping->getVirtualAddress());\n')

def recount(lines, idx):
    h = idx
    while not lines[h].startswith('@@'): h -= 1
    m = re.match(r'@@ -(\d+),(\d+) \+(\d+),(\d+) @@(.*)$', lines[h].rstrip('\n'))
    old = new = 0; j = h + 1
    while j < len(lines) and not lines[j].startswith(('@@', 'diff --git')):
        c = lines[j][:1]
        if c == ' ': old += 1; new += 1
        elif c == '-': old += 1
        elif c == '+': new += 1
        elif c != '\\': break
        j += 1
    lines[h] = f'@@ -{m.group(1)},{old} +{m.group(3)},{new} @@{m.group(5)}\n'
    return m.group(2), m.group(4), old, new

done = 0
for root in sys.argv[1:]:
    for p in sorted(Path(root).rglob('GopFramebuffer.patch')):
        if 'submodule-patches' not in p.parts: continue
        s = p.read_text()
        if '(bb138) diagnostic' in s: print(p, ': already'); done += 1; continue
        assert s.count(G1) == 1 and s.count(G2) == 1, (p, s.count(G1), s.count(G2))
        s = s.replace(G1, G1N, 1).replace(G2, G2N, 1)
        lines = s.splitlines(keepends=True)
        i = next(k for k, l in enumerate(lines) if '(bb138) diagnostic' in l)
        print(p, ': snapshot guards logged; hunk', recount(lines, i))
        p.write_text(''.join(lines)); done += 1
assert done, 'no GopFramebuffer.patch'
