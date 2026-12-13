# SPDX-FileCopyrightText: © 2026 Mike Kovetsky
# SPDX-License-Identifier: Apache-2.0
"""Blind SPI replacement, including the referee firmware's actual C edge handler."""

import ast
import ctypes
import io
import json
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from common import Ideal, ROOT
from examples.blind_swap.controller import exercise
from learn import challenge
from learn.host import session
from learn.lab import board, devices, jail, judge, mystery, swap

sys.path.insert(0, str(ROOT / "fpga/tang_nano_9k"))
from examples.blind_swap.bridge import ProbeBridge  # noqa: E402

# Both singletons take precedence over the masked read. Neither 00 nor FF
# can be treated as a reserved opcode. The status can itself look like text.
CARD = dict(key=[0, 255, 66], read=128, mask=240, status=136, clear=137,
            labels=[10, 87, 31, 92], message="KITE2026", nonce="13" * 16)
TOLD = dict(bus="spi", frame_bytes=8, serve=6000)


def target(card=CARD):
    return devices.spi_table(mystery.Peripheral(card))


class DesktopPico:
    def __init__(self, folder, card):
        (folder / "challenge.h").write_text(mystery.header(card))
        lib = folder / "pins.so"
        subprocess.run(["cc", "-O2", "-std=c11", "-Wall", "-Wextra", "-Werror", "-DDESKTOP_TEST",
                        "-shared", "-fPIC", "-I", str(folder), str(ROOT / "examples/blind_swap/target.c"),
                        "-o", str(lib)], check=True)
        self.sample = ctypes.CDLL(str(lib)).sample_pins

    def reset(self):
        if self.sample(32) or self.sample(96):
            raise ValueError("the target must release MISO during reset and deselect")

    def transfer(self, tx):
        got = bytearray()
        self.sample(64)
        for x in tx:
            rx = 0
            for bit in range(7, -1, -1):
                pins = 64 | ((x >> bit) & 1) << 3
                low = self.sample(pins)
                if not low & 128 or self.sample(pins | 4) != low:
                    raise ValueError("MISO not driven or changed as the clock rose")
                rx = rx << 1 | ((low >> 4) & 1)
                self.sample(pins)
            got.append(rx)
        if self.sample(96):
            raise ValueError("MISO still driven")
        return bytes(got)


class Loopback:
    """Real serial encoding, no USB, engine answers from a test double."""
    def __init__(self, table):
        self.firmware = ProbeBridge.__new__(ProbeBridge)
        self.firmware.drive_kill = False
        self.firmware.status = lambda: 0
        self.firmware.alert_rl = self.firmware.alert_kill = type("Pin", (), {"value": lambda self: 0})()
        self.ideal = Ideal(table)
        self.firmware.load = self.ideal.load
        self.firmware.exchange = self.ideal.exchange
        self.firmware.reset = lambda: None

    def write(self, line):
        self.reply = self.firmware.handle_line(line.decode())

    def readline(self):
        return json.dumps(self.reply).encode()


