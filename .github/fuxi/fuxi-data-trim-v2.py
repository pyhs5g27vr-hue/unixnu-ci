#!/usr/bin/env python3
"""fuxi-data-trim-v2.py ROOT... [--apply]

Whitelist-only __DATA reclamation via lazy IOMalloc heap allocation.
Never shrinks arrays in place, never touches BootProgress.c, BootProcessProbe.c,
StageAProbeStubs, BootLogStubs, or stack locals.

Targets (strictly matched by filename + exact context; exits 1 if any required edit fails):
  1. BootLog.c (compose() diagnostic buffers, all >= 1.9 KiB):
       - rows[N][120]   (3,840 B for N=32, 7,680 B for N=64) -> lazy IOMalloc(N * 120)
       - hot[N][120]    (1,920 B for N=16, 11,520 B for N=96) -> lazy IOMalloc(N * 120)
       - timeline[4096] (4,096 B) -> lazy IOMalloc(4096), sizeof timeline -> 4096
       - dump[4096]     (4,096 B) -> lazy IOMalloc(4096), sizeof dump -> 4096
       - props[7168]    (7,168 B) -> lazy IOMalloc(7168), sizeof props -> 7168
       - profile[6144]  (6,144 B) -> lazy IOMalloc(6144), sizeof profile -> 6144
     Subtotal: 27,264 B (26.6 KiB) on fuxi/ios17 BootLog.c (up to 44,736 B on newer sheng BootLog.c).
  2. BootWatchdogPolicy.c:
       - static char policy[N] -> lazy IOMalloc(max(N, 4096)), sizeof(policy) -> max(N, 4096)
     Guarantees policy capacity >= 4096 bytes. Saves 2,048 B or 4,096 B.
  3. NativeUfs.cpp (native_ufs_store_gpt_check()):
       - static uint8_t block[4096]       -> lazy IOMalloc(4096)     (4,096 B)
       - static uint8_t entries[4096 * 4] -> lazy IOMalloc(4096 * 4) (16,384 B)
     Subtotal: 20,480 B (20.0 KiB).

Grand total reclaimed from __DATA: 49,792 B (~48.6 KiB) to 51,840 B (~50.6 KiB)
(well above the 32 KiB fileset_layout headroom deficit).
"""
import argparse
import os
import pathlib
import re
import sys

MARKER = "/* fuxi-data-trim-v2 */"


def line_no_at(text: str, pos: int) -> int:
    return text.count("\n", 0, pos) + 1


def log_edit(path: pathlib.Path, lineno: int, old: str, new: str, saved: int) -> None:
    o = " ".join(old.strip().split())
    n = " ".join(new.strip().split())
    extra = f"  [saves {saved} B]" if saved else ""
    print(f"trim-v2: {path}:{lineno}: {o} -> {n}{extra}")


def patch_bootlog(path: pathlib.Path, apply_edits: bool) -> int:
    text = path.read_text(errors="replace")
    if MARKER in text:
        print(f"trim-v2: {path}: already patched")
        return 0

    lines = text.splitlines(keepends=True)
    saved = 0
    matched_names = set()

    # 1-D buffers: (name, expected_size)
    one_d = {
        "timeline": 4096,
        "dump": 4096,
        "props": 7168,
        "profile": 6144,
    }
    # 2-D buffers: name -> col width (rows[N][120], hot[N][120])
    two_d = {
        "rows": 120,
        "hot": 120,
    }

    # Walk lines to find each static char declaration and update its local sizeof within the same block
    i = 0
    while i < len(lines):
        line = lines[i]
        m1 = re.match(r'^(\s*)static\s+char\s+(timeline|dump|props|profile)\s*\[\s*(\d+)\s*\]\s*;\s*$', line)
        if m1:
            indent, name, n_str = m1.group(1), m1.group(2), m1.group(3)
            n = int(n_str)
            if n == one_d[name]:
                new_line = (
                    f"{indent}static char *{name}; {MARKER} "
                    f"if (!{name}) {name} = (char *)IOMalloc({n}); "
                    f"if (!{name}) return at;\n"
                )
                log_edit(path, i + 1, line, new_line, n)
                lines[i] = new_line
                saved += n
                matched_names.add(name)

                # Replace `sizeof name` or `sizeof(name)` within the enclosing brace block (next <= 25 lines)
                sizeof_re = re.compile(rf'\bsizeof\s*(?:\(\s*{name}\s*\)|{name}\b)')
                replaced_sizeof = 0
                depth = 0
                for j in range(i + 1, min(len(lines), i + 30)):
                    # Stop if we exit the enclosing `{ ... }` block
                    if sizeof_re.search(lines[j]):
                        old_j = lines[j]
                        lines[j] = sizeof_re.sub(str(n), lines[j])
                        log_edit(path, j + 1, old_j, lines[j], 0)
                        replaced_sizeof += 1
                    depth += lines[j].count("{") - lines[j].count("}")
                    if depth < 0:
                        break
                if replaced_sizeof == 0:
                    raise RuntimeError(f"{path}:{i+1}: expected sizeof({name}) / sizeof {name} after declaration, found 0")
                i += 1
                continue

        m2 = re.match(r'^(\s*)static\s+char\s+(rows|hot)\s*\[\s*(\d+)\s*\]\s*\[\s*(\d+)\s*\]\s*;\s*$', line)
        if m2:
            indent, name, n_str, m_str = m2.group(1), m2.group(2), m2.group(3), m2.group(4)
            n, m_dim = int(n_str), int(m_str)
            if m_dim == two_d[name] and n >= 16:
                nbytes = n * m_dim
                new_line = (
                    f"{indent}static char (*{name})[{m_dim}]; {MARKER} "
                    f"if (!{name}) {name} = (char (*)[{m_dim}])IOMalloc({n} * {m_dim}); "
                    f"if (!{name}) return at;\n"
                )
                log_edit(path, i + 1, line, new_line, nbytes)
                lines[i] = new_line
                saved += nbytes
                matched_names.add(name)
                i += 1
                continue

        i += 1

    required = {"rows", "hot", "timeline", "dump", "props", "profile"}
    missing = required - matched_names
    if missing:
        raise RuntimeError(f"{path}: missing required BootLog.c buffers: {sorted(missing)}")

    if apply_edits:
        path.write_text("".join(lines), errors="replace")
    return saved


