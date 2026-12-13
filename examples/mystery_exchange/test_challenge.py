# SPDX-FileCopyrightText: © 2026 Mike Kovetsky
# SPDX-License-Identifier: Apache-2.0
"""Blind discovery and replacement, including negative controls at every boundary."""

import json
import shutil
import tempfile
import unittest
from pathlib import Path

from . import challenge, equivalence, probe, referee, silicon, viewer


class Probe(unittest.TestCase):
    def test_every_octet_and_bad_stop_through_proteus(self):
        with probe.Board("spi") as chip:
            rx = probe.Receiver(chip)
            for value in range(256):
                self.assertEqual(rx.receive(512 | value << 1), value)
            with self.assertRaisesRegex(ValueError, "start"):
                rx.receive(513)
            with self.assertRaisesRegex(ValueError, "stop"):
                rx.receive(0)

    def test_link_only_allows_complete_bounded_words(self):
        link = probe.Probe(None, None)
        for word, want in ((b"\x06", 1), (b"\x03", 2), (bytes(65), 65)):
            with self.assertRaisesRegex(ValueError, "invalid query"):
                link.exchange(word, want)
        with self.assertRaisesRegex(ValueError, "measurement"):
            link.load(b"")
        self.assertEqual(link.exchange(b"", 0), (b"", b""))

    def test_different_secret_no_equal_clips(self):
        card = dict(clips=[[10, 20, 70], [60, 30, 10]], ties=["CFF", "FCC"], nonce="ff" * 16)
        with referee.Teacher(card) as original:
            rows, stats, log = probe.learn(original)
            equivalence.audit_queries(rows, stats, log)
            self.assertEqual(equivalence.read_rules(rows), dict(clips=card["clips"], ties=card["ties"]))
            self.assertEqual(equivalence.prove(card, rows)["pairs"], 16)
            self.assertNotIn("same_quantity", challenge.gateway.find(rows))
            with silicon.Pair(silicon.compile_model(rows).image) as pair:
                # Discovery leaves the original at the end of its last word.
                original.reset()
                pair.reset()
                for order, delta in [(2, 0), (1, 16), (1, 0), (2, -16), (1, 0), (1, 16)]:
                    self.assertEqual(original.step(order, delta), pair.step(order, delta)["event"])
        with self.assertRaisesRegex(ValueError, "two-action"):
            equivalence.audit_queries(rows, dict(stats, queries=0, frames=0), [])
        log[0][1] = "00" if log[0][1] != "00" else "ff"
        with self.assertRaisesRegex(ValueError, "contradicts"):
            equivalence.audit_queries(rows, stats, log)

    def test_no_order_semantics_sneak_into_the_classifier(self):
        class Toggle:
            @staticmethod
            def signals(word):
                state = 0
                frames = []
                for symbol in word:
                    frames.append(512 | ((231 - 103 * state + symbol) << 1))
                    state ^= symbol % 2
                return frames

        rows, stats, log = probe.learn(Toggle())
        self.assertEqual(len(rows), 2)
        self.assertEqual(equivalence.run(rows, [1, 4, 5, 0])[0], [232, 132, 133, 231])
        equivalence.audit_queries(rows, stats, log)


