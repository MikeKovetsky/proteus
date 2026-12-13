# SPDX-License-Identifier: Apache-2.0
"""27 MHz query images and the bounds used to generate their replacements."""
import unittest

from common import Ideal
from learn.host import session
from learn.host.bus import Refused
from learn.host.model import Model
from learn.lab import board, cloning, devices, judge


class TangClock(unittest.TestCase):
    def test_probe_and_clone(self):
        for table, rate, word in (
            (devices.flash(), 1500, (256, 6, 257, 256, 5, 0, 257)),
            (devices.flash(), 750, (256, 6, 257, 256, 5, 0, 257)),
            (devices.thermometer(), 100, (256 + 0x90, 0, 256 + 0x91, 513, 514)),
        ):
            opts = session.settings(dict(bus=table.bus, clock_khz=27000, rate=rate))
            bus = session.BUSES[table.bus](opts)
            with board.Board(table.bus) as dut:
                dut.plug(table)
                self.assertTrue(dut.load(bus.image()))
                data = bus.encode(word)
                self.assertEqual(dut.exchange(data, len(word)), Ideal(table).exchange(data, len(word)))
                dut.unplug()
                alphabet, defaults, phases, rows = cloning.described(table, bus)
                model = Model(bus, phases, rows, alphabet, defaults, [()] * len(rows), [()] * len(rows))
                made = bus.clone(model)
                truth = judge.Minimal(judge.TRUTH[table.bus](table))
                # Judge rates are calibrated in 60 MHz clocks. Round up so
                # the test controller is at least as fast as the requested one.
                result = judge.clone(dut, made["image"], truth, (rate * 60 + 26) // 27)
                self.assertTrue(result["complete"] and result["equal"], result)
                bus.serve = 5000 if table.bus == "spi" else 400
                with self.assertRaises(Refused):
                    bus.clone(model)

    def test_clock_mismatch_refused_before_loading(self):
        class Link:
            clock_khz = 27000
        result = session.run(dict(bus="spi", clock_khz=60000), Link())
        self.assertEqual(result["code"], "told")
