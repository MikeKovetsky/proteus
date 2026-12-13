# SPDX-FileCopyrightText: © 2026 Mike Kovetsky
# SPDX-License-Identifier: Apache-2.0
"""Build the Qubx gate simulator before running these offline exposure checks."""

import json
import unittest
from unittest.mock import Mock, call, patch

from . import exposure


def filled(order_id, qty):
    return (bytes([3, 0x41, order_id, qty]), bytes([4, 0x45, order_id, qty]), bytes([5, 0x49, order_id, 0]))


class Exposure(unittest.TestCase):
    def test_verilated_gate_then_two_independent_ledgers(self):
        settle = Mock(side_effect=filled)
        result = exposure.experiment(settle)
        self.assertEqual(json.loads(json.dumps(result)), result)
        first, second, oversized, killed = result["gate"]
        for order in (first, second):
            self.assertEqual(order["reply"], order["request"] + "00")
            self.assertEqual(order["audit"], "PASS_NEW_ORDER")
        self.assertEqual(oversized["audit"], "DROP_FAT_FINGER")
        self.assertEqual(killed["audit"], "DROP_KILL_SWITCH")
        self.assertFalse(oversized["passed"] or killed["passed"])
        self.assertEqual(settle.call_args_list, [call(1, 60), call(2, 60), call(1, 60)])
        self.assertEqual(result["cap"], 100)
        for name, accepted, blocked, total, excess in (
                ("naive", [1, 2], [], 120, 20), ("reserved", [1], [2], 60, 0)):
            row = result[name]
            self.assertEqual(row["accepted"], accepted)
            self.assertEqual(row["blocked"], blocked)
            self.assertEqual((row["pending"], row["position"], row["excess"]), (total, total, excess))

    def test_no_settlement_before_gate_checks_finish(self):
        settle = Mock(side_effect=filled)
        with patch.object(exposure, "ProteusHardwareGate") as factory:
            gate = factory.return_value.__enter__.return_value
            committed = Mock(audits=[0xA0], passed=True, tx_abort=False, overflow=False, raw_tx=b"")
            gate.submit.side_effect = [committed, committed, Mock(audits=[0xA0], passed=True)]
            with self.assertRaisesRegex(ValueError, "order 3"):
                exposure.experiment(settle)
            self.assertEqual(gate.submit.call_count, 3)
            settle.assert_not_called()

    def test_rejects_bad_settlement_evidence(self):
        for wrong in ((), filled(1, 60)[:-1], filled(2, 60), filled(1, 61), (b"\x03A\x01<", b"\x04C\x01<")):
            with self.subTest(wrong=wrong), self.assertRaises(ValueError):
                exposure.experiment(Mock(return_value=wrong))


if __name__ == "__main__":
    unittest.main()
