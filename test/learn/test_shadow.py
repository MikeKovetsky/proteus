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
                self.assertEqual(watch.conversations(), [])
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
                    self.assertEqual(watch.conversations()[0], word[:at_most])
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
        self.assertEqual(watch.conversations(), [])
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


class Hard(unittest.TestCase):
    """What a bus and a host do outside the tidy case."""

    def spoiled(self, table, part):
        """A copy that gets the first byte of the first register wrong by one bit."""
        first = part.store[0][0][0]

        def spoil(rows, phases):
            for q in range(len(rows)):
                for s, (to, out) in list(rows[q].items()):
                    if out == first and (s < 256 or s in (512, 513)):
                        rows[q][s] = (to, out ^ 1)

        return given(table, spoil)[0]

    def test_a_late_look_still_finds_the_wrong_conversation(self):
        """The host looks once in a while, and the device is reset in between. One of the conversations it hands
        back holds the wrong answer, and never more than it could belong to."""
        family, i = "spi registers", 1
        table, part = families.device(family, i), families.part(family, i)
        made, rng = self.spoiled(table, part), random.Random(4)
        idle = next(x for x in range(256) if x not in part.ops and x != part.switch)
        for wrong_at in range(12):
            with self.subTest(wrong_at=wrong_at), board.Board("spi", 5) as on:
                on.plug(table)
                on.load(made["image"])
                control, watch, words_, looks = judge.SpiController(on, made["khz"]), shadow.Watch("spi"), [], 0
                on.listen(True)
                for at in range(16):
                    if at % 3 == 0:
                        control.reset()
                        words_.append([])
                    word = [judge.SELECT, part.ops[0] if at == wrong_at else idle, 0, judge.DESELECT]
                    for s in word:
                        control.op(s)
                    words_[-1] += word
                    if rng.random() < 0.3:
                        watch.feed(*on.heard())
                        looks += 1
                on.run(400)
                watch.feed(*on.heard())
                found = watch.conversations()
                holds = [word for word in found if part.ops[0] in word]
                self.assertTrue(holds, (looks, found))
                self.assertTrue(all(any(whole[:len(word)] == word for whole in words_) for word in found))

    def test_a_wrong_answer_cut_off_by_a_reset_is_flagged_and_teaches_nothing_false(self):
        table, part = families.device("i2c registers", 2), families.part("i2c registers", 2)
        made = self.spoiled(table, part)
        with board.Board("i2c", 5) as on:
            on.plug(table)
            on.load(made["image"])
            control, watch = judge.I2cController(on, made["khz"]), shadow.Watch("i2c")
            on.listen(True)
            control.reset()
            asked = [judge.START + (part.address << 1 | 1), judge.READ_ACK]
            for s in asked:
                control.op(s)
            control.reset()
            for s in (judge.START + ((part.address ^ 0x10) << 1), judge.STOP):
                control.op(s)
            on.run(400)
            watch.feed(*on.heard())
        self.assertTrue(watch.mismatched)
        self.assertIn(asked, watch.conversations())

    def test_another_device_on_the_same_spi_wires_is_not_compared(self):
        table, part = families.device("spi registers", 1), families.part("spi registers", 1)
        made, _ = given(table)
        with board.Board("spi", 5) as on:
            on.plug(table)
            on.load(made["image"])
            control, watch = judge.SpiController(on, made["khz"]), shadow.Watch("spi")
            on.listen(True)
            control.reset()
            word = [judge.SELECT, part.ops[0], 0, judge.DESELECT]
            for turn in range(3):
                for s in word:
                    control.op(s)
                for bit in range(16):  # CS stays high. Another device answers another controller's bytes
                    level = board.P3 | (board.P2 if bit % 3 else 0)
                    on.far(board.P0 | board.P1 | board.P2 | board.P3, level)
                    on.run(15)
                    on.far(board.P0 | board.P1 | board.P2 | board.P3, level | board.P0)
                    on.run(15)
                on.far(board.P0 | board.P1 | board.P3, board.P3)
                on.run(60)
            on.run(200)
            watch.feed(*on.heard())
        self.assertFalse(watch.mismatched)
        self.assertEqual(watch.word, word * 3)

    def test_the_published_spi_limits_are_enough(self):
        for family, i in (("spi registers", 1), ("spi modes", 0), ("spi fields", 2)):
            table = families.device(family, i)
            made, _ = given(table)
            limits, rng = made["spi_timing"], random.Random(i)
            self.assertLessEqual(limits["sck_period"], 60000 // made["khz"])
            pins = board.P0 | board.P1 | board.P3
            with self.subTest(family), board.Board("spi", 5) as on:
                on.plug(table)
                on.load(made["image"])
                watch, sent = shadow.Watch("spi"), []
                on.listen(True)
                judge.SpiController(on, made["khz"]).reset()
                for word in split("spi", words(table, rng, 900)):
                    on.far(pins, 0)
                    on.run(limits["cs_lead"] - limits["sck_half"])
                    for s in word[1:-1]:
                        for bit in range(7, -1, -1):
                            level = board.P1 if s >> bit & 1 else 0
                            on.far(pins, level)
                            on.run(limits["sck_half"])
                            on.far(pins, level | board.P0)
                            on.run(limits["sck_half"])
                    on.far(pins, 0)
                    on.run(limits["cs_trail"])
                    on.far(pins, board.P3)
                    on.run(limits["cs_high"])
                    sent += word
                on.run(400)
                watch.feed(*on.heard())
                self.assertFalse(watch.mismatched)
                self.assertEqual(watch.word, sent)

    def test_the_loop_at_the_clock_of_the_board(self):
        """27 MHz, as on the Tang Nano 9K: a wrong copy is caught in its transaction and corrected."""
        family = "spi untraced"
        table, part = families.device(family, 0), families.part(family, 0)
        with board.Board("spi", 5) as on:
            on.plug(table)
            result, done, _ = bench.rounds(on, part, table, 3, enough=150, clock_khz=27000)
            self.assertEqual([row["outcome"] for row in done], [bench.CAUGHT, bench.QUIET])
            self.assertEqual(done[0]["flagged"], done[0]["should_flag"])
            self.assertEqual([(row["wrong_answers"], row["faults"], row["khz"]) for row in done], [(0, [], 900)] * 2)
            self.assertEqual(judge.judge(on, table, result)["verdict"], judge.EXACT)

    def test_a_mistake_without_a_recording_is_an_outcome_of_its_own(self):
        """The device is not reset for longer than the host can remember."""
        family = "spi untraced"
        table, part = families.device(family, 0), families.part(family, 0)
        made, model = given(table, lambda rows, phases: [
            rows[q].update({s: (to, out ^ 1) for s, (to, out) in rows[q].items() if s < 256 and out == part.plain[0]})
            for q in range(len(rows))])
        result = {"model": model, "shadow": made}
        rng = random.Random(2)
        quiet = [[judge.SELECT, 0, judge.DESELECT]] * (shadow.LONGEST // 3 + 1)
        coming = iter(quiet + [one for _ in range(80) for one in bench.manual(part, rng, 0.0)])
        with board.Board("spi", 5) as on:
            on.plug(table)
            row = bench.beside(on, table, result, coming, enough=len(quiet) + 40)
            self.assertEqual(row["outcome"], bench.UNTAUGHT)
            self.assertEqual((row["conversations"], row["flagged"]), ([], len(quiet) + 1))

    def test_a_dead_comparison_fails_the_count(self):
        table, part = families.device("spi modes", 0), families.part("spi modes", 0)
        first = part.store[0][0][0]
        right = shadow.MISMATCH
        shadow.MISMATCH = 0x00  # the chip now reports something the host does not take for a mismatch
        try:
            made, model = given(table, lambda rows, phases: [
                rows[q].update({s: (to, out ^ 1) for s, (to, out) in rows[q].items() if s < 256 and out == first})
                for q in range(len(rows))])
        finally:
            shadow.MISMATCH = right
        with board.Board("spi", 5) as on:
            on.plug(table)
            row = bench.beside(on, table, {"model": model, "shadow": made},
                               bench.traffic(part, random.Random(1)), enough=60)
        self.assertIsNotNone(row["should_flag"])
        self.assertIsNone(row["flagged"])
        rows = [{"family": "spi modes", "i": 0, "verdict": judge.MISSED, "rounds": [row]}]
        self.assertTrue(any("not flagged" in line for line in bench.failures(rows)))


class Reading(unittest.TestCase):
    """Watch alone, on bytes."""

    def setUp(self):
        self.R, self.B, self.S, self.E = shadow.RESET, shadow.BYTE, shadow.BEGIN, shadow.END
        self.bad = bytes((shadow.MISMATCH,))

    def test_a_recording_that_did_not_start_at_a_reset_is_not_used(self):
        R, B, S, E = self.R, self.B, self.S, self.E
        watch = shadow.Watch("spi")
        watch.feed(bytes((S, B, 1, E)), self.bad)
        watch.feed(bytes((R, S, B, 9, E)), b"")  # the copy was right here
        self.assertTrue(watch.mismatched)
        self.assertEqual(watch.conversations(), [])
        watch.feed(bytes((S, B)), self.bad)  # read in the middle of the transaction that broke it
        self.assertEqual(watch.conversations(), [])
        watch.feed(bytes((5, E)), b"")
        self.assertEqual(watch.conversations(), [[256, 9, 257, 256, 5, 257]])
        self.assertEqual((watch.transactions, watch.resets), (3, 1))

    def test_every_conversation_it_can_belong_to_is_kept(self):
        R, B, S, E = self.R, self.B, self.S, self.E
        watch = shadow.Watch("spi")
        watch.feed(bytes((R, S, B, 1, E, R, S, B, 2, E)), b"")
        watch.feed(bytes((R, S, B, 3, E)), b"")
        watch.feed(bytes((R, S, B, 4, E)), self.bad)
        self.assertEqual(watch.conversations(), [[256, x, 257] for x in (2, 3, 4)])

    def test_a_gap_spoils_it(self):
        watch = shadow.Watch("i2c")
        watch.feed(bytes((self.R, self.S, self.B)), b"", overflow=True)
        watch.feed(bytes((0xA0, 0x99, self.E)), self.bad, overflow=True)
        self.assertTrue(watch.lost and watch.mismatched)
        self.assertEqual(watch.conversations(), [])


if __name__ == "__main__":
    unittest.main()
