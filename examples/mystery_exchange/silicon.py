# SPDX-FileCopyrightText: © 2026 Mike Kovetsky
# SPDX-License-Identifier: Apache-2.0
"""Lower a learned six-symbol Mealy machine to Proteus and race it through the pads.

The compiler sees only transitions. Each triple of symbols corresponds to
CANCEL first, a tie, and MATCH first on one of two orders. The six input
symbols are never sent to the venue. The controller sends just the order
ID and a separately programmed Proteus generates the two request edges.
"""

from bakeoff.cand_table.compiler import Result, compile_text
from examples.adversarial_exchange import bench
from examples.adversarial_exchange.racer import MATCH_CLOCK, RADIUS

ARMED, REQUEST, TX = bench.ARMED, bench.REQUEST, bench.TX


def _check(rows):
    if not isinstance(rows, (list, tuple)) or not 1 <= len(rows) <= 16:
        raise ValueError("expected 1 to 16 learned states")
    for row in rows:
        if not isinstance(row, (list, tuple)) or len(row) != 6:
            raise ValueError("expected six transitions per state")
        for cell in row:
            if not isinstance(cell, (list, tuple)) or len(cell) != 2:
                raise ValueError("a transition must contain a successor and an event byte")
            target, event = cell
            if type(target) is not int or not 0 <= target < len(rows):
                raise ValueError("invalid successor state")
            if type(event) is not int or not 0 <= event <= 255:
                raise ValueError("invalid event byte")


def source(rows):
    """Build the complete FSM source without interpreting any event bits."""
    _check(rows)
    lines = [
        "const BIT = 20",
        "tcam 1/255 -> 1",
        "tcam 2/255 -> 2",
        "tcam 3/255 -> 3",
        "machine learned",
        "    in MATCH=P0, CANCEL=P1",
        "    out ARMED=P2, TX=P7",
        "    order lsb",
        "clear: TX=1, ARMED=0, N=0",
        "    goto q0",
    ]
    # The program counter holds the learned state. Each destination has one
    # UART call whose return address points directly back to its command loop.
    # Replay skips both races, preserving Nlo (the last event) and the state.
    actions = {}
    for q, row in enumerate(rows):
        lines += [
            f"q{q}: call read",
            f"    dispatch tcam4 => other{q} | 1: a{q} | 2: b{q} | 3: reply{q}",
            f"other{q}: => S==0: clear | q{q}",
            f"reply{q}: call send",
            f"    goto q{q}",
        ]
        for prefix, triple in (("a", row[:3]), ("b", row[3:])):
            cancel, tie, match = [actions.setdefault(tuple(cell), "emit%d" % len(actions)) for cell in triple]
            lines += [
                f"{prefix}{q}: ARMED=1",
                f"    wait => MATCH & CANCEL: {tie} | MATCH: {match} | CANCEL: {cancel}",
            ]
    for (target, event), label in actions.items():
        lines.append(f"{label}: ARMED=0, N=0x{event:02X} => reply{target}")
    lines += [
        "read: wait rx0",
        "    wait !MATCH & !CANCEL",
        "    S=pop0, ret",
        "send: S=Nlo, K=8",
        "    TX=0, hold BIT",
        "bit: TX=d, shift, K-=1, hold BIT => kz: stop | bit",
        "stop: TX=1, hold BIT",
        "    wait !MATCH & !CANCEL",
        "    ret",
    ]
    return "\n".join(lines) + "\n"


def compile_model(rows) -> Result:
    return compile_text(source(rows), "learned.fsm")


def _pins(chip, origin, outputs):
    """Resolve both halves of a simultaneous pad exchange before sampling."""
    status = chip.pins()
    if status.contention or status.status & 0xC0 != 0x40:
        raise ValueError("contention, overflow or stopped chip")
    settled = {}
    for tick, line, oe, _, device in chip.records():
        if oe != outputs or device:
            raise ValueError("unexpected pad direction")
        settled[tick - origin] = line
    return [[tick, line] for tick, line in settled.items()]


def _edges(pins, mask):
    return [t for (_, old), (t, new) in zip(pins, pins[1:]) if (old ^ new) & mask]


def _uart(pins, end):
    """An entire one-byte UART session. Reject off-grid and extra edges."""
    edges = _edges(pins, TX)
    if not pins[0][1] & TX or len(edges) < 2:
        raise ValueError("missing UART byte")
    start = edges[0]
    slots = [divmod(t - start, bench.BIT) for t in edges]
    if end < start + 10 * bench.BIT or any(i > 9 or phase for i, phase in slots):
        raise ValueError("truncated, extra or mistimed UART data")
    level = value = 0  # Start edge drove TX low.
    for i in range(1, 10):
        if (i, 0) in slots:
            level ^= 1
        if i < 9:
            value |= level << (i - 1)
    if not level:
        raise ValueError("bad UART stop bit")
    return value, start


