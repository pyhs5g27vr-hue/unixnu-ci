#!/usr/bin/env python3
"""aes-abi-guard.py DIR...

Make the Kerfand-era build-arm-driver.py tolerant of upstream SoftwareAES.

The old arm64e fix rewrites OriginalAESABI.h:

    own = '  virtual const char *getAlgorithmName();\\n'
    if header.count(parent) != 1 or header.count(own) != 1:
        raise SystemExit('OriginalAESABI.h: getAlgorithmName/IOCryptoAccelerator anchors changed')

Upstream SoftwareAES e060206 ships that same arm64e ABI in the header itself, behind
NATIVE_AES_DARWIN26, so `own` matches twice and the guard fires:

    == kernel: archive-05-build-arm-driver
    OriginalAESABI.h: getAlgorithmName/IOCryptoAccelerator anchors changed
    unixnu: python3 failed (1)

NATIVE_AES_DARWIN26 appears only in OriginalAESABI.h (zero hits in NativeAES.cpp), so
forcing that preprocessor branch produces exactly the declarations the old rewrite built
and changes nothing else.  The baseline header has no such switch and keeps the original
path byte-identical.  Idempotent; safe to run on any tree.
"""
import pathlib
import sys

MARK = '# bb78: upstream SoftwareAES e060206'

OLD = """    header = (source.with_name('OriginalAESABI.h')).read_text()
    parent = '  OSDeclareDefaultStructors(IOCryptoAccelerator)\\n'
    own = '  virtual const char *getAlgorithmName();\\n'
    if header.count(parent) != 1 or header.count(own) != 1:
        raise SystemExit('OriginalAESABI.h: getAlgorithmName/IOCryptoAccelerator anchors changed')
    header = header.replace(own, '  const char *getAlgorithmName() override;\\n')
    header = header.replace(parent, parent + 'public:\\n  virtual const char *getAlgorithmName();\\n')
"""

NEW = """    header = (source.with_name('OriginalAESABI.h')).read_text()
    parent = '  OSDeclareDefaultStructors(IOCryptoAccelerator)\\n'
    own = '  virtual const char *getAlgorithmName();\\n'
    """ + MARK + """ carries this arm64e ABI in the header
    # itself, behind NATIVE_AES_DARWIN26 (that macro appears nowhere else, not in
    # NativeAES.cpp), so `own` now matches twice and the old guard fired.  Force that
    # branch instead of rewriting the classes: same declarations, nothing else touched.
    if 'NATIVE_AES_DARWIN26' in header:
        header = header.replace('#if defined(NATIVE_AES_DARWIN26) && NATIVE_AES_DARWIN26', '#if 1')
    else:
        if header.count(parent) != 1 or header.count(own) != 1:
            raise SystemExit('OriginalAESABI.h: getAlgorithmName/IOCryptoAccelerator anchors changed')
        header = header.replace(own, '  const char *getAlgorithmName() override;\\n')
        header = header.replace(parent, parent + 'public:\\n  virtual const char *getAlgorithmName();\\n')
"""


def main():
    if len(sys.argv) < 2:
        print('usage: aes-abi-guard.py DIR...')
        return 1
    total = patched = 0
    for root in sys.argv[1:]:
        base = pathlib.Path(root)
        if not base.is_dir():
            continue
        for path in base.rglob('build-arm-driver.py'):
            total += 1
            try:
                text = path.read_text(encoding='utf-8')
            except (UnicodeDecodeError, OSError):
                continue
            if MARK in text or OLD not in text:
                continue
            path.write_text(text.replace(OLD, NEW, 1), encoding='utf-8')
            patched += 1
            print(f'bb78: patched {path}')
    print(f'bb78: {patched} of {total} build-arm-driver.py patched')
    return 0


sys.exit(main())
