#!/usr/bin/env python3
"""gop-shot-cpp.py GOPDIR : the USB screenshot shows the real screen under direct scanout, patched in the Gop source that is built.
bb137/bb138 edited device/ios17/submodule-patches/GopFramebuffer.patch, which the grandslam build does not apply: the Gop built is
UniXNU/drivers/GopFramebuffer + Kerfand's commit series (0001 holds usbShotCapture and snapshot()), reset by fix-direct-scanout.py.
So the call goes into that NativeLegacyDisplay.cpp: usbShotCapture() first calls native_legacy_direct_snapshot(), which copies the
surface on screen into the boot memory the shot reads (returns at once when direct scanout is off; boot-ci-shot 11-20 did this).
snapshot() also prints its guard values on the first 6 calls, so a shot that is still stale says why. (Claude 12-04, bb146)"""
import sys
from pathlib import Path

p = Path(sys.argv[1]) / 'NativeLegacyDisplay.cpp'
s = p.read_text()
if '(bb146)' in s:
    print(p, ': already'); sys.exit(0)
rep = [
 ('extern "C" int qcom_usb_debug_set_screenshot_storage(void *,size_t) __attribute__((weak_import));\n',
  'extern "C" int qcom_usb_debug_set_screenshot_storage(void *,size_t) __attribute__((weak_import));\n'
  '// fuxi 12-04 (bb146): under direct scanout the boot memory is not on screen; snapshot() copies the shown surface into it first\n'
  'extern "C" void native_legacy_direct_snapshot(void);\n'),
 ('    const UsbShot &s=*static_cast<const UsbShot *>(cookie);\n',
  '    const UsbShot &s=*static_cast<const UsbShot *>(cookie);\n'
  '    native_legacy_direct_snapshot();\n'),
 ('        if(gScaled || !directOn || directBoot || shownSlot<0 || !bootMapping || !shownStride)return;\n',
  '        static unsigned shotTold;const bool shotSay=shotTold<6;if(shotSay)shotTold++;  // fuxi 12-04 (bb146) diagnostic\n'
  '        if(shotSay)printf("fuxi shot: scaled %d on %d boot %d shown %d map %d stride %u\\n",int(gScaled),int(directOn),int(directBoot),int(shownSlot),bootMapping?1:0,unsigned(shownStride));\n'
  '        if(gScaled || !directOn || directBoot || shownSlot<0 || !bootMapping || !shownStride)return;\n'),
 ('        if(!source || PE_current_console(&video) || video.v_baseAddr!=bootMapping->getPhysicalAddress() || video.v_width!=width || video.v_height!=height)return;\n',
  '        const int shotCon=PE_current_console(&video);\n'
  '        if(shotSay)printf("fuxi shot: source %d console %d base 0x%llx map 0x%llx console %lux%lu row %lu display %ux%u\\n",source?1:0,shotCon,\n'
  '            (unsigned long long)video.v_baseAddr,(unsigned long long)bootMapping->getPhysicalAddress(),(unsigned long)video.v_width,(unsigned long)video.v_height,\n'
  '            (unsigned long)video.v_rowBytes,width,height);\n'
  '        if(!source || shotCon || video.v_baseAddr!=bootMapping->getPhysicalAddress() || video.v_width!=width || video.v_height!=height)return;\n'),
]
for old, new in rep:
    assert s.count(old) == 1, (old[:70], s.count(old))
    s = s.replace(old, new, 1)
p.write_text(s)
print(p, ': usbShotCapture snapshots the direct scanout first; snapshot() guards logged')
