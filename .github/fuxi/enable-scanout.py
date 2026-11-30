#!/usr/bin/env python3
"""enable-scanout.py BOARD_TOML [--vsync-fixed]

Turn on DPU direct scanout for fuxi, optionally pin the refresh rate, and free up kernel
command line headroom.

Background:
  * GopFramebuffer 19ef3a75 only takes the direct scanout path when the boot arg
    `sheng-dpu-scanout` is >= 2 (NativeLegacyDisplay.cpp:249). device/board.toml never
    set it, so every frame took the fallback copy path. Measured on bb61: enabling it
    moved the frame interval from 18-19 ms to 12-13 ms (53 -> 77-83 fps).
  * `getRefreshAttributes` publishes the panel rate only when `sheng-vsync` > 60, and
    only pins BOTH the minimum and maximum interval when `sheng-vsync-fixed=1`
    (NativeLegacyDisplay.cpp:507). Without it the render server still walks a 60 Hz step.

Usage:
    enable-scanout.py device/board.toml              # scanout only
    enable-scanout.py device/board.toml --vsync-fixed # scanout + pinned refresh

Dropped args (debug-only, 112 bytes): see DROPS.

Prints the resulting entry count so the CI log shows the command line budget.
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
FIXED = '  "sheng-vsync-fixed=1",\n'


def main():
    args = [a for a in sys.argv[1:] if not a.startswith('--')]
    want_fixed = '--vsync-fixed' in sys.argv
    if not args:
        print('usage: enable-scanout.py BOARD_TOML [--vsync-fixed]')
        return 1
    path = args[0]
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

    added = []
    if 'sheng-dpu-scanout' not in text:
        if VYSNC_ANCHOR in text:
            text = text.replace(VYSNC_ANCHOR, VYSNC_ANCHOR + SCANOUT, 1)
            added.append('sheng-dpu-scanout=2')
        else:
            print('enable-scanout: sheng-vsync=120 anchor missing, cannot insert scanout')
            return 2

    if want_fixed and 'sheng-vsync-fixed' not in text:
        if VYSNC_ANCHOR in text:
            text = text.replace(VYSNC_ANCHOR, VYSNC_ANCHOR + FIXED, 1)
            added.append('sheng-vsync-fixed=1')

    if text != original:
        open(path, 'w', encoding='utf-8').write(text)

    # rough budget: count characters inside the kernel_args array
    entries = text.count('  "')
    print(f'enable-scanout: dropped {len(dropped)} args')
    print(f'enable-scanout: added {added}')
    print(f'enable-scanout: kernel_args entries now ~{entries}')
    return 0


sys.exit(main())
