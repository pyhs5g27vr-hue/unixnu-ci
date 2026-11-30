#!/usr/bin/env python3
"""enable-scanout.py BOARD_TOML

Turn on DPU direct scanout for fuxi and free up kernel command line headroom.

Background: GopFramebuffer 19ef3a75 (the version fuxi ships) only takes the direct
scanout path when the boot arg `sheng-dpu-scanout` is >= 2:

    // NativeLegacyDisplay.cpp:249
    PE_parse_boot_argn("sheng-dpu-scanout", &mode, sizeof(mode));
    if (mode < 2 || ... ) return;

But device/board.toml never sets it (it only carries the older `sheng-dpu=3`), so every
frame takes the fallback copy path. That is where `copy wait 13-21 ms` comes from: the
driver copies a full 1080x2400 BGRA frame instead of letting the DPU fetch the surface
directly.

This script:
  1. drops five debug-only args to keep the 1000-byte limit satisfied
       offline-key-events=1        (debug)
       offline-legacy-validate=1   (validation probe)
       offline-legacy-transfer=1   (transfer experiment)
       kt_fixed_zones=120          (debug)
       qcom-usb-debug=1            (debug)
  2. inserts "sheng-dpu-scanout=2" right after "sheng-vsync=120" so the display
     knobs stay grouped

It is idempotent and prints the resulting kernel_args count.
"""
import sys

DROPS = [
    'offline-key-events=1',
    'offline-legacy-validate=1',
    'offline-legacy-transfer=1',
    'kt_fixed_zones=120',
    'qcom-usb-debug=1',
]
VYSNC_ANCHOR = '  "sheng-vsync=120",\n'
SCANOUT = '  "sheng-dpu-scanout=2",\n'


def main():
    if len(sys.argv) < 2:
        print('usage: enable-scanout.py BOARD_TOML')
        return 1
    path = sys.argv[1]
    try:
        text = open(path, encoding='utf-8').read()
    except OSError as e:
        print(f'enable-scanout: cannot read {path}: {e}')
        return 1

    original = text
    dropped = []
    for arg in DROPS:
        line = '  "' + arg + '",\n'
        if line in text:
            text = text.replace(line, '', 1)
            dropped.append(arg)

    added = False
    if 'sheng-dpu-scanout' not in text:
        if VYSNC_ANCHOR in text:
            text = text.replace(VYSNC_ANCHOR, VYSNC_ANCHOR + SCANOUT, 1)
            added = True
        else:
            print('enable-scanout: sheng-vsync=120 anchor missing, cannot insert scanout')
            return 2

    if text != original:
        open(path, 'w', encoding='utf-8').write(text)

    count = text.count('  "')
    print(f'enable-scanout: dropped {len(dropped)} args {dropped}')
    print(f'enable-scanout: scanout added = {added}')
    print(f'enable-scanout: kernel_args entries now ~{count}')
    return 0


sys.exit(main())
