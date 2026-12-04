#!/usr/bin/env python3
"""gop-shot-direct.py ROOT... : USB screenshots under direct scanout show the real screen again.

The GopFramebuffer submodule patch (device*/ios17/submodule-patches/GopFramebuffer.patch) registers usbShotCapture(), which reads
the GOP boot framebuffer. With direct scanout (sheng-dpu-scanout=2) the panel scans the flipped surface instead, so every shot was
black or an old boot picture (J1-bb127, 12-03 night). The same file already has snapshot() / native_legacy_direct_snapshot(), which
copies the surface on screen into the boot framebuffer and returns at once when direct scanout is off. The old ios17-kernel
workflow (boot-ci-shot, 11-20, verified on the phone) called it at capture time; grandslam lost that call when the screenshot moved
into the Gop patch. This inserts the call at the top of usbShotCapture() (plus a forward declaration) and fixes that hunk's count.
(Claude 12-04, bb137)"""
import re, sys
from pathlib import Path

DECL_ANCHOR = '+extern "C" int qcom_usb_debug_set_screenshot_storage(void *,size_t) __attribute__((weak_import));\n'
DECL_ADD = ('+// fuxi 12-04 (bb137): under direct scanout the boot framebuffer is not on screen; snapshot() copies the shown surface into it\n'
            '+// first (old ios17-kernel QUD direct mode, boot-ci-shot 11-20). Returns at once when direct scanout is off.\n'
            '+extern "C" void native_legacy_direct_snapshot(void);\n')
CALL_ANCHOR = '+    const UsbShot &s=*static_cast<const UsbShot *>(cookie);\n'
CALL_ADD = '+    native_legacy_direct_snapshot();\n'

def fix_hunk_counts(lines, idx):
    """recount the hunk that contains line idx"""
    h = idx
    while not lines[h].startswith('@@'): h -= 1
    m = re.match(r'@@ -(\d+),(\d+) \+(\d+),(\d+) @@(.*)$', lines[h].rstrip('\n'))
    assert m, lines[h]
    old = new = 0
    j = h + 1
    while j < len(lines) and not lines[j].startswith(('@@', 'diff --git')):
        c = lines[j][:1]
        if c == ' ': old += 1; new += 1
        elif c == '-': old += 1
        elif c == '+': new += 1
        elif c == '\\': pass
        else: break
        j += 1
    lines[h] = f'@@ -{m.group(1)},{old} +{m.group(3)},{new} @@{m.group(5)}\n'
    return int(m.group(4)), new

done = 0
for root in sys.argv[1:]:
    for p in sorted(Path(root).rglob('GopFramebuffer.patch')):
        if 'submodule-patches' not in p.parts: continue
        s = p.read_text()
        if 'fuxi 12-04 (bb137)' in s:
            print(p, ': already calls native_legacy_direct_snapshot at capture'); done += 1; continue
        assert s.count(DECL_ANCHOR) == 1 and s.count(CALL_ANCHOR) == 1, (p, s.count(DECL_ANCHOR), s.count(CALL_ANCHOR))
        assert 'int usbShotCapture(' in s and 'void snapshot()' in s, p
        s = s.replace(DECL_ANCHOR, DECL_ANCHOR + DECL_ADD, 1).replace(CALL_ANCHOR, CALL_ANCHOR + CALL_ADD, 1)
        lines = s.splitlines(keepends=True)
        i = next(k for k, l in enumerate(lines) if l == CALL_ADD)
        was, now = fix_hunk_counts(lines, i)
        p.write_text(''.join(lines)); done += 1
        print(f'{p}: usbShotCapture snapshots the direct scanout first; hunk +{was} -> +{now}')
assert done, 'no GopFramebuffer.patch with usbShotCapture found'
