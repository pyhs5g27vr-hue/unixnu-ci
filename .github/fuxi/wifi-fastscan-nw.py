#!/usr/bin/env python3
"""wifi-fastscan-nw.py ROOT... : in nw_sta.c do_scan(), ask only the channels the known networks are on
(g_bss[] filled by note_bss) plus the AP we were last associated with, instead of all 41 channels; every
fourth scan is still a full sweep so a network that moved is still found. wifi-fastjoin.py patched the
netlink path, but do_scan() is what really runs (it prints "scan starts on %d channels").
Log evidence: after an AP kick at 1451392 ms the driver scanned 41 channels over and over (6.7 s each)
and only re-associated at 1719071 ms -- 267 s. Idempotent."""
import pathlib
import sys

OLD = '''  int k = 0;
  /* 6 GHz is left out: the system is never offered its channels, and its 59 passive channels were most of an 11 s scan */
  for (int b = 0; b < NUM_NL80211_BANDS; b++) { struct ieee80211_supported_band *sb = g_hw->wiphy->bands[b]; if (!sb || b == NL80211_BAND_6GHZ) continue;
    for (int i = 0; i < sb->n_channels; i++) if (!(sb->channels[i].flags & IEEE80211_CHAN_DISABLED)) rq->req.channels[k++] = &sb->channels[i]; }
'''

NEW = '''  int k = 0;
  /* deepseek bb22: a phone that knows its access points does not spend 41 channels of radio time per scan.
     Ask the channels the known networks are on (g_bss, from note_bss) plus the AP we were last on, with a
     full sweep every fourth scan. 41 channels cost 6.7 s each and filled the whole reconnect window. */
  static unsigned scan_round;
  const int full_sweep = (g_nbss == 0) || (((++scan_round) & 3u) == 0u);
  if (!full_sweep) {
    for (int i = -1; i < g_nbss; i++) {
      const uint32_t want = (i < 0) ? C.ap.freq : g_bss[i].freq;
      if (!want) continue;
      for (int b = 0; b < NUM_NL80211_BANDS; b++) { struct ieee80211_supported_band *sb = g_hw->wiphy->bands[b];
        if (!sb || b == NL80211_BAND_6GHZ) continue;
        for (int i2 = 0; i2 < sb->n_channels; i2++) {
          if (sb->channels[i2].center_freq != want) continue;
          if (sb->channels[i2].flags & IEEE80211_CHAN_DISABLED) continue;
          int dup = 0; for (int j = 0; j < k; j++) if (rq->req.channels[j] == &sb->channels[i2]) { dup = 1; break; }
          if (!dup) rq->req.channels[k++] = &sb->channels[i2];
        }
      }
    }
  }
  if (k == 0) {
    /* 6 GHz is left out: the system is never offered its channels, and its 59 passive channels were most of an 11 s scan */
    for (int b = 0; b < NUM_NL80211_BANDS; b++) { struct ieee80211_supported_band *sb = g_hw->wiphy->bands[b]; if (!sb || b == NL80211_BAND_6GHZ) continue;
      for (int i = 0; i < sb->n_channels; i++) if (!(sb->channels[i].flags & IEEE80211_CHAN_DISABLED)) rq->req.channels[k++] = &sb->channels[i]; }
  }
'''

n = 0
for root in sys.argv[1:]:
    for p in sorted(pathlib.Path(root).rglob('nw_sta.c')):
        s = p.read_text()
        if 'deepseek bb22' in s:
            print('fastscan-nw: already', p); n += 1; continue
        if s.count(OLD) != 1:
            print('fastscan-nw: skip', p, 'anchor', s.count(OLD)); continue
        p.write_text(s.replace(OLD, NEW, 1)); n += 1
        print('fastscan-nw:', p)
assert n >= 1, 'no nw_sta.c patched'
