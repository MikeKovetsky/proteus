# SPDX-FileCopyrightText: © 2026 Mike Kovetsky
# SPDX-License-Identifier: Apache-2.0
"""Check the pin-level bridge independently of the SpanRail implementation.

source ~/oss-cad-suite/environment
LEARN_JOBS=2 python3 -m unittest examples.spanrail.rtl.test_bridge
"""

from pathlib import Path
import subprocess
import tempfile
import unittest

from bakeoff.cand_table.compiler import compile_text
from examples.spanrail.build_rtl import build

SAMPLE = Path(__file__).resolve().parents[1] / "public" / "sample.stim"
IDLE = """machine idle
    out GA=P6, GB=P7
    GA=0, GB=0, halt
"""
START = b"SR1 OUT 5800\n0 ZZZZZZ00\n"


class TestBridge(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.passive = build()

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.work = Path(folder.name)
        self.image = self.work / "program.bin"
        self.response = self.work / "out.resp"
        self.compile(IDLE)

    def compile(self, source):
        self.image.write_bytes(compile_text(source, "bridge.fsm").image)

    def invoke(self, source=SAMPLE, destination=None, binary=None, ok=True):
        destination = destination or self.response
        result = subprocess.run([binary or self.passive, self.image, source, destination],
                                capture_output=True, timeout=20)
        self.assertEqual(result.returncode, 0 if ok else 1, result.stderr)

    def test_idle(self):
        self.invoke()
        self.assertEqual(self.response.read_bytes(), START)

    def test_pullup_and_output_feedback(self):
        # Read driven-low Q back, then wait for the released line to rise.
        self.compile("""machine feedback
    in SELECT=P1, SENSE=P5.half
    out GA=P6, GB=P7, REPLY=P5
    GA=0, GB=0
    wait SELECT
    REPLY=0
    wait !SENSE
    REPLY=z
    wait SENSE
    GB=1, halt
""")
        self.invoke()
        self.assertEqual(self.response.read_bytes(),
                         START + b"323 ZZZZZ000\n327 ZZZZZZ00\n331 ZZZZZZ01\n")

    def test_one_response_per_encoder_edge(self):
        self.compile("""machine follow
    in ENCODER=P4
    out GA=P6, GB=P7, REPLY=P5
    GA=0, GB=0
low: REPLY=z, wait ENCODER
    REPLY=1, wait !ENCODER
    goto low
""")
        self.invoke()
        # Two synchronizer cycles, then one instruction after the branch.
        expected = "".join(f"{t+3} ZZZZZ100\n{t+83} ZZZZZZ00\n" for t in range(2880, 4161, 320))
        self.assertEqual(self.response.read_bytes(), START + expected.encode())

    def test_illegal_drive_is_visible(self):
        self.compile("""machine fault
    out GA=P6, GB=P7, BAD=P3
    GA=0, GB=0
    BAD=1, halt
""")
        self.invoke()
        self.assertEqual(self.response.read_bytes(), b"SR1 OUT 5800\n0 ZZZ1ZZ00\n")

    def test_host_link_and_batch_reset(self):
        # The loopback fixture sees only the host status and data nibble.
        self.compile("""machine handshake
    out GA=P6, GB=P7
    GA=0, GB=0, push1=0x0b
    wait rx0
    S=pop0
    => S==0xab: yes | no
yes: GA=1, halt
no: GB=1, halt
""")
        binary = build(Path(__file__).with_name("test_host.hpp"))
        self.assertNotEqual(self.passive, binary)
        stimuli = self.work / "samples"
        stimuli.mkdir()
        for case in ("a", "B_2"):
            (stimuli / (case + ".stim")).write_bytes(SAMPLE.read_bytes())
        out = self.work / "batch"
        self.invoke(stimuli, out, binary)
        self.assertEqual(sorted(p.name for p in out.iterdir()), ["B_2.resp", "a.resp"])
        self.invoke(binary=binary)
        self.assertEqual(self.response.read_bytes(), START + b"12 ZZZZZZ10\n")
        for path in out.iterdir():
            self.assertEqual(path.read_bytes(), self.response.read_bytes())

    def test_reject_partial_or_extra_image(self):
        image = self.image.read_bytes()
        for bad in (image[:-1], image + b"\x00"):
            self.image.write_bytes(bad)
            self.invoke(ok=False)
            self.assertFalse(self.response.exists())

    def test_fifo_overflow_fails_the_run(self):
        self.compile("""machine overflow
    in SELECT=P1
    wait SELECT
full: push1=0 => full
""")
        self.invoke(ok=False)
        self.assertFalse(self.response.exists())

    def test_reject_invalid_batch(self):
        folder = self.work / "files"
        folder.mkdir()
        self.invoke(folder, ok=False)
        (folder / "invalid.id.stim").write_bytes(SAMPLE.read_bytes())
        self.invoke(folder, ok=False)
        self.assertFalse(self.response.exists())

    def test_reject_invalid_files(self):
        stimulus = self.work / "invalid.stim"
        for bad in (b"SR1 IN 0\n", b"SR1 IN 144\n", b"SR1 IN 144\n0 10000",
                    b"SR1 IN 144\n0 10001\n", b"SR1 IN 144\n0 10000\n144 00000\n",
                    b"SR1 IN 144\n0 10000\n02 00000\n"):
            stimulus.write_bytes(bad)
            self.invoke(stimulus, ok=False)
            self.assertFalse(self.response.exists())

    def test_no_overwrite(self):
        self.response.write_bytes(b"preserve")
        self.invoke(ok=False)
        self.assertEqual(self.response.read_bytes(), b"preserve")
