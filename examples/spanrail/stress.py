# SPDX-FileCopyrightText: © 2026 Mike Kovetsky
# SPDX-License-Identifier: Apache-2.0
"""Directed SpanRail timing sweeps with reproducible jitter.

Each script varies the wire schedule of a known transaction. The lane
scripts predict a complete travel sequence with runs of gate levels. The
deadline scripts follow each probe with FLAGS to expose the reason it ended.
"""
from itertools import zip_longest
import random

from .public_tests import _Wire


SEED = 0x535231
SHORT, TIME, LONG = 16, 32, 64


class _Sweep(_Wire):
    def __init__(self, rng, phase, phases):
        super().__init__()
        self.rng = rng
        self.phase, self.phases = phase, phases

    def frame(self, op, target, x, reply, *, clocks=32, align=None, gaps=None,
              tail=None, high=None, expire=None):
        """Align a numbered rising edge (0 means select) to the requested phase."""
        rng = self.rng
        periods = {i: rng.randint(144, 184) for i in range(1, clocks + 1)}
        periods.update(gaps or {})
        self.next += rng.randrange(31)
        if align is not None:
            event = self.next + sum(periods[i] for i in range(1, align + 1))
            self.next += (self.phase - event) % self.phases
        if tail is None:
            tail = (high or 72) + rng.randint(72, 183)
        if high is None:
            high = rng.randint(72, tail - 72)
        fall = rise = self.next
        commit = self.send(op, target, x, reply, clocks=clocks, gaps=periods,
                           tail=tail, last_high=high, expire=expire)
        # Keep the data sampled at request edges. Vary setup and high time
        # and add one-tick data pulses while C is low, even during readout.
        for i in range(1, clocks + 1):
            rise += periods[i]
            data = self.inputs[rise - 24].pop(3)
            if i > 16:
                data = str(rng.randrange(2))
            if rng.randrange(3) == 0:
                self.inputs[fall][3] = "1"
                self.inputs[fall + 1][3] = "0"
                fall += 2
            change = rng.choice((fall, rise - 24, rng.randint(fall, rise - 24)))
            self.inputs[change][3] = data
            if i < clocks:
                del self.inputs[rise + 72][2]
                fall = rise + rng.randint(72, periods[i + 1] - 72)
                self.inputs[fall][2] = "0"
        return commit

    def belt(self, masks, start):
        """Vary encoder duty cycle and rate independently of the serial clock."""
        tick = start
        for mask in masks:
            self.travel(mask, at=tick)
            del self.inputs[tick + 72][4]
            fall = tick + self.rng.randint(72, 191)
            self.inputs[fall][4] = "0"
            tick = fall + self.rng.randint(72, 191)
        self.next = max(self.next, tick)

    def flags(self, expected):
        self.frame("FLAGS", 0, 127, 0x1800 | expected)


def _deadlines(w, delay):
    # S falls relative to Cn, or to select for n=0. An exact tie wins.
    # A complete read disables the timer even while selection continues.
    for n in range(35):
        late = n < 32 and delay > 4096
        w.frame("STATUS", 0, 0, 0x1800 if n >= 16 else None,
                clocks=n, align=n, tail=delay, expire=n if late and n >= 16 else None)
        w.flags(TIME if late else SHORT if n < 16 else LONG if n > 32 else 0)

    # Delay the first clock, a request bit, a reply bit or the 33rd
    # clock. Other long gaps must restart the deadline independently.
    for edge in (1, 8, 15, 16, 17, 24, 31, 32, 33):
        gaps = {3: 2011, 13: 2207, 27: 939, edge: delay}
        late = edge <= 32 and delay > 4096
        w.frame("STATUS", 0, 0, None if late and edge <= 16 else 0x1800,
                clocks=33, gaps=gaps, align=edge - 1,
                expire=edge - 1 if late and edge > 16 else None)
        w.flags(TIME if late else LONG)

    # A falling clock is never a timer event. With C high for this
    # long, S cannot legally fall in time even for a 4095-tick pulse.
    for n in (1, 15, 16, 31, 32, 33):
        w.frame("STATUS", 0, 0, 0x1800 if n >= 16 else None, clocks=n, align=n,
                high=delay, expire=n if 16 <= n < 32 else None)
        w.flags(TIME if n < 32 else LONG if n > 32 else 0)