class Challenge(unittest.TestCase):
    def test_two_reads_distinguish_four_modes_without_a_secret(self):
        # An unrelated target. Neither of its diagnostic reads suffices alone.
        class Latches:
            name = "two latches"

            def reset(self):
                return 0, None

            def select(self, state):
                return state[0], None

            deselect = select

            def sends(self, state):
                return 0 if state[1] is None else state[1]

            def byte(self, state, op):
                mode, stream = state
                if stream is not None:
                    return mode, 0
                if op in (44, 65):
                    return mode, 7 + ((mode >> (op == 65)) & 1)
                return mode ^ {39: 1, 40: 2}.get(op, 0), 0

        table = devices.spi_table(Latches())
        result = session.run(TOLD, Ideal(table))
        self.assertTrue(result["ok"], result["reason"])
        self.assertEqual(result["stats"]["reads"], [44, 65])
        self.assertEqual(result["stats"]["modes"], 4)
        truth = judge.SpiTruth(table)
        self.assertTrue(judge.hypothesis(truth, judge.Minimal(truth), result["model"])["equal"])

    def test_an_unobservable_mode_is_outside_the_contract(self):
        class Hidden(mystery.Peripheral):
            def byte(self, state, op):
                if state == (1, None) and op == self.card["status"]:
                    return 1, bytes([self.card["labels"][0]])
                return super().byte(state, op)

        table = devices.spi_table(Hidden(CARD))
        result = session.run(TOLD, Ideal(table))
        self.assertTrue(result["ok"], result["reason"])
        self.assertIn("merged", " ".join(result["warnings"]))
        truth = judge.SpiTruth(table)
        self.assertFalse(judge.hypothesis(truth, judge.Minimal(truth), result["model"])["equal"])
        with self.assertRaisesRegex(ValueError, "differs"):
            swap.verify(CARD, result["model"], result["image"], 6000)

    def test_native_firmware_and_reference_identical_on_every_command(self):
        with tempfile.TemporaryDirectory() as root:
            pico = DesktopPico(Path(root), CARD)
            self.assertEqual(exercise(CARD, pico), swap.reference(CARD, 6000))
            # A partial opcode followed by reset while selected leaves no progress.
            pico.sample(64)
            for _ in range(7):
                pico.sample(68)
                pico.sample(64)
            self.assertEqual(pico.sample(0), 0)
            self.assertEqual(pico.sample(96), 0)
            self.assertEqual(pico.transfer(bytes([136, 0])), b"\xff\x0a")

    def test_no_card_in_jail_then_real_rtl_swap(self):
        record = []
        with board.Board("spi") as on:
            on.run(5)
            on.plug(target())
            result = jail.learn(on, TOLD, record=record)
        self.assertEqual(ast.literal_eval(record[0][1].decode()), TOLD)
        self.assertEqual({body[:1] for side, body in record if side == "<"}, {b"L", b"X"})
        self.assertTrue(result["ok"], result["reason"])
        self.assertEqual(result["stats"]["paths"][-1], tuple(CARD["key"]))
        self.assertEqual(result["stats"]["reads"], [136])
        _, _, rules = swap.parse_image_v2(result["image"])
        self.assertIn((128, 240), [(v, m) for v, m, _ in rules])
        hits = challenge.identify(result["model"])
        self.assertEqual(len(hits), 1)
        path, codes, message, again = hits[0]
        self.assertIn("00 | FF | 42", path)
        self.assertEqual(codes, [x for x in range(128, 144) if x not in (136, 137)])
        self.assertEqual((message, again), ("KITE2026", b"\xff" * 10))
        check = swap.verify(CARD, result["model"], result["image"], 6000)
        self.assertEqual(check["transactions"], 3606)
        self.assertIn("received", check["mutation"])
        self.assertIn("not driven", check["absent"])
        bad = swap.damage(result["image"], ord("K"))
        self.assertEqual(sum(bin(a ^ b).count("1") for a, b in zip(result["image"], bad)), 1)

    def test_27mhz_slow_probe_and_maximum_key(self):
        card = dict(CARD, key=[23, 36, 0, 255], labels=[0, 2, 3, 4, 254], message="!")
        # Replay the first and last batches at the board's slower rate on the pins.
        opts = dict(TOLD, clock_khz=27000, rate=135, serve=2700, reset_us=10, boot_us=10)
        link = Loopback(target(card))
        wire = challenge.SerialProbe(link)
        with patch.object(wire, "exchange", wraps=wire.exchange) as calls:
            result = jail.learn(wire, opts)
        self.assertTrue(result["ok"], result["reason"])
        self.assertIsNone(result["chip_ms"])
        self.assertEqual(result["stats"]["modes"], 5)
        self.assertEqual(result["stats"]["batches"], 512)
        self.assertEqual(len(link.ideal.images), 1)
        with board.Board("spi") as on:
            on.run(5)
            on.plug(target(card))
            self.assertTrue(on.load(link.ideal.images[0]))
            for index in (0, -1):
                args = calls.call_args_list[index].args
                self.assertEqual(on.exchange(*args), link.ideal.exchange(*args))
        self.assertEqual(swap.verify(card, result["model"], result["image"], 6000)["transactions"], 5152)

    def test_bridge_refuses_wrong_mode_and_bad_lengths(self):
        link = Loopback(target())
        self.assertFalse(link.firmware.handle_line("X 4096 00")["ok"])
        self.assertFalse(link.firmware.handle_line("X 1 0")["ok"])
        self.assertFalse(link.firmware.handle_line("SET_KILL 0")["ok"])
        link.firmware.drive_kill = True
        with self.assertRaises(ValueError):
            challenge.SerialProbe(link)

    def test_no_image_for_unsupported_or_broken_probes(self):
        for code, link, settings in (
                ("budget", Ideal(target()), dict(TOLD, budget=1)),
                ("unsupported", Ideal(target()), dict(TOLD, frame_bytes=1)),
                ("link", Ideal(target(), stuck=True), TOLD),
                ("told", Ideal(target()), dict(TOLD, bus="i2c")),
                ("told", Ideal(target()), dict(TOLD, inputs=[0])),
                ("states", Ideal(target()), dict(TOLD, limit_states=1)),
                ("alphabet", Ideal(target()), dict(TOLD, limit_alphabet=3))):
            result = session.run(settings, link)
            self.assertEqual(result["code"], code)
            self.assertIsNone(result["image"])
        with board.Board("spi") as dut:
            self.assertEqual(jail.learn(dut, TOLD)["code"], "nothing")

    def test_wrong_card_receipt_and_image_are_rejected(self):
        with tempfile.TemporaryDirectory() as root, redirect_stdout(io.StringIO()):
            folder = Path(root)
            result = session.run(TOLD, Ideal(target()))
            receipt = challenge.freeze(folder, mystery.commitment(CARD), challenge.families.digest(), result)
            with self.assertRaisesRegex(ValueError, "commitment"):
                challenge.replay(folder, dict(CARD, nonce="45" * 16), receipt, False)
            with self.assertRaisesRegex(ValueError, "receipt"):
                challenge.restore(folder, "00" * 32)
            with patch.object(jail, "learn", side_effect=AssertionError("must not relearn")):
                report = folder / "scope.html"
                evidence = challenge.replay(folder, CARD, receipt, False, report)
            self.assertEqual(evidence["transactions"], 3606)
            captures = evidence["traces"]
            self.assertNotIn("__CAPTURE__", report.read_text())
            first = captures["original"][1]
            self.assertEqual(len(first["edges"]), 88)
            self.assertEqual(first["rx"], captures["clone"][1]["rx"])
            self.assertEqual(first["rx"][1] ^ captures["damaged"][1]["rx"][1], 1)
            (folder / "clone.bin").write_bytes(b"changed")
            with self.assertRaisesRegex(ValueError, "clone.bin"):
                challenge.restore(folder, receipt)

    def test_private_files_and_malformed_cards(self):
        with tempfile.TemporaryDirectory() as root, redirect_stdout(io.StringIO()) as log:
            folder = Path(root) / "judge-files"
            with patch.object(challenge.getpass, "getpass", side_effect=["QUIET!", "ff 00 12 ab 34"]):
                self.assertEqual(challenge.main(["prepare", str(folder), "--choose"]), 0)
            card = challenge.read_card(folder / "card.json")
            self.assertIn(mystery.commitment(card), log.getvalue())
            self.assertNotIn("QUIET!", log.getvalue())
            self.assertEqual(card["key"], [255, 0])
            self.assertEqual((folder / "challenge.h").read_text(), mystery.header(card))
        for codes in ([0, 1, 2], [1, 1, 2, 3, 4], [0, 1, 2, 3, 256]):
            with self.assertRaises(ValueError):
                mystery.generate("word", codes)
        for text in ("", "too many characters", "bad\n"):
            with self.assertRaises(ValueError):
                mystery.generate(text)
