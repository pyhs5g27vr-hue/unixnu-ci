#!/usr/bin/env python3
"""fuxi-uim-1slot.py ROOT...

Rewrites QMI UIM GET_CARD_STATUS (0x2f response) and CARD_STATUS_IND (0x32 indication)
in coachz_baseband.cpp before forwarding to CommCenter so only slot 0 (num_cards=1) is
reported and multi-slot extended TLVs (0x11/0x15/0x16/0x17/0x18) are dropped.

Always active (no boot-arg consumed). Only touches UIM 0x2f response & 0x32 indication;
leaves all other UIM messages (e.g. 0x20 ReadTransparent) untouched.
Exits 1 if no coachz_baseband.cpp is patched (strict anchor check); idempotent on re-run.
"""
import pathlib
import sys

MARKER = "/* fuxi-uim-1slot */"

HELPER = r'''/* fuxi-uim-1slot */
static uint32_t fuxi_uim_1slot_rewrite(uint32_t service, const uint8_t *sdu, uint32_t n, uint8_t *out, uint32_t room)
{
  if (service != CBE_SVC_UIM || n < 7u || !cbd_sdu_ok(sdu, n)) return 0u;
  const uint32_t msg = cbd_rd16(sdu + 3);
  const bool is_2f = (sdu[0] == CBQ_QMI_RESPONSE && msg == 0x2fu && !cbd_error(sdu, n));
  const bool is_32 = (sdu[0] == CBQ_QMI_INDICATION && msg == 0x32u);
  if (!is_2f && !is_32) return 0u;
  const uint32_t end = 7u + cbd_rd16(sdu + 5);
  if (end > n || room < 7u) return 0u;
  for (uint32_t i = 0; i < 7u; ++i) out[i] = sdu[i];
  uint32_t w = 7u;
  bool changed = false;
  for (uint32_t at = 7u; at + 3u <= end;) {
    const uint8_t t = sdu[at];
    const uint32_t l = cbd_rd16(sdu + at + 1);
    if (at + 3u + l > end) break;
    const uint8_t *v = sdu + at + 3u;
    if (t == 0x10u && l >= 15u && v[8] > 1u) {
      /* Walk slot 0 header (6 B at v[9..14]) + its num_app records (each 7 + aid_len + 7 B). */
      const uint32_t apps = v[14];
      uint32_t cut = 15u;
      bool ok = true;
      for (uint32_t a = 0; a < apps; ++a) {
        if (cut + 7u > l) { ok = false; break; }
        const uint32_t aid_len = v[cut + 6u];
        if (cut + 7u + aid_len + 7u > l) { ok = false; break; }
        cut += 7u + aid_len + 7u;
      }
      if (ok && w + 3u + cut <= room) {
        out[w] = 0x10u;
        cbd_wr16(out + w + 1u, cut);
        memcpy(out + w + 3u, v, cut);
        /* Clear secondary slot indices (gw_sec/1x_sec at v[4..7]) and clamp num_cards to 1. */
        out[w + 3u + 4u] = 0xffu; out[w + 3u + 5u] = 0xffu;
        out[w + 3u + 6u] = 0xffu; out[w + 3u + 7u] = 0xffu;
        out[w + 3u + 8u] = 1u;
        w += 3u + cut;
        changed = true;
      } else {
        if (w + 3u + l > room) return 0u;
        w += cbd_tlv(out + w, room - w, t, v, l);
      }
    } else if (t == 0x11u || t == 0x15u || t == 0x16u || t == 0x17u || t == 0x18u) {
      /* Drop multi-slot extended optional TLVs so CommCenter sees a consistent 1-slot answer. */
      changed = true;
    } else {
      if (w + 3u + l > room) return 0u;
      w += cbd_tlv(out + w, room - w, t, v, l);
    }
    at += 3u + l;
  }
  if (!changed) return 0u;
  cbd_wr16(out + 5u, w - 7u);
  printf("COACHZ uim: 1slot rewrite msg 0x%x len %u -> %u\n", msg, n, w);
  return w;
}
'''

