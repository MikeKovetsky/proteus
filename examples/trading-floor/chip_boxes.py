#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Reduce a routed Proteus layout to the boxes drawn by dist/chip.html.

    pip install klayout
    python3 examples/trading-floor/chip_boxes.py tinytapeout.oas

The layout comes from the viewer job of the GDS workflow, which publishes it at
https://mikekovetsky.github.io/proteus/tinytapeout.oas. The output keeps the
placement outline of every register, buffer and logic cell, both SRAMs with
their upper two metals, the power lines and all top-level wiring on Metal2 to
Metal4. It drops vias, fillers, antenna diodes, tie cells and everything inside
the standard cells. Heights follow Tiny Tapeout's viewer for this process.
"""
import base64
import collections
import hashlib
import json
import pathlib
import re
import struct
import sys

import klayout.db as kdb

SRAM = 'RM_IHPSG13_1P_512x32_c2_bm_bist'
OUTLINE = (189, 4)
SKIP = {'decap', 'fill', 'antennanp', 'tielo', 'tiehi'}
BUFFERS = {'buf', 'dlygate4sd3'}
STRAP = 2000  # nm; signal wires on Metal4 are at most 300 nm wide


def main(source, target):
    layout = kdb.Layout()
    layout.read(str(source))
    top = layout.top_cell()
    step = top.dbbox().width() / 65535

    def rects(region):
        return [p.bbox() for p in region.merged().decompose_trapezoids_to_region().each()]

    def wires(number):
        region = kdb.Region(top.shapes(layout.find_layer(number, 0))).merged()
        assert all(p.is_rectilinear() for p in region.each()), number
        return rects(region)

    cells, srams = collections.defaultdict(list), []
    for inst in top.each_inst():
        cell = layout.cell(inst.cell_index)
        if cell.name.lower().startswith('via'):
            continue
        if cell.name == SRAM:
            srams.append(inst)
            continue
        kind = re.sub(r'_\d+$', '', cell.name).replace('sg13cmos5l_', '')
        if kind in SKIP:
            continue
        outline = cell.bbox_per_layer(layout.find_layer(*OUTLINE))
        assert not outline.empty(), cell.name
        group = 'regs' if kind.startswith('dfr') else 'bufs' if kind in BUFFERS else 'logic'
        cells[group].append(outline.transformed(inst.trans))
    assert len(srams) == 2

    def macro(number, close):
        # Close gaps too small to see, which removes most of the array detail.
        shapes = layout.cell(SRAM).begin_shapes_rec(layout.find_layer(number, 0))
        region = kdb.Region(shapes).merged().sized(close).sized(-close)
        return [r for i in srams for r in rects(region.transformed(kdb.ICplxTrans(i.trans)))]

    metal4 = wires(50)
    straps = [r for r in metal4 if min(r.width(), r.height()) >= STRAP]
    signals = [r for r in metal4 if min(r.width(), r.height()) < STRAP]
    bodies = [layout.cell(SRAM).bbox().transformed(i.trans) for i in srams]
    records = [
        ('base', [top.bbox()], -3, 0),
        ('regs', cells['regs'], 0, .9),
        ('bufs', cells['bufs'], 0, .9),
        ('logic', cells['logic'], 0, .9),
        ('sram', bodies, 0, 2.6),
        ('sram', macro(30, 150), 2.63, 3.12),
        ('sram', macro(50, 0), 3.66, 4.15),
        ('power', wires(8), .64, 1.06),
        ('power', straps, 3.66, 4.2),  # just above the SRAM metal it overlaps
        ('m2', wires(10), 1.6, 2.09),
        ('m3', wires(30), 2.63, 3.12),
        ('m4', signals, 3.66, 4.15),
    ]

    def pack(shapes):
        out = bytearray()
        for r in shapes:
            r = r.to_dtype(layout.dbu)
            x, y = round(r.left / step), round(r.bottom / step)
            out += struct.pack('<4H', x, y, max(1, round(r.right / step) - x),
                               max(1, round(r.top / step) - y))
        return base64.b64encode(out).decode()

    lines = [json.dumps(dict(group=g, count=len(r), z0=a, z1=b, um=step, boxes=pack(r)))
             for g, r, a, b in records]
    digest = hashlib.sha256(source.read_bytes()).hexdigest()
    target.write_text('// SPDX-License-Identifier: Apache-2.0\n'
                      f'// Written by chip_boxes.py from the layout with SHA-256\n// {digest}.\n'
                      '// Each box is four little-endian 16-bit numbers: x, y, width, height.\n'
                      'const chipLayout = [\n' + ',\n'.join(lines) + '\n];\n')
    print({g: len(r) for g, r in cells.items()}, sum(len(r[1]) for r in records), 'boxes')


if __name__ == '__main__':
    here = pathlib.Path(__file__).resolve().parent
    main(pathlib.Path(sys.argv[1]), here / 'dist' / 'chip-data.js')
