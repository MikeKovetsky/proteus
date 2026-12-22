# SPDX-FileCopyrightText: © 2026 Mike Kovetsky
# SPDX-License-Identifier: Apache-2.0
"""The copy beside its original, on RTL: what the chip records is what was said, it flags a wrong copy in the
transaction that was wrong and never a right one, it touches no pin of the bus, and what it recorded teaches the
learner what its own questions could not."""

import random
import unittest

import common
from learn.host import session, shadow
from learn.host.model import Model
from learn.lab import board, cloning, devices, families, judge
from learn.lab import shadow as bench
from test_generators import Fan

GIVEN = [("spi registers", 1), ("spi modes", 0), ("spi untraced", 0), ("spi fields", 2),
         ("i2c registers", 2), ("i2c modes", 0), ("i2c untraced", 0), ("i2c fields", 1)]


def given(table, spoil=None):
    """The shadow of a machine that is given and not learned, after `spoil` has had the model's rows."""
    told = session.settings({"bus": table.bus})
    bus = session.BUSES[table.bus](told)
    alphabet, defaults, phases, rows = cloning.described(table, bus)
    if spoil:
        spoil(rows, phases)
    model = Model(bus, phases, rows, alphabet, defaults, [()] * len(rows), [()] * len(rows))
    return shadow.program(bus, model), session.exported(model, bus)


def words(table, rng, count):
    """Symbols the bus allows, half of them those that lead somewhere."""
    truth = judge.TRUTH[table.bus](table)
    minimal = judge.Minimal(truth)
    q, out = minimal.start, []
    while len(out) < count or minimal.phase[q] != 0:
        row = minimal.rows[q]
        usual = max(set(row.values()), key=list(row.values()).count)
        rare = [s for s in row if row[s] != usual]
        s = rng.choice(rare if rare and rng.random() < 0.6 else list(row))
        if len(out) >= count:  # end it
            s = judge.DESELECT if table.bus == "spi" else judge.STOP if judge.STOP in row else judge.READ_NACK
        q = row[s][0]
        out.append(s)
    return out


def split(bus, word):
    """The word in whole transactions, each ending as the bus goes idle."""
    last, out, part = judge.DESELECT if bus == "spi" else judge.STOP, [], []
    for s in word:
        part.append(s)
        if s == last:
            out.append(part)
            part = []
    return out


def run(table, made, word, gap=4):
    """The word at the shadow's rate. (Watch, pins, per transaction whether a mismatch had been reported)."""
    with board.Board(table.bus, 5) as on:
        on.plug(table)
        assert on.load(made["image"])
        control, watch, when = judge.CONTROLLER[table.bus](on, made["khz"]), shadow.Watch(table.bus), []
        on.listen(True, gap)
        control.reset()
        on.clear()
        for transaction in split(table.bus, word):
            for s in transaction:
                control.op(s)
            on.run(400)
            watch.feed(*on.heard(), bool(on.pins().status & judge.OVERFLOW))
            when.append(watch.mismatched)
        return watch, on.pins(), when


