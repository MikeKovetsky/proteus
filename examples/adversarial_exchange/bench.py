# SPDX-FileCopyrightText: © 2026 Mike Kovetsky
# SPDX-License-Identifier: Apache-2.0
"""Two full Proteus RTL instances connected through digital pads.

The host only loads programs, posts a schedule and an order, and observes.
No device models are plugged into either Verilated board. The SPI board
fixture supplies ordinary push-pull pin timing with no modeled rise delay.
"""

from contextlib import ExitStack
from dataclasses import dataclass
from typing import Tuple

from learn.lab.board import Board

from .racer import MATCH_CLOCK, RADIUS, compile_racer

MATCH, CANCEL, ARMED, FILLED, CANCELED, TX = 1, 2, 4, 8, 16, 128
REQUEST = MATCH | CANCEL
VERDICT = FILLED | CANCELED
OUTPUTS = ARMED | VERDICT | TX
BIT = 20
ORDER = 0x4F
REPLAY = 0x52
ORDER_ID, QUANTITY = 7, 100


@dataclass(frozen=True)
class Trial:
    frames: Tuple[bytes, ...]
    # Relative to the rising edge of ARMED. Requests, outcomes and UART
    # bytes come from the pin monitor, not from the intended schedule.
    match: int
    cancel: int
    decision: int
    winner: str
    starts: Tuple[int, ...]
    pins: Tuple[Tuple[int, int], ...]

    def evidence(self):
        return dict(match=self.match, cancel=self.cancel, decision=self.decision, winner=self.winner,
                    starts=list(self.starts), pins=[list(edge) for edge in self.pins],
                    frames=[f.hex() for f in self.frames])


def decode_uart(pins, end):
    """Decode complete 8N1 bit cells, rejecting even an off-center runt pulse."""
    if not pins or not pins[0][1] & TX:
        raise ValueError("UART did not start idle high")
    edges = []
    level = TX
    for tick, line in pins:
        if (line & TX) != level:
            level = line & TX
            edges.append(tick)
    i, octets, starts = 0, [], []
    while i < len(edges):
        start = edges[i]
        if end < start + 10 * BIT:
            raise ValueError("truncated UART stop bit")
        starts.append(start)
        value, high = 0, True
        for slot in range(10):
            boundary = start + slot * BIT
            if i < len(edges) and edges[i] == boundary:
                high = not high
                i += 1
            if i < len(edges) and edges[i] < boundary + BIT:
                raise ValueError("UART edge outside 20-clock grid")
            if 0 < slot < 9 and high:
                value |= 1 << (slot - 1)
        if not high:
            raise ValueError("UART framing error")
        octets.append(value)
    if not octets or len(octets) % 4:
        raise ValueError("incomplete venue events")
    return tuple(bytes(octets[i:i + 4]) for i in range(0, len(octets), 4)), tuple(starts)


def _capture(chip, arm, order_id, qty):
    pins = []
    for clock, line, oe, _, device in chip.records():
        if oe != OUTPUTS or device:
            raise ValueError("unexpected exchange output enables")
        if not pins or pins[-1][1] != line:
            pins.append((clock - arm, line))
    return decode_trial(pins, chip.cycle - arm, order_id, qty)


def decode_trial(pins, end, order_id=ORDER_ID, qty=QUANTITY):
    """Recover a complete race from the pad log, including the return to idle."""
    if not pins or pins[0][1] != TX or pins[-1][1] != TX:
        raise ValueError("expected idle pads at both ends of the capture")
    for t, line in pins:
        if type(t) is not int or type(line) is not int or line & ~(REQUEST | OUTPUTS):
            raise ValueError("invalid pin sample")
    for (t, line), (u, new) in zip(pins, pins[1:]):
        # On a shared tick the bridge records local outputs first, then
        # changes to the two request inputs. No other zero-time edges occur.
        if u < t or new == line or (u == t and (line ^ new) & ~REQUEST):
            raise ValueError("invalid pin transition")

    def pulse(mask):
        changes = [(t, new & mask) for (_, old), (t, new) in zip(pins, pins[1:]) if (old ^ new) & mask]
        if len(changes) != 2 or changes[0][0] >= changes[1][0] or changes[0][1] == VERDICT:
            raise ValueError("expected one pulse on mask %02x" % mask)
        return changes[0][0], changes[1][0]

    armed, disarm = pulse(ARMED)
    match, release = pulse(MATCH)
    cancel, cancel_release = pulse(CANCEL)
    decision, clear = pulse(VERDICT)
    if armed != 0 or match != MATCH_CLOCK or abs(cancel - match) > RADIUS:
        raise ValueError("invalid request timing relative to ARMED")
    if release != cancel_release or release != max(match, cancel) + 3001 or clear != release + 4:
        raise ValueError("invalid handshake release")
    verdict = next(line for tick, line in pins if tick == decision and line & VERDICT)
    if disarm != decision or decision != min(match, cancel) + 4:
        raise ValueError("invalid arbitration boundary")
    frames, starts = decode_uart(pins, end)
    expected = bytes([3, 0x41, order_id, qty])
    winner = "fill" if verdict & FILLED else "cancel"
    if len(frames) < 2 or frames[0] != expected or frames[1][1] != (0x45 if winner == "fill" else 0x43):
        raise ValueError("order acknowledgement or pin verdict disagrees with UART")
    # send_byte takes ten bit cells plus four clocks of call/setup. The
    # inter-event branch adds one clock. ACCEPT ends two clocks before arm.
    stride = 10 * BIT + 4
    first = [-3 * stride - 10 * BIT - 2] + [decision + 4 + i * (4 * stride + 1)
                                           for i in range(len(frames) - 1)]
    if starts != tuple(t + i * stride for t in first for i in range(4)):
        raise ValueError("unexpected UART event timing")
    return Trial(frames, match, cancel, decision, winner, starts, tuple(pins))


