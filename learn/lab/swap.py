# SPDX-FileCopyrightText: © 2026 Mike Kovetsky
# SPDX-License-Identifier: Apache-2.0
"""Independent checks of an already frozen replacement. No learning here."""

from bakeoff.cand_table.entry import parse_image_v2
from examples.blind_swap.controller import ResponseMismatch, exercise

from . import board, devices, judge, mystery


class Pins:
    """Identical controller on the reference and replacement. No host access."""

    def __init__(self, dut, rate, traces=None, *, clock_khz=60000):
        self.controller = judge.SpiController(dut, rate, clock_khz=clock_khz)
        self.traces = traces

    def reset(self):
        self.controller.reset()
        self.controller.check()

    def transfer(self, tx):
        c = self.controller
        # The first three multi-byte reads are locked, unlocked and relocked.
        record = self.traces is not None and len(tx) > 1 and len(self.traces) < 3
        if record:
            c.b.log()
        c.op(judge.SELECT)
        rx = bytes(c.op(x) for x in tx)
        c.op(judge.DESELECT)
        c.check()
        if record:
            events = c.b.records()
            c.b.log(False)
            self.traces.append(trace(events, tx, rx))
        return rx


def trace(events, tx, rx):
    """Check the independent pin log against the controller samples before plotting."""
    if not events or len(rx) != len(tx):
        raise ValueError("incomplete pin capture")
    start = events[0][0]
    edges, pins = [], []
    last = events[0][1]
    for cycle, line, chip, _, device in events:
        pins.append((cycle - start, line))
        if line & 1 and not last & 1 and not line & 8:
            if not (chip | device) & 4:
                raise ValueError("MISO floating during capture")
            edges.append(cycle - start)
            i = len(edges) - 1
            for data, mask in ((tx, 2), (rx, 4)):
                if i >= len(data) * 8 or bool(line & mask) != bool(data[i // 8] & (128 >> (i % 8))):
                    raise ValueError("pin log and controller samples differ")
        last = line
    if len(edges) != 8 * len(tx):
        raise ValueError("incomplete pin capture")
    return dict(edges=edges, pins=pins, tx=list(tx), rx=list(rx))


def damage(image, value):
    """Flip bit zero of one transmitted byte in the packed table itself."""
    _, words, _ = parse_image_v2(image)
    # At the ten-clock SPI period the masked dispatch reaches the high-SCK
    # copy of the paired preload, at the higher address. Flip only that copy.
    for i in range(len(words) - 1, -1, -1):
        _, b = words[i]  # K=7, S=imm, K_LOAD. First bit comes from a separate entry.
        if b == (0x700 | value | (1 << 19) | (6 << 28)):
            pos = len(image) - 8 * (len(words) - i) + 4
            broken = bytearray(image)
            broken[pos] ^= 1
            return bytes(broken)
    raise ValueError("no response byte to mutate")


def reference(card, rate, traces=None, *, clock_khz=60000):
    with board.Board("spi") as dut:
        dut.run(5)  # reset the unprogrammed chip before connecting any driver
        dut.plug(devices.spi_table(mystery.Peripheral(card)))
        return exercise(card, Pins(dut, rate, traces, clock_khz=clock_khz))


def verify(card, model, image, rate, exhaustive=False, *, clock_khz=60000):
    """Use fresh instances. Even a learner retaining the original device cannot serve these pins."""
    table = devices.spi_table(mystery.Peripheral(card))
    truth = judge.SpiTruth(table)
    minimal = judge.Minimal(truth)
    result = judge.hypothesis(truth, minimal, model)
    if not result["equal"]:
        raise ValueError("learned model differs from the committed target: %s" % result)
    traces = dict(original=[], clone=[], damaged=[])
    original = reference(card, rate, traces["original"], clock_khz=clock_khz)
    with board.Board("spi") as dut:
        if not dut.load(image):
            raise ValueError("replacement did not start")
        copied = exercise(card, Pins(dut, rate, traces["clone"], clock_khz=clock_khz))
        if original != copied:
            raise ValueError("controller transcripts differ")
        evidence = dict(transactions=copied[0], transcript=copied[1].hex(), model_pairs=result["pairs"], traces=traces)
        if exhaustive:
            sweep = judge.clone(dut, image, minimal, rate, clock_khz=clock_khz)
            if not (sweep["equal"] and sweep["complete"]):
                raise ValueError("incomplete or incorrect RTL product: %s" % sweep)
            evidence["exhaustive"] = sweep

    # Require a completed, incorrect byte. A crash, timeout or load error
    # cannot earn credit for detecting a corruption.
    with board.Board("spi") as dut:
        if not dut.load(damage(image, ord(card["message"][0]))):
            raise ValueError("broken image did not load")
        try:
            exercise(card, Pins(dut, rate, traces["damaged"], clock_khz=clock_khz))
        except ResponseMismatch as error:
            # The first locked read must survive. The unlocked read must
            # show bit zero changing in the first message byte on the wire.
            damaged, good = traces["damaged"], traces["clone"]
            if (len(damaged) != 2 or damaged[0] != good[0] or
                    damaged[1]["tx"] != good[1]["tx"] or
                    damaged[1]["rx"][1] ^ good[1]["rx"][1] != 1):
                raise ValueError("missing or unexpected one-bit fault capture") from error
            evidence["mutation"] = str(error)
        else:
            raise ValueError("a one-bit error escaped the controller")
    with board.Board("spi") as dut:
        dut.run(5)
        try:
            exercise(card, Pins(dut, rate, clock_khz=clock_khz))
        except judge.Fault as fault:
            if "MISO is not driven" not in str(fault):
                raise
            evidence["absent"] = str(fault)
        else:
            raise ValueError("the controller accepted an empty socket")
    return evidence