class Shadow(unittest.TestCase):
    def test_a_right_copy_is_quiet_and_the_recording_is_what_was_said(self):
        for at, (family, i) in enumerate(GIVEN):
            with self.subTest(family):
                table = families.device(family, i)
                made, _ = given(table)
                self.assertIsNotNone(made["image"], made["reason"])
                word = words(table, random.Random(at), 1200)
                watch, pins, when = run(table, made, word)
                self.assertEqual(watch.word, word)
                self.assertFalse(watch.mismatched or watch.lost or watch.trapped)
                self.assertIsNone(watch.counterexample())
                self.assertEqual(pins.drove, bench.ONLY)
                self.assertFalse(pins.contention)

    def test_a_wrong_copy_is_flagged_in_the_transaction_that_was_wrong(self):
        flagged = 0
        for at in range(40):
            family, i = GIVEN[at % len(GIVEN)]
            table = families.device(family, i)
            rng = random.Random(at)

            def spoil(rows, phases):
                """One bit of one state's answers, or one transition sent to another state of the same phase."""
                sends = [q for q in range(len(rows)) if any(s < 256 or s in (512, 513) for s in rows[q])
                         and (table.bus == "spi" and phases[q] == 1 or phases[q] == 2)]
                q = rng.choice(sends)
                if rng.random() < 0.5:
                    bit = 1 << rng.randrange(8)
                    for s, (to, out) in list(rows[q].items()):
                        if s < 256 or s in (512, 513):
                            rows[q][s] = (to, out ^ bit)
                else:
                    s = rng.choice(list(rows[q]))
                    to, out = rows[q][s]
                    rows[q][s] = (rng.choice([p for p in range(len(rows)) if phases[p] == phases[to]]), out)

            with self.subTest(family=family, seed=at):
                made, model = given(table, spoil)
                word = words(table, rng, 1200)
                truth = judge.TRUTH[table.bus](table)
                rows, learned = [{s: (to, out) for s, to, out in row} for row in model["rows"]], set(model["alphabet"])
                state, q, expected = (0, 0), 0, []
                wrong = False
                for transaction in split(table.bus, word):
                    for s in transaction:
                        state, out = truth.step(state, s)
                        found = None if wrong else judge.hypothesis_step(truth, model, rows, learned, q, s)
                        if found is None or found[1] != out:
                            wrong = True
                        else:
                            q = found[0]
                    expected.append(wrong)
                watch, pins, when = run(table, made, word)
                self.assertEqual(when, expected)
                self.assertEqual(watch.word, word)
                self.assertEqual(pins.drove, bench.ONLY)
                if wrong:
                    flagged += 1
                    at_most = sum(len(part) for part in split(table.bus, word)[:expected.index(True) + 1])
                    self.assertEqual(watch.counterexample(), word[:at_most])
        self.assertGreaterEqual(flagged, 20)

    def test_the_longest_i2c_decision_that_each_rate_allows(self):
        for split_, k, khz in ((False, 12, 400), (True, 3, 400), (False, 13, 100), (True, 4, 100), (True, 63, 100)):
            with self.subTest(k=k, split=split_):
                table = devices.i2c_table(Fan(k, split_))
                made, _ = given(table)
                self.assertEqual(made["khz"], khz, made)
                word = words(table, random.Random(k), 600)
                watch, pins, _ = run(table, made, word)
                self.assertFalse(watch.mismatched)
                self.assertEqual(watch.word, word)
        made, _ = given(devices.i2c_table(Fan(64, True)))
        self.assertIsNone(made["image"])
        self.assertIn("100 kHz", made["reason"])

    def test_a_host_that_reads_too_slowly_knows_it(self):
        table = families.device("spi modes", 0)
        made, _ = given(table)
        word = words(table, random.Random(1), 400)
        watch, pins, _ = run(table, made, word, gap=2000)
        self.assertTrue(watch.lost)
        self.assertIsNone(watch.counterexample())
        self.assertEqual(pins.drove, bench.ONLY)

    def test_a_conversation_teaches_what_questions_missed(self):
        for family in ("spi untraced", "i2c untraced"):
            with self.subTest(family):
                table, part = families.device(family, 1), families.part(family, 1)
                before = common.learn(table)
                self.assertEqual(common.verdict(table, before), judge.MISSED)
                rng = random.Random(3)
                plain = [bench.manual(part, rng, 0.0) for _ in range(30)]
                word = [s for some in plain + [bench.manual(part, rng, 1.0)] for one in some for s in one]
                after = common.learn(table, seen=[word])
                self.assertEqual(common.verdict(table, after), judge.EXACT)
                self.assertGreater(after["stats"]["found_by"]["seen"], 0)
                self.assertTrue(any("earlier copy" in line for line in after["warnings"]))
                same = common.learn(table, seen=[[s for some in plain for one in some for s in one]])
                self.assertEqual(same["model"], before["model"])

    def test_what_can_be_told(self):
        table = families.device("spi modes", 0)
        for told in ({"seen": [[]]}, {"seen": [[258]]}, {"seen": [7]}, {"seen": [[True]]}, {"shadow": 2},
                     {"seen": [[0] * (shadow.LONGEST + 1)]}, {"frame_bytes": 1, "shadow": 1}):
            result = common.learn(table, **told)
            self.assertEqual(result["code"], "told", told)


class Reading(unittest.TestCase):
    """Watch alone, on bytes."""

    def test_only_a_recording_from_a_reset_counts(self):
        R, B, S, E = shadow.RESET, shadow.BYTE, shadow.BEGIN, shadow.END
        watch = shadow.Watch("spi")
        watch.feed(bytes((S, B, 1, E)), bytes((shadow.MISMATCH,)))
        self.assertIsNone(watch.counterexample())
        watch.feed(bytes((R, S, B)), b"")
        self.assertIsNone(watch.counterexample())
        watch.feed(bytes((9, E)), b"")
        self.assertEqual(watch.counterexample(), [256, 9, 257])
        watch.feed(bytes((S, B, 5, E, R)), b"")
        self.assertEqual(watch.counterexample(), [256, 9, 257])
        self.assertEqual((watch.transactions, watch.resets), (3, 2))

    def test_a_gap_spoils_it(self):
        watch = shadow.Watch("i2c")
        watch.feed(bytes((shadow.RESET, shadow.BEGIN, shadow.BYTE)), b"", overflow=True)
        watch.feed(bytes((0xA0, 0x99, shadow.END)), bytes((shadow.MISMATCH,)), overflow=True)
        self.assertTrue(watch.lost)
        self.assertIsNone(watch.counterexample())


if __name__ == "__main__":
    unittest.main()
