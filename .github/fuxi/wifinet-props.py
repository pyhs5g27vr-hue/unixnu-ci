#!/usr/bin/env python3
"""wifinet-props.py ROOT : port UniXNU-evb10 package/Evb10Wifi/WifiNet.cpp's handling of Apple80211 set 383 (a property list) and
470 / 471 (two flags) into every FuxiWifiNet.cpp under ROOT. wifid sends them at every state change; our driver refused them
(EOPNOTSUPP = 102: 36 refusals of 383 in 5 minutes, COM3 12-04), and in that state wifid never started auto-join (it never asked
the keychain for the saved password; a manual tap joins at once). evb10 accepts them without effect and logs the property list.
Verbatim except for log budget names. Idempotent. (Claude 12-04)"""
import sys
from pathlib import Path

ENUM_OLD = 'kCurrentNetwork = 103, kChannelsInfo = 207, kHwSupportedChannels = 254,'
ENUM_NEW = ('kCurrentNetwork = 103, kChannelsInfo = 207, kHwSupportedChannels = 254, kProperty = 383, kFlagA = 470, kFlagB = 471,')
SET_OLD = ('    case kScanCacheClear: case kLocale: case kCountryCode: case kPowerSave: case kAuthType: case kCipherKey: return 0;\n'
           '    default: return EOPNOTSUPP;\n')
SET_NEW = ('    case kScanCacheClear: case kLocale: case kCountryCode: case kPowerSave: case kAuthType: case kCipherKey: return 0;\n'
           '    // UniXNU-evb10 WifiNet.cpp: settings the module has no use for, that the wireless daemon sends at every state change (a property\n'
           '    // list, two flags): taking them without effect is what a driver with nothing to configure does; refusing makes the daemon repeat\n'
           '    // them and log errors. (fuxi 12-04: with them refused wifid never started auto-join at boot.)\n'
           '    case kProperty: {\n'
           '      static int seen; uint8_t buf[320];\n'
           '      if (seen < 150 && rq.req_data) {\n'
           '        ++seen;\n'
           '        memset(buf, 0, sizeof buf); if (copyin(rq.req_data, buf, rq.req_len < sizeof buf - 1 ? rq.req_len : sizeof buf - 1)) return 0;\n'
           '        for (unsigned i = 0; i < sizeof buf; i++) if (buf[i] < 32 || buf[i] > 126) buf[i] = \' \';\n'
           '        buf[sizeof buf - 1] = 0;\n'
           '        // the document\'s own text starts at "<dict>"; the long header before it is the same every time\n'
           '        const char *d = strnstr(reinterpret_cast<char *>(buf + 8), "<dict>", sizeof buf - 8);\n'
           '        log(6, "wifi-net: property list %.200s", d ? d : reinterpret_cast<char *>(buf + 8)); }\n'
           '      return 0; }\n'
           '    case kFlagA: case kFlagB: return 0;\n'
           '    default: return EOPNOTSUPP;\n')
root = Path(sys.argv[1])
files = [p for p in root.rglob('FuxiWifiNet.cpp') if p.is_file()]
assert files, f'no FuxiWifiNet.cpp under {root}'
for p in files:
    s = p.read_text()
    if 'case kProperty:' in s:
        print(p, ': already accepts 383/470/471'); continue
    assert s.count(ENUM_OLD) == 1, (p, 'enum', s.count(ENUM_OLD))
    assert s.count(SET_OLD) == 1, (p, 'set default', s.count(SET_OLD))
    assert 'strnstr' in s or '#include' in s
    s = s.replace(ENUM_OLD, ENUM_NEW, 1).replace(SET_OLD, SET_NEW, 1)
    p.write_text(s); print(p, ': accepts Apple80211 set 383 (property list) and 470/471 (flags), as evb10')
