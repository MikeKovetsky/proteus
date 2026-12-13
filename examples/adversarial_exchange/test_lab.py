# SPDX-FileCopyrightText: © 2026 Mike Kovetsky
# SPDX-License-Identifier: Apache-2.0
"""End-to-end checks across two independently programmed Proteus tops."""

import json
import tempfile
import unittest
from copy import deepcopy
from pathlib import Path

from . import lab
from .bench import Pair, decode_uart
from .venue import compile_venue


class ExchangeLab(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(temp.cleanup)
        cls.folder = Path(temp.name)
        cls.report = lab.record(cls.folder, gate=True)

    def test_controlled_difference_of_one_row_and_two_ties(self):
        self.assertEqual(self.report["tie_row"], 15)
        left, right = (self.report["profiles"][k] for k in ("fill", "cancel"))
        differences = [(a["offset"], a["replay"]) for a, b in zip(left["cases"], right["cases"]) if a != b]
        self.assertEqual(differences, [(0, False), (0, True)])
        for policy, profile in self.report["profiles"].items():
            self.assertEqual(profile["inferred"], policy)
            self.assertEqual(len(profile["cases"]), 66)
            for c in profile["cases"]:
                self.assertEqual((c["match"], c["cancel"]), (32, 32 + c["offset"]))
                self.assertEqual(c["decision"], 4 + min(c["match"], c["cancel"]))
                filled = c["offset"] > 0 or (c["offset"] == 0 and policy == "fill")
                self.assertEqual(c["winner"], "fill" if filled else "cancel")
                qty = 100 if filled else 0
                self.assertEqual(c["positions"], {"correct": qty, "sequence": 0,
                                                  "duplicate": qty * (1 + c["replay"])})
                self.assertEqual(len(c["starts"]), 4 * len(c["frames"]))

    def test_four_witnesses_and_clean_reference(self):
        for policy, first in (("fill", 0), ("cancel", 1)):
            results = self.report["profiles"][policy]["results"]
            self.assertEqual(results["correct"]["failures"], 0)
            self.assertIsNone(results["correct"]["witness"])
            for client, repeat, qty in (("sequence", False, 0), ("duplicate", True, 200)):
                r = results[client]
                self.assertEqual(r["failures"], (17 - first) * (1 if repeat else 2))
                self.assertTrue(r["reproduced"])
                w = r["witness"]
                self.assertEqual((w["offset"], w["replay"], w["expected"], w["actual"]),
                                 (first, repeat, 100, qty))
                expected = ["03410764", "04450764", "05490700"] + (["04450764"] if repeat else [])
                self.assertEqual(w["frames"], expected)

    def test_exposure_on_simulated_gate_then_venue(self):
        risk = self.report["exposure"]
        self.assertEqual([e["passed"] for e in risk["gate"]], [True, True, False, False])
        self.assertEqual((risk["naive"]["position"], risk["reserved"]["position"]), (120, 60))
        self.assertEqual(risk["naive"]["settlements"][1]["frames"], ["0341023c", "0445023c", "05490200"])
        self.assertEqual(risk["reserved"]["settlements"], risk["naive"]["settlements"][:1])

    def test_html_embeds_real_sessions_and_replays_on_fresh_chips(self):
        page = (self.folder / "replay.html").read_text(encoding="utf-8")
        payload = page.split('type="application/json">', 1)[1].split("</script>", 1)[0]
        self.assertEqual(json.loads(payload), self.report)
        self.assertEqual(lab.replay(self.folder), self.report)

    def test_corrupted_image_and_shifted_edge_are_detected(self):
        with tempfile.TemporaryDirectory() as d:
            folder = Path(d)
            for path in self.folder.iterdir():
                (folder / path.name).write_bytes(path.read_bytes())
            image = folder / "fill.bin"
            original = image.read_bytes()
            image.write_bytes(original[:-1] + bytes([original[-1] ^ 1]))
            with self.assertRaisesRegex(ValueError, "image mismatch"):
                lab.replay(folder)
            image.write_bytes(original)
            report = folder / "report.json"
            evidence = json.loads(report.read_bytes())
            evidence["profiles"]["cancel"]["cases"][32]["pins"][1][0] += 1
            lab.write_json(report, evidence)
            with self.assertRaisesRegex(ValueError, "fresh RTL"):
                lab.replay(folder)

    def test_uart_rejects_runt_framing_error_and_truncation(self):
        case = self.report["profiles"]["fill"]["cases"][32]
        pins = case["pins"]
        start = case["starts"][0]
        self.assertEqual(pins[1][0], start)
        # Glitch before the first data bit, invisible to a center-only decoder.
        glitch = pins[:2] + [[start+4, 128], [start+5, 0]] + pins[2:]
        with self.assertRaisesRegex(ValueError, "grid"):
            decode_uart(glitch, 3000)
        with self.assertRaisesRegex(ValueError, "framing"):
            decode_uart([[0, 128], [1, 0]], 500)
        with self.assertRaisesRegex(ValueError, "truncated"):
            decode_uart(pins, case["starts"][-1]+199)

    def test_offline_replay_verifies_non_uart_pins_and_labels(self):
        profile = self.report["profiles"]["fill"]
        self.assertEqual(len(lab._verified_grid(profile, "fill")), 66)
        for fault in ("uart_only", "unarmed", "false_verdict", "late_release",
                      "match", "cancel", "decision", "offset", "winner", "position", "starts"):
            with self.subTest(fault=fault):
                changed = deepcopy(profile)
                case = changed["cases"][32]
                pins = case["pins"]
                if fault == "uart_only":
                    for sample in pins:
                        sample[1] &= 0x80
                elif fault == "unarmed":
                    for sample in pins:
                        sample[1] &= ~4
                elif fault == "false_verdict":
                    # Keep a legal pulse with the wrong winner, preserving UART.
                    for sample in pins:
                        if sample[1] & 8:
                            sample[1] ^= 8 | 16
                    case["winner"] = "cancel"
                elif fault == "late_release":
                    pins[-1][0] += 1
                elif fault == "winner":
                    case["winner"] = "cancel"
                elif fault == "position":
                    case["positions"]["correct"] += 1
                elif fault == "starts":
                    case["starts"][4] += 1
                else:
                    case[fault] += 1
                with self.assertRaises(ValueError):
                    lab._verified_grid(changed, "fill")

    def test_invalid_order_does_not_poison_next_session(self):
        with Pair(compile_venue("cancel").image) as pair:
            for args in ((-17, False), (17, True), (True, True), (1, 1), (0, True, 0),
                         (0, False, 7, 256), (0, False, 7, 0)):
                with self.subTest(args=args), self.assertRaises(ValueError):
                    pair.trial(*args)
            for order, qty in ((1, 255), (255, 1), (79, 82)):
                early = pair.trial(-1, True, order, qty)
                late = pair.trial(1, True, order, qty)
                self.assertEqual(early.frames[-1], bytes([4, 67, order, qty]))
                self.assertEqual(late.frames[-1], bytes([4, 69, order, qty]))


if __name__ == "__main__":
    unittest.main()
