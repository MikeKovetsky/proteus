# SPDX-License-Identifier: Apache-2.0
"""Probe P4 without the controller's normal implicit deselect."""
import unittest

import common  # noqa: F401
from learn.lab import board, cloning, devices, judge


class SelectedReset(unittest.TestCase):
    def test_reset_during_every_bit_with_clock_stopped_or_running(self):
        flash = devices.flash()
        for rate in (5000, 6000):
            made, _ = cloning.generate(flash, rate)
            with board.Board("spi") as b:
                self.assertTrue(b.load(made["image"]))
                controller = judge.SpiController(b, rate)
                controller.begin()

                def transaction(*data):
                    controller.op(judge.SELECT)
                    result = bytes(controller.op(x) for x in data)
                    controller.op(judge.DESELECT)
                    return result

                for step in range(controller.period * 8 * 2):
                    offset, running = divmod(step, 2)
                    with self.subTest(khz=rate, offset=offset, running=running):
                        transaction(6)
                        self.assertEqual(transaction(5, 0), b"\xff\x02")
                        controller.op(judge.SELECT)
                        level = 0
                        for i in range(offset):
                            level = board.P0 if i % controller.period < controller.high else 0
                            b.far(board.P0 | board.P1 | board.P3, level)
                            b.run(1)
                        # Exercise both a frozen and a free-running SCK at every offset.
                        for i in range(60):
                            if running:
                                level = board.P0 if (offset + i) % controller.period < controller.high else 0
                            b.far(board.P0 | board.P1 | board.P3 | board.P4, level)
                            b.run(1)
                            if i >= 16:
                                self.assertFalse(b.pins().chip_oe & board.P2)
                        b.far(board.P0 | board.P1 | board.P3, 0)
                        b.run(300)
                        self.assertFalse(b.pins().chip_oe & board.P2)
                        controller.op(judge.DESELECT)
                        self.assertEqual(transaction(5, 0), b"\xff\x00")