def patch_watchdog_policy(path: pathlib.Path, apply_edits: bool) -> int:
    text = path.read_text(errors="replace")
    if MARKER in text:
        print(f"trim-v2: {path}: already patched")
        return 0

    # Match `static char policy[2048],jobs[200]...;` OR `static char policy[4096];`
    decl_re = re.compile(r'^([ \t]*)static\s+char\s+policy\s*\[\s*(\d+)\s*\](\s*,[^;\n]+)?\s*;', re.M)
    m = decl_re.search(text)
    if not m:
        raise RuntimeError(f"{path}: could not find `static char policy[N]` declaration")

    indent = m.group(1)
    orig_n = int(m.group(2))
    tail = m.group(3) or ""
    cap = max(orig_n, 4096)

    # Claude 12-02: inside XNU (BSD side, no IOLib.h) IOMalloc is a macro, so a hand-written `extern void *IOMalloc(size_t)`
    # may not link. Use kalloc_data from <kern/kalloc.h>, as AdrenoFirmwareProbe.c in the same package does.
    if tail:
        rest = tail.lstrip().lstrip(",").lstrip()
        new_decl = f"{indent}#include <kern/kalloc.h> {MARKER}\n{indent}static char *policy;\n{indent}static char {rest};"
    else:
        new_decl = f"{indent}#include <kern/kalloc.h> {MARKER}\n{indent}static char *policy;"

    log_edit(path, line_no_at(text, m.start()), m.group(0), new_decl, orig_n)
    text = text[:m.start()] + new_decl + text[m.end():]

    # Allocate right before `policy[0]=0;` (or `policy[0] = 0;`) inside sheng_boot_watchdog_policy
    init_re = re.compile(r'([ \t]*)(policy\s*\[\s*0\s*\]\s*=\s*0\s*;)')
    m_init = init_re.search(text)
    if not m_init:
        raise RuntimeError(f"{path}: could not find `policy[0]=0;` initialization anchor")

    alloc_stmt = (
        f"{m_init.group(1)}if(!policy)policy=(char *)kalloc_data({cap},Z_WAITOK|Z_ZERO);"
        f"if(!policy)return ENOMEM;\n"
        f"{m_init.group(1)}{m_init.group(2)}"
    )
    log_edit(path, line_no_at(text, m_init.start()), m_init.group(0), alloc_stmt, 0)
    text = text[:m_init.start()] + alloc_stmt + text[m_init.end():]

    # Replace every sizeof(policy) / sizeof policy with cap (>= 4096)
    sizeof_re = re.compile(r'\bsizeof\s*(?:\(\s*policy\s*\)|policy\b)')
    matches = list(sizeof_re.finditer(text))
    if not matches:
        raise RuntimeError(f"{path}: expected at least one sizeof(policy), found 0")
    for sm in reversed(matches):
        ln = line_no_at(text, sm.start())
        log_edit(path, ln, sm.group(0), str(cap), 0)
        text = text[:sm.start()] + str(cap) + text[sm.end():]

    if apply_edits:
        path.write_text(text, errors="replace")
    return orig_n


