# SPDX-FileCopyrightText: © 2026 Mike Kovetsky
# SPDX-License-Identifier: Apache-2.0
"""Inspect the actual packed venue tables, independently of the pin tests."""

import unittest

from bakeoff.cand_table import entry
from bakeoff.cand_table.compiler import compile_file
from examples.adversarial_exchange.venue import SOURCE, compile_venue


class VenueImages(unittest.TestCase):
    def test_both_profiles_use_the_same_wire_and_opcode_map(self):
        self.assertEqual(compile_file(SOURCE).image, compile_venue("fill").image)
        for tie in ("fill", "cancel"):
            compiled = compile_venue(tie)
            self.assertFalse(compiled.unreached)
            self.assertLessEqual(compiled.entries, entry.DEPTH)
            configs, _, rules = entry.parse_image_v2(compiled.image)
            self.assertEqual(len(configs), 1)
            self.assertEqual(configs[0].inp[:2], [0, 1])
            self.assertEqual(configs[0].out, [2, 3, 4, 7])
            self.assertFalse(configs[0].in_b_half)
            self.assertEqual(rules, [(0x4F, 0xFF, 1), (0x52, 0xFF, 2)])

    def test_only_the_simultaneous_entry_changes(self):
        fill, cancel = [compile_venue(tie).image for tie in ("fill", "cancel")]
        _, left, _ = entry.parse_image_v2(fill)
        _, right, _ = entry.parse_image_v2(cancel)
        self.assertEqual(len(left), len(right))
        self.assertEqual(fill[:-8 * len(left)], cancel[:-8 * len(right)])
        changed = [i for i, pair in enumerate(zip(left, right)) if pair[0] != pair[1]]
        self.assertEqual(len(changed), 1)
        slot = changed[0]
        self.assertEqual(slot % 4, 3)
        base = slot - 3
        # 00 waits on the same two inputs. 11 duplicates either the 01 or 10
        # successor in full, including its destination and verdict pin action.
        self.assertEqual(entry.unpack(*left[base])[:3], (base, entry.C_A, entry.C_B))
        self.assertEqual(left[slot], left[base + 1])
        self.assertEqual(right[slot], right[base + 2])

    def test_unknown_tie_never_defaults_to_a_venue(self):
        for typo in ("", "CANCEL", "fill-first", "other"):
            with self.assertRaises(ValueError):
                compile_venue(typo)


if __name__ == "__main__":
    unittest.main()
