# SPDX-FileCopyrightText: © 2026 Mike Kovetsky
# SPDX-License-Identifier: Apache-2.0
"""Ledger and shortest counterexample checks independent of the learner and CAD."""

import json
import unittest
from itertools import product

from .gateway import FAULTS, decode, find, position


def table(a=(4, 4, 2), b=(3, 5, 2)):
    """Synthetic tables with slot 4*i+j representing i and j previous fills."""
    rows = []
    for i, j in product(range(4), repeat=2):
        q = 4 * i + j
        row = []
        for order, progress, clips, stride in ((0, i, a, 4), (1, j, b, 1)):
            if progress == 3:
                row.extend([[q, order << 7]] * 3)
                continue
            prefix = (order << 7) + 32 * (progress + 1)
            fill = [q + stride, prefix + clips[progress]]
            cancel = [q + stride * (3 - progress), prefix + 16 + sum(clips[progress:])]
            row.extend((cancel, (fill, cancel)[(progress + order) % 2], fill))
        rows.append(row)
    return rows


def execute(rows, actions):
    state = last = 0
    for symbol in actions:
        if symbol != 6:
            state, last = rows[state][symbol]
        yield last


class TradingGateway(unittest.TestCase):
    def test_all_octets_and_non_octets(self):
        legal = 0
        for raw in range(256):
            try:
                e = decode(raw)
            except ValueError:
                continue
            legal += 1
            self.assertEqual(e["order"], 1 + (raw >= 128))
            self.assertEqual(e["qty"], 10 * (raw % 16))
            self.assertEqual(e["revision"], raw // 32 % 4)
            self.assertEqual(e["kind"], "closed" if not e["revision"] else
                             ("cancel" if raw & 16 else "fill"))
        self.assertEqual(legal, 84)  # per order 24 fills, 17 cancels and one closed
        for value in (True, None, -1, 256, 0.0, b"\x24", 0x01, 0x10, 0x20, 0x29, 0x39, 0x51, 0x79):
            with self.subTest(value=value), self.assertRaises(ValueError):
                decode(value)

    def test_equal_sized_executions_and_retransmission(self):
        events = bytes.fromhex("24 44 44 72 00")
        self.assertEqual(position(events), 80)
        self.assertEqual(position(events, "duplicate"), 120)
        self.assertEqual(position(events, "first_fill"), 40)
        self.assertEqual(position(events, "same_quantity"), 40)
        self.assertEqual(position(events, "global_revision"), 80)
        self.assertEqual(position([0, 0, 0x24]), 40)  # empty replay register

    def test_interleaved_orders_have_independent_revisions(self):
        tape = bytes.fromhex("24 a3 44 44 72 c5 e2 e2 80 00")
        self.assertEqual(position(iter(tape)), 180)
        self.assertEqual(position(tape, "global_revision"), 100)
        self.assertEqual(position(tape, "duplicate"), 240)
        self.assertEqual(position(tape, "first_fill"), 70)
        self.assertEqual(position(tape, "same_quantity"), 140)
        self.assertEqual(position([0x3a, 0xba, 0, 128]), 0)

    def test_malformed_prefixes_rejected_by_every_client(self):
        for bad in (None, [128], [0x24, 0], [0x44], [0x24, 0x23], [0x24, 0x55],
                    [0x24, 0x44, 0x63], [0x28, 0x42], [0x3a, 0x44],
                    [0x24, 0xa3, 0x24], [0x24, 0x56, 0x24], [0xa3, 0xc5, 0xe1]):
            for client in ("correct", *FAULTS):
                with self.subTest(bad=bad, client=client), self.assertRaises(ValueError):
                    position(bad, client)
        with self.assertRaises(ValueError):
            position([], "unknown")

    def test_each_witness_is_replayable_and_minimal(self):
        rows = table((2, 6, 2))
        results = find(rows)
        self.assertEqual(set(results), set(FAULTS))
        self.assertEqual(json.loads(json.dumps(results)), results)
        for name, witness in results.items():
            actions = witness["actions"]
            self.assertEqual(len(actions), 3 if name == "same_quantity" else 2)
            events = list(execute(rows, actions))
            self.assertEqual(events, witness["events"])
            self.assertEqual(position(events), witness["expected"])
            self.assertEqual(position(events, name), witness["actual"])
            self.assertNotEqual(witness["actual"], witness["expected"])
            tested = 0
            for depth in range(1, len(actions)):
                for other in product(range(7), repeat=depth):
                    data = list(execute(rows, other))
                    self.assertEqual(position(data), position(data, name))
                    tested += 1
            self.assertEqual(witness["shorter_checked"], tested)

    def test_every_three_clip_partition(self):
        for first in range(1, 9):
            for second in range(1, 10 - first):
                clips = (first, second, 10 - first - second)
                rows = table(clips, clips[::-1])
                self.assertEqual(position(execute(rows, (2, 5, 2, 5, 2, 5))), 200)
                results = find(rows)
                self.assertEqual("same_quantity" in results, len(set(clips)) < 3)
                self.assertTrue({"global_revision", "duplicate", "first_fill"} <= results.keys())

    def test_bad_learned_rows_fail_closed(self):
        for action, corrupted in ((0, [0, 0]), (1, [1, 0xA3]), (2, [4, 0x3a]), (2, [16, 0x24]),
                                  (2, [True, 0x24]), (2, [0, 0x24]), (2, [4, 0x00])):
            rows = table()
            rows[0][action] = corrupted
            with self.subTest(row=corrupted), self.assertRaises(ValueError):
                find(rows)
        for malformed in (None, table()[:-1], [None] * 16, [[None] * 6] * 16):
            with self.assertRaises(ValueError):
                find(malformed)
