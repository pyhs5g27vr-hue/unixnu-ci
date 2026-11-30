#!/usr/bin/env python3
"""add-legacy-metaclass.py TARGET_CPP

Add the missing `OSDefineMetaClassAndStructors(IOMobileFramebufferLegacy, IOService)` right
above `OSDefineMetaClassAndStructors(NativeLegacyDisplay, IOMobileFramebufferLegacy)`.

Why: the borrowed OriginalLegacyFramebufferABI.h only declares IOMobileFramebufferLegacy via
OSDeclareAbstractStructors. Declaring a base class is not enough: without a matching
OSDefineMetaClass, that class has no OSMetaClass at all, so the derived
NativeLegacyDisplay (which does define its own metaclass) has a broken superclass chain and
clang refuses `return new NativeLegacyDisplay;` from a function returning IOService*.

Idempotent: reports "already present" on a second run.
"""
import sys

DERIVED = 'OSDefineMetaClassAndStructors(NativeLegacyDisplay,IOMobileFramebufferLegacy)'
BASE = 'OSDefineMetaClassAndStructors(IOMobileFramebufferLegacy,IOService)'
MARK = 'OSDefineMetaClassAndStructors(IOMobileFramebufferLegacy'


def main():
    if len(sys.argv) < 2:
        print('usage: add-legacy-metaclass.py TARGET_CPP')
        return 1
    path = sys.argv[1]
    try:
        text = open(path, encoding='utf-8').read()
    except OSError as e:
        print(f'add-legacy-metaclass: cannot read {path}: {e}')
        return 1

    if MARK in text:
        print('add-legacy-metaclass: already present')
        return 0
    if DERIVED not in text:
        print('add-legacy-metaclass: derived metaclass anchor not found')
        return 2

    text = text.replace(DERIVED, BASE + '\n' + DERIVED, 1)
    open(path, 'w', encoding='utf-8').write(text)
    print('add-legacy-metaclass: inserted base metaclass before NativeLegacyDisplay')
    return 0


sys.exit(main())
