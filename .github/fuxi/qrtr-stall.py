#!/usr/bin/env python3
"""qrtr-stall.py ROOT... : ljhhkx529/QcomBaseband 059b3efe "QRTR: recover a destination whose credit stalls", verbatim, on the
Kerfand ceb99ca file names (qcom_qrtr.c/h -> modem_qrtr.c/h, qcom_glink_poll -> modem_glink_poll in fuxi_modem.c). The coachz
half of 059b3efe (whole TX queue per pass) is already in Kerfand 2a1c720.

Why (COM3 12-04 13:46, J1-bb127 daily, 15 min up): the modem stays registered (440-10) but CommCenter's signal comes and goes.
QRTR tx 14271 of which 9777 retries, ~13 frames/s get out, a RESUME_TX ~every 2 s; the bridge TX queue (1024) is full and drops
CommCenter's UIM/NAS/DMS requests ("txdrop: queue full", 208 in 15 min), CommCenter times out, frees its clients ("mdrop ... client
free") and opens new ones every ~25 s. Upstream: a destination held at the high watermark 300 ms gets its credit back.
(Claude 12-04, bb139)
bb149 (Claude 12-04 23:30): the call is guarded on >= 12 idle modem GLINK intents (forced sends held all 48 -> no signal)."""
import sys
from pathlib import Path

H_OLD = ('        uint32_t pending;   /* the DATA packets the peer has not credited yet */\n'
         '        uint8_t used;\n'
         '    } flow[QRTR_MAX_FLOWS];\n'
         '    uint32_t resumes_sent, resumes_received;\n')
H_NEW = ('        uint32_t pending;   /* the DATA packets the peer has not credited yet */\n'
         '        uint32_t high_since; /* ms when pending reached the high watermark; 0 while below it */\n'
         '        uint8_t used;\n'
         '    } flow[QRTR_MAX_FLOWS];\n'
         '    uint32_t resumes_sent, resumes_received;\n'
         '    /* Destinations whose credit sat at the high watermark past the stall window: a RESUME_TX that never came\n'
         '       would otherwise hold the destination for the life of the link. */\n'
         '    uint32_t flows_recovered;\n')
H2_OLD = '/* Resets the protocol state and sends HELLO. */\nvoid qrtr_init('
H2_NEW = ('/* Ages the credit of every destination: one held at its high watermark past the stall window gets its count\n'
          '   back, so a RESUME_TX the peer lost (or its transmit queue refused) cannot deadlock the destination. */\n'
          'void qrtr_flow_tick(struct qrtr_state *q, uint32_t now_ms);\n' + H2_OLD)
C_OLD = ('        if (q->flow[i].used && q->flow[i].node == node && q->flow[i].port == port) return q->flow[i].pending;\n'
         '    return 0xffffffffu;\n'
         '}\n')
C_NEW = C_OLD + ('\n'
         '/* The stall window: a destination held at the high watermark this long gets its credit back. The peer\'s\n'
         '   RESUME_TX travels on the same link as the data, and the peer\'s own transmit queue can refuse it; upstream\'s\n'
         '   accounting has no recovery for that, which is how one destination ends up refused forever while every other\n'
         '   destination still flows. The peer\'s transport drops what it cannot take (GLINK\'s intents), so a packet sent\n'
         '   past a stale count is not worse than a packet that never leaves. (ljhhkx529/QcomBaseband 059b3efe) */\n'
         '#define QRTR_FLOW_STALL_MS 300u\n'
         'void qrtr_flow_tick(struct qrtr_state *q, uint32_t now_ms)\n'
         '{\n'
         '    for (uint32_t i = 0; i < QRTR_MAX_FLOWS; i++) {\n'
         '        struct qrtr_flow *f = &q->flow[i];\n'
         '        if (!f->used) continue;\n'
         '        if (f->pending < QRTR_TX_FLOW_HIGH) {\n'
         '            f->high_since = 0;\n'
         '            continue;\n'
         '        }\n'
         '        if (!f->high_since) {\n'
         '            f->high_since = now_ms ? now_ms : 1u;\n'
         '            continue;\n'
         '        }\n'
         '        const uint32_t held = now_ms - f->high_since;\n'
         '        if (held < QRTR_FLOW_STALL_MS) continue;\n'
         '#ifdef KERNEL\n'
         '        if (q->flows_recovered < 64u)\n'
         '            printf("COACHZ qrtr: flow recovered node %u port %u after %u ms\\n", f->node, f->port, held);\n'
         '#endif\n'
         '        f->pending = 0;\n'
         '        f->high_since = 0;\n'
         '        q->flows_recovered++;\n'
         '    }\n'
         '}\n')
M_OLD = ('    if (!link->channel) return;\n'
         '    modem_glink_poll(&link->glink);\n')
M_NEW = ('    if (!link->channel) return;\n'
         '    {   /* ljhhkx529 059b3efe: stalled credit comes back. Claude 12-04 bb149: only while the modem still offers idle\n'
         '           intents. A forced send the modem does not consume holds one of its intents (no RX_DONE); unguarded, two\n'
         '           recoveries on port 65 held all 48 and froze the whole link (no signal). Keep 12 for the other services. */\n'
         '        unsigned idle = 0;\n'
         '        for (unsigned k = 0; k < MODEM_GLINK_MAX_REMOTE_INTENTS; ++k)\n'
         '            if (link->channel->remote[k].valid && !link->channel->remote[k].busy) idle++;\n'
         '        if (idle >= 12u) qrtr_flow_tick(&link->qrtr, fuxi_modem_now_ms());\n'
         '    }\n'
         '    modem_glink_poll(&link->glink);\n')

def patch(p, pairs, mark):
    s = p.read_text()
    if mark in s: print(p, ': already'); return 1
    for old, new in pairs:
        assert s.count(old) == 1, (p, old[:60], s.count(old))
        s = s.replace(old, new, 1)
    p.write_text(s); print(p, ': patched'); return 1

n = {'h': 0, 'c': 0, 'm': 0}
for root in sys.argv[1:]:
    for p in sorted(Path(root).rglob('modem_qrtr.h')):
        n['h'] += patch(p, [(H_OLD, H_NEW), (H2_OLD, H2_NEW)], 'qrtr_flow_tick')
    for p in sorted(Path(root).rglob('modem_qrtr.c')):
        n['c'] += patch(p, [(C_OLD, C_NEW)], 'qrtr_flow_tick')
    for p in sorted(Path(root).rglob('fuxi_modem.c')):
        n['m'] += patch(p, [(M_OLD, M_NEW)], 'qrtr_flow_tick')
print('qrtr-stall:', n)
assert n['h'] and n['c'] and n['m'] and n['h'] == n['c'] == n['m'], n
