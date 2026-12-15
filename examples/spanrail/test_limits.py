# SPDX-FileCopyrightText: © 2026 Mike Kovetsky
# SPDX-License-Identifier: Apache-2.0
"""Check the public single-wire alternatives and the FIFO exhaustion argument."""
import itertools
import unittest

from bakeoff.cand_table.compiler import compile_text
from examples.spanrail import limits as lim


def edges(wave, pin):
    return [t for t in range(1, len(wave)) if (wave[t] ^ wave[t - 1]) & pin]


class Observability(unittest.TestCase):
    def test_every_static_map_misses_a_necessary_input(self):
        positive = lim.waveform("rise")
        alternatives = {}
        for index, pin in enumerate(lim.WIRES):
            diff = [a ^ b for a, b in zip(positive, lim.waveform(pin)) if a != b]
            self.assertEqual(set(diff), {1 << index})
            if pin in "CP":
                self.assertEqual(len(diff), 1)
            alternatives[pin] = diff[0]
        # Include arbitrary output feedback pins, reordered and duplicate
        # selections. Selecting fewer pins can only reduce visibility.
        for inputs in itertools.product(range(8), repeat=4):
            mask = sum(1 << i for i in set(inputs))
            self.assertTrue(any(mask & diff == 0 for diff in alternatives.values()))

    def test_one_tick_expiries(self):
        for case, (phase, late) in lim.DEADLINES.items():
            with self.subTest(case=case):
                wave = lim.waveform(case)
                self.assertEqual(len(wave), lim.LONG_ROUND)
                self.assertEqual(wave[:144], bytes([lim.R]) * 144)
                self.assertEqual(wave[-144:], bytes(144))
                self.assertFalse(any(v & ~(lim.S | lim.C | lim.R) for v in wave))
                start, end = edges(wave, lim.S)
                self.assertGreaterEqual(start - edges(wave, lim.R)[0], 144)
                clocks = edges(wave, lim.C)
                self.assertEqual(len(clocks), 32)
                self.assertEqual(clocks[-2], lim.STATUS + phase)
                self.assertGreaterEqual(clocks[0] - start, 144)
                self.assertGreaterEqual(end - clocks[-1], 72)
                self.assertGreaterEqual(min(b - a for a, b in zip(clocks, clocks[1:])), 72)
                events = [start, *clocks[::2], end]
                expired = [i for i, (a, b) in enumerate(zip(events, events[1:]), 1)
                           if b - a > 4096]
                if late == "ok":
                    self.assertEqual(expired, [])
                else:
                    self.assertEqual(expired, [1 if late == "S" else int(late[1:])])
                    valid = lim.waveform(f"phase{phase}_ok")
                    diff = [(i, a ^ b) for i, (a, b) in enumerate(zip(valid, wave)) if a != b]
                    self.assertEqual(len(diff), 1)
                    self.assertEqual(diff[0][1], lim.S if late == "S" else lim.C)

    def test_no_assignment_covers_both_deadline_families_and_all_inputs(self):
        # For each machine count, find the observable inputs and eligibility
        # to be the first Q writer for the two valid STATUS selections.
        # A missing (pin, tick) makes a timed-out variant indistinguishable.
        needed = [set(), set()]
        for case, (phase, late) in lim.DEADLINES.items():
            if late != "ok":
                valid = lim.waveform(f"phase{phase}_ok")
                needed[phase].update((a ^ b, t) for t, (a, b) in
                                     enumerate(zip(valid, lim.waveform(case))) if a != b)
        for n in range(1, 5):
            differences = [{(pin, tick % n) for pin, tick in view} for view in needed]
            combined = {0}
            for turn in range(n):
                possible = set()
                # Replacing any feedback wire by an external input can only
                # increase the coverage used for this necessary-condition test.
                for pins in itertools.product((lim.R, lim.S, lim.C, lim.D, lim.P), repeat=4):
                    for delta in (-1, 0, 1):  # even allow B one tick ahead
                        seen = {(pin, (turn + (delta if i == 1 else 0)) % n)
                                for i, pin in enumerate(pins)}
                        coverage = sum(set(pins))
                        for i, view in enumerate(differences):
                            if view <= seen:
                                coverage |= 1 << (5 + i)
                        possible.add(coverage)
                combined = {x | y for x in combined for y in possible}
            self.assertNotIn(0b1111111, combined, f"{n} machines")

    def test_rounds_are_legal_and_only_the_positive_one_feeds(self):
        for case in lim.CASES:
            with self.subTest(case=case):
                w = lim.waveform(case)
                self.assertEqual(len(w), lim.ROUND)
                self.assertEqual(w[:144], bytes([lim.R]) * 144)
                self.assertEqual(w[-144:], bytes(144))
                self.assertFalse(any((v & lim.R and v != lim.R) or
                                     (v & lim.C and not v & lim.S) for v in w))
                for pin, gap in ((lim.S, 144), (lim.R, 144), (lim.P, 72), (lim.C, 72)):
                    ticks = edges(w, pin)
                    self.assertTrue(all(b - a >= gap for a, b in zip(ticks, ticks[1:])))
                for r in edges(w, lim.R) + [lim.ROUND]:
                    self.assertTrue(all(abs(t - r) >= 144 for t in edges(w, lim.P) + edges(w, lim.S)))
                changes = edges(w, lim.D)
                self.assertFalse(any(w[t] & lim.C for t in changes))
                clocks = edges(w, lim.C)
                for t in clocks[::2]:
                    self.assertTrue(all(not (0 <= t - d < 24) for d in changes))

                words, lengths = [], []
                selects = edges(w, lim.S)
                for start, end in zip(selects[::2], selects[1::2]):
                    pulses = [t for t in clocks if start < t < end]
                    self.assertGreaterEqual(pulses[0] - start, 144)
                    self.assertGreaterEqual(end - pulses[-1], 72)
                    self.assertLess(end - start, 4096)
                    lengths.append(len(pulses) // 2)
                    if lengths[-1] == 16:
                        words.append(int("".join(str(int(bool(w[t] & lim.D))) for t in pulses[::2]), 2))
                self.assertEqual(lengths, [16, 8, 8] if case == "S" else [16, 16])
                self.assertEqual(words[0], 0x4001)  # disable both feeds
                self.assertEqual(words[1:], [] if case == "S" else [0x2800 + (case == "D")])
                # A second reset enables feed. The append must commit before
                # travel, with correct parity, to load a zero-gap span on A.
                enabled = len(edges(w, lim.R)) == 3
                valid = len(words) == 2 and words[1] == 0x2800
                before = clocks[-2] < edges(w, lim.P)[0]
                self.assertEqual(enabled and valid and before, case == "rise")

    def test_longest_adversarial_sequence_fits(self):
        n = 4 * lim.FIFO_DEPTH + 1
        self.assertLessEqual(n * lim.LONG_ROUND, 60_000_000)
        lines = lim.stimulus(("rise",) * n).decode("ascii").splitlines()
        self.assertEqual(lines[0], f"SR1 IN {lim.ROUND * n}")
        self.assertLessEqual(lim.ROUND * n, 60_000_000)
        self.assertEqual([int(x.split()[0]) for x in lines if x.endswith(" 10000")],
                         [t + k * lim.ROUND for k in range(n) for t in (0, lim.SECOND_RESET)])

    def test_model_can_spend_fifo_capacity_but_cannot_renew_it(self):
        # A probe specific to these six stimuli. It only produces gate A.
        # At the fixed reset opportunity a helper communicates one bit by
        # filling TX1. The writer tests S, D, then C and P at the known
        # times. This defeats a naive single-round proof. Both machines
        # halt, so a second round must expose the missing rise.
        image = compile_text("""
            machine writer
            in Select=P1, Clk=P2, Bit=P3, Encoder=P4
            out GateA=P6, GateB=P7
            GateA=0, GateB=0, hold 3000
            nop => !Select: stop
            hold 779
            nop => Bit: stop | tx1: stop
            hold 11
            nop => !Clk: stop | Encoder: stop
            hold 10
            GateA=1
            stop: halt

            machine messenger
            in Reset=P0
            hold 2150
            nop => !Reset: endall
            push1=0
            push1=0
            push1=0
            push1=0
            endall: halt
        """, "two-machine-probe").image
        failure = lim.counterexample(image, pull_q=0)
        self.assertEqual(len(failure.sequence), 2)
        self.assertNotEqual(failure.sequence[0], "R")
        self.assertEqual(failure.tick, lim.ROUND + lim.STEP + 96)
        self.assertEqual(failure.reason, "A must be high")
        # With the default pull-up we also check the timeout families.
        self.assertEqual(lim.counterexample(image).sequence, ("phase0_ok",))

    def test_model_catches_absent_and_spurious_rises(self):
        image = compile_text("machine\nout X=P6, Y=P7\nX=0, Y=0, halt\n", "never").image
        self.assertEqual(lim.counterexample(image).sequence, ("rise",))
        image = compile_text("""
            machine
            in Step=P4
            out X=P6, Y=P7
            X=0, Y=0
            wait Step
            hold 20
            X=1, halt
        """, "always").image
        failure = lim.counterexample(image)
        self.assertEqual(failure.sequence, ("R",))
        self.assertEqual(failure.reason, "unexpected A rise")


if __name__ == "__main__":
    unittest.main()
