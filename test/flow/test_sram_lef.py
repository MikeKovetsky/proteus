# SPDX-FileCopyrightText: © 2026 Mike Kovetsky
# SPDX-License-Identifier: Apache-2.0
"""The LEF trimming of librelane_plugin_proteus: it opens the supply gaps and touches nothing else."""
import collections
import dataclasses
import os
import tempfile
import unittest

import fakes
from test_sram_pins import config

plugin, _ = fakes.load_plugin()

# Two supply columns and one signal, with the shapes and spelling of IHP's 512x32 LEF.
LEF = """VERSION 5.7 ;
MACRO SRAM
  SIZE 40 BY 100 ;
  PIN VDD!
    USE POWER ;
    PORT
      LAYER Metal4 ;
        RECT 4.26 0 7.07 38.825 ;
    END
  END VDD!
  PIN VDDARRAY!
    USE POWER ;
    PORT
      LAYER Metal4 ;
        RECT 4.26 45.465 7.07 100 ;
    END
  END VDDARRAY!
  PIN VSS!
    USE GROUND ;
    PORT
      LAYER Metal4 ;
        RECT 9.88 0 12.69 100 ;
    END
  END VSS!
  PIN A_DIN[0]
    USE SIGNAL ;
    PORT
      LAYER Metal4 ;
        RECT 20 0 21 38.825 ;
        RECT 20 45.465 21 100 ;
    END
  END A_DIN[0]
  OBS
    LAYER Metal3 ;
      RECT 0 39.085 9.62 45.205 ;
    LAYER Metal4 ;
      RECT 0 39.085 9.62 45.205 ;
      RECT 12.95 39.085 30 45.205 ;
      RECT 4 60 8 70 ;
  END
END SRAM
"""


class Trim(unittest.TestCase):
    def setUp(self):
        self.text, self.gaps = plugin._trim(LEF)

    def test_only_the_gap_in_the_split_supply_column_opens(self):
        self.assertEqual(self.gaps, [(4.26, 7.07)])
        before, after = LEF.splitlines(), self.text.splitlines()
        self.assertEqual([line.split() for line in after if line not in before], [
            "RECT 0.000 39.085 4.260 45.205 ;".split(), "RECT 7.070 39.085 9.620 45.205 ;".split()])
        lost = [line for line in before if line not in after]
        self.assertEqual(lost, [])  # the same RECT is still there once, on Metal3
        self.assertEqual(self.text.count("RECT 0 39.085 9.62 45.205 ;"), 1)

    def test_signal_gaps_and_blocks_inside_a_pin_stay_closed(self):
        self.assertIn("RECT 12.95 39.085 30 45.205 ;", self.text)
        self.assertIn("RECT 4 60 8 70 ;", self.text)

    def test_the_pins_are_untouched_and_a_second_pass_changes_nothing(self):
        self.assertEqual(self.text.split("  OBS")[0], LEF.split("  OBS")[0])
        self.assertEqual(plugin._trim(self.text), (self.text, []))

    def test_a_lef_without_obstructions_is_returned_as_it_was(self):
        text = LEF.split("  OBS")[0] + "END SRAM\n"
        self.assertEqual(plugin._trim(text), (text, []))


@dataclasses.dataclass
class Macro:
    lef: list
    gds: str = "macro.gds"


class Config(collections.UserDict):
    def copy(self, **changes):
        return Config({**self.data, **changes})


class Flow(unittest.TestCase):
    def test_the_flow_reads_the_trimmed_copy_and_leaves_the_pdk_alone(self):
        with tempfile.TemporaryDirectory() as folder:
            source = os.path.join(folder, "sram.lef")
            with open(source, "w") as f:
                f.write(LEF)
            other = os.path.join(folder, "plain.lef")
            with open(other, "w") as f:
                f.write("MACRO PLAIN\nEND PLAIN\n")
            start = Config(MACROS={"SRAM": Macro([source]), "PLAIN": Macro([other])}, KEEP=1)
            used = plugin.SramClassic(start, os.path.join(folder, "run")).run(None)
            (copy,) = used["MACROS"]["SRAM"].lef
            self.assertEqual(copy, os.path.join(folder, "run", "trimmed_lef", "sram.lef"))
            with open(copy) as f:
                self.assertEqual(f.read(), plugin._trim(LEF)[0])
            with open(source) as f:
                self.assertEqual(f.read(), LEF)
            self.assertEqual(used["MACROS"]["PLAIN"].lef, [other])
            self.assertEqual((used["MACROS"]["SRAM"].gds, used["KEEP"]), ("macro.gds", 1))

    def test_the_config_selects_it(self):
        self.assertEqual(config()["meta"]["flow"], plugin.SramClassic.__name__)


if __name__ == "__main__":
    unittest.main()
