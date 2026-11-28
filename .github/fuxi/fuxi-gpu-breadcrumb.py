#!/usr/bin/env python3
"""Gemini 2026-11-28 (bb15): fuxi-gpu-breadcrumb.py ROOT...
Records the last GPU/GMU MMIO operation in extern "C" volatile uint32_t fuxi_gpu_crumb[4]:
  [0] = op (1=gpuRd, 2=gpuWr, 3=gmuWr; bit 0x100 set on return -> missing 0x100 means stalled mid-MMIO!)
  [1] = dword reg offset
  [2] = value (read or written)
  [3] = sequence counter
Read by FuxiHwdt.inc.c in fuxi_hwdt_bark_irq() on hard hang. Zero lock overhead, idempotent.
Usage: fuxi-gpu-breadcrumb.py ROOT..."""
import pathlib
import sys

OLD = '''uint32_t gpuRd(uint32_t reg) {
    uint32_t v = 0xdeadbeef;
    gColdDevice.io.read32(gColdDevice.io.cookie, ShengGmuGpu, size_t(reg) * 4, &v);
    return v;
}
void gpuWr(uint32_t reg, uint32_t value) {
    gColdDevice.io.write32(gColdDevice.io.cookie, ShengGmuGpu, size_t(reg) * 4, value);
}
void gpuWr64(uint32_t reg, uint64_t value) {gpuWr(reg, uint32_t(value)); gpuWr(reg + 1, uint32_t(value >> 32));}
void gmuWr(uint32_t dword, uint32_t value) {gColdDevice.io.write32(gColdDevice.io.cookie, ShengGmuCore, kGmuReg(dword), value);}'''

NEW = '''extern "C" volatile uint32_t fuxi_gpu_crumb[4];
extern "C" volatile uint32_t fuxi_gpu_crumb[4] = {};
uint32_t gpuRd(uint32_t reg) {
    uint32_t v = 0xdeadbeef;
    fuxi_gpu_crumb[0] = 1u; fuxi_gpu_crumb[1] = reg; fuxi_gpu_crumb[3] = fuxi_gpu_crumb[3] + 1u;
    gColdDevice.io.read32(gColdDevice.io.cookie, ShengGmuGpu, size_t(reg) * 4, &v);
    fuxi_gpu_crumb[2] = v; fuxi_gpu_crumb[0] = 0x101u;
    return v;
}
void gpuWr(uint32_t reg, uint32_t value) {
    fuxi_gpu_crumb[0] = 2u; fuxi_gpu_crumb[1] = reg; fuxi_gpu_crumb[2] = value; fuxi_gpu_crumb[3] = fuxi_gpu_crumb[3] + 1u;
    gColdDevice.io.write32(gColdDevice.io.cookie, ShengGmuGpu, size_t(reg) * 4, value);
    fuxi_gpu_crumb[0] = 0x102u;
}
void gpuWr64(uint32_t reg, uint64_t value) {gpuWr(reg, uint32_t(value)); gpuWr(reg + 1, uint32_t(value >> 32));}
void gmuWr(uint32_t dword, uint32_t value) {
    fuxi_gpu_crumb[0] = 3u; fuxi_gpu_crumb[1] = dword; fuxi_gpu_crumb[2] = value; fuxi_gpu_crumb[3] = fuxi_gpu_crumb[3] + 1u;
    gColdDevice.io.write32(gColdDevice.io.cookie, ShengGmuCore, kGmuReg(dword), value);
    fuxi_gpu_crumb[0] = 0x103u;
}'''

n = 0
for root in sys.argv[1:]:
    for p in sorted(pathlib.Path(root).rglob('GpuPowerProbe.cpp')):
        s = p.read_text()
        if 'fuxi_gpu_crumb' in s:
            print('gpu-breadcrumb: already', p)
            n += 1
            continue
        if s.count(OLD) != 1:
            print('gpu-breadcrumb: skip', p, 'anchor count', s.count(OLD))
            continue
        p.write_text(s.replace(OLD, NEW, 1))
        print('gpu-breadcrumb: patched', p)
        n += 1
assert n >= 1, 'no GpuPowerProbe.cpp patched'
