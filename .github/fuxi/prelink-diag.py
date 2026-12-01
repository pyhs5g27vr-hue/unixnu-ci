#!/usr/bin/env python3
"""prelink-diag.py TREE CACHE NATIVE...

bb87 died in the fileset layout with

    ValueError: Native __DATA overlaps a retained segment     (fileset_layout.py:248)

and neither build.log nor prelink.log records any sizes, so the next attempt would have
been guesswork.  This prints exactly what the layout code consumes:

  * the base kernelcache's root segments and the native kernel's segments
  * the native __DATA size against the original __DATA root, and the delta
  * the native sections grouped by segment, then the largest sections, so it is obvious
    whether the growth sits in __DATA,__data, __DATA,__bss, __DATA,__common or elsewhere
  * every retained kext segment that lives inside the __DATA root and would block it

Read-only: it opens files, prints, and changes nothing.  The layout raise stays untouched.
"""
import pathlib
import sys

tree = pathlib.Path(sys.argv[1])
cache_path = pathlib.Path(sys.argv[2])
natives = [pathlib.Path(p) for p in sys.argv[3:]]
sys.path.insert(0, str(tree / 'kits/XnuPrelink'))

from kc_image import Image      # noqa: E402


def load(path):
    return Image(path.read_bytes())


def main():
    if not cache_path.is_file():
        print(f'DIAG: cache missing: {cache_path}')
        return 1
    cache = load(cache_path)
    print('DIAG: cache roots')
    for s in cache.segments:
        print(f'  {s["name"]:<18} va={s["va"]:#014x} size={s["size"]:#x} filesize={s["filesize"]:#x}')

    data_root = next((s for s in cache.segments if s['name'] == '__DATA'), None)
    if data_root:
        print(f'DIAG: __DATA root va={data_root["va"]:#x} size={data_root["size"]:#x} '
              f'end={data_root["va"] + data_root["size"]:#x}')

    # retained entries inside the __DATA root are what a grown native __DATA runs into
    blocked = []
    for name, (_, offset) in getattr(cache, 'entries', {}).items():
        if name == 'com.apple.kernel':
            continue
        try:
            entry = Image(cache.data, offset)
        except Exception:                                       # noqa: BLE001
            continue
        for seg in entry.segments:
            if not seg['size'] or seg['name'] == '__LINKEDIT':
                continue
            if data_root and data_root['va'] <= seg['va'] < data_root['va'] + data_root['size']:
                blocked.append((seg['va'], seg['va'] + seg['size'], name, seg['name']))
    if data_root:
        blocked.sort()
        print(f'DIAG: retained segments inside __DATA root: {len(blocked)}')
        for begin, end, name, segname in blocked[:12]:
            print(f'  {begin:#x}..{end:#x}  {name} {segname}')

    for path in natives:
        if not path.is_file():
            print(f'DIAG: native missing: {path}')
            continue
        native = load(path)
        print(f'DIAG: native {path.name}')
        for s in native.segments:
            print(f'  {s["name"]:<18} va={s["va"]:#014x} size={s["size"]:#x} '
                  f'filesize={s["filesize"]:#x}')

        by_seg = {}
        for sect in native.sections:
            by_seg[sect['segment']] = by_seg.get(sect['segment'], 0) + sect['size']
        print('DIAG: native section bytes by segment')
        for name, size in sorted(by_seg.items(), key=lambda kv: -kv[1]):
            print(f'  {name:<18} {size:#x}')

        print('DIAG: native largest sections')
        for sect in sorted(native.sections, key=lambda s: -s['size'])[:15]:
            print(f'  {sect["segment"]},{sect["name"]:<24} {sect["size"]:#x}')

        data_sects = [s for s in native.sections if s['segment'] == '__DATA']
        if data_sects:
            print('DIAG: native __DATA sections')
            for sect in sorted(data_sects, key=lambda s: -s['size']):
                print(f'  __DATA,{sect["name"]:<24} {sect["size"]:#x}')

        nd = next((s for s in native.segments if s['name'] == '__DATA'), None)
        if nd and data_root:
            print(f'DIAG: native __DATA size={nd["size"]:#x}  original={data_root["size"]:#x}  '
                  f'delta={nd["size"] - data_root["size"]:+#x}')
            if blocked:
                room = blocked[0][0] - data_root['va']
                print(f'DIAG: room before the first retained segment={room:#x}  '
                      f'over_by={nd["size"] - room:+#x}')
    return 0


sys.exit(main())
