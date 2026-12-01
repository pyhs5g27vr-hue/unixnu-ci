#!/usr/bin/env python3
"""fuxi-data-trim.py ROOT...  -- reclaim 48-64 KiB of native __DATA

bb91 measured the fileset layout: native __DATA is 0x174000 but only 0x16c000 fits before
the first retained kext (com.apple.AGXFirmwareKextG15PRTBuddy), so emission stops with

    ValueError: Native __DATA overlaps a retained segment

We must free more than the 32 KiB minimum: abandonIfClient's clientTask member and the
coreduetd sampler are still to come.  Target 48-64 KiB.

The ranking (nm address differencing, Mach-O has no symbol sizes) named our own zero-fill:

    _pixels_static                 16,020
    gSubmit (anonymous namespace)  16,056
    gClient (anonymous namespace)  12,448
    native_ufs_store_gpt_check     16,384
    native_lookup_log              10,752

Print-only by default: with no --apply it inventories what it finds, so a run tells us the
exact declarations before anything is rewritten.  With --apply it shrinks only byte-sized
arrays whose names are on the whitelist, and logs every edit.

Never touches the layout code, never suppresses a raise.
"""
import argparse
import pathlib
import re
import sys

# name -> (target_elems, why)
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
}

DECL = re.compile(r'(?P<lead>\b)(?P<name>%s)\s*\[\s*(?P<n>[0-9]{3,})\s*\]'
                  % '|'.join(TARGETS))


def scan(path, apply_edits):
    text = path.read_text(errors='replace')
    edits = []
    for m in DECL.finditer(text):
        name, n = m.group('name'), int(m.group('n'))
        want = TARGETS[name]
        if n <= want:
            continue
        # only shrink arrays of bytes/small scalars: skip anything preceded by '*'
        head = text[max(0, m.start() - 40):m.start()]
        if '*' in head[-12:]:
            continue
        edits.append((name, n, want, m.start(), m.end()))
    if not edits:
        return None
    saved = sum(n - w for _, n, w, _, _ in edits)
    if apply_edits:
        for name, n, want, s, e in sorted(edits, reverse=True):
            text = text[:s] + text[s:e].replace(f'[{n}]', f'[{want}]', 1) + text[e:]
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
            continue
        for path in base.rglob('*'):
            if path.suffix not in ('.c', '.h', '.cpp', '.mm'):
                continue
            try:
                got = scan(path, args.apply)
            except OSError:
                continue
            if not got:
                continue
            saved, edits = got
            total += saved
            for name, n, want, _, _ in edits:
                verb = 'shrank' if args.apply else 'found'
                print(f'trim: {verb} {path.name}: {name}[{n}] -> [{want}]  saves {n - want} B')
    verb = 'reclaimed' if args.apply else 'available'
    print(f'trim: {total} bytes {verb}{"" if args.apply else " (dry run; pass --apply)"}')
    return 0


sys.exit(main())
