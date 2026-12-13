# SPDX-FileCopyrightText: © 2026 Mike Kovetsky
# SPDX-License-Identifier: Apache-2.0

import json
import unittest
from unittest.mock import Mock

from .search import explore


class Venue:
    """Small test double. The RTL integration tests supply a pin-level runner."""

    def __init__(self, tie):
        self.tie = tie
        self.calls = []

    def __call__(self, offset, replay):
        self.calls.append((offset, replay))
        events = [bytes([3, 65, 77, 100])]
        if offset < 0 or (offset == 0 and self.tie == "cancel"):
            events.append(bytes([4, 67, 77, 100]))
        else:
            events.append(bytes([4, 69, 77, 100]))
            events.append(bytes([5, 73, 77, 0]))
        if replay:
            events.append(events[1])
        return tuple(events)


class SearchTests(unittest.TestCase):
    def test_correct_client_covers_full_grid(self):
        for policy in ("fill", "cancel"):
            venue = Venue(policy)
            result = explore(venue, "correct")
            self.assertEqual(result["tie"], policy)
            self.assertEqual(result["trials"], 66)
            self.assertEqual(venue.calls, [(i, r) for i in range(-16, 17) for r in (False, True)])
            self.assertEqual(venue.calls, [(c["offset"], c["replay"]) for c in result["cases"]])
            self.assertEqual(result["failures"], 0)
            self.assertIsNone(result["witness"])
            self.assertFalse(result["reproduced"])

    def test_minimal_reproducible_witnesses_both_policies(self):
        for policy, boundary, count in (("fill", 0, 17), ("cancel", 1, 16)):
            for client in ("sequence", "duplicate"):
                with self.subTest(policy=policy, client=client):
                    venue = Venue(policy)
                    result = explore(venue, client)
                    replay = client == "duplicate"
                    self.assertEqual(result["failures"], count if replay else count * 2)
                    self.assertEqual(len(venue.calls), 67)
                    self.assertEqual(venue.calls[-1], (boundary, replay))
                    self.assertTrue(result["reproduced"])
                    frames = ["03414d64", "04454d64", "05494d00"]
                    if replay:
                        frames.append(frames[1])
                    self.assertEqual(result["witness"], dict(offset=boundary, replay=replay, winner="fill",
                                                             expected=100, actual=200 if replay else 0,
                                                             frames=frames))
                    self.assertEqual(json.loads(json.dumps(result)), result)

    def test_invalid_arguments_do_not_query_hardware(self):
        run = Mock()
        for radius in (True, 1.0, -1, 0, 17):
            with self.assertRaises(ValueError):
                explore(run, radius=radius)
        with self.assertRaises(ValueError):
            explore(run, client="invalid")
        run.assert_not_called()

    def test_tie_is_the_only_free_choice(self):
        venue = Venue("fill")
        for faulty in (
            lambda t, r: venue(-t, r),  # strict ordering reversed
            lambda t, r: venue(t, False),  # replay suppressed
            lambda t, r: venue(t, True),  # unsolicited extra frame
            lambda t, r: venue(t, r)[:-1],  # truncated reply
            lambda t, r: (b"\x03J\x4d\0",),  # order refused
            lambda t, r: (b"\x03A\x00\x64",),
            lambda t, r: (b"\x03A\x4d\x00",),
            lambda t, r: None,
            lambda t, r: (),
            lambda t, r: (b"x",),
        ):
            with self.subTest(faulty=faulty):
                with self.assertRaises(ValueError):
                    explore(faulty, radius=1)

    def test_no_policy_change_with_replay(self):
        def inconsistent(offset, replay):
            return Venue("fill" if replay else "cancel")(offset, replay)

        with self.assertRaisesRegex(ValueError, "tie policy"):
            explore(inconsistent, radius=1)

    def test_one_order_per_sweep(self):
        venue = Venue("cancel")

        def changed(offset, replay):
            events = venue(offset, replay)
            return tuple(f.replace(b"M", b"N") for f in events) if offset > 0 else events

        with self.assertRaisesRegex(ValueError, "order ID"):
            explore(changed, radius=1)

    def test_failure_must_repeat_on_wire(self):
        venue = Venue("fill")

        def flaky(offset, replay):
            if len(venue.calls) == 6:  # first repeated observation of the tie
                venue.tie = "cancel"
            return venue(offset, replay)

        with self.assertRaisesRegex(ValueError, "reproduce"):
            explore(flaky, radius=1)


if __name__ == "__main__":
    unittest.main()
