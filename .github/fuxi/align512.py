#!/usr/bin/env python3
"""align512.py ADRENOMETAL_DIR : linear texture alignment at least 512 bytes (Claude + Gemini 2026-11-27).
CoreAnimation sizes the swap IOSurfaces from minimumLinearTextureAlignmentForPixelFormat:(BGRA8) = 256, so a 1179-wide
surface gets stride 4864. On the new GPU stack any stride that is not a multiple of 512 renders black (1152/4608 and
1280/5120 light, 1153..1216/4864 black). With 512 the 1179/1170 surfaces get stride 5120.
v2 (2026-12-03, bb122): AdrenoMetal bfb49d4 (#77) routes both the capability answer and nmb_device_linear_bytes_per_row
through capabilities::linear_texture_alignment() and clamps it to <= 64 B on iOS (an iOS 26 QuartzCore rule). On iOS 17
we keep >= 512 there; the old two-anchor form is still handled for b25e48e5."""
import sys
from pathlib import Path
d = Path(sys.argv[1]) / 'bridge'
p = d / 'NativeMetalCapabilities.rs'; s = p.read_text()
new_a = '    Ok(clamp_linear_alignment(raw, cfg!(target_os = "ios")))\n}'
old_a = '            .map_err(|e| format!("linear alignment: {e:?}"))?,\n        "deviceLinearReadOnlyTextureAlignmentBytes"'
if s.count(new_a) == 1:
    s = s.replace(new_a, '    Ok(clamp_linear_alignment(raw, cfg!(target_os = "ios")).max(512))   // fuxi align512 v2 (iOS 17 new GPU stack)\n}', 1)
    p.write_text(s)
    o = (d / 'NativeMetalObjects.rs').read_text()
    assert 'crate::capabilities::linear_texture_alignment(' in o, 'bytes_per_row no longer uses linear_texture_alignment()'
    print('align512 v2: linear_texture_alignment() >= 512 (covers the capability answer and nmb_device_linear_bytes_per_row)')
    sys.exit(0)
assert s.count(old_a) == 1, 'capabilities anchor (neither bfb49d4 nor b25e48e5 form)'
s = s.replace(old_a, '            .map_err(|e| format!("linear alignment: {e:?}"))?\n            .max(512),\n        "deviceLinearReadOnlyTextureAlignmentBytes"', 1)
p.write_text(s)
p = d / 'NativeMetalObjects.rs'; s = p.read_text()
a = '            .map_err(e("linear texture"))?;\n'
assert s.count(a) == 1, 'objects anchor'
s = s.replace(a, '            .map_err(e("linear texture"))?\n            .max(512);\n', 1)
p.write_text(s)
print('align512: minimumLinearTextureAlignmentForPixelFormat: and nmb_device_linear_bytes_per_row now >= 512')
