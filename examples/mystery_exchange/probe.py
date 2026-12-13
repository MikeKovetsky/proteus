# SPDX-FileCopyrightText: © 2026 Mike Kovetsky
# SPDX-License-Identifier: Apache-2.0
"""Restrict the existing active learner to reset-and-query words on the wire."""

import hashlib
import tempfile
from pathlib import Path

from bakeoff.cand_table.compiler import compile_file
from learn.lab import jail
from learn.lab.board import Board

HERE = Path(__file__).resolve().parent
UART = HERE.parents[1] / "bakeoff/cand_table/programs/uart_3m.fsm"
SETTINGS = dict(budget=120_000, limit_states=16, limit_alphabet=6)
RX = 2  # P1 on the stock two-machine UART image


def host_sources():
    files = {p.name: p.read_bytes() for p in jail.HOST.glob("*.py")}
    files["session.py"] = (HERE / "inference.py").read_bytes()
    return files


def fingerprint():
    files = host_sources()
    files["jail_child.py"] = jail.CHILD.read_bytes()
    return hashlib.sha256(b"".join(k.encode() + hashlib.sha256(files[k]).digest()
                                   for k in sorted(files))).hexdigest()


class Receiver:
    """Play back the teacher's sampled 8N1 cells on P1 of a Verilated chip."""

    def __init__(self, dut):
        self.dut = dut
        dut.run(5)
        dut.far(RX, RX)
        if not dut.load(compile_file(UART).image):
            raise ValueError("UART receiver did not load")
        dut.clear()

    def receive(self, cells):
        if type(cells) is not int or not 0 <= cells < 1024 or cells & 1:
            raise ValueError("bad UART start or frame length")
        for bit in range(10):
            self.dut.far(RX, RX if cells & (1 << bit) else 0)
            self.dut.run(20)
        data, errors = self.dut.exchange(b"", 1, limit=48)
        pins = self.dut.pins()
        if not data or errors or pins.contention or pins.status & 0xC0 != 0x40:
            raise ValueError("bad UART stop, overflow or missing reply")
        return data[0]


class Probe:
    """The parent owns the fixture. The isolated child sees only exchange()."""

    def __init__(self, receiver, teacher):
        self.receiver, self.teacher = receiver, teacher
        self.log = []

    def load(self, image):
        raise ValueError("the learner may not change the measurement program")

    def exchange(self, word, want):
        if len(word) != want or want > 64 or any(a >= 6 for a in word):
            raise ValueError("invalid query")
        signals = self.teacher.signals(word) if word else []
        if len(signals) != want:
            raise ValueError("truncated probe reply")
        reply = bytes(self.receiver.receive(frame) for frame in signals)
        self.log.append([word.hex(), reply.hex()])
        return reply, b""


def learn(teacher):
    """Run the same locked child and classification tree used in the SPI swap."""
    with tempfile.TemporaryDirectory(prefix="venue-host-") as root, Board("spi") as dut:
        for name, data in host_sources().items():
            (Path(root) / name).write_bytes(data)
        link = Probe(Receiver(dut), teacher)
        result = jail.learn(link, SETTINGS, source=root, limit_s=120)
    if not result["ok"]:
        raise ValueError("learning refused [%s] %s" % (result["code"], result["reason"]))
    if result["stats"]["queries"] != len(link.log):
        raise ValueError("incomplete transcript")
    result["stats"]["frames"] = sum(len(response) // 2 for _, response in link.log)
    return result["rows"], result["stats"], link.log
