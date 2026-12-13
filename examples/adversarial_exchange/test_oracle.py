# SPDX-FileCopyrightText: © 2026 Mike Kovetsky
# SPDX-License-Identifier: Apache-2.0
"""Independent black-box exchange checks on Icarus with the functional IHP SRAMs."""

import subprocess
import tempfile
import unittest
from pathlib import Path

from examples.adversarial_exchange.venue import compile_venue

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]


class ExchangePins(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        work = tempfile.TemporaryDirectory(prefix="exchange-oracle-")
        cls.addClassCleanup(work.cleanup)
        cls.folder = Path(work.name)
        for policy in ("fill", "cancel"):
            (cls.folder / (policy + ".bin")).write_bytes(compile_venue(policy).image)
        sources = sorted((ROOT / "test/ihp_sram").glob("*.v"))
        sources += [ROOT / "src" / (name + ".v") for name in
                    ("project", "proteus_core", "proteus_fifo", "proteus_table", "proteus_trace")]
        sources.append(HERE / "oracle/exchange_tb.sv")
        subprocess.run(["iverilog", "-g2012", "-DFUNCTIONAL", "-s", "exchange_tb",
                        "-o", "oracle.vvp", *sources], cwd=cls.folder, check=True, timeout=30)

    def run_pins(self, *args):
        return subprocess.run(["vvp", "oracle.vvp", *args], cwd=self.folder, stdout=subprocess.PIPE,
                              stderr=subprocess.STDOUT, text=True, timeout=60)

    def test_wire_frames_and_reload(self):
        run = self.run_pins()
        self.assertEqual(run.returncode, 0, run.stdout)
        self.assertIn("EXCHANGE PASS: 134 races, 6 rejects, reset and reload", run.stdout)

    def test_checker_catches_wrong_tie_policy(self):
        run = self.run_pins("+wrong_tie")
        self.assertNotEqual(run.returncode, 0, run.stdout)
        self.assertIn("wrong winner", run.stdout)


if __name__ == "__main__":
    unittest.main()
