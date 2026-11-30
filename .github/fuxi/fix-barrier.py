#!/usr/bin/env python3
"""fix-barrier.py TARGET_WORKFLOW

Neutralise the MTLBarrierScopeRenderTargets shim so it stops hard-failing on AdrenoMetal
revisions that already carry upstream commit 8ae847d.

That commit replaced the API_UNAVAILABLE(ios) enum with
    static constexpr MTLBarrierScope kRenderTargetsScope = static_cast<MTLBarrierScope>(1u << 2);
so the anchor
    'MTLBarrierScopeBuffers|MTLBarrierScopeTextures|MTLBarrierScopeRenderTargets'
no longer exists and the old `assert s.count(old) == 1` aborted the whole build.

New behaviour:
  * anchor present  -> do the original substitution (older AdrenoMetal revisions)
  * anchor absent   -> print a line and leave the file untouched (upstream already fixed it)
and the trailing `assert 'MTLBarrierScopeRenderTargets' not in s` becomes a warning, not a
hard failure, so the build continues either way.

Idempotent: running twice reports "already relaxed".
"""
import sys


def main():
    if len(sys.argv) < 2:
        print('usage: fix-barrier.py TARGET')
        return 1
    path = sys.argv[1]
    text = open(path, encoding='utf-8').read()
    if 'barrier scope anchor missing' in text:
        print('fix-barrier: already relaxed')
        return 0

    lines = text.split('\n')
    out = []
    changed = 0
    i = 0
    while i < len(lines):
        line = lines[i]
        stripped = line.strip()
        indent = line[:len(line) - len(line.lstrip())]

        # 1) the hard assert on the anchor
        if stripped.startswith("assert s.count(old) == 1, ('barrier scope anchor'"):
            out.append(indent + 'if s.count(old) == 1:')
            out.append(indent + '    s = s.replace(old, new, 1); n += 1')
            out.append(indent + 'else:')
            out.append(indent + '    print("barrier scope anchor missing (upstream already has 8ae847d) - skipping")')
            changed += 1
            i += 1
            continue

        # 2) the unconditional replace that followed it (now redundant)
        if stripped.startswith("s = s.replace(old, 'MTLBarrierScopeBuffers|MTLBarrierScopeTextures|(MTLBarrierScope)(1 << 2)')"):
            changed += 1
            i += 1
            continue

        # 3) the hard assert on the result
        if stripped.startswith("assert 'MTLBarrierScopeRenderTargets' not in s"):
            out.append(indent + "if 'MTLBarrierScopeRenderTargets' in s:")
            out.append(indent + '    print("barrier scope text still present - leaving upstream value untouched")')
            changed += 1
            i += 1
            continue

        out.append(line)
        i += 1

    if changed == 0:
        print('fix-barrier: nothing matched')
        return 2
    open(path, 'w', encoding='utf-8').write('\n'.join(out))
    print(f'fix-barrier: rewrote {changed} statement(s)')
    return 0


sys.exit(main())
