"""CAN 2.0A scenarios: can_tx_hostcrc, can_tx and can_rx. See ../SCENARIOS.md.

The chip has separate CAN_TX and CAN_RX pins and an external transceiver, modelled here with its loop delay. On the
other side of the bus is one bench node. It is written from the CAN 2.0 specification: hard synchronisation on SOF,
resynchronisation on recessive-to-dominant edges, one sample per bit at 75%, destuffing, CRC-15 and the ACK slot.
"""
from __future__ import annotations

import random
from collections import deque
from typing import Callable, Dict, List, NamedTuple, Optional, Sequence, Tuple

from bakeoff.harness.chip import Chip
from bakeoff.harness.sim import MASK, Bench, Result, Sim, payload
from bakeoff.harness.stim import low_runs, run

from . import codec
from .common import Command, check_channels, check_never_drives, contention, converse, finish, first_of, pack_msb

PINS = {"CAN_TX": 0, "CAN_RX": 1}
TX, RX = PINS["CAN_TX"], PINS["CAN_RX"]

BIT = 120        # cycles per bit at 500 kbit/s
TO_BUS = 4       # transceiver delay from CAN_TX to the bus
FROM_BUS = 5     # and from the bus to CAN_RX
EDGE = 3         # how far an edge of CAN_TX may sit from a whole number of bits after the edge before it
TAIL = 13        # recessive bits from the CRC delimiter to the end of the intermission: 1 + 1 + 1 + 7 + 3
SAMPLE = 90      # the bench node samples 75% into a bit
MAX_ID = 0x7EF   # CAN 2.0A forbids identifiers whose seven top bits are all recessive


class Frame(NamedTuple):
    identifier: int
    data: bytes


def message(frame: Frame) -> bytes:
    """`[ID high][ID low][DLC][data]`, the host's form of a frame in can_tx and can_rx."""
    return bytes([frame.identifier >> 8, frame.identifier & 0xFF, len(frame.data)]) + frame.data


def hostcrc_message(frame: Frame) -> bytes:
    """`[number of bits][the bits, first one in bit 7]`, SOF to the end of the CRC, unstuffed."""
    bits = codec.can_sequence(frame.identifier, frame.data)
    return bytes([len(bits)]) + pack_msb(bits)


# ---- the bus ----------------------------------------------------------------------------------------------------


class Bus:
    """The transceiver and the wired-AND bus, as an actor. `node` has `level(cycle)` and `see(cycle, bus level)`."""

    def __init__(self, node: Optional[object]) -> None:
        self.node = node
        self._tx = deque([1] * TO_BUS)
        self._rx = deque([1] * FROM_BUS)

    def __call__(self, sim: Sim) -> None:
        self._tx.append((sim.peek() >> TX) & 1)
        bus = self._tx.popleft()
        node = self.node
        if node is not None:
            bus &= node.level(sim.cycle)
            node.see(sim.cycle, bus)
        self._rx.append(bus)
        sim.set(RX, self._rx.popleft())


