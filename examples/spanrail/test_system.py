# SPDX-FileCopyrightText: © 2026 Mike Kovetsky
# SPDX-License-Identifier: Apache-2.0
"""Run public pin trials and negative controls. No private grader is needed."""
from hashlib import sha256
from itertools import chain
from pathlib import Path
import subprocess
import tempfile
import unittest

from bakeoff.cand_table.compiler import compile_file, compile_text
from . import limits, public_tests, stress
from .build_rtl import HERE, build


class SpanRail(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.program = compile_file(HERE / "spanrail.fsm")
        cls.board = build(HERE / "host.hpp")

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.work = Path(folder.name)
        self.image = self.work / "spanrail.bin"
        self.image.write_bytes(self.program.image)

    def test_published_files(self):
        for row in (HERE / "PUBLIC.sha256").read_text().splitlines():
            digest, path = row.split("  ")
            self.assertEqual(sha256((HERE / path).read_bytes()).hexdigest(), digest, path)

    def test_companion(self):
        for name in ("test_lanes", "test_schedule"):
            with self.subTest(name=name):
                binary = self.work / name
                subprocess.run(["c++", "-std=c++17", "-O3", "-Wall", "-Wextra", "-Werror",
                                "-pedantic", HERE / "rtl" / (name + ".cpp"), "-o", binary],
                               check=True)
                subprocess.run([binary], check=True)

    def test_pin_traces(self):
        print(f"\n{self.program.states} states, {self.program.entries}/512 rows, "
              f"{len(self.program.image)} bytes", flush=True)
        stimuli = self.work / "input"
        stimuli.mkdir()
        responses = self.work / "output"
        expected = {}
        ticks = 0
        for name, source, reference in chain(public_tests.cases(), stress.cases(),
                                              limits.witness_cases(), limits.deadline_cases()):
            self.assertNotIn(name, expected)
            (stimuli / (name + ".stim")).write_bytes(source)
            expected[name] = reference
            ticks += int(source.split(b"\n", 1)[0].split()[-1])
        subprocess.run([self.board, self.image, stimuli, responses], check=True)
        self.assertEqual({p.name for p in responses.iterdir()}, {n + ".resp" for n in expected})
        delays = {pin: [] for pin in "QAB"}
        for name, reference in expected.items():
            with self.subTest(trace=name):
                actual = responses / (name + ".resp")
                self.assertFalse(actual.is_symlink())
                self.assertEqual(actual.stat().st_nlink, 1)
                for pin, measurements in public_tests.check_response(reference, actual.read_bytes()).items():
                    delays[pin].extend(measurements)
        print(f"Checked {len(expected)} public pin traces over {ticks:,} ticks", flush=True)
        for pin, samples in delays.items():
            self.assertTrue(samples)
            print(f"{pin} {len(samples):,} changes, delay {min(samples)}..{max(samples)} ticks")

    def test_wrong_parity_branch_is_detected(self):
        # Change only the on-chip decision. A host that computed answers
        # directly from stimuli could hide this fault.
        source = (HERE / "spanrail.fsm").read_text()
        self.assertEqual(source.count("=> c: odd"), 1)
        faulty = compile_text(source.replace("=> c: odd", "=> !c: odd"), "faulty.fsm")
        self.assertNotEqual(faulty.image, self.program.image)
        self.image.write_bytes(faulty.image)
        response = self.work / "fault.resp"
        subprocess.run([self.board, self.image, HERE / "public/sample.stim", response], check=True)
        with self.assertRaisesRegex(ValueError, "Q expected"):
            public_tests.check_response((HERE / "public/sample.resp").read_bytes(), response.read_bytes())

    def test_host_dependency(self):
        # The passive RTL bench stops on FIFO overflow. The frozen model
        # can also continue through it to show the missing physical edge.
        run = subprocess.run([build(), self.image, HERE / "public/sample.stim", self.work / "idle.resp"],
                             capture_output=True)
        self.assertEqual(run.returncode, 1)
        self.assertIn(b"host link reported overflow", run.stderr)
        for pull in (0, 1):
            failure = limits.counterexample(self.program.image, pull_q=pull)
            self.assertEqual(failure, (("rise",), limits.STEP + 96, "A must be high"))
