# SPDX-FileCopyrightText: © 2026 Mike Kovetsky
# SPDX-License-Identifier: Apache-2.0
"""Reference checks using only the transaction interface and sampled P7 bits."""

import hashlib
import json
import unittest
from itertools import combinations

from .referee import Teacher, commitment, encode, generate, validate

CARD = dict(clips=[[40, 40, 20], [30, 50, 20]], ties=["FCF", "CFC"], nonce="0" * 32)


class PrivateCard(unittest.TestCase):
    def test_canonical_salted_commitment(self):
        actual = encode(CARD)
        self.assertEqual(json.loads(actual), CARD)
        self.assertEqual(actual, encode(dict(reversed(list(CARD.items())))))
        self.assertEqual(commitment(CARD), hashlib.sha256(actual).hexdigest())
        for change in (dict(clips=CARD["clips"][::-1]), dict(ties=["FCC", "CFC"]), dict(nonce="1" * 32)):
            self.assertNotEqual(commitment(CARD), commitment(dict(CARD, **change)))
        for _ in range(50):
            validate(generate())

    def test_reject_invalid_private_rules(self):
        for change in (dict(extra=1), dict(clips=None), dict(clips=[[40, 40, 20]]),
                       dict(clips=[[40, 60], [40, 40, 20]]), dict(clips=[[20, 10, 60], [30, 50, 20]]),
                       dict(clips=[[25, 25, 50], [30, 50, 20]]), dict(clips=[[0, 80, 20], [30, 50, 20]]),
                       dict(clips=[[40, 40, 20], [30.0, 50, 20]]), dict(ties=["FFF", "CCC", "CCC"]),
                       dict(ties=["F", "CC"]), dict(ties=["CFC", "FCX"]), dict(ties=["FCF", None]),
                       dict(nonce="F" * 31), dict(nonce=" " * 32), dict(nonce=0)):
            with self.subTest(change=change), self.assertRaises(ValueError):
                Teacher(dict(CARD, **change))
        for malformed in ({}, None, []):
            with self.assertRaises(ValueError):
                encode(malformed)

    def test_every_tie_policy_and_partition(self):
        # Cover every 6-bit tie policy. Rotate the 36 partitions of the ten
        # lots independently across both orders, without crossing all axes.
        plans = [[10 * x, 10 * (y - x), 10 * (10 - y)] for x, y in combinations(range(1, 10), 2)]
        for mask in range(64):
            policy = "".join("F" if mask >> i & 1 else "C" for i in range(6))
            clips = [plans[mask % 36], plans[(-mask - 1) % 36]]
            card = dict(clips=clips, ties=[policy[:3], policy[3:]], nonce=f"{mask:032x}")
            with Teacher(card) as t:
                for order, amounts in enumerate(clips):
                    for stage, shares in enumerate(amounts):
                        prefix = [order * 3 + 2] * stage
                        for race in range(3):
                            with self.subTest(mask=mask, order=order, stage=stage, race=race):
                                fill = race == 2 or (race == 1 and policy[3 * order + stage] == "F")
                                value = shares // 10 if fill else 16 + sum(amounts[stage:]) // 10
                                expected = 128 * order + 32 * (1 + stage) + value
                                self.assertEqual(t.query(prefix + [3 * order + race])[-1], expected)
                                self.assertEqual(t.replay(), expected)


class ReferencePins(unittest.TestCase):
    def setUp(self):
        self.teacher = Teacher(CARD)
        self.addCleanup(self.teacher.close)
        self.teacher.__enter__()

    def test_distinct_equal_sized_executions_and_replays(self):
        # The same 40-share quantity with two distinct execution revisions.
        t = self.teacher
        self.assertEqual(t.replay(), 0)
        self.assertEqual(t.step(1, 1), 0x24)
        self.assertEqual(t.replay(), 0x24)
        self.assertEqual(t.replay(), 0x24)
        self.assertEqual(t.step(1, 1), 0x44)
        self.assertEqual(t.step(1, -1), 0x72)
        self.assertEqual(t.step(1, 16), 0)
        self.assertEqual(t.replay(), 0)
        self.assertEqual(t.step(2, 0), 0xBA)
        self.assertEqual(t.step(2, 1), 0x80)
        self.assertEqual(t.replay(), 0x80)
        t.reset()
        self.assertEqual(t.replay(), 0)
        self.assertEqual(t.step(2, 1), 0xA3)

    def test_sampled_symbols_and_word_boundaries(self):
        t = self.teacher
        word = (1, 5, 4, 1, 4)
        expected = bytes.fromhex("24 a3 c5 56 f2")
        self.assertEqual(t.query(iter(word)), expected)
        self.assertEqual(t.signals(word), [0x200 + 2 * byte for byte in expected])
        self.assertEqual(t.query([]), b"")
        self.assertEqual(t.replay(), 0)
        # A batch boundary must not reset either order.
        self.assertEqual(t.query(word + (5,) * 300), expected + b"\x80" * 300)

    def test_all_offsets_and_revisions(self):
        # Fixed expectations independent of the venue's packing or arithmetic.
        # Each row has a shortest access sequence and early/tied/late replies.
        for order, table in (
            (1, [([], 0x3A, 0x24, 0x24), ([2], 0x56, 0x56, 0x44),
                 ([2, 2], 0x72, 0x62, 0x62), ([0], 0x00, 0x00, 0x00)]),
            (2, [([], 0xBA, 0xBA, 0xA3), ([5], 0xD7, 0xC5, 0xC5),
                 ([5, 5], 0xF2, 0xF2, 0xE2), ([3], 0x80, 0x80, 0x80)]),
        ):
            for prefix, early, tie, late in table:
                for offset in range(-16, 17):
                    with self.subTest(order=order, prefix=prefix, offset=offset):
                        self.teacher.query(prefix)
                        actual = self.teacher.step(order, offset)
                        self.assertEqual(actual, early if offset < 0 else late if offset > 0 else tie)

    def test_private_straps_change_only_the_expected_races(self):
        other = dict(CARD, clips=[[10, 80, 10], [80, 10, 10]], ties=["CCC", "FFF"])
        with Teacher(other) as second:
            self.assertEqual(second.query([1, 4, 4, 4]), bytes.fromhex("3a a8 c1 e1"))
            self.assertEqual(self.teacher.query([1, 4, 4, 4]), bytes.fromhex("24 ba 80 80"))
            self.assertEqual(second.query([2, 2, 2, 1]), bytes.fromhex("21 48 61 00"))
            self.assertEqual(second.query([0, 3]), self.teacher.query([0, 3]))

    def test_bad_word_does_not_advance_reference(self):
        t = self.teacher
        self.assertEqual(t.query([2]), b"\x24")
        for word in ([1, 6], [2, -1], [True], ["2"]):
            with self.assertRaises(ValueError):
                t.query(word)
        for args in ((1, 17), (2, -17), (3, 1), (False, 0), (1, 0.0)):
            with self.assertRaises(ValueError):
                t.step(*args)
        self.assertEqual(t.step(1, 1), 0x44)
        t.close()
        with self.assertRaises(RuntimeError):
            t.replay()


if __name__ == "__main__":
    unittest.main()