class Listener:
    """A bench node that receives the chip's frames and acknowledges the good ones.

    `plan` has one entry per frame: how many cycles after the start of the ACK slot, as this node sees it, it starts
    to drive dominant, or None to leave that frame unacknowledged.
    """

    def __init__(self, plan: Sequence[Optional[int]]) -> None:
        self.plan = list(plan)
        self.count = 0  # frames seen so far
        self.acked: List[int] = []
        self.ack = (0, 0)
        self.state = "idle"
        self._last = 1
        self._high = 0
        self._sync = 0
        self._sample = 0
        self._raw: List[int] = []

    def level(self, cycle: int) -> int:
        return 0 if self.ack[0] <= cycle < self.ack[1] else 1

    def see(self, cycle: int, bus: int) -> None:
        fell = self._last and not bus
        self._last = bus
        self._high = self._high + 1 if bus else 0
        if self.state == "idle":
            if fell:
                self.state = "frame"
                self._raw = []
                self._sync = cycle
                self._sample = cycle + SAMPLE
                self.count += 1
            return
        if self.state == "tail":
            if self._high >= 8 * BIT and cycle >= self.ack[1]:
                self.state = "idle"
            return
        if fell:
            error = (cycle - self._sync + BIT // 2) % BIT - BIT // 2
            error = max(-BIT // 4, min(BIT // 4, error))
            self._sync += error
            self._sample += error
        if cycle == self._sample:
            self._raw.append(bus)
            self._sample += BIT
            self._decide(cycle)

    def _decide(self, cycle: int) -> None:
        bits, error = codec.can_destuff(self._raw)
        if error is not None:
            self.state = "tail"  # a stuffing error: a real node would send an error frame, this one just gives up
            return
        if len(bits) < 19:
            return
        n_data = min(8, sum(bit << (3 - k) for k, bit in enumerate(bits[15:19])))
        total = 19 + 8 * n_data + 15
        if len(bits) <= total:
            return
        # One bit past the CRC sequence, stuff bits taken out: the CRC delimiter. The ACK slot comes next.
        self.state = "tail"
        sequence = bits[:total]
        good = codec.crc15(sequence) == 0 and bits[total] == 1
        index = self.count - 1
        late = self.plan[index] if index < len(self.plan) else None
        if good and late is not None:
            slot = cycle - SAMPLE + BIT
            self.ack = (slot + late, slot + late + BIT)
            self.acked.append(index)


class Sender:
    """A bench node that sends frames on a schedule: `(start, bit time, levels)`, in cycles and bits."""

    def __init__(self, frames: Sequence[Tuple[float, float, List[int]]]) -> None:
        self.frames = list(frames)
        self._k = 0

    def level(self, cycle: int) -> int:
        while self._k < len(self.frames):
            start, bit, levels = self.frames[self._k]
            if cycle < start:
                return 1
            index = int((cycle - start) / bit)
            if index < len(levels):
                return levels[index]
            self._k += 1
        return 1

    def see(self, cycle: int, bus: int) -> None:
        pass


# ---- sending ----------------------------------------------------------------------------------------------------


def split_frames(wave: Sequence[int]) -> Tuple[List[Tuple[int, List[int], float]], List[str]]:
    """Read CAN_TX as frames of `(SOF cycle, bits up to the last dominant one, recessive bits after it)`.

    Between two edges lie one or more whole bits, within EDGE cycles. Seven or more recessive bits end a frame.
    """
    problems: List[str] = []
    changes = [(0, wave[0] >> TX & 1)]
    for cycle in range(1, len(wave)):
        level = wave[cycle] >> TX & 1
        if level != changes[-1][1]:
            changes.append((cycle, level))
    frames: List[Tuple[int, List[int], float]] = []
    start = -1
    bits: List[int] = []
    for (cycle, level), (after, _) in zip(changes, changes[1:] + [(len(wave), -1)]):
        span = after - cycle
        if start < 0:
            if level:
                continue
            start, bits = cycle, []
        if level and span > 6.5 * BIT:
            frames.append((start, bits, span / BIT))
            start = -1
            continue
        count = max(1, int(span / BIT + 0.5))  # a pulse of a few cycles is a bad bit, not no bit at all
        if after < len(wave) and abs(span - count * BIT) > EDGE:
            problems.append("CAN_TX edge at cycle %d is %d cycles after the one before, which is not a whole number "
                            "of %d-cycle bits within %d" % (after, span, BIT, EDGE))
        bits += [level] * count
    if start >= 0:
        problems.append("CAN_TX does not go back to recessive after the frame that starts at cycle %d" % start)
    return frames, first_of(problems)


def check_sent(wave: Sequence[int], frames: Sequence[Frame]) -> List[str]:
    """Compare what the chip put on CAN_TX with the frames it was asked for."""
    if not wave[0] >> TX & 1:
        return ["CAN_TX is dominant from the start"]
    seen, problems = split_frames(wave)
    for index, (frame, (start, bits, tail)) in enumerate(zip(frames, seen)):
        sequence = codec.can_sequence(frame.identifier, frame.data)
        stuffed = codec.can_stuff(sequence)
        body = list(stuffed)
        ones = 0
        while body and body[-1] == 1:  # recessive bits at the end of the CRC run into the CRC delimiter
            body.pop()
            ones += 1
        if bits != body:
            width = max(len(bits), len(body)) + 1
            on_wire, wanted = bits + [1] * (width - len(bits)), body + [1] * (width - len(body))
            k = next(i for i in range(width) if on_wire[i] != wanted[i])
            plain, _ = codec.can_destuff(stuffed[:k])
            problems.append("frame %d (SOF at cycle %d), bit %d on the wire, near %s: expected %d, got %d"
                            % (index, start, k, codec.can_field(len(plain), len(frame.data)), wanted[k], on_wire[k]))
        elif tail * BIT < (ones + TAIL) * BIT - EDGE:
            problems.append("frame %d (SOF at cycle %d): %.1f recessive bits after the CRC, %d needed before the next SOF"
                            % (index, start, tail - ones, TAIL))
        if problems:
            break
    if not problems and len(seen) != len(frames):
        problems.append("%d frames on CAN_TX, expected %d" % (len(seen), len(frames)))
    return problems


def stuffed_after(frame: Frame, index: int) -> Optional[int]:
    """The level of the stuff bit that follows unstuffed bit `index` of `frame`, or None when there is none."""
    sequence = codec.can_sequence(frame.identifier, frame.data)
    before, after = codec.can_stuff(sequence[:index]), codec.can_stuff(sequence[: index + 1])
    return after[-1] if len(after) == len(before) + 2 else None


def forgetful_stuff(bits: Sequence[int]) -> List[int]:
    """Wrong stuffing: the stuff bit is not counted as the first of the next run."""
    out: List[int] = []
    run, last = 0, -1
    for bit in bits:
        run = run + 1 if bit == last else 1
        out.append(bit)
        last = bit
        if run == 5:
            out.append(1 - bit)
            run, last = 0, -1
    return out


def awkward_frames(seed: int) -> List[Frame]:
    """Frames whose stuff bits fall in awkward places, found by a fixed search and checked by the self-test.

    In order: a CRC that ends in five dominant bits and one that ends in five recessive bits (so a stuff bit comes
    after the last CRC bit), a run that starts in the DLC and ends in the data, a stuff bit between the data and the
    CRC, and a run that starts with a stuff bit.
    """
    rng = random.Random(seed)

    def search(good: Callable[[Frame], bool], sizes: Sequence[int]) -> Frame:
        while True:
            n = rng.choice(list(sizes))
            frame = Frame(rng.randrange(MAX_ID + 1), bytes(rng.randrange(256) for _ in range(n)))
            if good(frame):
                return frame

    def last_crc_bit(frame: Frame) -> int:
        return 19 + 8 * len(frame.data) + 14

    def counts_stuff_bit(frame: Frame) -> bool:
        sequence = codec.can_sequence(frame.identifier, frame.data)
        return codec.can_stuff(sequence) != forgetful_stuff(sequence)

    return [
        search(lambda f: stuffed_after(f, last_crc_bit(f)) == 1, range(1, 9)),
        search(lambda f: stuffed_after(f, last_crc_bit(f)) == 0, range(1, 9)),
        search(lambda f: stuffed_after(f, 20) == 1, (8,)),
        search(lambda f: stuffed_after(f, 18 + 8 * len(f.data)) is not None, range(1, 9)),
        search(counts_stuff_bit, range(1, 9)),
    ]


class CanSend(Bench):
    """The chip sends frames. In run A they are all queued and some are acknowledged; in run B one at a time."""

    pins = PINS
    seed = 0
    host_crc = False

    def frames(self) -> Tuple[List[Frame], List[Frame]]:
        s = self.seed
        awkward = awkward_frames(s)
        rng = random.Random(s + 1)

        def some(n: int, k: int) -> Frame:
            return Frame(rng.randrange(MAX_ID + 1), payload(s + 10 + k, n))

        first = [
            some(3, 0),
            Frame(0x000, bytes(8)),
            Frame(0x555, b""),
            Frame(MAX_ID, b"\xff" * 8),
            awkward[0],
            awkward[4],
            awkward[2],
        ]
        second = [awkward[1], some(8, 2), Frame(0x001, b"\x00"), awkward[3], some(5, 3), some(0, 4)]
        return first, second

    def run(self, make_chip: Callable[[], Chip], image: bytes) -> Result:
        problems: Dict[str, List[str]] = {}
        cycles = 0
        first, second = self.frames()
        plans = (
            ("run A", first, [1, 27, None, 14, 1, None, 27], False),
            ("run B", second, [27, None, 1, 27, None, 1], True),
        )
        make = hostcrc_message if self.host_crc else message
        for label, frames, plan, one_by_one in plans:
            sim = Sim(make_chip(), image, pull=MASK)
            node = Listener(plan)
            commands: List[Command] = [
                (make(frame), b"", b"\x01" if late is None else b"\x00") for frame, late in zip(frames, plan)
            ]
            found = converse(sim, commands, one_by_one, Bus(node))
            cycles += sim.cycle
            on_wire = check_sent(sim.wave, frames)
            found = on_wire + check_channels(sim, commands) + found
            found += check_never_drives(sim, RX, "CAN_RX") + contention(sim)
            if found:
                problems[label] = found
                break
        passed, detail = finish(problems)
        return Result(self.name, passed, detail, cycles)


class CanTxHostCrc(CanSend):
    name = "can_tx_hostcrc"
    seed = 4100
    host_crc = True


class CanTx(CanSend):
    name = "can_tx"
    seed = 4200


# ---- receiving --------------------------------------------------------------------------------------------------


class CanRx(Bench):
    """The chip receives frames, acknowledges the good ones and reports each. Three runs, at three bit rates."""

    name = "can_rx"
    pins = PINS
    seed = 4300
    early, late = -12, 36      # when CAN_TX may go low, and high again, around the edges of the ACK slot at CAN_RX
    patience = 12000           # cycles the bench waits after the last frame
    first_at = 3000

    def traffic(self) -> List[Tuple[str, float, List[Tuple[Frame, Optional[int], int]]]]:
        """Per run: a label, the bit time, and `(frame, bit to flip or None, recessive bits before the next SOF)`."""
        s = self.seed
        awkward = awkward_frames(s)
        rng = random.Random(s + 1)

        def some(n: int, k: int) -> Frame:
            return Frame(rng.randrange(MAX_ID + 1), payload(s + 10 + k, n))

        return [
            ("at 500 kbit/s", BIT, [
                (some(2, 0), None, 3), (Frame(0x555, b""), None, 3), (Frame(0x000, bytes(8)), None, 5),
                (some(4, 1), 19 + 13, 3), (some(8, 2), None, 3), (awkward[0], None, 3), (some(1, 3), None, 9),
            ]),
            ("0.5% fast", BIT * 0.995, [
                (awkward[1], None, 3), (Frame(MAX_ID, b"\xff" * 8), None, 3), (some(0, 4), 19 + 14, 3),
                (some(6, 5), None, 4), (awkward[2], None, 3), (Frame(0x001, b"\x00"), None, 3), (awkward[4], None, 3),
            ]),
            ("0.5% slow", BIT * 1.005, [
                (awkward[3], None, 3), (some(7, 6), 19 + 56 + 2, 3), (some(7, 7), None, 3),
                (Frame(0x2AA, b"\xaa\x55" * 4), None, 3), (Frame(0x07F, b"\x00\xff\x00\xff\x00\xff\x00"), None, 6),
                (some(3, 8), 19 + 0, 3), (some(5, 9), None, 3),
            ]),
        ]

    def run(self, make_chip: Callable[[], Chip], image: bytes) -> Result:
        problems: Dict[str, List[str]] = {}
        cycles = 0
        rng = random.Random(self.seed + 2)
        for label, bit, traffic in self.traffic():
            schedule: List[Tuple[float, float, List[int]]] = []
            slots: List[Optional[Tuple[float, float]]] = []
            commands: List[Command] = []
            at = self.first_at + rng.random()
            for frame, flip, gap in traffic:
                sequence = codec.can_sequence(frame.identifier, frame.data)
                data = frame.data
                if flip is not None:
                    sequence[flip] ^= 1  # flipped before stuffing, so the stuffing is good and only the CRC is not
                    data = bytes(sum(b << (7 - k) for k, b in enumerate(sequence[i : i + 8]))
                                 for i in range(19, 19 + 8 * len(data), 8))
                stuffed = codec.can_stuff(sequence)
                slot = at + (len(stuffed) + 1) * bit + FROM_BUS
                slots.append((slot, slot + bit) if flip is None else None)
                schedule.append((at, bit, stuffed))
                commands.append((b"", message(Frame(frame.identifier, data)), b"\x00" if flip is None else b"\x01"))
                at += (len(stuffed) + 10 + gap) * bit
            sim = Sim(make_chip(), image, pull=MASK)
            run(sim, at + self.patience, Bus(Sender(schedule)))
            cycles += sim.cycle
            found = self.check_acks(sim.wave, slots) + check_channels(sim, commands)
            found += check_never_drives(sim, RX, "CAN_RX") + contention(sim)
            if found:
                problems[label] = found
                break
        passed, detail = finish(problems)
        return Result(self.name, passed, detail, cycles)

    def check_acks(self, wave: Sequence[int], slots: Sequence[Optional[Tuple[float, float]]]) -> List[str]:
        pulses = low_runs([level >> TX & 1 for level in wave])
        problems: List[str] = []
        used = 0
        for index, slot in enumerate(slots):
            if slot is None:
                continue
            start, end = slot
            mine = [k for k, (low, width) in enumerate(pulses)
                    if start + self.early <= low <= start + self.late and end + self.early <= low + width <= end + self.late]
            if len(mine) == 1:
                used += 1
                del pulses[mine[0]]
                continue
            near = [(low, low + width) for low, width in pulses if low < end + BIT and low + width > start - BIT]
            shown = "CAN_TX is low from cycle %d to %d" % near[0] if near else "CAN_TX stays high"
            problems.append("no proper ACK of frame %d: %s, and the ACK slot is from %.0f to %.0f"
                            % (index, shown, start, end))
        if pulses and not problems:
            problems.append("CAN_TX goes low at cycle %d, outside the ACK slot of a good frame" % pulses[0][0])
        return first_of(problems)


BENCHES = [CanTxHostCrc(), CanTx(), CanRx()]
