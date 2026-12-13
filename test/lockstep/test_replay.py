# SPDX-License-Identifier: Apache-2.0
"""Check the real replay binary's error contract before scoring mutants."""
from pathlib import Path
import struct
import subprocess
import tempfile
import unittest

from mutants import BUILD, confirmed_mismatch


class ReplayErrors(unittest.TestCase):
    def test_bad_input_never_counts_as_a_mutation(self):
        good = next((BUILD / "traces").glob("*.trace"))
        raw = good.read_bytes()
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "bad.trace"
            for data in (None, b"x", b"PETR" + struct.pack("<II", 2, 0), raw[:-1], raw + b"x"):
                with self.subTest(size=None if data is None else len(data)):
                    if data is not None:
                        path.write_bytes(data)
                    result = subprocess.run([BUILD / "lockstep", good, path], capture_output=True, text=True)
                    self.assertEqual(result.returncode, 2, result.stdout[-500:])
                    self.assertIn("ERROR", result.stderr)
                    self.assertEqual(confirmed_mismatch(result), "")


if __name__ == "__main__":
    unittest.main()
