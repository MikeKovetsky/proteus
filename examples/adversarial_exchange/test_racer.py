# SPDX-FileCopyrightText: © 2026 Mike Kovetsky
# SPDX-License-Identifier: Apache-2.0
"""Run the scheduler alone on Verilated RTL. Observe pins without a venue."""

import unittest

from examples.adversarial_exchange.racer import compile_racer
from learn.lab.board import Board


class RacerPins(unittest.TestCase):
    def setUp(self):
        self.chip = Board("spi", seed=22)
        self.addCleanup(self.chip.close)
        self.chip.run(5)
        self.chip.far(4, 0)  # Only P2 (ARMED) is driven by this bench.
        self.assertTrue(self.chip.load(compile_racer().image))
        self.chip.clear()

    def post(self, code):
        self.assertEqual(self.chip.exchange(bytes([code]), 0, limit=128), (b"", b""))

    def check_edges(self, arm, code):
        # Independent wire expectations. P0 always rises at +32, P1 at
        # +16+code. Both clear one turn after the 3000-turn settle.
        match, cancel = [], []
        previous = 0
        for clock, line, oe, _, device in self.chip.records():
            self.assertEqual((oe, device), (3, 0))
            for mask, edges in ((1, match), (2, cancel)):
                if (previous ^ line) & mask:
                    edges.append((clock - arm, bool(line & mask)))
            previous = line
        pins = self.chip.pins()
        self.assertEqual((pins.contention, pins.status & 0xC0), (0, 0x40))
        if code is None:
            self.assertEqual((match, cancel), ([], []))
        else:
            release = max(32, 16 + code) + 3001
            self.assertEqual(match, [(32, True), (release, False)])
            self.assertEqual(cancel, [(16 + code, True), (release, False)])

    def trial(self, code):
        self.chip.log()
        self.post(code)
        self.chip.run(96)  # A queued code alone cannot emit either request.
        arm = self.chip.cycle
        self.chip.far(4, 4)
        self.chip.run(6400)
        self.chip.far(4, 0)
        self.chip.run(64)
        self.check_edges(arm, code if code <= 32 else None)

    def test_all_offsets_on_one_load(self):
        for code in range(33):
            with self.subTest(code=code):
                self.trial(code)

    def test_all_invalid_codes_are_silent_and_consumed(self):
        for code in range(33, 256):
            with self.subTest(code=code):
                self.trial(code)
                # A wedged receiver would also emit nothing. Require a fresh
                # legal race after each reject, alternating the two extremes.
                self.trial(32 if code & 1 else 0)

    def test_held_arm_cannot_retrigger_queued_schedule(self):
        self.chip.log()
        self.post(0)
        self.chip.run(96)
        arm = self.chip.cycle
        self.chip.far(4, 4)
        self.chip.run(64)
        self.post(32)
        self.chip.run(6600)
        self.check_edges(arm, 0)
        self.chip.log()
        self.chip.far(4, 0)
        self.chip.run(64)
        arm = self.chip.cycle
        self.chip.far(4, 4)
        self.chip.run(3200)
        self.check_edges(arm, 32)

    def test_schedule_posted_high_waits_for_a_fresh_arm(self):
        self.chip.log()
        self.chip.far(4, 4)
        self.chip.run(64)
        self.post(16)
        self.chip.run(3200)
        self.chip.far(4, 0)
        self.chip.run(64)
        arm = self.chip.cycle
        self.chip.far(4, 4)
        self.chip.run(3200)
        self.check_edges(arm, 16)

    def test_no_schedule_never_pulses(self):
        self.chip.log()
        for _ in range(3):
            self.chip.far(4, 4)
            self.chip.run(3120)
            self.chip.far(4, 0)
            self.chip.run(64)
        self.check_edges(0, None)


if __name__ == "__main__":
    unittest.main()