OLD_CALL = (
    "    const uint32_t fixed = bb_esim_enabled ? cbe_card_status_fix(&bb_esim, r.service,\n"
    "      static_cast<const uint8_t *>(body), size, bb_fix, sizeof bb_fix) : 0;\n"
    "    if (fixed) {\n"
    "      cbq_frame_header(bb_out, fixed, r.service, r.cid);\n"
    "      memcpy(bb_out + CBQ_HDR, bb_fix, fixed);\n"
    "      bb_push(r.channel == 0 ? CBH_QMUX1 : CBH_QMUX2, bb_out, CBQ_HDR + fixed);\n"
    "    } else bb_push(r.channel == 0 ? CBH_QMUX1 : CBH_QMUX2, bb_out, r.len);\n"
)

NEW_CALL = (
    "    uint32_t fixed = bb_esim_enabled ? cbe_card_status_fix(&bb_esim, r.service,\n"
    "      static_cast<const uint8_t *>(body), size, bb_fix, sizeof bb_fix) : 0;\n"
    "    uint8_t fuxi_1slot_buf[512];\n"
    "    const uint32_t one = fuxi_uim_1slot_rewrite(r.service,\n"
    "      fixed ? bb_fix : static_cast<const uint8_t *>(body), fixed ? fixed : size,\n"
    "      fuxi_1slot_buf, sizeof fuxi_1slot_buf);\n"
    "    if (one && one <= sizeof bb_fix) {\n"
    "      memcpy(bb_fix, fuxi_1slot_buf, one);\n"
    "      fixed = one;\n"
    "    }\n"
    "    if (fixed) {\n"
    "      cbq_frame_header(bb_out, fixed, r.service, r.cid);\n"
    "      memcpy(bb_out + CBQ_HDR, bb_fix, fixed);\n"
    "      bb_push(r.channel == 0 ? CBH_QMUX1 : CBH_QMUX2, bb_out, CBQ_HDR + fixed);\n"
    "    } else bb_push(r.channel == 0 ? CBH_QMUX1 : CBH_QMUX2, bb_out, r.len);\n"
)

HELPER_ANCHOR = "extern \"C\" int coachz_baseband_qrtr("


def patch_file(path: pathlib.Path) -> str:
    text = path.read_text(encoding="utf-8", errors="replace")
    if MARKER in text:
        print(f"fuxi-uim-1slot: already patched {path}")
        return "already"
    if HELPER_ANCHOR not in text or OLD_CALL not in text:
        raise RuntimeError(
            f"{path}: anchor mismatch (helper={HELPER_ANCHOR in text}, call={OLD_CALL in text})"
        )
    if text.count(OLD_CALL) != 1:
        raise RuntimeError(f"{path}: expected 1 call-site match, got {text.count(OLD_CALL)}")
    text = text.replace(HELPER_ANCHOR, HELPER + "\n" + HELPER_ANCHOR, 1)
    text = text.replace(OLD_CALL, NEW_CALL, 1)
    path.write_text(text, encoding="utf-8")
    print(f"fuxi-uim-1slot: patched {path}")
    return "patched"


def main() -> int:
    if len(sys.argv) < 2:
        print("usage: fuxi-uim-1slot.py ROOT...", file=sys.stderr)
        return 1
    found = 0
    seen = set()
    for root in sys.argv[1:]:
        base = pathlib.Path(root)
        if not base.is_dir():
            print(f"fuxi-uim-1slot: skipping {root} (not a directory)")
            continue
        for p in sorted(base.rglob("coachz_baseband.cpp")):
            rp = str(p.resolve())
            if rp in seen:
                continue
            seen.add(rp)
            patch_file(p)
            found += 1
    if found == 0:
        print("fuxi-uim-1slot: ERROR: no coachz_baseband.cpp found under roots", file=sys.stderr)
        return 1
    print(f"fuxi-uim-1slot: OK ({found} file(s))")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as exc:
        print(f"fuxi-uim-1slot: ERROR: {exc}", file=sys.stderr)
        sys.exit(1)