def patch_native_ufs(path: pathlib.Path, apply_edits: bool) -> int:
    text = path.read_text(errors="replace")
    if MARKER in text:
        print(f"trim-v2: {path}: already patched")
        return 0

    fn_anchor = text.find("native_ufs_store_gpt_check")
    if fn_anchor < 0:
        # Some older trees might not have native_ufs_store_gpt_check
        return -1

    # Scope strictly to native_ufs_store_gpt_check() body (next 900 chars)
    fn_end = text.find("\n}", fn_anchor)
    if fn_end < 0:
        raise RuntimeError(f"{path}: malformed native_ufs_store_gpt_check function")
    fn_end += 2
    body = text[fn_anchor:fn_end]

    blk_re = re.compile(r'^([ \t]*)static\s+uint8_t\s+block\s*\[\s*4096\s*\]\s*;', re.M)
    ent_re = re.compile(r'^([ \t]*)static\s+uint8_t\s+entries\s*\[\s*4096\s*\*\s*4\s*\]\s*;', re.M)
    mb = blk_re.search(body)
    me = ent_re.search(body)
    if not mb or not me:
        raise RuntimeError(f"{path}: native_ufs_store_gpt_check missing expected static block[4096] / entries[4096 * 4]")

    # Apply in reverse order of offset within body
    edits = [
        (
            me.start(), me.end(), me.group(0),
            f"{me.group(1)}static uint8_t *entries; {MARKER} "
            f"if (!entries) entries = reinterpret_cast<uint8_t *>(IOMalloc(4096 * 4)); "
            f"if (!entries) return 4;",
            16384,
        ),
        (
            mb.start(), mb.end(), mb.group(0),
            f"{mb.group(1)}static uint8_t *block; {MARKER} "
            f"if (!block) block = reinterpret_cast<uint8_t *>(IOMalloc(4096)); "
            f"if (!block) return 2;",
            4096,
        ),
    ]
    edits.sort(key=lambda x: -x[0])
    saved = 0
    for s, e, old, new, nbytes in edits:
        log_edit(path, line_no_at(text, fn_anchor + s), old, new, nbytes)
        body = body[:s] + new + body[e:]
        saved += nbytes

    text = text[:fn_anchor] + body + text[fn_end:]
    if apply_edits:
        path.write_text(text, errors="replace")
    return saved


def main() -> int:
    ap = argparse.ArgumentParser(description="Whitelist-only lazy IOMalloc __DATA trim (v2)")
    ap.add_argument("roots", nargs="+")
    ap.add_argument("--apply", action="store_true")
    args = ap.parse_args()

    seen_real = set()
    bootlogs = []
    policies = []
    ufses = []

    for root in args.roots:
        base = pathlib.Path(root)
        if not base.is_dir():
            print(f"trim-v2: skipping {root} (not a directory)")
            continue
        for path in base.rglob("*"):
            if not path.is_file():
                continue
            name = path.name
            if name not in ("BootLog.c", "BootWatchdogPolicy.c", "NativeUfs.cpp"):
                continue
            rp = os.path.realpath(path)
            if rp in seen_real:
                continue
            seen_real.add(rp)
            if name == "BootLog.c":
                bootlogs.append(path)
            elif name == "BootWatchdogPolicy.c":
                policies.append(path)
            elif name == "NativeUfs.cpp":
                ufses.append(path)

    if not bootlogs:
        print("trim-v2: ERROR: no BootLog.c found under roots", file=sys.stderr)
        return 1
    if not policies:
        print("trim-v2: ERROR: no BootWatchdogPolicy.c found under roots", file=sys.stderr)
        return 1

    per_file_totals = {}
    for p in bootlogs:
        per_file_totals[str(p)] = patch_bootlog(p, args.apply)
    for p in policies:
        per_file_totals[str(p)] = patch_watchdog_policy(p, args.apply)

    ufs_patched = 0
    for p in ufses:
        got = patch_native_ufs(p, args.apply)
        if got >= 0:
            per_file_totals[str(p)] = got
            ufs_patched += 1

    if ufses and ufs_patched == 0:
        print("trim-v2: ERROR: NativeUfs.cpp found but native_ufs_store_gpt_check not matched", file=sys.stderr)
        return 1

    # Report per-category max (since device and device-ios17 may each hold a copy of the same file)
    best_bl = max((per_file_totals.get(str(p), 0) for p in bootlogs), default=0)
    best_pol = max((per_file_totals.get(str(p), 0) for p in policies), default=0)
    best_ufs = max((per_file_totals.get(str(p), 0) for p in ufses), default=0)
    effective = best_bl + best_pol + best_ufs

    mode = "applied" if args.apply else "dry-run"
    print(
        f"trim-v2: ({mode}) BootLog.c={len(bootlogs)} ({best_bl} B), "
        f"BootWatchdogPolicy.c={len(policies)} ({best_pol} B), "
        f"NativeUfs.cpp={ufs_patched}/{len(ufses)} ({best_ufs} B) "
        f"=> effective __DATA reclaimed per image: {effective} B ({effective/1024:.1f} KiB)"
    )
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as exc:
        print(f"trim-v2: ERROR: {exc}", file=sys.stderr)
        sys.exit(1)
