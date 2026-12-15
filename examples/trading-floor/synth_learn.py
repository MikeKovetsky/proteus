# SPDX-License-Identifier: Apache-2.0
"""Build the original exchange and a relocatable Proteus program for the browser."""
import graphlib
import json
import re
import subprocess
import tempfile
from pathlib import Path

from synth_web import DIST, ROOT, compile_logic
from examples.minecraft.export import OPS, wire
from examples.mystery_exchange import silicon
from bakeoff.cand_table import entry
from bakeoff.cand_table.compiler import compile_file


def original():
    rtl = ROOT / 'examples/mystery_exchange/rtl/venue.sv'
    with tempfile.TemporaryDirectory() as path:
        subprocess.run(['yosys', '-q', '-p', f'read_verilog -sv "{rtl}"; synth -top venue; write_json v.json'],
                       check=True, cwd=path)
        top = json.loads((Path(path) / 'v.json').read_text())['modules']['venue']
    # Keep the external ABI explicit. Internal wires never reach the learner.
    cursor = 2
    for name, size in [('clk', 1), ('rst_n', 1), ('clips', 24), ('ties', 6), ('command', 2),
                       ('valid', 1), ('match', 1), ('cancel', 1), ('ready', 1), ('armed', 1), ('tx', 1)]:
        assert top['ports'][name]['bits'] == list(range(cursor, cursor + size))
        cursor += size
    gates, flops = {}, []
    for cell in top['cells'].values():
        kind = cell['type']
        pins = {k: wire(v[0]) for k, v in cell['connections'].items()}
        assert all(len(v) == 1 for v in cell['connections'].values())
        ff = re.fullmatch(r'\$_DFF(E?)_PN([01])(P?)_', kind)
        if ff:
            assert pins['C'] == 2 and pins['R'] == 3 and bool(ff[1]) == bool(ff[3]) == ('E' in pins)
            flops.extend([pins['Q'], pins['D'], pins['R'], int(ff[2]), pins.get('E', 1)])
        else:
            op = kind[2:-1]
            assert kind == f'$_{op}_' and op in OPS and pins['Y'] not in gates
            gates[pins['Y']] = [OPS.index(op), pins['Y'], pins['A'], pins.get('B', 0), pins.get('S', 0)]
    order = graphlib.TopologicalSorter({y: g[2:] for y, g in gates.items()}).static_order()
    return compile_logic([v for y in order if y in gates for v in gates[y]], flops, [])


def skeleton():
    """Compile a synthetic ring with unique markers. Erase ALL events and successor addresses."""
    markers = [[[(q+1) % 16, 6*q + a + 1] for a in range(6)] for q in range(16)]
    result = silicon.compile_model(markers)
    assert result.entries == 261
    raw = bytearray(result.image)
    header = len(raw) - 8 * result.entries
    replies, sites = [None]*16, [None]*96
    for row, line in enumerate(result.listing):
        if hit := re.match(r'\s*\d+\s+learned\.reply(\d+)\s', line):
            replies[int(hit[1])] = row
    for row, pair in enumerate(entry.parse_image_v2(raw)[1]):
        f = dict(zip(entry.FIELDS, entry.unpack(*pair)))
        if f['dst'] == entry.DST_N and f['src'] == entry.SRC_IMM and f['imm']:
            i = f['imm'] - 1
            assert sites[i] is None and f['base'] == replies[(i//6 + 1) % 16]
            sites[i] = row
            # base occupies bits 0..8 of word A, imm occupies bits 0..15 of B.
            raw[header + 8*row:header + 8*(row+1)] = bytes([
                0, (pair[0] >> 8) & 254, (pair[0] >> 16) & 255, pair[0] >> 24,
                0, 0, (pair[1] >> 16) & 255, pair[1] >> 24])
    assert None not in replies and None not in sites
    return dict(header=header, rows=result.entries, destinations=replies, slots=sites, program=raw.hex())


def assets():
    return {'exchange.wasm': original(),
            'probe.bin': compile_file(ROOT / 'bakeoff/cand_table/programs/uart_3m.fsm').image,
            'layout.json': (json.dumps(skeleton(), separators=(',', ':'))+'\n').encode()}


if __name__ == '__main__':
    for name, content in assets().items():
        (DIST / name).write_bytes(content)
        print(name, len(content), 'bytes')
