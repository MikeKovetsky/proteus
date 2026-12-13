# SPDX-License-Identifier: Apache-2.0
"""Test all 256 byte values at each dispatch width through the Verilated host pins."""
import unittest

from bakeoff.cand_table.compiler import compile_text
from learn.lab.board import Board


class Classifier(unittest.TestCase):
    def check_width(self, width):
        # Fifteen exact rules precede a range overlapping all of them. Only
        # 0x80 should reach the final rule. Outside 0x80..0x8f the class is 0.
        rules = [f"tcam {0x80 + k} -> {k}" for k in range(1, 16)]
        rules.append("tcam 0x80/0xf0 -> 13")
        cases = "".join(f" | {k}: send{k}" for k in range(1, width))
        program = rules + [
            "machine classify",
            "idle: wait rx0",
            "S=pop0",
            "wait tx1",
            f"dispatch tcam{width} => send0{cases}",
        ]
        program.extend(f"send{k}: push1={k} => idle" for k in range(width))
        image = compile_text("\n".join(program)).image

        with Board("spi") as board:
            board.run(5)
            self.assertTrue(board.load(image))
            replies, errors = board.exchange(bytes(range(256)), 256)
            self.assertEqual(errors, b"")
            self.assertEqual(board.pins().status & 0xC0, 0x40)  # running, no overflow
        self.assertIsNotNone(replies)
        self.assertEqual(len(replies), 256)
        classes = bytearray(256)
        classes[0x80:0x90] = [13, *range(1, 16)]
        for byte, cls in enumerate(classes):
            self.assertEqual(replies[byte], cls % width, f"tcam{width}, byte 0x{byte:02x}, class {cls}")

    def test_tcam4(self):
        self.check_width(4)

    def test_tcam8(self):
        self.check_width(8)

    def test_tcam16(self):
        self.check_width(16)
