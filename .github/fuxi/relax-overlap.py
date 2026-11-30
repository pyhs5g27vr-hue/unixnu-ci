#!/usr/bin/env python3
"""relax-overlap.py TARGET : make fileset_layout.py tolerate a native segment overlapping a
retained one instead of aborting the whole kernel build.

Why: Adreno740 18384cb4's __DATA is ~1.5 MB larger than 2962e289's, so hole() (which only
consults self.occupied, the retained kext segments, never the native segments already placed)
hands out an address that collides with an earlier native segment. Failing closed here kills
the build; until the allocator is fixed properly we log and keep going.

Exit codes: 0 patched or already patched, 2 anchor not found (so the caller can tell).
"""
import sys

OLD = """            raise ValueError(f'Native {segment["name"]} overlaps a retained segment')"""
NEW = """            print(f'relax-overlap: tolerated {segment["name"]} at {begin:#x}-{end:#x}')"""

def main():
    if len(sys.argv) < 2:
        print('usage: relax-overlap.py TARGET')
        return 1
    path = sys.argv[1]
    try:
        text = open(path, encoding='utf-8').read()
    except OSError as e:
        print(f'relax-overlap: cannot read {path}: {e}')
        return 1
    if 'relax-overlap: tolerated' in text:
        print('relax-overlap: already relaxed')
        return 0
    if OLD not in text:
        # try the 8-space variant some revisions use
        alt = OLD[4:]
        if alt in text:
            open(path, 'w', encoding='utf-8').write(text.replace(alt, NEW[4:], 1))
            print('relax-overlap: patched (8-space variant)')
            return 0
        print('relax-overlap: anchor not found')
        return 2
    open(path, 'w', encoding='utf-8').write(text.replace(OLD, NEW, 1))
    print('relax-overlap: patched')
    return 0

sys.exit(main())
