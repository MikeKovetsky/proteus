# SPDX-FileCopyrightText: © 2026 Mike Kovetsky
# SPDX-License-Identifier: Apache-2.0
"""Sanity checks on the public SpanRail fixtures and timing comparator."""
import os
from pathlib import Path
import tempfile
import unittest

from .public_tests import cases, check_directory, check_response


def _rows(blob):
    for row in blob.splitlines()[1:]:
        tick, vector = row.split(b" ")
        yield int(tick), vector.decode("ascii")


def _rises(blob, pin):
    level = "0"
    for t, bits in _rows(blob):
        if level == "0" and bits[pin] == "1":
            yield t
        level = bits[pin]


def _read_word(blob, pin, sample_ticks):
    rows = iter(_rows(blob))
    event = next(rows)
    word = ""
    for tick in sample_ticks:
        while event and event[0] <= tick:
            value = event[1][pin]
            event = next(rows, None)
        word += value
    return int(word, 2)


class FixtureTests(unittest.TestCase):
    def check_stimulus(self, stim, resp):
        records = stim.split(b"\n")
        self.assertRegex(records[0], rb"^SR1 IN [1-9][0-9]{2,7}$")
        self.assertEqual(records[1], b"0 10000")
        self.assertEqual(records[-1], b"")
        n = int(records[0][7:])
        self.assertTrue(144 <= n <= 60_000_000)
        self.assertEqual(resp.split(b"\n", 1)[0], f"SR1 OUT {n}".encode())
        last = 0
        prev = (1, 0, 0, 0, 0)
        rt = st = ct = dt = pt = 0
        for row in records[2:-1]:
            self.assertRegex(row, rb"^[1-9][0-9]{0,7} [01]{5}$")
            tick = int(row[:-6])
            r, s, c, d, p = vector = tuple(bit - 48 for bit in row[-5:])
            self.assertTrue(last < tick <= n - 144)
            self.assertNotEqual(vector, prev)
            if r:
                self.assertTrue(not any((s, c, d, p)))
            if c:
                self.assertTrue(s)
            if r != prev[0]:
                self.assertFalse(s or c or p)
                self.assertGreaterEqual(tick - max(rt, st, pt), 144)
                rt = tick
            if s != prev[1]:
                self.assertGreaterEqual(tick - max(rt, st), 144)
                if not s:
                    self.assertGreaterEqual(tick - ct, 72)
                st = tick
            if d != prev[3]:
                self.assertFalse(c)
                dt = tick
            if c != prev[2]:
                self.assertGreaterEqual(tick - ct, 72)
                if c:
                    self.assertGreaterEqual(tick - st, 144)
                    self.assertGreaterEqual(tick - dt, 24)
                else:
                    self.assertTrue(s)
                ct = tick
            if p != prev[4]:
                self.assertGreaterEqual(tick - pt, 72)
                self.assertGreaterEqual(tick - rt, 144)
                pt = tick
            last, prev = tick, vector
        self.assertFalse(prev[1] or prev[2] or prev[4])

    def test_all_stimuli_follow_input_contract(self):
        names = set()
        for name, stimulus, response in cases():
            with self.subTest(name=name):
                self.assertNotIn(name, names)
                names.add(name)
                self.check_stimulus(stimulus, response)
                check_response(response, response)
        self.assertIn("wrap", names)
        self.assertEqual(names - {"wrap"}, {name for name, _, _ in cases(quick=True)})

    def test_sample(self):
        name, stimulus, response = next(cases())
        self.assertEqual(name, "sample")
        clocks = list(_rises(stimulus, 2))
        self.assertEqual(_read_word(stimulus, 3, clocks[:16]), 0x3843)
        self.assertEqual(_read_word(response, 5, clocks[16:]), 0x1805)
        self.assertEqual(list(_rises(response, 6)), [3568])
        self.assertEqual(list(_rises(response, 7)), [3568])

    def test_one_tick_changes_read_and_clear_result(self):
        traces = {name: (stim, resp) for name, stim, resp in cases(quick=True)}
        for offset, when in ((-1, "before"), (0, "same"), (1, "after")):
            stim, resp = traces["clear_" + when]
            c = list(_rises(stim, 2))
            self.assertEqual(list(_rises(stim, 4))[1] - c[47], offset)
            self.assertEqual(_read_word(stim, 3, c[32:48]), 0xC802)
            self.assertEqual(_read_word(resp, 5, c[48:64]), 0x1800 if offset > 0 else 0x1801)
            self.assertEqual(_read_word(resp, 5, c[80:96]), 0x1801 if offset > 0 else 0x1800)
        with self.assertRaises(ValueError):
            check_response(traces["clear_same"][1], traces["clear_after"][1])

    def test_phase_walk_hits_all_adjacent_ticks(self):
        stimulus, response = next((s, r) for name, s, r in cases(quick=True) if name == "phase_walk")
        clocks = list(_rises(stimulus, 2))
        completions = list(_rises(stimulus, 4))[1::2]
        commits = clocks[47::96]
        self.assertEqual(len(completions), 24)
        self.assertEqual([(c % 8, p - c) for c, p in zip(commits, completions)],
                         [(phase, offset) for phase in range(8) for offset in (-1, 0, 1)])
        self.assertEqual(_read_word(response, 5, clocks[-16:]), 0x1818)


