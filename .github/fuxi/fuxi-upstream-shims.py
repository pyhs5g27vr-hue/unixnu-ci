#!/usr/bin/env python3
"""fuxi-upstream-shims.py ROOT...

bb78 finally reached the XNU link on the upstream track and failed with:

    Undefined symbols for architecture arm64e.kernel:
      "_arm64_platform_sleep_hook", referenced from ArmCpu::start(IOService*)
      "_armcpu_sgi_unexpected" (+ _core/_id/_mask), referenced from fuxiBatteryLog()
      "_native_gop_handoff_abandon", referenced from AGXDeviceUserClient::clientClose()

Why each one is missing -- and why the fix is small:

1. armcpu_sgi_unexpected*  Kerfand's unixnu/commits/drivers_ArmCpu/0001 (base 93a5030c)
   adds four counters to ArmCpu.cpp and turns the SGI panic into counting.  The upstream
   track stashes every drivers_* commit patch and pins ArmCpu to 5f370269, which has no
   such counters -> BatteryProbe.cpp's externs are undefined.  The 9-line change ports
   verbatim onto 5f370269 (same armcpu_spi_unhandled anchor, same panic line).

2. arm64_platform_sleep_hook  New in ArmCpu 5f370269 ("enable platform suspend with the
   board sleep hook").  ArmCpu.cpp declares it `weak_import` and *assigns* to it, and the
   comment says the storage belongs to a board XNU patch in osfmk/arm64/cpu.c -- a patch
   this tree does not carry.  Nothing defines it, so give ArmCpu its own storage
   (`= nullptr`).  There is no other definition anywhere, so no duplicate-symbol risk.

3. native_gop_handoff_abandon  Our a740 patch declares and calls it, but GopFramebuffer is
   pinned to 19ef3a75, which has no such symbol (it arrives in a newer Gop that we cannot
   take yet: build/xnu-prelink is the known upstream gap).  Make the declaration
   weak_import and guard the call, exactly like the neighbouring boot_log_export_put.

Idempotent.
"""
import pathlib
import sys

MARK = '# bb79: fuxi upstream track'

SLEEP_OLD = (
    'extern "C" void (*arm64_platform_sleep_hook) (boolean_t boot_cpu) __attribute__((weak_import));\n'
)
SLEEP_NEW = (
    '// ' + MARK + ' has no board ml_arm_sleep patch, so ArmCpu owns the storage\n'
    '// (it only ever assigns armcpuPlatformSleep to it; nothing else defines this symbol).\n'
    'extern "C" void (*arm64_platform_sleep_hook) (boolean_t boot_cpu) = nullptr;\n'
)

COUNTER_OLD = (
    'volatile uint32_t armcpu_spi_unhandled_id = 0;\n'
)
COUNTER_NEW = (
    'volatile uint32_t armcpu_spi_unhandled_id = 0;\n'
    '// ' + MARK + ': re-port of Kerfand drivers_ArmCpu/0001, whose base was 93a5030c.\n'
    '// A software-generated interrupt other than the IPI\'s SGI 0 panicked at idle after data\n'
    '// migration; count it, keep its INTID, the receiving core and ICC_IAR1\'s source bits.\n'
    'volatile uint64_t armcpu_sgi_unexpected = 0;\n'
    'volatile uint32_t armcpu_sgi_unexpected_id = 0, armcpu_sgi_unexpected_core = 0, armcpu_sgi_unexpected_mask = 0;\n'
)

IRQ_OLD = """        write32 (gDist, 0x180 + (intid / 32) * 4, 1U << (intid % 32));
      } else {
        panic ("ArmCpu: unexpected architectural IRQ %llu", id);
"""
IRQ_NEW = """        write32 (gDist, 0x180 + (intid / 32) * 4, 1U << (intid % 32));
      } else if (intid < 16) {
        // """ + MARK + """: count the stray SGI instead of panicking (2026-11-14
        // "unexpected architectural IRQ 2" at idle after data migration).
        armcpu_sgi_unexpected = armcpu_sgi_unexpected + 1;
        armcpu_sgi_unexpected_id = intid;
        armcpu_sgi_unexpected_core = logicalId;
        armcpu_sgi_unexpected_mask |= 1U << intid;
      } else {
        panic ("ArmCpu: unexpected architectural IRQ %llu", id);
"""

A740_DECL_OLD = 'extern "C" void native_gop_handoff_abandon(task_t task);\n'
A740_DECL_NEW = (
    '// ' + MARK + ': GopFramebuffer is pinned at 19ef3a75, which has no such symbol;\n'
    '// a newer Gop has it, but taking one needs build/xnu-prelink (known upstream gap).\n'
    'extern "C" void native_gop_handoff_abandon(task_t task) __attribute__((weak_import));\n'
)

A740_CALL_OLD = 'if(handoffTask_) {native_gop_handoff_abandon(handoffTask_);handoffTask_=TASK_NULL;}'
A740_CALL_NEW = ('if(handoffTask_) {if(native_gop_handoff_abandon) '
                 'native_gop_handoff_abandon(handoffTask_);handoffTask_=TASK_NULL;}')


def patch_armcpu(path):
    text = path.read_text(encoding='utf-8')
    if MARK in text:
        return 0
    orig = text
    for old, new in ((SLEEP_OLD, SLEEP_NEW), (COUNTER_OLD, COUNTER_NEW), (IRQ_OLD, IRQ_NEW)):
        if old not in text:
            print(f'bb79: anchor missing in {path}: {old.strip().splitlines()[0][:60]}')
            return 0
        text = text.replace(old, new, 1)
    path.write_text(text, encoding='utf-8')
    print(f'bb79: patched ArmCpu {path}')
    return 1


def patch_a740(path):
    text = path.read_text(encoding='utf-8')
    if 'native_gop_handoff_abandon(task_t task) __attribute__((weak_import))' in text:
        return 0
    if A740_DECL_OLD not in text:
        return 0
    text = text.replace(A740_DECL_OLD, A740_DECL_NEW, 1)
    if A740_CALL_OLD in text:
        text = text.replace(A740_CALL_OLD, A740_CALL_NEW, 1)
    else:
        print(f'bb79: call site not found in {path}, declaration only')
    path.write_text(text, encoding='utf-8')
    print(f'bb79: patched {path}')
    return 1


def main():
    if len(sys.argv) < 2:
        print('usage: fuxi-upstream-shims.py ROOT...')
        return 1
    n = 0
    for root in sys.argv[1:]:
        base = pathlib.Path(root)
        if not base.is_dir():
            continue
        for p in base.rglob('ArmCpu.cpp'):
            n += patch_armcpu(p)
        for p in base.rglob('NativeAdrenoPublish.cpp'):
            n += patch_a740(p)
    print(f'bb79: {n} file(s) patched')
    return 0


sys.exit(main())
