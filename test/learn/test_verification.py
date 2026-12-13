# SPDX-License-Identifier: Apache-2.0
"""Check what a clone promises at its pins, and what counts as evidence."""
import io
import subprocess
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

from common import Ideal, ROOT
from examples.blind_swap.controller import ResponseMismatch, exercise
from learn import challenge
from learn.host import session
from learn.lab import board, cloning, devices, judge, mystery, swap


CARD = challenge.read_card(ROOT / "examples/blind_swap/example.json")


def public_result(clock_khz=60000):
    table = devices.spi_table(mystery.Peripheral(CARD))
    settings = dict(bus="spi", clock_khz=clock_khz, serve=clock_khz // 10, frame_bytes=8)
    result = session.run(settings, Ideal(table))
    if not result["ok"]:
        raise AssertionError(result["reason"])
    return table, result


class Timing(unittest.TestCase):
    def test_spi_frame_boundaries(self):
        """Test the advertised minima at eight subcycle phases and both odd-period splits."""
        rtl = [ROOT / "src/project.v", *sorted((ROOT / "src").glob("proteus_*.v")),
               *sorted((ROOT / "test/ihp_sram").glob("*.v"))]
        tb = Path(__file__).with_name("spi_boundaries.sv")
        with tempfile.TemporaryDirectory() as folder:
            subprocess.run(["iverilog", "-g2012", "-DFUNCTIONAL", "-s", "spi_boundaries", "-o", "check",
                            tb, *rtl], cwd=folder, check=True)

            def boundaries(table, image, clock, timing):
                truth = judge.SpiTruth(table)
                state, expected = (0, judge.HIGH), []
                for op in (judge.SELECT, 0, judge.DESELECT, judge.SELECT, 0x2B, 0):
                    state, byte = truth.step(state, op)
                    if op < 256:
                        expected.append(byte)
                Path(folder, "image.hex").write_text("".join("%02x\n" % b for b in image))
                args = ["vvp", "check", "+length=%d" % len(image), "+want=" + bytes(expected).hex(),
                        "+half_ps=%d" % round(500000000 / clock), "+period=%d" % timing["sck_period"],
                        "+gap=%d" % timing["cs_high"], "+lead=%d" % timing["cs_lead"],
                        "+trail=%d" % timing["cs_trail"]]
                result = subprocess.run(args, cwd=folder, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                        timeout=30, text=True)
                self.assertEqual(result.returncode, 0, result.stdout)
                self.assertIn("PASS all phases", result.stdout)

            for clock in (60000, 27000):
                table, result = public_result(clock)
                timing = result["stats"]["spi_timing"]
                # The former 6-clock gap, 5-clock lead and near-zero trail
                # left the first bit floating even with the public image.
                self.assertEqual(timing, dict(sck_period=10, sck_half=5, cs_high=10, cs_lead=10, cs_trail=2))
                self.assertIn("CS high 10", " ".join(result["differs"]))
                boundaries(table, result["image"], clock, timing)
            for params, rate, depth in (((1, 0, 0), 6000, 0), ((2, 20, 19), 5000, 4), ((2, 20, 19), 3000, 12)):
                table = cloning.scrambled("spi", *params)
                made, _ = cloning.generate(table, rate)
                self.assertEqual(made["chain"], depth)
                boundaries(table, made["image"], 60000, made["spi_timing"])

    def test_27mhz_judge_rejects_slow_image_at_2700khz(self):
        table = devices.spi_table(mystery.Peripheral(CARD))
        inputs = [256, 257, *CARD["key"], CARD["read"], CARD["status"], CARD["clear"]]
        result = session.run(dict(bus="spi", clock_khz=27000, rate=1500, inputs=inputs), Ideal(table))
        self.assertEqual(result["stats"]["chain"], 6)
        with board.Board("spi") as dut:
            self.assertEqual(judge.judge(dut, table, result)["verdict"], judge.EXACT)
            report = judge.judge(dut, table, result, rates=[2700])
        self.assertEqual(report["verdict"], judge.WRONG_CLONE)
        self.assertEqual(report["clone"][0]["clock_khz"], 27000)
        self.assertIn("MISO is not driven", report["clone"][0]["fault"])

    def test_27mhz_i2c_and_spi_periods_at_the_pins(self):
        with board.Board("i2c") as dut:
            dut.plug(devices.thermometer())
            dut.log()
            judge.play(dut, 100, (judge.START + 0x90, 0, judge.STOP), clock_khz=27000)
            log = dut.records()
            rises = [t for (_, a, *_), (t, b, *_) in zip(log, log[1:]) if (a & 1) == 0 and b & 1]
            self.assertEqual(rises[1] - rises[0], 270)
        table, result = public_result(27000)
        with board.Board("spi") as dut:
            self.assertTrue(dut.load(result["image"]))
            dut.log()
            self.assertEqual(judge.play(dut, 2700, (judge.SELECT, 0x2B, 0, judge.DESELECT),
                                        clock_khz=27000), [0, 255, CARD["labels"][0], 0])
            log = dut.records()
            rises = [t for (_, a, *_), (t, b, *_) in zip(log, log[1:]) if (a & 1) == 0 and b & 1]
            self.assertEqual([b - a for a, b in zip(rises, rises[1:])], [10] * 15)


class Evidence(unittest.TestCase):
    def test_receipt_required_before_load(self):
        _, result = public_result(27000)
        with tempfile.TemporaryDirectory() as folder, redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            receipt = challenge.freeze(Path(folder), mystery.commitment(CARD), challenge.families.digest(), result)
            with patch.object(challenge, "bridge") as bridge:
                for digest in ("", " ", "not hex", "0" * 64):
                    with self.assertRaisesRegex(ValueError, "receipt"):
                        challenge.restore(Path(folder), digest)
                    self.assertEqual(challenge.main(["load", folder, "--port", "fake", "--receipt", digest]), 1)
                bridge.assert_not_called()
                self.assertEqual(challenge.main(["load", folder, "--port", "fake", "--receipt", receipt]), 0)
                bridge.return_value.__enter__.return_value.load.assert_called_once_with(result["image"])
            self.assertEqual(challenge.restore(Path(folder))[2], result["image"])

    def test_broken_pin_logger_cannot_earn_corruption_credit(self):
        _, result = public_result()
        trace = swap.trace

        def fail_damaged(*args):
            if patched.call_count == 7:  # first damaged trace after three original and three clean reads
                raise ValueError("incomplete pin capture")
            return trace(*args)

        with patch.object(swap, "trace", side_effect=fail_damaged) as patched:
            with self.assertRaisesRegex(ValueError, "incomplete pin capture"):
                swap.verify(CARD, result["model"], result["image"], 6000)
        self.assertEqual(patched.call_count, 7)

    def test_short_response_is_not_a_completed_wrong_byte(self):
        class ShortRead:
            def reset(self):
                pass

            def transfer(self, tx):
                return bytes(len(tx) - 1)

        with self.assertRaisesRegex(ValueError, "incomplete response") as caught:
            exercise(CARD, ShortRead())
        self.assertNotIsInstance(caught.exception, ResponseMismatch)
