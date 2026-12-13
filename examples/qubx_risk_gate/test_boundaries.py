# SPDX-FileCopyrightText: © 2026 Mike Kovetsky
# SPDX-License-Identifier: Apache-2.0
"""Observe RX kill and refill boundaries directly at the Verilated top's pads."""

import unittest

from bakeoff.cand_table.compiler import compile_file
from examples.qubx_risk_gate.qubx_gate import (FSM_PATH, OP_CANCEL, OP_HEARTBEAT, OP_NEW_ORDER,
                                              OrderFrame, ProteusHardwareGate)
from learn.lab.board import Board

RX, TX, ACK, KILL_N, REFILL = 1, 2, 8, 16, 32
WINDOW = 24002


class GateBoundaries(unittest.TestCase):
    def setUp(self):
        self.b = Board("spi")  # push-pull pads, no external device
        self.addCleanup(self.b.close)
        self.b.far(RX | KILL_N, RX | KILL_N)
        self.b.run(5)
        self.assertTrue(self.b.load(compile_file(FSM_PATH).image))
        self.assertTrue(self.b.pins().chip_oe & REFILL)
        self.assertFalse(self.b.pins().line & REFILL)

    def send(self, opcode=OP_NEW_ORDER, kill=None, release=0):
        """Send 8N1. If requested, hold P4 low until P3 rises and release time passes."""
        b = self.b
        frame = OrderFrame(opcode, 1, 130, 10).to_bytes()
        bits = []
        for byte in frame:
            bits.append(0)
            bits.extend((byte >> i) & 1 for i in range(8))
            bits.append(1)
        b.log()
        if kill is None:
            for bit in bits:
                b.far(RX | KILL_N, bit | KILL_N)
                b.run(20)
        else:
            if kill < 0:
                b.far(RX | KILL_N, RX)
                b.run(-kill)
            ack = None
            for tick in range(800):
                if tick >= kill and ack is None and b.pins().line & ACK:
                    ack = tick
                inhibited = tick >= kill and (ack is None or tick < release)
                b.far(RX | KILL_N, bits[tick // 20] | (0 if inhibited else KILL_N))
                b.run(1)
            self.assertIsNotNone(ack)
        b.far(RX | KILL_N, RX | KILL_N)
        b.run(1200)
        samples = b.records()
        b.log(False)
        audit, errors = b.exchange(b"", 1, limit=128)
        self.assertFalse(errors)
        self.assertIsNotNone(audit)
        self.assertEqual(b.pins().status & 0xE0, 0x40)  # running, no overflow or second audit
        tx = [(t, bool(line & TX)) for (_, prev, *_), (t, line, *_) in zip(samples, samples[1:])
              if (line ^ prev) & TX]
        if audit[0] in (0xE1, 0xE2):
            self.assertFalse(tx, "rejected request drove TX")
            return audit[0], None
        # The last falling edge starts the zero trailer. Nine low bits and
        # a stop bit give an independent timestamp for each authorization.
        self.assertGreaterEqual(len(tx), 2)
        commit = tx[-2][0]
        self.assertEqual(tx[-2:], [(commit, False), (commit + 180, True)])
        return audit[0], commit

    def test_rearm_cannot_revive_disabled_frame(self):
        b = self.b
        b.run(25)
        for phase in (0, 1):
            initial = b.save()
            for opcode in (OP_NEW_ORDER, OP_CANCEL, OP_HEARTBEAT):
                for start in (-50, 0):
                    for release in (7, 100, 200):
                        with self.subTest(phase=phase, opcode=opcode, start=start, release=release):
                            b.restore(initial)
                            self.assertEqual(self.send(opcode, start, release), (0xE2, None))
                            self.assertEqual(self.send(OP_CANCEL)[0], 0xA1)
            # Sweep the first byte, rearming on the first acknowledged clock.
            for tick in range(200):
                with self.subTest(phase=phase, kill=tick):
                    b.restore(initial)
                    self.assertEqual(self.send(kill=tick), (0xE2, None))
                    self.assertEqual(self.send(OP_CANCEL)[0], 0xA1)
            b.restore(initial)
            b.run(1)

    def test_commit_charged_to_correct_interval(self):
        b = self.b
        initial = b.save()
        origin = b.cycle
        b.log()
        b.run(WINDOW)
        refill, = [t - origin for t, line, *_ in b.records() if line & REFILL]
        b.log(False)
        b.restore(initial)
        origin = b.cycle
        latency = self.send()[1] - origin
        observed = set()
        # Put the trailer on both sides of the timer edge. Also cross
        # during RX, during TX and between admission and start of TX.
        for offset in (*range(-8, 9), 300, 800, 1200, 1600):
            with self.subTest(offset=offset):
                b.restore(initial)
                origin = b.cycle
                b.run(refill - latency + offset)
                results = [self.send() for _ in range(5)]
                commits = [t - origin - refill for _, t in results if t is not None]
                observed.add(commits[0])
                self.assertEqual(sum(0 <= t < WINDOW for t in commits), 3)
                count = 3 + int(commits[0] < 0)
                self.assertEqual([code for code, _ in results], [0xA0] * count + [0xE1] * (5 - count))
        self.assertTrue({-1, 1} <= observed)

    def test_aborted_transmission_preserves_allowance(self):
        order = OrderFrame(OP_NEW_ORDER, 1, 128, 10)
        with ProteusHardwareGate() as gate:
            self.assertEqual(gate.submit(order, kill_mid_tx_clks=700).audits, [0xE2])
            gate.set_kill_switch(True)
            self.assertEqual([gate.submit(order).audits for _ in range(4)],
                             [[0xA0], [0xA0], [0xA0], [0xE1]])
