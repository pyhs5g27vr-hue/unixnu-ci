#!/usr/bin/env python3
"""fuxi-data-trim.py ROOT... [--apply]  -- reclaim 48-64 KiB of native __DATA

bb91 measured the fileset layout: native __DATA is 0x174000 but only 0x16c000 fits before
the first retained kext (com.apple.AGXFirmwareKextG15PRTBuddy), so emission stops with

    ValueError: Native __DATA overlaps a retained segment

We need more than the 32 KiB minimum: abandonIfClient's clientTask member and the coreduetd
sampler are still to come.  Target 48-64 KiB, from our own zero-fill diagnostic buffers.

The ranking (nm address differencing -- Mach-O has no symbol size) named:
    _pixels_static 16,020 / gSubmit 16,056 / gClient 12,448 /
    native_ufs_store_gpt_check.entries 16,384 / native_lookup_log 10,752

plus the boot-log tables that never fit the single-dimension pattern:
    props[7168] profile[6144] timeline[4096] dump[4096]
    rows[32][120] rows[48][120] banner[49][120] hot[16][120] cached[2500] io[1300]

Prints every edit with the bytes it saves, and a scan count so "found nothing" is visible.
Only shrinks whitelisted arrays; never touches the layout code and never suppresses a raise.
"""
import argparse
import pathlib
import re
import sys

# name -> target element count (1-D arrays) ; for N-D the largest first dimension that
# keeps the total at or below the target is chosen.
TARGETS = {
    'props': 1024,
    'profile': 1024,
    'timeline': 512,
    'dump': 512,
    'pixels_static': 2048,
    'native_lookup_log': 1024,
    'policy': 512,
    'cached': 512,
    'io': 128,
    'rows': 480,                     # 4 x 120
    'hot': 240,                      # 2 x 120
    'boot_progress_banner_text': 1920,   # 16 x 120
    'boot_progress_page_text': 1920,
    'boot_progress_rows': 480,
    'boot_process_rows': 480,
    'boot_ui_trace_rows': 480,
    'native_touch_rows': 480,
}

NAME_RE = re.compile(r'\b(?P<name>%s)\s*\[\s*(?P<n>[0-9]{2,})\s*\](?:\s*\[\s*(?P<m>[0-9]{2,})\s*\])?'
                     % '|'.join(sorted(TARGETS, key=len, reverse=True)))


def scan(path, apply_edits):
    text = path.read_text(errors='replace')
    edits = []
    for m in NAME_RE.finditer(text):
        name = m.group('name')
        n = int(m.group('n'))
        mdim = int(m.group('m') or 1)
        elems = n * mdim
        target = TARGETS[name]
        if elems <= target:
            continue
        head = text[max(0, m.start() - 40):m.start()]
        if '*' in head[-12:]:
            continue
        new_n = max(1, target // mdim)
        if new_n >= n:
            continue
        edits.append((name, n, mdim, new_n, m.start(), m.end()))
    if not edits:
        return None
    saved = sum((n - new_n) * mdim for _, n, mdim, new_n, _, _ in edits)
    if apply_edits:
        for name, n, mdim, new_n, s, e in sorted(edits, key=lambda x: -x[4]):
            span = text[s:e]
            text = text[:s] + span.replace(f'[{n}]', f'[{new_n}]', 1) + text[e:]
        path.write_text(text, errors='replace')
    return saved, edits


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('roots', nargs='+')
    ap.add_argument('--apply', action='store_true')
    args = ap.parse_args()

    total = 0
    scanned = 0
    for root in args.roots:
        base = pathlib.Path(root)
        if not base.is_dir():
            print(f'trim: skipping {root} (not a directory)')
            continue
        for path in base.rglob('*'):
            if path.suffix not in ('.c', '.h', '.cpp', '.mm'):
                continue
            scanned += 1
            try:
                got = scan(path, args.apply)
            except OSError:
                continue
            if not got:
                continue
            saved, edits = got
            total += saved
            for name, n, mdim, new_n, _, _ in edits:
                dims = f'[{n}]' if mdim == 1 else f'[{n}][{mdim}]'
                newdims = f'[{new_n}]' if mdim == 1 else f'[{new_n}][{mdim}]'
                verb = 'shrank' if args.apply else 'found'
                print(f'trim: {verb} {path.name}: {name}{dims} -> {newdims}  saves {(n-new_n)*mdim} B')
    verb = 'reclaimed' if args.apply else 'available'
    print(f'trim: scanned {scanned} source files, {total} bytes {verb}'
          f'{"" if args.apply else " (dry run; pass --apply)"}')
    return 0


sys.exit(main())
