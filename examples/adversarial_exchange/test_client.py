# SPDX-FileCopyrightText: © 2026 Mike Kovetsky
# SPDX-License-Identifier: Apache-2.0

import unittest

from .client import CLIENTS, checked_frames, position

ACCEPT = b"\x03A\x11\x64"
FILL = b"\x04E\x11\x64"
CANCELED = b"\x04C\x11\x64"
LATE = b"\x05I\x11\x00"
REJECT = b"\x03J\x11\x00"


class GatewayTests(unittest.TestCase):
    def test_distinct_booking_errors(self):
        for events, expected in (
            ((ACCEPT, FILL, LATE), (100, 0, 100)),
            ((ACCEPT, FILL, LATE, FILL), (100, 0, 200)),
            ((ACCEPT, CANCELED), (0, 0, 0)),
            ((ACCEPT, CANCELED, CANCELED), (0, 0, 0)),
            ((REJECT,), (0, 0, 0)),
            ((b"\x03J\0\0",), (0, 0, 0)),
        ):
            with self.subTest(events=events):
                self.assertEqual(tuple(checked_frames(iter(events))), events)
                self.assertEqual(tuple(position(iter(events), c) for c in CLIENTS), expected)

    def test_all_share_quantities_and_nonzero_ids(self):
        for qty in range(1, 256):
            order = 256 - qty
            accepted = bytes([3, 65, order, qty])
            fill = bytes([4, 69, order, qty])
            late = bytes([5, 73, order, 0])
            self.assertEqual(position([accepted, fill, late, fill]), qty)
            self.assertEqual(position([accepted, fill, late, fill], "duplicate"), 2 * qty)

    def test_reject_bad_openings_and_lengths(self):
        for events in (
            None, (), ACCEPT, [None], [ACCEPT[:3]], [ACCEPT + b"x"], [FILL, LATE],
            [b"\x04A\x11\x64", CANCELED], [b"\x03X\x11\x64", CANCELED],
            [b"\x03A\x00\x64"], [b"\x03A\x11\x00"], [b"\x03J\x11\x01"],
            [REJECT, None], [ACCEPT], [ACCEPT, b""], [ACCEPT, FILL],
        ):
            with self.subTest(events=events):
                with self.assertRaises(ValueError):
                    position(events)

    def test_conflicts_never_count_as_replays(self):
        for tail in (
            [b"\x04C\x10\x64"], [b"\x04C\x11\x63"], [b"\x05C\x11\x64"],
            [FILL, b"\x05I\x10\x00"], [FILL, b"\x05I\x11\x01"], [FILL, CANCELED],
            [FILL, FILL, LATE], [FILL, LATE, CANCELED], [FILL, LATE, LATE],
            [FILL, LATE, FILL, FILL], [CANCELED, FILL], [CANCELED, CANCELED, CANCELED],
        ):
            for client in CLIENTS:
                with self.subTest(tail=tail, client=client):
                    with self.assertRaises(ValueError):
                        position([ACCEPT] + tail, client)

    def test_single_bit_corruptions_of_accepted_sessions(self):
        for frames in ((ACCEPT, FILL, LATE, FILL), (ACCEPT, CANCELED, CANCELED)):
            for index, frame in enumerate(frames):
                for bit in range(32):
                    corrupt = (int.from_bytes(frame, "big") ^ (1 << bit)).to_bytes(4, "big")
                    with self.subTest(frames=frames, index=index, bit=bit), self.assertRaises(ValueError):
                        position(frames[:index] + (corrupt,) + frames[index + 1:])

    def test_unknown_gateway_refused(self):
        with self.assertRaises(ValueError):
            position([ACCEPT, CANCELED], "typo")


if __name__ == "__main__":
    unittest.main()
