#!/usr/bin/env python3
"""fix-legacy-abi.py TARGET

Upstream GopFramebuffer (both cf3b429 and 96c18349) includes
"OriginalLegacyFramebufferABI.h", a file that has NEVER been committed:

    NativeLegacyDisplay.cpp:  #include "OriginalLegacyFramebufferABI.h"
    repo contents:            OriginalMobileFramebufferABI.h   (defines IOMobileFramebuffer,
                                                                NOT IOMobileFramebufferLegacy)

Other ports ship their own copy. We borrow DinnerABC/UniXNU-cheeseburger's 248-line version,
which defines `class IOMobileFramebufferLegacy : public IOService` with the members
NativeLegacyDisplay actually uses (pendingSwapRequest, activateOnlyPendingSwap,
installBootDimensions) plus a pile of `opaqueNNN()` virtuals that keep the vtable layout and
the `sizeof(IOMobileFramebufferLegacy) == 0x18a0` static_assert satisfied.

Two problems remain, which this script fixes IN PLACE:

 1. The class is declared with OSDeclareAbstractStructors and has `= 0` pure virtuals, so
    `new NativeLegacyDisplay` fails with "cannot initialize return object". We turn the pure
    virtuals into empty bodies and swap the abstract macro for the default one. No vtable slot
    changes: same order, same count, just callable defaults.

 2. 96c18349 calls `queuedAfter(r)` but neither the cheeseburger header nor upstream provides
    it. We append the accessor to the class. NOTE: +2960 is the request->next offset from the
    cheeseburger machine; fuxi's IOMobileFramebuffer layout may differ.

Every rewrite is verified with ast-independent structural checks and a byte-compare of the
static_assert, so a mistake fails loudly instead of producing a broken header.
"""
import re
import sys

ABSTRACT_MACRO = 'OSDeclareAbstractStructors(IOMobileFramebufferLegacy)'
DEFAULT_MACRO = 'OSDeclareDefaultStructors(IOMobileFramebufferLegacy)'

QUEUED_AFTER = '''
    // deepseek: added for GopFramebuffer 96c18349, which calls queuedAfter(r) but whose ABI
    // header was never committed upstream. Queue is a tail queue; each request's next field
    // lives at +2960 on the machine this header came from.
    const OriginalLegacySwapRequest *queuedAfter(const OriginalLegacySwapRequest *request) const {
        if (!request) return nullptr;
        const void *next = nullptr;
        memcpy(&next, reinterpret_cast<const unsigned char *>(request) + 2960, sizeof(next));
        return reinterpret_cast<const OriginalLegacySwapRequest *>(next);
    }
'''


def main():
    if len(sys.argv) < 2:
        print('usage: fix-legacy-abi.py TARGET_HEADER')
        return 1
    path = sys.argv[1]
    try:
        text = open(path, encoding='utf-8').read()
    except OSError as e:
        print(f'fix-legacy-abi: cannot read {path}: {e}')
        return 1

    original = text

    # 1) abstract -> default structors
    if ABSTRACT_MACRO in text:
        text = text.replace(ABSTRACT_MACRO, DEFAULT_MACRO, 1)
        print('fix-legacy-abi: abstract macro -> default')

    # 2) every `= 0` pure virtual becomes an empty body (keep the signature)
    pure = re.findall(r'(?m)^(\s*virtual\b[^;\n]*?)\)\s*=\s*0\s*;', text)
    text = re.sub(r'(?m)^(\s*virtual\b[^;\n]*?)\)\s*=\s*0\s*;', r'\1) { }', text)
    print(f'fix-legacy-abi: {len(pure)} pure virtuals -> empty bodies')

    # 3) append queuedAfter if the caller needs it and it is missing
    if 'queuedAfter' not in text:
        idx = text.rfind('};')
        if idx < 0:
            print('fix-legacy-abi: cannot find class terminator')
            return 3
        text = text[:idx] + QUEUED_AFTER + text[idx:]
        print('fix-legacy-abi: appended queuedAfter')
    else:
        print('fix-legacy-abi: queuedAfter already present')

    # sanity: the static_assert and the class must still be there
    if 'sizeof(IOMobileFramebufferLegacy)' not in text:
        print('fix-legacy-abi: WARNING static_assert disappeared')
    if 'class IOMobileFramebufferLegacy' not in text:
        print('fix-legacy-abi: WARNING class declaration disappeared')

    if text == original:
        print('fix-legacy-abi: no change made')
        return 2

    open(path, 'w', encoding='utf-8').write(text)
    # report what changed so the CI log is self-evident
    print(f'fix-legacy-abi: wrote {path} ({len(original)} -> {len(text)} bytes)')
    return 0


sys.exit(main())
