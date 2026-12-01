#!/usr/bin/env python3
"""fuxi-upstream-shims.py ROOT...

Adapter between the fuxi bring-up and the UniXNU upstream pins.  Every fix is applied
independently and is idempotent (each replacement removes its own anchor).

1. armcpu_sgi_unexpected*  Kerfand's unixnu/commits/drivers_ArmCpu/0001 (base 93a5030c)
   adds four counters and turns the stray-SGI panic into counting.  The upstream track
   stashes every drivers_* patch and pins ArmCpu 5f370269, which has no such counters,
   so BatteryProbe.cpp's externs go undefined.  Re-port the 9 lines.

2. arm64_platform_sleep_hook  New in 5f370269 ("enable platform suspend with the board
   sleep hook"): ArmCpu.cpp declares it weak_import and *assigns* to it, while the storage
   belongs to a board XNU patch in osfml/arm64/cpu.c that this tree does not carry.
   Nothing else defines it, so give ArmCpu the storage.

3. ...and then `&arm64_platform_sleep_hook` stops being a weak-import test and becomes
   "address of an object", which clang rejects under -Werror,-Wpointer-bool-conversion:
       ArmCpu.cpp:607:24: error: address of 'arm64_platform_sleep_hook' will always
       evaluate to 'true' [-Werror,-Wpointer-bool-conversion]
   Drop the term; the condition was always true anyway.

4. native_gop_handoff_abandon  Our a740 port declares and calls it, but GopFramebuffer is
   pinned at 19ef3a75, which has no such symbol (it is a fuxi addition in Kerfand's
   drivers_GopFramebuffer/0001, not an upstream one -- 96c18349 does not have it either).
   Make the declaration weak_import and guard the call, like the neighbouring
   boot_log_export_put.
"""
import pathlib
import sys

MARK = '# bb82: the hook is defined here'

SLEEP_DECL_OLD = (
    'extern "C" void (*arm64_platform_sleep_hook) (boolean_t boot_cpu) __attribute__((weak_import));\n'
)
SLEEP_DECL_NEW = (
    '// bb79: the upstream track has no board ml_arm_sleep patch, so ArmCpu owns the storage\n'
    '// (it only ever assigns armcpuPlatformSleep to it; nothing else defines this symbol).\n'
    'extern "C" void (*arm64_platform_sleep_hook) (boolean_t boot_cpu) = nullptr;\n'
)

SLEEP_COND_OLD = '    if (sleep == 1 && &arm64_platform_sleep_hook && !skipGic && psciConduit (&gSleepHvc)) {\n'
SLEEP_COND_NEW = (
    '    ' + MARK + ' (not weak_import), so &hook was always true and\n'
    '    // -Werror,-Wpointer-bool-conversion rejected it.  Keep the original always-true intent.\n'
    '    if (sleep == 1 && !skipGic && psciConduit (&gSleepHvc)) {\n'
)

COUNTER_OLD = 'volatile uint32_t armcpu_spi_unhandled_id = 0;\n'
COUNTER_NEW = (
    'volatile uint32_t armcpu_spi_unhandled_id = 0;\n'
    '// bb79: re-port of Kerfand drivers_ArmCpu/0001, whose base was 93a5030c.  A software\n'
    '// generated interrupt other than the IPI\'s SGI 0 panicked at idle after data migration;\n'
    '// count it, keep its INTID, the receiving core and ICC_IAR1\'s source bits.\n'
    'volatile uint64_t armcpu_sgi_unexpected = 0;\n'
    'volatile uint32_t armcpu_sgi_unexpected_id = 0, armcpu_sgi_unexpected_core = 0, armcpu_sgi_unexpected_mask = 0;\n'
)

IRQ_OLD = """        write32 (gDist, 0x180 + (intid / 32) * 4, 1U << (intid % 32));
      } else {
        panic ("ArmCpu: unexpected architectural IRQ %llu", id);
"""
IRQ_NEW = """        write32 (gDist, 0x180 + (intid / 32) * 4, 1U << (intid % 32));
      } else if (intid < 16) {
        // bb79: count the stray SGI instead of panicking (2026-11-14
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
    '// bb79: GopFramebuffer is pinned at 19ef3a75, which has no such symbol; it is a fuxi\n'
    '// addition in Kerfand drivers_GopFramebuffer/0001, not upstream (96c18349 lacks it too).\n'
    'extern "C" void native_gop_handoff_abandon(task_t task) __attribute__((weak_import));\n'
)
A740_CALL_OLD = 'if(handoffTask_) {native_gop_handoff_abandon(handoffTask_);handoffTask_=TASK_NULL;}'
A740_CALL_NEW = ('if(handoffTask_) {if(native_gop_handoff_abandon) '
                 'native_gop_handoff_abandon(handoffTask_);handoffTask_=TASK_NULL;}')

ARMcpu_EDITS = (
    (SLEEP_DECL_OLD, SLEEP_DECL_NEW, 'sleep decl'),
    (SLEEP_COND_OLD, SLEEP_COND_NEW, 'sleep cond'),
    (COUNTER_OLD, COUNTER_NEW, 'sgi counters'),
    (IRQ_OLD, IRQ_NEW, 'stray sgi'),
)


def patch_armcpu(path):
    text = path.read_text(encoding='utf-8')
    # The counter edit inserts *after* its anchor, so the anchor survives and a second run
    # would duplicate the block.  Skip it once the counters are already there.
    edits = tuple(e for e in ARMcpu_EDITS
                  if not (e[2] == 'sgi counters' and 'volatile uint64_t armcpu_sgi_unexpected' in text))
    hits = 0
    for old, new, tag in edits:
        if old in text:
            text = text.replace(old, new, 1)
            hits += 1
    if hits:
        path.write_text(text, encoding='utf-8')
        print(f'bb79: patched ArmCpu {path} ({hits} edits)')
    return 1 if hits else 0


def patch_a740(path):
    text = path.read_text(encoding='utf-8')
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
            print(f'bb79: skipping {root} (not a directory)')
            continue
        for p in base.rglob('ArmCpu.cpp'):
            n += patch_armcpu(p)
        for p in base.rglob('NativeAdrenoPublish.cpp'):
            n += patch_a740(p)
    print(f'bb79: {n} file(s) patched')
    return 0


sys.exit(main())
