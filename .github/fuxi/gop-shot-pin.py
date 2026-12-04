#!/usr/bin/env python3
"""gop-shot-pin.py GOPDIR : safe direct-scanout USB screenshot with slot pinning + gSnapshotLock
(port of UniXNU/GopFramebuffer fd3079e + 2b9c953 onto Kerfand's NativeLegacyDisplay.cpp, replacing bb146 gop-shot-cpp.py).
- gSnapshotLock guards gDirectDisplay registration, lookup in native_legacy_direct_snapshot(), and stop() teardown.
- snapshot() pins snapshotSlot=shownSlot and retains source & bootMapping under gSnapshotLock, then copies outside the lock.
- directSlot() skips snapshotSlot during eviction so a pinned surface cannot be unmapped/released mid-copy.
- usbShotCapture() calls native_legacy_direct_snapshot() before encoding the boot framebuffer. (Gemini 12-04, bb149)"""
import sys
from pathlib import Path

p = Path(sys.argv[1]) / 'NativeLegacyDisplay.cpp'
s = p.read_text()
if '(bb149)' in s:
    print(p, ': already')
    sys.exit(0)

rep = [
    ('#include <IOKit/IOLib.h>\n',
     '#include <IOKit/IOLib.h>\n#include <IOKit/IOLocks.h>\n'),

    ('extern "C" int qcom_usb_debug_set_screenshot_storage(void *,size_t) __attribute__((weak_import));\n',
     'extern "C" int qcom_usb_debug_set_screenshot_storage(void *,size_t) __attribute__((weak_import));\n'
     '// fuxi 12-04 (bb149): under direct scanout the boot memory is not on screen; snapshot() copies the pinned shown surface into it first\n'
     'extern "C" void native_legacy_direct_snapshot(void);\n'),

    ('    const UsbShot &s=*static_cast<const UsbShot *>(cookie);\n',
     '    const UsbShot &s=*static_cast<const UsbShot *>(cookie);\n'
     '    native_legacy_direct_snapshot();\n'),

    ('static NativeLegacyDisplay *gDirectDisplay=nullptr;\n',
     'static NativeLegacyDisplay *gDirectDisplay=nullptr;\n'
     'static IOLock *gSnapshotLock=nullptr;  // fuxi 12-04 (bb149): upstream 2b9c953/fd3079e snapshot lock\n'),

    ('    int shownSlot=-1,pendingSlot=-1;\n',
     '    int shownSlot=-1,pendingSlot=-1,snapshotSlot=-1;\n'),

    ('        directOn=true;gDirectDisplay=this;\n',
     '        if(!gSnapshotLock)gSnapshotLock=IOLockAlloc();\n'
     '        if(gSnapshotLock)IOLockLock(gSnapshotLock);\n'
     '        directOn=true;gDirectDisplay=this;\n'
     '        if(gSnapshotLock)IOLockUnlock(gSnapshotLock);\n'),

    ('    void snapshot() {\n'
     '        if(gScaled || !directOn || directBoot || shownSlot<0 || !bootMapping || !shownStride)return;\n'
     '        IOMemoryDescriptor *source=directSlots[shownSlot].memory;\n'
     '        PE_Video video={};uint32_t width=0,height=0;getDisplayDimensions(&width,&height);\n'
     '        if(!source || PE_current_console(&video) || video.v_baseAddr!=bootMapping->getPhysicalAddress() || video.v_width!=width || video.v_height!=height)return;\n'
     '        uint8_t *out=reinterpret_cast<uint8_t *>(bootMapping->getVirtualAddress());\n'
     '        for(uint32_t y=0;y<height && uint64_t(y+1)*video.v_rowBytes<=bootMapping->getLength();++y)\n'
     '            if(source->readBytes(uint64_t(y)*shownStride,out+uint64_t(y)*video.v_rowBytes,uint64_t(width)*4)!=uint64_t(width)*4)return;\n'
     '    }\n',
     '    void snapshot() {\n'
     '        IOMemoryDescriptor *source=nullptr;\n'
     '        IOMemoryMap *bootMap=nullptr;\n'
     '        uint32_t stride=0;\n'
     '        int slot=-1;\n'
     '        if(gSnapshotLock)IOLockLock(gSnapshotLock);\n'
     '        if(!gScaled && directOn && !directBoot && shownSlot>=0 && bootMapping && shownStride && snapshotSlot<0) {\n'
     '            slot=shownSlot;\n'
     '            source=directSlots[slot].memory;\n'
     '            if(source) {\n'
     '                snapshotSlot=slot;\n'
     '                stride=shownStride;\n'
     '                bootMap=bootMapping;\n'
     '                source->retain();\n'
     '                bootMap->retain();\n'
     '            }\n'
     '        }\n'
     '        if(gSnapshotLock)IOLockUnlock(gSnapshotLock);\n'
     '        if(!source || !bootMap)return;\n'
     '        PE_Video video={};uint32_t width=0,height=0;getDisplayDimensions(&width,&height);\n'
     '        static unsigned shotTold;\n'
     '        if(shotTold<3){shotTold++;printf("fuxi shot: pin slot %d %ux%u stride %u\\n",slot,width,height,unsigned(stride));}\n'
     '        if(!PE_current_console(&video) && video.v_baseAddr==bootMap->getPhysicalAddress() && video.v_width==width && video.v_height==height) {\n'
     '            uint8_t *out=reinterpret_cast<uint8_t *>(bootMap->getVirtualAddress());\n'
     '            for(uint32_t y=0;y<height && uint64_t(y+1)*video.v_rowBytes<=bootMap->getLength();++y)\n'
     '                if(source->readBytes(uint64_t(y)*stride,out+uint64_t(y)*video.v_rowBytes,uint64_t(width)*4)!=uint64_t(width)*4)break;\n'
     '        }\n'
     '        if(gSnapshotLock)IOLockLock(gSnapshotLock);\n'
     '        if(snapshotSlot==slot)snapshotSlot=-1;\n'
     '        if(gSnapshotLock)IOLockUnlock(gSnapshotLock);\n'
     '        bootMap->release();\n'
     '        source->release();\n'
     '    }\n'),

    ('            if(int(k)==shownSlot || int(k)==pendingSlot)continue;\n',
     '            if(int(k)==shownSlot || int(k)==pendingSlot || int(k)==snapshotSlot)continue;\n'),

    ('        shownSlot=pendingSlot;pendingSlot=-1;\n',
     '        if(gSnapshotLock)IOLockLock(gSnapshotLock);\n'
     '        shownSlot=pendingSlot;pendingSlot=-1;\n'
     '        if(gSnapshotLock)IOLockUnlock(gSnapshotLock);\n'),

    ('        directOn=false;\n',
     '        if(gSnapshotLock)IOLockLock(gSnapshotLock);\n'
     '        if(gDirectDisplay==this)gDirectDisplay=nullptr;\n'
     '        directOn=false;\n'
     '        if(gSnapshotLock)IOLockUnlock(gSnapshotLock);\n'),

    ('extern "C" void native_legacy_direct_snapshot(void) {if(gDirectDisplay)gDirectDisplay->snapshot();}\n',
     'extern "C" void native_legacy_direct_snapshot(void) {\n'
     '    NativeLegacyDisplay *d=nullptr;\n'
     '    if(gSnapshotLock)IOLockLock(gSnapshotLock);\n'
     '    d=gDirectDisplay;\n'
     '    if(d)d->retain();\n'
     '    if(gSnapshotLock)IOLockUnlock(gSnapshotLock);\n'
     '    if(d){d->snapshot();d->release();}\n'
     '}\n'),
]

for old, new in rep:
    assert s.count(old) == 1, (old[:75], s.count(old))
    s = s.replace(old, new, 1)

p.write_text(s)
print(p, ': bb149 snapshotPin + gSnapshotLock applied')