def _exchange_pads(a, b):
    """Connect both tops while the generator waits for ARM and drives requests."""
    log = a.records()
    arm = next((t for t, line, *_ in log if line & ARMED), None)
    if arm is None:
        raise ValueError("venue never armed")
    # ARMED rises before the host link returns. Bring the scheduler up to the
    # same clock with that actual edge. Verify it stayed idle until then.
    b.run(arm - log[0][0])
    origin = b.cycle
    b.far(ARMED, ARMED)
    b.run(a.cycle - arm)
    if b.pins().line & REQUEST:
        raise ValueError("request arrived before the host link returned")
    ack, req = ARMED, 0
    # Step together through every possible assertion and release. The existing
    # racer holds the pair for 3000 clocks. Skip its quiet middle in one block
    # and compare both complete handshake logs, including that interval.
    for clocks in (1,) * 64 + (2940,) + (1,) * 64 + (32,):
        a.run(clocks)
        b.run(clocks)
        armed, request = a.pins().line & ARMED, b.pins().line & REQUEST
        if armed != ack:
            b.far(ARMED, armed)
            ack = armed
        if request != req:
            a.far(REQUEST, request)
            req = request
    if ack or req:
        raise ValueError("handshake did not drain")
    pins = _pins(a, arm, ARMED | TX)
    generator = _pins(b, origin, REQUEST)
    if any(line & REQUEST and t <= 0 for t, line in generator):
        raise ValueError("requests before arm")
    if bench._handshake(pins) != bench._handshake(generator):
        raise ValueError("chips disagree on settled pad timing")
    return arm, pins


class Pair:
    """The existing two-board fixture with a learned one-byte venue protocol."""

    def __init__(self, image):
        self._boards = bench.Pair(image)

    def __enter__(self):
        self._boards.__enter__()
        self._venue, self._racer = self._boards.venue, self._boards.racer
        return self

    def __exit__(self, *exc):
        return self._boards.__exit__(*exc)

    def reset(self):
        """Issue venue command zero, clearing state and replay storage."""
        chip = self._venue
        chip.log()
        bench._send(chip, b"\x00")
        chip.run(32)
        pins = _pins(chip, chip.cycle, ARMED | TX)
        if any(line & (ARMED | REQUEST | TX) != TX for _, line in pins):
            raise ValueError("unexpected activity during reset")

    def replay(self):
        """Ask the venue to re-emit its last event, timed from host command start."""
        chip = self._venue
        chip.log()
        origin = chip.cycle
        bench._send(chip, b"\x03")
        chip.run(256)
        pins = _pins(chip, origin, ARMED | TX)
        if any(line & (ARMED | REQUEST) for _, line in pins):
            raise ValueError("unexpected race on replay")
        event, start = _uart(pins, chip.cycle - origin)
        return dict(event=event, pins=pins, start=start, match=None, cancel=None, decision=None)

    def step(self, order, offset):
        """Issue one race. All returned timings come from the venue's pad log."""
        if type(order) is not int or order not in (1, 2):
            raise ValueError("order must be 1 or 2")
        if type(offset) is not int or not -RADIUS <= offset <= RADIUS:
            raise ValueError("cancel offset must be an integer from -16 to +16")
        a, b = self._venue, self._racer
        b.log()
        bench._send(b, bytes([offset + RADIUS]))
        b.run(16)
        a.log()
        bench._send(a, bytes([order]))
        arm, pins = _exchange_pads(a, b)
        pulse = _edges(pins, ARMED)
        match = _edges(pins, bench.MATCH)
        cancel = _edges(pins, bench.CANCEL)
        if (len(pulse) != 2 or pulse[0] != 0 or len(match) != 2 or len(cancel) != 2
                or match[0] != MATCH_CLOCK or cancel[0] != MATCH_CLOCK + offset
                or match[1] != cancel[1] or match[1] != max(match[0], cancel[0]) + 3001):
            raise ValueError("observed handshake differs from requested race")
        event, start = _uart(pins, a.cycle - arm)
        decision = pulse[1]
        if decision != min(match[0], cancel[0]) + 4 or start != decision + 3:
            raise ValueError("wrong decision or UART latency")
        return dict(event=event, pins=pins, start=start, match=match[0], cancel=cancel[0], decision=decision)
