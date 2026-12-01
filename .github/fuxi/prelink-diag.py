#!/usr/bin/env python3
"""prelink-diag.py TREE CACHE NATIVE...

Read-only diagnostics for the fileset layout failure

    ValueError: Native __DATA overlaps a retained segment     (fileset_layout.py:248)

It prints what the layout code consumes, and ranks the native __DATA symbols so the bytes
to trim can be named:

  * base-cache roots, native segments, native section bytes per segment;
  * the native __DATA size against the original __DATA root, and how far it is over the
    room before the first retained kext segment;
  * the retained kext segments sitting inside the __DATA root;
  * **__DATA symbol ranking by address differencing** -- Mach-O nlist_64 has no size field,
    so `nm -S` and `objdump --macho --syms` both report 0.  Sorting symbols by address and
    taking `next_addr - this_addr` gives the real footprint, which is what actually needs to
    shrink.  Undefined/absolute entries are skipped and the tail is clamped to the segment
    end.

Nothing here changes or suppresses anything.
"""
import pathlib
import re
import subprocess
import sys

tree = pathlib.Path(sys.argv[1])
cache_path = pathlib.Path(sys.argv[2])
natives = [pathlib.Path(p) for p in sys.argv[3:]]
sys.path.insert(0, str(tree / 'kits/XnuPrelink'))

from kc_image import Image      # noqa: E402

HEX = re.compile(r'^([0-9a-fA-F]{8,16})\s+(\S)\s+(.+)$')


def load(path):
    return Image(path.read_bytes())


def rank_symbols(binary, lo, hi, limit=25):
    """Symbols inside [lo,hi) ranked by the address gap to the next symbol."""
    r = subprocess.run(['xcrun', 'llvm-nm', '-n', str(binary)],
                       capture_output=True, text=True)
    if r.returncode != 0 or not r.stdout.strip():
        print(f'DIAG: nm failed for {binary}: {r.stderr.strip()[:120]}')
        return
    syms = []
    for line in r.stdout.splitlines():
        m = HEX.match(line.strip())
        if not m:
            continue
        addr, kind, name = int(m.group(1), 16), m.group(2), m.group(3).strip()
        if kind in ('U', 'u', 'A', 'a'):
            continue
        if lo <= addr < hi:
            syms.append((addr, kind, name))
    syms.sort()
    gaps = []
    for i, (addr, kind, name) in enumerate(syms):
        nxt = syms[i + 1][0] if i + 1 < len(syms) else hi
        gaps.append((nxt - addr, kind, addr, name))
    gaps.sort(reverse=True)
    print(f'DIAG: __DATA symbols ranked by address gap (top {limit} of {len(gaps)})')
    for size, kind, addr, name in gaps[:limit]:
        print(f'  {size:>8}  {kind}  {addr:#012x}  {name}')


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
        for begin, end, name, segname in blocked[:10]:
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

        data_sects = [s for s in native.sections if s['segment'] == '__DATA']
        if data_sects:
            print('DIAG: native __DATA sections')
            for sect in sorted(data_sects, key=lambda s: -s['size']):
                print(f'  __DATA,{sect["name"]:<24} {sect["size"]:#x}')

        nd = next((s for s in native.segments if s['name'] == '__DATA'), None)
        if nd:
            if data_root:
                print(f'DIAG: native __DATA size={nd["size"]:#x}  original={data_root["size"]:#x}  '
                      f'delta={nd["size"] - data_root["size"]:+#x}')
            if blocked:
                room = blocked[0][0] - data_root['va']
                print(f'DIAG: room before the first retained segment={room:#x}  '
                      f'over_by={nd["size"] - room:+#x}')
            rank_symbols(path, nd['va'], nd['va'] + nd['size'])
    return 0


sys.exit(main())
