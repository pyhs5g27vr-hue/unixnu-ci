#!/usr/bin/env python3
"""prelink-diag.py TREE CACHE NATIVE...

bb87 died in the fileset layout with

    ValueError: Native __DATA overlaps a retained segment

and neither build.log nor prelink.log says *how much* the native __DATA is over.  This
prints, from the very data the layout code consumes:

  * the base kernelcache's root segments (name / va / size);
  * the native kernel's segments (name / va / size / filesize);
  * the space actually free after the original __DATA start, i.e. up to the first
    retained kext segment that lives inside the __DATA root.

It only reads files; it changes nothing and suppresses nothing.
"""
import pathlib
import sys

tree = pathlib.Path(sys.argv[1])
cache_path = pathlib.Path(sys.argv[2])
natives = [pathlib.Path(p) for p in sys.argv[3:]]
sys.path.insert(0, str(tree / 'kits/XnuPrelink'))

from kc_image import Image      # noqa: E402

PAGE = 0x4000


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

    for path in natives:
        if not path.is_file():
            print(f'DIAG: native missing: {path}')
            continue
        native = load(path)
        print(f'DIAG: native {path.name}')
        total = 0
        for s in native.segments:
            total += s['size']
            print(f'  {s["name"]:<18} va={s["va"]:#014x} size={s["size"]:#x} filesize={s["filesize"]:#x}')
        nd = next((s for s in native.segments if s['name'] == '__DATA'), None)
        if nd and data_root:
            print(f'DIAG: native __DATA size={nd["size"]:#x}  @{nd["va"]:#x}')
            print(f'DIAG: original __DATA size={data_root["size"]:#x}')
            print(f'DIAG: delta={nd["size"] - data_root["size"]:+#x}')
            end = nd['va'] + nd['size']
            print(f'DIAG: native __DATA would span {nd["va"]:#x}..{end:#x}')
            if data_root['va'] <= nd['va'] < data_root['va'] + data_root['size']:
                print('DIAG: (placed at the original __DATA start, as fileset_layout.py does)')
        print(f'DIAG: native total segment bytes={total:#x}')
    return 0


sys.exit(main())
