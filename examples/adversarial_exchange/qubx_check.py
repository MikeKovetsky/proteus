# SPDX-FileCopyrightText: © 2026 Mike Kovetsky
# SPDX-License-Identifier: Apache-2.0
"""Optional offline integration tests. Run with qubx[connectors]==5.9.0."""

import json
import unittest

from .qubx_replay import check

ACCEPT = b"\x03A\x4d\x64"
FILL = b"\x04E\x4d\x64"
CANCEL = b"\x04C\x4d\x64"
LATE = b"\x05I\x4d\x00"


class QubxChecks(unittest.TestCase):
    def test_replayed_fill_and_late_cancel_reach_reducer(self):
        result = check((ACCEPT, FILL, LATE, FILL))
        self.assertEqual(json.loads(json.dumps(result)), dict(
            version="5.9.0", position=100, status="FILLED", deals=1,
            events=["OrderAcceptedEvent", "OrderFilledEvent",
                    "OrderCancelRejectedEvent", "OrderFilledEvent"],
            statuses=["ACCEPTED", "FILLED", "FILLED", "FILLED"],
            ignored=[False, False, True, True],
        ))

    def test_cancel_and_replay_do_not_open_position(self):
        result = check((ACCEPT, CANCEL, CANCEL))
        self.assertEqual(result["position"], 0)
        self.assertEqual(result["status"], "CANCELED")
        self.assertEqual(result["deals"], 0)
        self.assertEqual(result["events"], ["OrderAcceptedEvent", "OrderCanceledEvent", "OrderCanceledEvent"])
        self.assertEqual(result["statuses"], ["ACCEPTED", "CANCELED", "CANCELED"])
        self.assertEqual(result["ignored"], [False, False, True])

    def test_rejection_without_acceptance(self):
        result = check((b"\x03J\x4d\x00",))
        self.assertEqual(result["status"], "REJECTED")
        self.assertEqual(result["position"], 0)
        self.assertEqual(result["events"], ["OrderRejectedEvent"])
        self.assertEqual(result["ignored"], [False])

    def test_sessions_are_independent(self):
        # Reuse the exact order ID across sessions, including quantity limits.
        for qty in (1, 255, 30, 1):
            with self.subTest(qty=qty):
                fill = (bytes([3, 65, 77, qty]), bytes([4, 69, 77, qty]), LATE)
                result = check(fill)
                self.assertEqual(result["position"], qty)
                self.assertEqual(result["status"], "FILLED")
                self.assertEqual(result["deals"], 1)
                self.assertEqual(check((ACCEPT, CANCEL))["position"], 0)

    def test_invalid_stream_fails_validation(self):
        for frames in ((ACCEPT, FILL), (ACCEPT, CANCEL, FILL), (ACCEPT, FILL, LATE, CANCEL)):
            with self.subTest(frames=frames), self.assertRaises(ValueError):
                check(frames)


if __name__ == "__main__":
    unittest.main()
