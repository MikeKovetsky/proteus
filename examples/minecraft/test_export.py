# SPDX-License-Identifier: Apache-2.0
"""Small contract tests for the netlist exporter and pin checker."""

import graphlib
import json
import struct
import unittest

from examples.minecraft.export import NETLIST, SRAM, TOP, encode, programs, wire
from examples.minecraft.verify import PinMismatch, SAMPLES, compare


class ExportTests(unittest.TestCase):
    def setUp(self):
        self.top = json.loads(NETLIST.read_text())["modules"][TOP]

    def first(self, kind):
        return next(c["connections"] for c in self.top["cells"].values() if c["type"] == kind)

    def test_every_cell_and_dependent_gate(self):
        data, counts = encode(self.top)
        cells = list(self.top["cells"].values())
        self.assertEqual(sum(counts), sum(c["type"] != "$scopeinfo" for c in cells))
        gates, rise, fall, sram = counts
        self.assertEqual(len(data), 4 * (4 + 5 * (gates + rise + fall) + 108 * sram))
        length, = struct.unpack_from(">i", data)
        self.assertEqual(length, 5 * gates)
        ops = list(struct.iter_unpack(">5i", data[4:4 + 4 * length]))
        remaining = {op[1] for op in ops}
        for _, out, a, b, select in ops:
            self.assertTrue(remaining.isdisjoint((a, b, select)))
            remaining.remove(out)

    def test_unsupported_cells(self):
        self.top["cells"]["unmodeled"] = {"type": "$_UNKNOWN_", "connections": {}}
        with self.assertRaisesRegex(ValueError, "unsupported gate"):
            encode(self.top)

    def test_width_and_unknown_bits(self):
        self.assertEqual([wire(i) for i in ("0", "1", 2)], [0, 1, 2])
        for bit in ("x", "z", 0, -1, 16384):
            with self.assertRaises(ValueError):
                wire(bit)

    def test_changed_port_order(self):
        self.top["ports"]["ui_in"]["bits"].reverse()
        with self.assertRaisesRegex(ValueError, "port numbering"):
            encode(self.top)

    def test_unmodeled_memory_mode(self):
        self.first(SRAM)["A_BIST_EN"] = ["1"]
        with self.assertRaisesRegex(ValueError, "SRAM"):
            encode(self.top)

    def test_unmodeled_enable(self):
        del self.first("$_DFFE_PN0P_")["E"]
        with self.assertRaisesRegex(ValueError, "enable"):
            encode(self.top)

    def test_combinational_loop(self):
        gate = self.first("$_AND_")
        gate["A"] = gate["Y"]
        with self.assertRaises(graphlib.CycleError):
            encode(self.top)


class ProbeTests(unittest.TestCase):
    def test_programs(self):
        images = programs()
        self.assertEqual({k: len(v) for k, v in images.items()}, {"fill": 826, "cancel": 826, "racer": 1019})

    def test_mismatch_near_either_end(self):
        case = ("fill", -16, False)
        expected = {case: bytes(SAMPLES)}
        for i in (0, 814, SAMPLES - 1):
            actual = bytearray(SAMPLES)
            actual[i] ^= 128
            with self.assertRaises(PinMismatch) as result:
                compare(actual, expected, [case])
            self.assertEqual(result.exception.tick, i - 814)

    def test_missing_sample(self):
        with self.assertRaisesRegex(ValueError, "output size"):
            compare(b"", {}, [("fill", 0, False)])
