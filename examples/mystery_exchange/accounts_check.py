# SPDX-FileCopyrightText: © 2026 Mike Kovetsky
# SPDX-License-Identifier: Apache-2.0
"""Optional, offline Qubx 5.9.0 observations. No venue or live connector required."""

import json
import unittest
from itertools import product

from .accounts import check
from .gateway import find, position
from .test_gateway import execute, table


class SimulatedAccounts(unittest.TestCase):
    def test_replayed_partial_changes_status_once_without_another_deal(self):
        # An observable lifecycle choice under this adapter's notification
        # order. The synthetic cancellation rejection is absent on the wire.
        case = check([0x24, 0x24, 0x24])
        self.assertEqual(case["version"], "5.9.0")
        self.assertEqual(case["position"], 40)
        self.assertEqual(case["deals"], 1)
        self.assertEqual(case["status_changes_on_replay"], [1])
        first, second, third = case["observations"]
        self.assertEqual([x["status"] for x in first["updates"]], ["PENDING_CANCEL", "ACCEPTED"])
        self.assertEqual((second["before"], second["after"]), ("ACCEPTED", "PARTIALLY_FILLED"))
        self.assertTrue(second["replay"])
        self.assertFalse(second["booked"])
        self.assertFalse(second["updates"][0]["ignored"])
        self.assertTrue(all(x["ignored"] for x in third["updates"]))

    def test_notification_order_control(self):
        case = check([0x24, 0x24], rejection_first=True)
        self.assertEqual(case["status_changes_on_replay"], [])
        self.assertEqual([x["after"] for x in case["observations"]], ["PARTIALLY_FILLED"] * 2)
        self.assertTrue(all(u["ignored"] for u in case["observations"][1]["updates"]))
        self.assertEqual((case["position"], case["deals"]), (40, 1))

    def test_delivery_order_independent_of_event_time_on_all_short_histories(self):
        rows = table()
        histories = [list(execute(rows, actions)) for n in range(1, 4) for actions in product(range(7), repeat=n)]
        self.assertEqual(len(histories), 399)
        for earlier, first in product((False, True), repeat=2):
            with self.subTest(rejection_earlier=earlier, rejection_first=first):
                changed = 0
                for tape in histories:
                    outcome = check(tape, rejection_earlier=earlier, rejection_first=first)
                    self.assertEqual(outcome["position"], position(tape))
                    changed += bool(outcome["status_changes_on_replay"])
                    original = None
                    for event in outcome["observations"]:
                        updates = event["updates"]
                        if len(updates) != 2:
                            continue
                        fill, reject = reversed(updates) if first else updates
                        self.assertEqual(reject["type"], "OrderCancelRejectedEvent")
                        self.assertEqual(reject["event_time_us"] - fill["event_time_us"], -1 if earlier else 1)
                        self.assertEqual(reject["received_us"] - fill["received_us"], -1 if first else 1)
                        stamps = (fill["event_time_us"], reject["event_time_us"])
                        if event["replay"]:
                            self.assertEqual(stamps, original)
                        else:
                            original = stamps
                self.assertEqual(changed, 0 if first else 40)

    def test_equal_clips_and_cancel_of_remaining_twenty(self):
        case = check(bytes.fromhex("24 44 44 72 72 00"))
        self.assertEqual(case["filled"], [80, 0])
        self.assertEqual(case["statuses"], ["CANCELED", "ACCEPTED"])
        self.assertEqual((case["position"], case["deals"]), (80, 2))
        self.assertEqual([x["position"] for x in case["observations"]], [40, 80, 80, 80, 80, 80])
        self.assertEqual(case["observations"][-1]["updates"], [])
        self.assertEqual(case, json.loads(json.dumps(case)))

    def test_two_concurrent_orders_share_one_account(self):
        for first in (True, False):
            case = check(bytes.fromhex("24 a3 44 44 72 c5 e2 e2 80 00"), rejection_first=first)
            self.assertEqual(case["statuses"], ["CANCELED", "FILLED"])
            self.assertEqual(case["filled"], [80, 100])
            self.assertEqual(case["deals"], 5)
            self.assertEqual(case["position"], 180)
            self.assertEqual([x["position"] for x in case["observations"]],
                             [40, 70, 110, 110, 110, 160, 180, 180, 180, 180])

    def test_every_minimized_fault_keeps_the_reference_position(self):
        for name, result in find(table()).items():
            with self.subTest(name=name):
                case = check(result["events"])
                self.assertEqual(case["position"], result["expected"])
                self.assertEqual([o["position"] for o in case["observations"]], result["expected_path"])
                self.assertNotEqual(case["position"], result["actual"])

    def test_fresh_accounts_and_malformed_input(self):
        self.assertEqual(check([0x24])["position"], 40)
        self.assertEqual(check([])["position"], 0)
        self.assertEqual(check([0, 0, 0x3a, 0xba, 128])["statuses"], ["CANCELED", "CANCELED"])
        with self.assertRaises(ValueError):
            check([0x24, 0x44, 0x24])
