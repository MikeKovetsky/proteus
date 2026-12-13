# SPDX-FileCopyrightText: © 2026 Mike Kovetsky
# SPDX-License-Identifier: Apache-2.0
"""Host-side unit tests for `fpga/tang_nano_9k/pico2_host.py` (verifies MicroPython subset + protocol)."""
import ast
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import pico2_host as ph  # noqa: E402


class FakePin:
    IN = 0
    OUT = 1
    PULL_UP = 2

    def __init__(self, num, mode=0, pull=None, value=0):
        self.num = num
        self.mode = mode
        self._val = value

    def value(self, v=None):
        if v is not None:
            self._val = 1 if v else 0
        return self._val


class FakeUART:
    def __init__(self, idx, baudrate=1350000, tx=None, rx=None):
        if (idx, tx.num, rx.num) != (0, 16, 17):
            raise ValueError("UART0 must use the wired TX/RX pair")
        self.baudrate = baudrate
        self.buf = bytearray()

    def write(self, data):
        self.buf.extend(data)
        return len(data)

    def any(self):
        return len(self.buf)

    def read(self):
        out = bytes(self.buf)
        self.buf.clear()
        return out


class TestPico2Host(unittest.TestCase):
    def test_micropython_syntax_and_zero_external_imports(self):
        tree = ast.parse((HERE / "pico2_host.py").read_text())
        allowed = {"json", "sys", "time", "machine"}
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    self.assertIn(alias.name, allowed)
            elif isinstance(node, ast.ImportFrom):
                self.assertIn(node.module, allowed)

    def test_nibble_loader_and_send_frame_protocol(self):
        host = ph.Pico2Host(pin_cls=FakePin, uart_cls=FakeUART, drive_kill=True)
        # Simulate Proteus ready (ROOM=1, RUNNING=1)
        host.uo[4].value(1)  # ST_ROOM
        host.uo[6].value(1)  # ST_RUNNING

        resp = host.handle_line("LOAD 01020304")
        self.assertTrue(resp["ok"])
        self.assertTrue(resp["running"])

        ping = host.handle_line("PING")
        self.assertEqual(ping["board"], "pico2-tang9k")
        self.assertTrue(ping["running"])
        self.assertEqual(host.rst_n.num, 18)
        self.assertEqual(ping["clock_hz"], 27_000_000)
        self.assertEqual(host.uart.baudrate, 1_350_000)
        self.assertEqual(ping["protocol"], 2)

        # Loopback UART frame test
        res = host.handle_line("SEND_FRAME 4f01820a -1 0")
        self.assertTrue(res["ok"])
        self.assertEqual(res["tx_hex"], "4f01820a")
        self.assertEqual(res["lat_clks"], -1)
        self.assertFalse(host.handle_line("SEND_FRAME 4f01820a 700 0")["ok"])
        self.assertFalse(host.handle_line("SEND_FRAME 4f01820a5801820a -1 0")["ok"])

        # Software kill-switch drive
        k = host.handle_line("SET_KILL 0")
        self.assertEqual(k["kill_n"], 0)

    def test_low_nibble_is_sampled_after_has_rises(self):
        host = ph.Pico2Host(pin_cls=FakePin, uart_cls=FakeUART)
        samples = iter([ph.ST_HAS, ph.ST_HAS | 5, ph.ST_HAS | 10])
        host.status = lambda: next(samples)
        self.assertEqual(host.try_read_byte(0), 0xA5)
        self.assertEqual(host.ui_rd.value(), 0)

    def test_input_only_and_incompatible_pin_modes(self):
        host = ph.Pico2Host(pin_cls=FakePin, uart_cls=FakeUART)
        self.assertFalse(host.handle_line("SET_KILL 0")["ok"])
        with self.assertRaises(ValueError):
            host.load(b"")
        with self.assertRaises(ValueError):
            ph.Pico2Host(pin_cls=FakePin, use_uart=False, drive_kill=True)

    def test_exchange_drains_during_writes_and_fails_closed(self):
        class Link(ph.Pico2Host):
            pending = bytearray()
            error = None
            def status(self):
                return ph.ST_RUNNING | ph.ST_ROOM | (ph.ST_HAS if self.pending else 0)

            def write_byte(self, port, byte):
                if len(self.pending) >= 4:
                    raise AssertionError("filled the receive FIFO without polling")
                self.pending.append(byte)

            def try_read_byte(self, port):
                if port == ph.PORT_CH3_CH2:
                    return self.error
                return self.pending.pop(0) if self.pending else None

        link = Link(pin_cls=FakePin, uart_cls=FakeUART, use_uart=False)
        data = bytes(range(32))
        self.assertEqual(link.exchange(data, len(data)), (data, b""))
        self.assertEqual(link.exchange(b"", 1, timeout_ms=0), (None, b""))
        link.error = 1
        self.assertEqual(link.exchange(b"x", 1), (b"", b"\x01"))
        self.assertFalse(link.handle_line("SEND_FRAME 4f01820a -1 0")["ok"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
