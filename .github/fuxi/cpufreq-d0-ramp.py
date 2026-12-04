#!/usr/bin/env python3
"""cpufreq-d0-ramp.py ROOT... : Performance scheduling optimization for CpuFreqProbe.cpp (Gemini 2026-12-04).

Evidence from com3-at-J1-bb137-132339.log (24-swipe benchmark):
1. During active swipes, d0 (efficiency cluster, CPUs 0-2) carries the HIGHEST load
   (42% busy vs d1 15%, d2 3%), yet flaps 45-47 freq changes/10s and averages only
   1286-1312 MHz (stuck at v8@1228 / c672) because `if (d > 0)` excludes d0 from
   touch boost and quiet-hysteresis.
2. Ramp-up stall below 90% busy: `l.khz[cur] * busy * 125 / 100000` yields 1.00x at
   80% busy (zero ramp-up) and only +6.25% per 16 ms tick at 85% busy (~200 ms to
   climb from idle). Jumping to max at busy >= 800 and using 140/100000 headroom
   eliminates ramp-up lag while idle (<15% busy) still scales down to min OPP.
3. Frame-floor activation lag: requiring GPU submits in 2 of 4 16 ms windows adds
   32 ms (4 frames at 120 Hz) delay before framing engages. Triggering immediately
   when >= 2 submits arrive in a single 16 ms window cuts activation lag to <= 16 ms.
4. Raising default framePct from 60 -> 70 keeps all 3 domains responsive during
   sustained GPU animation without affecting idle power.

Idempotent. Run with --check to dry-run without writing.
"""
import pathlib, sys

DRY = '--check' in sys.argv
ROOTS = [a for a in sys.argv[1:] if a != '--check']

OLD_FRAME = (
    '            const uint32_t now = native_adreno_method_stats[5][0] + native_adreno_method_stats[19][0];\n'
    '            recent = ((recent << 1) | (now != submits)) & 15;\n'
    '            submits = now;\n'
    '            if (__builtin_popcount(recent) >= 2) {\n'
)
NEW_FRAME = (
    '            const uint32_t now = native_adreno_method_stats[5][0] + native_adreno_method_stats[19][0];\n'
    '            const uint32_t delta = now - submits;\n'
    '            recent = ((recent << 1) | (delta != 0)) & 15;\n'
    '            submits = now;\n'
    '            if (delta >= 2 || __builtin_popcount(recent) >= 2) {\n'
)

OLD_RAMP = (
    '            if (busy[d] < 900) {\n'
    '                const uint64_t need = l.khz[cur[d]] * busy[d] * 125 / 100000;\n'
)
NEW_RAMP = (
    '            if (busy[d] < 800) {\n'
    '                const uint64_t need = l.khz[cur[d]] * busy[d] * 140 / 100000;\n'
)

OLD_BOOST = (
    '            if (d > 0) {\n'
    '                quiet[d] = busy[d] < 100 ? quiet[d] + 1 : 0;\n'
    '                if (boost) want = l.count - 1;\n'
    '                else if (quiet[d] < 12)\n'
    '                    while (want + 1 < l.count && l.khz[want] * 2 < l.khz[l.count - 1]) ++want;\n'
    '            }\n'
)
NEW_BOOST = (
    '            quiet[d] = busy[d] < 100 ? quiet[d] + 1 : 0;\n'
    '            if (boost) want = l.count - 1;\n'
    '            else if (quiet[d] < (d > 0 ? 12u : 8u))\n'
    '                while (want + 1 < l.count && l.khz[want] * 2 < l.khz[l.count - 1]) ++want;\n'
)

OLD_PCT = '    unsigned mode = 0, capMHz = 0, minMHz = 0, boostMs = 1000, frameMs = 300, framePct = 60;\n'
NEW_PCT = '    unsigned mode = 0, capMHz = 0, minMHz = 0, boostMs = 1000, frameMs = 300, framePct = 70;\n'

done = bad = 0
for root in ROOTS:
    for p in sorted(pathlib.Path(root).rglob('CpuFreqProbe.cpp')):
        s = p.read_text(errors='surrogateescape')
        if 'const uint32_t delta = now - submits;' in s:
            print('already', p); done += 1; continue
        if 'native_adreno_method_stats[19][0]' not in s:
            print('skip-old', p); continue
        ok = True
        for name, old, new in [('frame', OLD_FRAME, NEW_FRAME), ('ramp', OLD_RAMP, NEW_RAMP),
                               ('boost', OLD_BOOST, NEW_BOOST), ('pct', OLD_PCT, NEW_PCT)]:
            c = s.count(old)
            if c != 1:
                print('BAD', p, name, c); ok = False
            else:
                s = s.replace(old, new, 1)
        if not ok:
            bad += 1; continue
        if not DRY:
            p.write_text(s, errors='surrogateescape')
        print(('DRY-OK' if DRY else 'patched'), p); done += 1

print('cpufreq-d0-ramp: done', done, 'bad', bad)
assert done >= 1 and not bad, (done, bad)