class ResponseTests(unittest.TestCase):
    # The two simultaneous logical transitions are at 152 and 312.
    expected = b"SR1 OUT 500\n0 ZZZZZZ00\n200 ZZZZZ011\n360 ZZZZZZ00\n"
    varied = (b"SR1 OUT 500\n0 ZZZZZZ00\n168 ZZZZZZ10\n211 ZZZZZ010\n248 ZZZZZ011\n"
              b"328 ZZZZZ010\n400 ZZZZZ000\n408 ZZZZZZ00\n")

    def test_per_pin_delays_and_inclusive_edges(self):
        self.assertEqual(check_response(self.expected, self.varied),
                         {"Q": [59, 96], "A": [16, 88], "B": [96, 16]})
        for old, new in ((b"168", b"167"), (b"248", b"249"), (b"328", b"327"), (b"408", b"409")):
            with self.subTest(tick=new), self.assertRaises(ValueError):
                check_response(self.expected, self.varied.replace(old, new))

    def test_wrong_drive_glitches_and_missing_edges(self):
        for invalid in (
            self.varied.replace(b"ZZZZZ010", b"ZZZZZ110"),
            self.varied.replace(b"400 ZZZZZ000", b"400 ZZZZZZ00"),
            self.expected.replace(b"360", b"210 ZZZZZZ11\n211 ZZZZZ011\n360"),
            self.expected.replace(b"360 ZZZZZZ00\n", b""),
            self.expected.replace(b"200 Z", b"200 0"),
            self.expected.replace(b"011", b"01Z"),
        ):
            with self.subTest(trace=invalid), self.assertRaises(ValueError):
                check_response(self.expected, invalid)

    def test_strict_trace_format(self):
        for bad in (
            b"", self.expected[:-1], self.expected + b"\n", b"\xef\xbb\xbf" + self.expected,
            self.expected.replace(b"\n", b"\r\n"), self.expected.replace(b"500", b"501"),
            self.expected.replace(b"500", b"0500"), self.expected.replace(b"OUT", b"IN"),
            self.expected.replace(b"200 ", b"0200 "), self.expected.replace(b"200 ", b"200  "),
            self.expected.replace(b"200 ", b"200\t"), self.expected.replace(b"360", b"500"),
            self.expected.replace(b"360", b"200"), self.expected.replace(b"360", b"199"),
            self.expected.replace(b"200", b"100 ZZZZZZ00\n200"),
            self.expected.replace(b"0 ZZZZZZ00", b"0 ZZZZZZ01"),
        ):
            with self.subTest(trace=bad), self.assertRaises(ValueError):
                check_response(self.expected, bad)

    def test_complete_batch_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            directory = root / "responses"
            directory.mkdir()
            traces = list(cases(quick=True))
            for name, _, response in traces:
                (directory / (name + ".resp")).write_bytes(response)
            self.assertEqual(check_directory(directory, quick=True), len(traces))
            with self.assertRaises(ValueError):
                check_directory(directory)  # wrap missing
            path = directory / "sample.resp"
            other = root / "sample"
            path.rename(other)
            for link in (path.symlink_to, lambda target: os.link(target, path)):
                link(other)
                with self.assertRaises(ValueError):
                    check_directory(directory, quick=True)
                path.unlink()
            other.rename(path)
            (directory / "extra").touch()
            with self.assertRaises(ValueError):
                check_directory(directory, quick=True)


if __name__ == "__main__":
    unittest.main()