def _send(chip, data):
    if chip.exchange(data, 0, limit=512) != (b"", b""):
        raise ValueError("host-link command failed")


def _handshake(pins):
    """Normalize P0..P2 so the bridge can be checked against both pad logs."""
    edges = []
    # Each side logs its own outputs, then receives the peer's change on
    # the same tick. Compare the settled levels before the next clock edge.
    for t, line in dict(pins).items():
        state = line & (REQUEST | ARMED)
        if t >= 0 and (not edges or state != edges[-1][1]):
            edges.append((t, state))
    return edges


class Pair:
    """A fresh pair loads once, then runs consecutive order sessions."""
    def __init__(self, venue_image, racer_image=None):
        self.venue_image = venue_image
        self.racer_image = compile_racer().image if racer_image is None else racer_image

    def __enter__(self):
        with ExitStack() as stack:
            self.venue, self.racer = [stack.enter_context(Board("spi", seed)) for seed in (1, 7)]
            for chip, mask, image in ((self.venue, REQUEST, self.venue_image), (self.racer, ARMED, self.racer_image)):
                chip.run(5)
                chip.far(mask, 0)
                if not chip.load(image):
                    raise ValueError("venue or racer did not load")
                chip.clear()
            self.stack = stack.pop_all()
        return self

    def __exit__(self, *exc):
        self.stack.close()

    def trial(self, offset, replay, order_id=ORDER_ID, qty=QUANTITY):
        if type(offset) is not int or not -RADIUS <= offset <= RADIUS or type(replay) is not bool:
            raise ValueError("invalid race settings")
        if any(type(x) is not int or not 1 <= x <= 255 for x in (order_id, qty)):
            raise ValueError("expected a nonzero one-byte order ID and quantity")
        a, b = self.venue, self.racer
        if a.pins().line & (REQUEST | ARMED | VERDICT) or b.pins().line & REQUEST:
            raise ValueError("new session started on a busy wire")
        # Load the schedule before the exchange is allowed to accept an order.
        b.log()
        _send(b, bytes([offset + RADIUS]))
        b.run(16)
        a.log()
        submitted = a.cycle
        _send(a, bytes([REPLAY if replay else ORDER, order_id, qty]))
        a.run(750)  # less than one four-byte ACCEPT at 20 clocks per bit
        for _ in range(256):
            if a.pins().line & ARMED:
                break
            a.run(1)
        else:
            raise ValueError("exchange never armed")
        arm = a.cycle
        # The scheduler must stay quiet throughout the order and ACCEPT.
        b.run(arm - submitted)
        origin = b.cycle
        # Connect the pads in lockstep during the race. A chip sees the other
        # chip's new pad level on the next edge of their common clock.
        b.far(ARMED, ARMED)
        alevel, blevel = ARMED, 0
        for _ in range(72):
            a.run(1)
            b.run(1)
            ack, requests = a.pins().line & ARMED, b.pins().line & REQUEST
            if ack != alevel:
                b.far(ARMED, ack)
                alevel = ack
            if requests != blevel:
                a.far(REQUEST, requests)
                blevel = requests
        if alevel or blevel != REQUEST:
            raise ValueError("the chips did not complete arbitration")
        # The racer holds its outputs for 3,000 clocks. Skip the quiet part
        # in one block and check both logs for unexpected handshake edges.
        a.run(2910)
        b.run(2910)
        for _ in range(80):
            a.run(1)
            b.run(1)
            requests = b.pins().line & REQUEST
            if requests != blevel:
                a.far(REQUEST, requests)
                blevel = requests
        a.run(64)
        b.run(64)
        for chip in (a, b):
            p = chip.pins()
            if p.contention or p.status & 0xC0 != 0x40:
                raise ValueError("contention, overflow or stopped engine")
        if blevel or a.pins().line & (REQUEST | ARMED | VERDICT):
            raise ValueError("handshake did not return to idle")
        log = b.records()
        if any(oe != REQUEST or dev for _, _, oe, _, dev in log):
            raise ValueError("unexpected racer output enables")
        if any(t <= origin and line & REQUEST for t, line, *_ in log):
            raise ValueError("race began before a fresh ARMED edge")
        observed = _capture(a, arm, order_id, qty)
        if _handshake((t - origin, line) for t, line, *_ in log) != _handshake(observed.pins):
            raise ValueError("racer and exchange disagree on the handshake")
        if observed.match != MATCH_CLOCK or observed.cancel - observed.match != offset:
            raise ValueError("observed arrival clocks do not match schedule")
        return observed