class Replacement(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temporary = tempfile.TemporaryDirectory()
        cls.addClassCleanup(temporary.cleanup)
        cls.root = Path(temporary.name)
        cls.folder = cls.root / "public"
        cls.folder.mkdir()
        cls.card = json.loads((challenge.HERE / "example.json").read_text())
        cls.sequence = []

        def observe(line):
            cls.sequence.append((line.split()[0], (cls.folder / "receipt.json").exists(),
                                 (cls.folder / "reveal.json").exists()))

        cls.report = challenge.record(cls.folder, cls.card, say=observe)

    def test_public_card_is_inferred_before_reveal(self):
        self.assertEqual(self.sequence[0], ("Venue", False, False))
        self.assertIn(("Frozen", True, False), self.sequence)
        self.assertEqual(self.sequence[-1], ("Revealed.", True, True))
        receipt = self.report["receipt"]
        self.assertEqual(receipt["commitment"], referee.commitment(self.card))
        self.assertEqual(receipt["rules"], dict(clips=[[40, 40, 20], [30, 50, 20]], ties=["FCF", "CFC"]))
        self.assertEqual(receipt["stats"]["states"], 16)
        self.assertLessEqual(receipt["stats"]["entries"], 512)
        self.assertEqual(self.report["proof"], dict(pairs=16, transitions=96, distinct_signatures=16))

    def test_cover_every_timing_and_successor_twice(self):
        sweep = self.report["matrix"]
        self.assertEqual((sweep["races"], sweep["held_out"], sweep["sessions"]), (1056, 960, 2112))
        self.assertEqual(len(self.report["corpus"]), 399)
        self.assertEqual(self.report["mutation"]["expected"] ^ self.report["mutation"]["observed"], 1)
        self.assertEqual(self.report["events"], sweep["wire_events"] + 1134 + 132 + 8)

    def test_one_clock_two_real_fills_and_one_replay(self):
        traces = self.report["fork"]
        self.assertEqual(len(traces), 33)
        self.assertEqual([step["event"] for step in traces[16]], [0x24, 0x56, 0x56, 0])
        tape = viewer.annotate(traces[17])
        self.assertEqual([step["event"] for step in tape], [0x24, 0x44, 0x44, 0x72])
        self.assertEqual([step["positions"]["correct"] for step in tape], [40, 80, 80, 80])
        self.assertEqual(tape[-1]["positions"]["duplicate"], 120)
        self.assertEqual(tape[-1]["positions"]["same_quantity"], 40)
        for i, trace in enumerate(traces):
            self.assertEqual(trace[1]["cancel"] - trace[1]["match"], i - 16)

    def test_shortest_failures_recur_in_independent_corpus(self):
        report, _ = challenge.verified_corpus(self.folder)
        self.assertEqual(set(report["witnesses"]), set(challenge.gateway.FAULTS))
        for name, w in report["witnesses"].items():
            self.assertEqual(w["shorter_checked"], 7)
            self.assertEqual([step["original"] for step in w["trace"]], w["events"])
            self.assertEqual([step["event"] for step in w["trace"]], w["events"])
            for case in report["corpus"]:
                if len(case["actions"]) < len(w["actions"]):
                    self.assertEqual(challenge.gateway.position(case["events"], name), case["expected"])

    def test_tamper_controls(self):
        with self.assertRaisesRegex(ValueError, "recorded digest"):
            challenge.restore(self.folder, "0" * 64)
        for name in challenge.FROZEN + ("reveal.json", "report.json"):
            sub = self.root / name.replace(".", "-")
            shutil.copytree(self.folder, sub)
            path = sub / name
            if name == "reveal.json":
                path.write_bytes(referee.encode(dict(self.card, nonce="0" * 32)))
            elif name == "report.json":
                data = json.loads(path.read_bytes())
                data["corpus"][0]["events"][0] ^= 1
                path.write_bytes(challenge.document(data))
            else:
                path.write_bytes(path.read_bytes() + b"0")
            with self.subTest(name=name), self.assertRaises(ValueError):
                challenge.verified_corpus(sub)
        # Editing both the log and its local checksum still contradicts the
        # separately frozen state table.
        (sub / "report.sha256").write_text(challenge.digest(path.read_bytes()))
        with self.assertRaisesRegex(ValueError, "captured tape"):
            challenge.verified_corpus(sub)

    def test_html_is_self_contained_and_driven_by_captures(self):
        viewer.render(self.folder, self.report)
        page = (self.folder / "replay.html").read_text(encoding="utf-8")
        raw = page.split('id="report">', 1)[1].split("</script>", 1)[0]
        data = json.loads(raw)
        self.assertNotIn("<script src=", page)
        self.assertIsNone(data["accounts"])
        self.assertEqual(data["receipt"], self.report["receipt"])
        for i, tape in enumerate(data["fork"]):
            self.assertEqual(tape[1]["offset"], i - 16)
            self.assertEqual(tape[1]["pins"], self.report["fork"][i][1]["pins"])
            self.assertEqual(tape[1]["event"], self.report["fork"][i][1]["original"])

    def test_corrupt_successor_with_correct_immediate_byte(self):
        rows = json.loads((self.folder / "model.json").read_bytes())
        rows[0][2][0] = 0
        with self.assertRaisesRegex(ValueError, "transition"):
            equivalence.prove(self.card, rows)

    def test_saved_program_reproduces_without_learning(self):
        report = challenge.replay(self.folder, self.report["receipt_sha256"])
        self.assertEqual(report, self.report)


if __name__ == "__main__":
    unittest.main()
