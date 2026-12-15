# SPDX-FileCopyrightText: © 2026 Mike Kovetsky
# SPDX-License-Identifier: Apache-2.0
"""Verify sweep coverage on the emitted wires, independent of the scheduler."""
import unittest

from . import test_public
from .public_tests import DELAY, check_response
from .stress import cases
from .test_public import _read_word, _rises, _rows


def _selections(stimulus):
    """Yield select time, rising clock ticks, falling clock ticks and end."""
    previous = "10000"
    for tick, pins in _rows(stimulus):
        if pins[1] > previous[1]:
            start, up, down = tick, [], []
        if pins[2] != previous[2]:
            (up if pins[2] == "1" else down).append(tick)
        if pins[1] < previous[1]:
            yield start, up, down, tick
        previous = pins


class SweepTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.traces = {name: (stim, resp) for name, stim, resp in cases()}

    def test_contract_and_size(self):
        self.assertEqual(len(self.traces), 8 * 8)
        total = 0
        for name, (stim, resp) in self.traces.items():
            with self.subTest(trace=name):
                test_public.FixtureTests().check_stimulus(stim, resp)
                check_response(resp, resp)
                total += int(stim.splitlines()[0][7:])
        self.assertLess(total, 23_000_000)

    def test_seed_controls_jitter(self):
        self.assertEqual(next(cases()), next(cases()))
        self.assertNotEqual(next(cases(seed=1))[1], next(cases(seed=2))[1])
        self.assertEqual(len(list(cases(phases=1))), 8)
        with self.assertRaises(ValueError):
            next(cases(phases=0))

    def test_deadline_coverage(self):
        for phase in range(8):
            for delay in (4095, 4096, 4097):
                stim, _ = self.traces[f"stress_deadline_{delay}_{phase}"]
                # Alternate probe and flag reads. Check all three types
                # of scheduled event against the preceding timer origin.
                lengths, rises, falls = [], [], []
                for start, up, down, end in list(_selections(stim))[::2]:
                    times = [start] + up
                    if end - times[-1] == delay:
                        lengths.append(len(up))
                        self.assertEqual(times[-1] % 8, phase)
                    for i, tick in enumerate(up):
                        if tick - times[i] == delay:
                            rises.append(i + 1)
                            self.assertEqual(times[i] % 8, phase)
                        if down[i] - tick == delay:
                            falls.append(i + 1)
                            self.assertEqual(tick % 8, phase)
                self.assertEqual(lengths, list(range(35)))
                self.assertEqual(rises, [1, 8, 15, 16, 17, 24, 31, 32, 33])
                self.assertEqual(falls, [1, 15, 16, 31, 32, 33])

    def test_travel_at_commit(self):
        for phase in range(8):
            for opcode, op, stride in ((1, "append", 2), (2, "feed", 4), (3, "flush", 3)):
                stim, _ = self.traces[f"stress_{op}_{phase}"]
                pulses = list(_rises(stim, 4))
                probes = list(_selections(stim))[stride - 2::stride]
                observations = []
                for start, up, _, end in probes:
                    request = _read_word(stim, 3, up[:16])
                    self.assertEqual(request >> 13, opcode)
                    lanes = (request >> (1 if op == "feed" else 11)) & 3
                    first = next(p for p in pulses if start < p < end)
                    self.assertEqual(up[15] % 8, phase)
                    observations.append((lanes, first - up[15]))
                self.assertEqual(observations, [(m, d) for m in (1, 2, 3) for d in (-1, 0, 1)])

    def test_queued_gate_durations(self):
        for phase in range(8):
            stim, resp = self.traces[f"stress_queues_{phase}"]
            frames = list(_selections(stim))
            steps = [p + DELAY for p in _rises(stim, 4)]
            # Count enabled travel intervals directly at the pins.
            # Adjacent spans may give a single physical pulse.
            for lane in range(2):
                expected = []
                for _, up, _, _ in frames[3 * lane:3 * lane + 3]:
                    request = _read_word(stim, 3, up[:16])
                    self.assertEqual((request >> 11) & 3, 1 << lane)
                    gap = (request >> 6) & 31
                    width = ((request >> 1) & 31) + 1
                    expected.extend([0] * gap + [1] * width)
                gate = _read_word(resp, 6 + lane, steps)
                self.assertLess(len(expected), len(steps))
                self.assertEqual(f"{gate:0{len(steps)}b}",
                                 "".join(map(str, expected)).ljust(len(steps), "0"))

    def test_heartbeat_commit_collisions(self):
        timings = set()
        for phase in range(8):
            stim, resp = self.traces[f"stress_heartbeat_{phase}"]
            resets = [tick for tick, pins in _rows(stim) if pins == "10000"]
            pulses = list(_rises(stim, 4))
            frames = list(_selections(stim))
            self.assertEqual(len(frames), 14)
            self.assertEqual(len(pulses), 28)
            for i, (_, up, _, end) in enumerate(frames):
                commit = up[15]
                heartbeat = resets[i] + 144 + (11 + phase) * 255
                if i % 2:
                    self.assertEqual(end, commit + 144)
                else:
                    self.assertEqual(_read_word(resp, 5, up[16:]), 0x1805)
                timings.add((commit % 8, pulses[2 * i] - commit, heartbeat - commit))
            for gate in (6, 7):
                self.assertEqual(list(_rises(resp, gate)), [p + DELAY for p in pulses[::2]])
        offsets = {(d, 0) for d in range(1, 13)} | {(10, 9), (13, 12)}
        self.assertEqual(timings, {(phase, d, h) for phase in range(8) for d, h in offsets})


if __name__ == "__main__":
    unittest.main()
