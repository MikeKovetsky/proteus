# SPDX-License-Identifier: Apache-2.0
"""Changing either clock option must never select an incompatible bitstream."""
from pathlib import Path
import subprocess
import tempfile
import unittest

PROJECT = Path(__file__).resolve().parents[2] / "fpga" / "tang_nano_9k"


class ClockSelection(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.build = Path(directory.name)

    def dry_run(self, *options):
        return subprocess.check_output(
            ["make", "-n", "BUILD=" + str(self.build), *options], cwd=PROJECT, text=True)

    def cached(self, variant):
        folder = self.build / variant
        folder.mkdir()
        for suffix in (".json", "_pnr.json", ".fs"):
            (folder / ("proteus_tang9k" + suffix)).touch()

    def test_cached_crystal_is_never_programmed_as_pll(self):
        self.cached("pll0-27MHz")
        self.assertNotIn("yosys -p", self.dry_run("bitstream"))
        pll = self.dry_run("USE_PLL=1", "FREQ=60", "sram")
        self.assertIn("yosys -p", pll)
        self.assertNotIn("-DFPGA_CLK_27M", pll)
        self.assertIn("--freq 60", pll)
        self.assertIn("pll1-60MHz/proteus_tang9k.fs", pll.splitlines()[-1])
        self.assertIn("--freq 28", self.dry_run("FREQ=28", "bitstream"))

    def test_cached_pll_is_never_programmed_as_crystal(self):
        self.cached("pll1-60MHz")
        self.assertNotIn("yosys -p", self.dry_run("USE_PLL=1", "bitstream"))
        crystal = self.dry_run("flash")
        self.assertIn("-DFPGA_CLK_27M", crystal)
        self.assertIn("--freq 27", crystal)
        self.assertIn("pll0-27MHz/proteus_tang9k.fs", crystal.splitlines()[-1])
        self.assertIn("-DFPGA_CLK_27M", self.dry_run("FREQ=60", "bitstream"))
