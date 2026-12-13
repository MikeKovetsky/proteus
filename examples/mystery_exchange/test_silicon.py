# SPDX-FileCopyrightText: © 2026 Mike Kovetsky
# SPDX-License-Identifier: Apache-2.0
"""Exercise the compiler without a venue card, teacher or gateway decoder."""

import json
import unittest

from bakeoff.cand_table import entry
from .silicon import Pair, _uart, compile_model


# Deliberately different outcomes for all six inputs, including a distinct
# tie. The first four symbols toggle state bits, so every state is reachable.
ACTIONS = ((1, -1), (1, 0), (1, 1), (2, -1), (2, 0), (2, 1))
MASKS = (1, 2, 4, 8, 5, 11)


def arbitrary():
    return [[[q ^ mask, (6 * q + s) * 173 & 255] for s, mask in enumerate(MASKS)]
            for q in range(16)]


class Lowering(unittest.TestCase):
    def test_full_table_uses_one_machine_and_three_rules(self):
        program = compile_model(arbitrary())
        cfg, table, rules = entry.parse_image_v2(program.image)
        self.assertLessEqual(len(table), entry.DEPTH)
        self.assertFalse(program.unreached)
        self.assertEqual(len(cfg), 1)
        self.assertEqual(cfg[0].inp[:2], [0, 1])
        self.assertEqual(cfg[0].out[:2], [2, 7])
        self.assertEqual(rules, [(1, 255, 1), (2, 255, 2), (3, 255, 3)])
        self.assertEqual(compile_model(arbitrary()).image, program.image)

    def test_invalid_machine_refused(self):
        for rows in (None, [], arbitrary() * 2, [None], [[[0, 0]] * 5], [[[0, 0]] * 7]):
            with self.subTest(rows=rows), self.assertRaises(ValueError):
                compile_model(rows)
        for edge in (None, [], [0], [0, 1, 2], [1, 2], [-1, 0], [0, -1], [0, 256],
                     [False, 1], [0, True], [0, 1.0], [0, "42"], "00"):
            with self.subTest(edge=edge), self.assertRaises(ValueError):
                compile_model([[edge] * 6])

    def test_every_uart_byte_and_bad_edges(self):
        for byte in range(256):
            pins = [[0, 128], [1, 0]]
            for i in range(9):
                line = 128 * (((byte | 256) >> i) & 1)
                if pins[-1][1] != line:
                    pins.append([21 + i * 20, line])
            self.assertEqual(_uart(pins, 201), (byte, 1))
        for pins, end in (([[0, 128]], 201), ([[0, 128], [1, 0], [181, 128]], 200),
                          ([[0, 128], [1, 0], [180, 128]], 201),
                          ([[0, 128], [1, 0], [21, 128], [41, 0]], 201),
                          ([[0, 128], [1, 0], [181, 128], [201, 0]], 401)):
            with self.subTest(pins=pins), self.assertRaises(ValueError):
                _uart(pins, end)


class LearnedPair(unittest.TestCase):
    def setUp(self):
        boards = Pair(compile_model(arbitrary()).image)
        self.pair = boards.__enter__()
        self.addCleanup(boards.__exit__, None, None, None)

    def test_every_transition_successor_and_replay(self):
        for q in range(16):
            for s, cmd in enumerate(ACTIONS):
                with self.subTest(state=q, symbol=s):
                    self.pair.reset()
                    for bit in range(4):
                        if q & (1 << bit):
                            self.pair.step(*ACTIONS[bit])
                    expected = (6 * q + s) * 173 & 255
                    self.assertEqual(self.pair.step(*cmd)["event"], expected)
                    self.assertEqual(self.pair.replay()["event"], expected)
                    # Observe the successor through a fresh output. Replaying
                    # must not execute the previous transition a second time.
                    after = self.pair.step(1, -1)
                    self.assertEqual(after["event"], 6 * (q ^ MASKS[s]) * 173 & 255)

    def test_all_offsets_and_both_orders_on_one_load(self):
        for order in (1, 2):
            for offset in range(-16, 17):
                with self.subTest(order=order, offset=offset):
                    self.pair.reset()
                    result = self.pair.step(order, offset)
                    symbol = (order - 1) * 3 + (0 if offset < 0 else 1 if offset == 0 else 2)
                    self.assertEqual(result["event"], symbol * 173 & 255)
                    self.assertEqual((result["match"], result["cancel"]), (32, 32 + offset))
                    self.assertEqual(result["decision"], 36 + min(offset, 0))
                    self.assertEqual(result["start"], result["decision"] + 3)
                    self.assertEqual(json.loads(json.dumps(result)), result)
                    pins = result["pins"]
                    self.assertEqual(len(pins), len(dict(pins)))
                    # Sample all 200 clocks of the start/data/stop cells directly.
                    frame = 512 | (result["event"] << 1)
                    for n in range(200):
                        level = next(line for t, line in reversed(pins) if t <= result["start"] + n)
                        self.assertEqual(level >> 7, (frame >> (n // 20)) & 1)

    def test_reset_clears_replay_and_restores_the_same_pins(self):
        initial = self.pair.replay()
        self.assertEqual(initial["event"], 0)
        for field in ("match", "cancel", "decision"):
            self.assertIsNone(initial[field])
        first = self.pair.step(2, 0)
        sent = self.pair.replay()
        self.assertEqual(sent["event"], first["event"])
        self.assertEqual(sent, self.pair.replay())
        self.pair.reset()
        self.assertEqual(initial, self.pair.replay())
        self.assertEqual(first, self.pair.step(2, 0))

    def test_reserved_bytes_are_consumed_silently(self):
        before = self.pair.step(2, 0)
        chip = self.pair._venue
        chip.log()
        for command in range(4, 256):
            self.assertEqual(chip.exchange(bytes([command]), 0, limit=128), (b"", b""))
        chip.run(64)
        self.assertEqual(len(chip.records()), 1)
        self.assertEqual(self.pair.replay()["event"], before["event"])
        self.assertEqual(self.pair.step(1, -1)["event"], 6 * MASKS[4] * 173 & 255)

    def test_stale_requests_cannot_win_a_new_command(self):
        # Bypass the normal race generator deliberately. The venue must see
        # both requests idle even if an order is queued while both are high.
        chip = self.pair._venue
        chip.far(3, 3)
        chip.run(16)
        chip.log()
        self.assertEqual(chip.exchange(b"\x01", 0, limit=128), (b"", b""))
        chip.run(64)
        chip.far(3, 2)
        chip.run(64)
        self.assertTrue(all(line & 0x84 == 0x80 for _, line, *_ in chip.records()))
        chip.far(3, 0)
        chip.run(16)
        self.assertEqual(chip.pins().line & 0x84, 0x84)
        chip.far(3, 1)
        chip.run(256)
        chip.far(3, 0)
        chip.run(32)
        self.assertEqual(self.pair.replay()["event"], 2 * 173 & 255)

    def test_invalid_host_values_have_no_side_effects(self):
        for order, offset in ((0, 0), (3, 0), (True, 0), (1, False), (1, -17), (2, 17), (1, 0.0)):
            with self.subTest(order=order, offset=offset), self.assertRaises(ValueError):
                self.pair.step(order, offset)
        self.assertEqual(self.pair.replay()["event"], 0)
        self.assertEqual(self.pair.step(1, 0)["event"], 173)


if __name__ == "__main__":
    unittest.main()
