#!/usr/bin/env python3
"""wifinet-diag-scan.py ROOT : FuxiWifiNet.cpp auto-join compatibility & diagnostics (Gemini 2026-12-04).

1. Fill standard OFDM rates (rate_count=8) in fill_result() instead of rate_count=0,
   and zero-fill up to rq.req_len (1228 B on iOS 17) when answering kScanResult (11)
   and kCurrentNetwork (103) so trailing 64 B of iOS 17's 1228-byte struct are clean.
2. Accept set 25 / 419 / 473 returning 0 (avoiding EOPNOTSUPP=102 during wifid init).
3. Log kScanReq (type 10) requested ssidLength/ssid and 10086's caps/age_ms/ie_len
   so COM3 immediately shows whether wifid is issuing directed auto-join scans and
   whether 10086's beacon IE / age_ms are valid.

Runs AFTER wifinet-props.py. Idempotent. Supports --check dry-run.
"""
import sys
from pathlib import Path

DRY = '--check' in sys.argv
ROOTS = [a for a in sys.argv[1:] if a != '--check']

OLD_FILL = (
    '  r.age_ms = b.age_ms; r.elements_length = b.ie_len > sizeof r.elements ? sizeof r.elements : b.ie_len; memcpy(r.elements, b.ie, r.elements_length);\n'
    '  r.rate_count = 0;\n'
)
NEW_FILL = (
    '  r.age_ms = b.age_ms; r.elements_length = b.ie_len > sizeof r.elements ? sizeof r.elements : b.ie_len; memcpy(r.elements, b.ie, r.elements_length);\n'
    '  static const uint32_t kStdRates[8] = { 12, 18, 24, 36, 48, 72, 96, 108 };\n'
    '  r.rate_count = 8; memcpy(r.rates, kStdRates, sizeof kStdRates);\n'
)

OLD_SCANREQ = (
    '      uint32_t ssidLength; memcpy(&ssidLength, buf + 16, 4); const uint8_t *ssid = buf + 20;\n'
)
NEW_SCANREQ = (
    '      uint32_t ssidLength; memcpy(&ssidLength, buf + 16, 4); const uint8_t *ssid = buf + 20;\n'
    '      static unsigned scanReqLog;\n'
    '      if (++scanReqLog <= 12) { uint32_t stype = 0, nch = 0; memcpy(&stype, buf + 12, 4); memcpy(&nch, buf + 64, 4);\n'
    '        log(6, "wifi-net: scan-req %u type %u len %u ssidLen %u [%.*s] nch %u", scanReqLog, stype, rq.req_len, ssidLength, ssidLength <= 32 ? (int)ssidLength : 0, reinterpret_cast<const char *>(ssid), nch); }\n'
)

OLD_SCANRES = (
    '    if (gResultsShown < 24) { ++gResultsShown; log(6, "wifi-net: scan result %u: %u MHz, %d dBm, %.*s", gScanCursor, b.freq_mhz, b.signal_dbm, b.ssid_len, reinterpret_cast<const char *>(b.ssid)); }\n'
    '    return copy_out(rq, &out.res, sizeof out.res); }\n'
)
NEW_SCANRES = (
    '    if (gResultsShown < 24) { ++gResultsShown; log(6, "wifi-net: scan result %u: %u MHz, %d dBm, caps 0x%x age %u ie %u, %.*s", gScanCursor, b.freq_mhz, b.signal_dbm, b.caps, b.age_ms, b.ie_len, b.ssid_len, reinterpret_cast<const char *>(b.ssid)); }\n'
    '    return copy_out(rq, out.raw, rq.req_len <= sizeof out.raw ? rq.req_len : sizeof out.res); }\n'
)

OLD_FLAGS = '    case kFlagA: case kFlagB: return 0;\n'
NEW_FLAGS = '    case kFlagA: case kFlagB: case 25: case 419: case 473: return 0;\n'

done = bad = 0
for root in ROOTS:
    for p in sorted(Path(root).rglob('FuxiWifiNet.cpp')):
        if not p.is_file():
            continue
        s = p.read_text(errors='surrogateescape')
        if 'kStdRates' in s:
            print('already', p); done += 1; continue
        ok = True
        for name, old, new in [('fill', OLD_FILL, NEW_FILL), ('scanreq', OLD_SCANREQ, NEW_SCANREQ),
                               ('scanres', OLD_SCANRES, NEW_SCANRES)]:
            c = s.count(old)
            if c != 1:
                print('BAD', p, name, c); ok = False
            else:
                s = s.replace(old, new, 1)
        # In CI, wifinet-props.py runs before us so OLD_FLAGS is present; during dry-run on battest, check fallback
        if OLD_FLAGS in s:
            s = s.replace(OLD_FLAGS, NEW_FLAGS, 1)
        elif not DRY:
            print('BAD', p, 'flags (run wifinet-props.py first)'); ok = False
        else:
            print('  (dry-run note: flags anchor will be present after wifinet-props.py)')
        if not ok:
            bad += 1; continue
        if not DRY:
            p.write_text(s, errors='surrogateescape')
        print(('DRY-OK' if DRY else 'patched'), p); done += 1

print('wifinet-diag-scan: done', done, 'bad', bad)
assert done >= 1 and not bad, (done, bad)
