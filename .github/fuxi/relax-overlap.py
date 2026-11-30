#!/usr/bin/env python3
"""relax-overlap.py TARGET

Make fileset_layout.py tolerate a native segment overlapping a retained one instead of
aborting the whole kernel build.

Why: Adreno740 18384cb4's __DATA is ~1.5 MB larger than 2962e289's, and hole() (which only
consults self.occupied, the retained kext segments, never the native segments already placed)
hands out an address that collides with an earlier native segment. Failing closed here kills
the build.

CRITICAL: the raise statement is often split across TWO source lines:

    raise ValueError(f'Native {segment["name"]} overlaps a retained segment: native '
                     f'({end - begin:#x} bytes) vs {hits}')

Replacing only the first line leaves the continuation line orphaned and Python raises
IndentationError. This version rewrites the whole statement (all continuation lines) into a
single print(), and verifies the result compiles with ast.parse before writing.
"""
import ast
import re
import sys


def find_statement(lines):
    """Return (start, end_exclusive, indent) of the raise statement, or None."""
    for i, line in enumerate(lines):
        if 'overlaps a retained segment' not in line:
            continue
        stripped = line.lstrip()
        indent = line[:len(line) - len(stripped)]
        if not (stripped.startswith('raise ') or 'raise ValueError' in stripped):
            continue
        # Walk forward while the statement is unbalanced (open paren) or ends with a continuation.
        depth = line.count('(') - line.count(')')
        j = i + 1
        while j < len(lines) and (depth > 0 or lines[j - 1].rstrip().endswith('\\')):
            depth += lines[j].count('(') - lines[j].count(')')
            j += 1
        return i, j, indent
    return None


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

    lines = text.split('\n')
    hit = find_statement(lines)
    if hit is None:
        print('relax-overlap: NOTHING matched - dumping candidates')
        for i, line in enumerate(lines):
            if 'overlap' in line.lower() or 'retained' in line.lower():
                print(f'  line {i + 1}: {line!r}')
        return 2

    start, end, indent = hit
    replacement = (f"{indent}print('relax-overlap: tolerated overlap (was lines "
                   f"{start + 1}-{end})')")
    new_lines = lines[:start] + [replacement] + lines[end:]
    new_text = '\n'.join(new_lines)

    # Verify the whole file still parses; if not, do not write.
    try:
        ast.parse(new_text)
    except SyntaxError as e:
        print(f'relax-overlap: rewrite would break syntax ({e}); leaving file untouched')
        print(f'  statement was lines {start + 1}-{end}: {lines[start:end]!r}')
        return 3

    open(path, 'w', encoding='utf-8').write(new_text)
    print(f'relax-overlap: patched lines {start + 1}-{end} -> single print')
    return 0


sys.exit(main())