def _races(w, op):
    # Each lane has either one waiting unit span or none. The first step
    # loads it only if it is already available, enabled and unflushed.
    for lanes, queued in ((1, 1), (2, 4), (3, 5)):
        for offset in (-1, 0, 1):
            w.reset()
            header = 0x1800
            if op == "APPEND":
                commit = w.frame("APPEND", lanes, 0, header | queued, align=16)
            elif op == "FEED":
                header = lanes << 11
                w.frame("FEED", 0, 0, 0)
                w.frame("APPEND", lanes, 0, queued)
                commit = w.frame("FEED", 0, lanes, header | queued, align=16)
            else:
                w.frame("APPEND", lanes, 0, header | queued)
                # Travel first on a tie. A current span survives FLUSH.
                active = lanes * 0x50 if offset <= 0 else 0
                commit = w.frame("FLUSH", lanes, 0, header | active, align=16)
            if op == "FLUSH":
                masks = [lanes, 0] if offset <= 0 else [0, 0]
            else:
                masks = [0, lanes, 0] if offset <= 0 else [lanes, 0, 0]
            w.belt(masks, commit + offset)
            w.frame("DONE", 2 if lanes == 2 else 1, 0, header | int(any(masks)))


def _queues(w):
    # Concatenate three independent gap/width runs on each gate. Spans
    # with no intervening gap must merge without a physical low glitch.
    a, b = [], []
    for lane, levels, statuses in ((1, a, (1, 2, 0x103)), (2, b, (0x107, 0x10B, 0x30F))):
        for status in statuses:
            gap = w.rng.choice((0, 1, 31, w.rng.randrange(32)))
            width = w.rng.randint(1, 32)
            levels.extend([0] * gap + [lane] * width)
            w.frame("APPEND", lane, 32 * gap + width - 1, 0x1800 | status)
    # The queues are both full at the snapshot. Travel begins one tick
    # later, during a stalled readout, and carries on after deselection.
    commit = w.frame("STATUS", 0, 0, 0x1B0F, align=16, gaps={17: 4096, 21: 4095})
    masks = [x | y for x, y in zip_longest(a, b, fillvalue=0)]
    w.belt(masks + [0], commit + 1)
    w.frame("DONE", 1, 0, 0x1803)
    w.frame("DONE", 2, 0, 0x1803)
    w.frame("STATUS", 0, 0, 0x1800)


def _heartbeat(phase):
    # Quiet P since reset. Every 255 ticks a recorder heartbeat can
    # precede the first travel sample. Align it first with C16, then
    # one tick before P at two offsets that leave little write margin.
    w = _Wire()
    probes = [(offset, 0) for offset in range(1, 13)] + [(10, 9), (13, 12)]
    for i, (offset, heartbeat) in enumerate(probes):
        if i:
            w.next += -w.next % 8   # keep every reset on the same phase
            w.reset()
        # next starts 144 ticks after reset falls. The first probe
        # starts at 645, so its C16 is 144 + 11*255 = 2949.
        w.next += (11 + phase) * 255 - 17 * 144 - heartbeat
        # Alternate full readout and the earliest possible deselection.
        commit = w.send("APPEND", 3, 0, 0x1805, clocks=16 if i % 2 else 32)
        w.travel(3, 0, at=commit + offset)
    return w.case(f"stress_heartbeat_{phase}")


def cases(seed=SEED, phases=8):
    """Yield (name, stimulus bytes, example response bytes) for check_response."""
    if phases < 1:
        raise ValueError("phases must be positive")
    rng = random.Random(seed)
    for phase in range(phases):
        for delay in (4095, 4096, 4097):
            w = _Sweep(rng, phase, phases)
            _deadlines(w, delay)
            yield w.case(f"stress_deadline_{delay}_{phase}")
        for op in ("APPEND", "FEED", "FLUSH"):
            w = _Sweep(rng, phase, phases)
            _races(w, op)
            yield w.case(f"stress_{op.lower()}_{phase}")
        w = _Sweep(rng, phase, phases)
        _queues(w)
        yield w.case(f"stress_queues_{phase}")
        yield _heartbeat(phase)
