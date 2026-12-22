"""SWD scenarios: swd_dpidr, swd_write_hostparity, swd_write and swd_read. See ../SCENARIOS.md.

The bench's target is a serial wire debug port written from Arm's ADIv5 specification (IHI 0031, chapters 4 and 5): it
samples SWDIO on the rising edge of SWCLK and changes it after the rising edge, needs a line reset and the JTAG-to-SWD
select sequence, checks the request's parity, stop and park bits, and falls silent after a protocol error until the
next line reset.
"""
from __future__ import annotations

from typing import Callable, Dict, List, NamedTuple, Optional, Sequence, Tuple

from bakeoff.harness.chip import Chip
from bakeoff.harness.sim import MASK, Bench, Result, Sim, payload

from . import codec
from .codec import ACK_FAULT, ACK_OK, ACK_WAIT
from .common import Command, check_channels, check_clock, check_stable, contention, converse, finish, first_of

PINS = {"SWCLK": 0, "SWDIO": 1}
SWCLK, SWDIO = PINS["SWCLK"], PINS["SWDIO"]
PULL = MASK & ~(1 << SWCLK)  # SWCLK is pulled low, the rest high

RESET_CLOCKS = 50     # clocks with SWDIO high that make a line reset
RESET_IDLE = 2        # and the idle clocks after it
IDLE_CLOCKS = 8       # idle clocks after every transfer
DPIDR_READ = codec.swd_request(0, 1, 0x0)


class Answer(NamedTuple):
    """How the target answers one request."""

    ack: int
    data: int = 0
    spoil: bool = False  # send the read data with the wrong parity bit


class Transfer:
    """One request the target took, and what followed it."""

    def __init__(self, request: int, first: int) -> None:
        self.request = request
        self.rises = [first]            # the rising edges from the start bit on
        self.ack: Optional[int] = None  # None when the target is not there
        self.data: Optional[int] = None    # write data
        self.parity: Optional[int] = None  # and its parity bit
        self.idle = 0                   # idle clocks right after it
        self.first_idle: Optional[int] = None


class Target:
    """The debug port, as an actor. `answers` are used one per valid request."""

    def __init__(self, answers: Sequence[Answer], delay: int, connected: bool, present: bool = True) -> None:
        self.answers = list(answers)
        self.delay = delay
        self.present = present
        self.swd = connected     # the JTAG-to-SWD select sequence has been seen
        self.state = "idle" if connected else "lost"
        self.in_reset = False    # after a line reset only a read of DPIDR is valid
        self.transfers: List[Transfer] = []
        self.sampled: List[int] = []  # rising edges at which the target read SWDIO
        self.notes: List[str] = []    # what went by, for the failure message
        self._ones = 0                # consecutive 1s the host has clocked
        self._gap: List[int] = []     # the bits after a run of RESET_CLOCKS ones
        self._head: List[int] = []
        self._head_rises: List[int] = []
        self._now: Optional[Transfer] = None
        self._answer = Answer(ACK_OK)
        self._bits: List[int] = []     # what the target sends: ACK, then RDATA and its parity bit
        self._written: List[int] = []  # what it has received of WDATA and its parity bit
        self._counting: Optional[Transfer] = None  # the transfer whose idle clocks are being counted
        self._last = 0
        self._change: Optional[Tuple[int, Optional[int]]] = None

    def __call__(self, sim: Sim) -> None:
        line = sim.peek()
        clock = line >> SWCLK & 1
        if clock and not self._last:
            self._rise(sim.cycle, line >> SWDIO & 1)
        self._last = clock
        if self._change is not None and sim.cycle >= self._change[0]:
            level = self._change[1]
            if level is None:
                sim.release(SWDIO)
            else:
                sim.set(SWDIO, level)
            self._change = None

    def _put(self, cycle: int, level: Optional[int]) -> None:
        self._change = (cycle + self.delay, level)

    def _rise(self, cycle: int, bit: int) -> None:
        if self.state == "transfer":
            self._transfer(cycle, bit)
            return
        if self.state == "gone":
            return
        self.sampled.append(cycle)
        if self._counting is not None:
            if bit:
                self._counting = None
            else:
                self._counting.idle += 1
        before = self._ones
        self._ones = before + 1 if bit else 0
        if self.state == "idle":
            if bit:
                self.state = "head"
                self._head, self._head_rises = [bit], [cycle]
        elif self.state == "head":
            self._head.append(bit)
            self._head_rises.append(cycle)
            if len(self._head) == 8:
                self._request(cycle)
        elif self.state == "lost":
            if not bit and before >= RESET_CLOCKS:
                self.state = "gap"
                self._gap = [0]
        elif self.state == "gap":
            self._gap.append(bit)
            if self._gap == [0] * RESET_IDLE:
                if self.swd:
                    self.state, self.in_reset = "idle", True
                    self.notes.append("line reset at cycle %d" % cycle)
                else:
                    self.state = "lost"
                    self.notes.append("line reset without the select sequence at cycle %d" % cycle)
            elif self._gap == codec.SWD_SELECT[: len(self._gap)]:
                if len(self._gap) == len(codec.SWD_SELECT):
                    self.swd = True
                    self.state = "lost"  # and now a line reset
                    self._ones = 0
                    self.notes.append("select sequence done at cycle %d" % cycle)
            else:
                self.state = "lost"
                self.notes.append("neither two idle clocks nor the select sequence after a line reset, at cycle %d" % cycle)

    def _request(self, cycle: int) -> None:
        head = self._head
        value = codec.from_lsb(head)
        wrong = []
        if (head[1] ^ head[2] ^ head[3] ^ head[4]) != head[5]:
            wrong.append("parity")
        if head[6]:
            wrong.append("stop bit")
        if not head[7]:
            wrong.append("park bit")
        if not wrong and self.in_reset and value != DPIDR_READ:
            wrong.append("register (only DPIDR can be read after a line reset)")
        if wrong:
            if self._ones < 8:  # eight 1s are a line reset under way, not a request
                self.notes.append("protocol error at cycle %d: request 0x%02x has a wrong %s"
                                  % (cycle, value, " and ".join(wrong)))
            self.state = "lost"
            return
        self.in_reset = False
        transfer = Transfer(value, self._head_rises[0])
        transfer.rises = list(self._head_rises)
        self.transfers.append(transfer)
        self._ones = 0
        if not self.present:
            self.state = "gone"  # nobody answers, and what the host does after that is not judged
            return
        self._now = transfer
        self._answer = self.answers.pop(0) if self.answers else Answer(ACK_OK)
        transfer.ack = self._answer.ack
        self._bits = codec.lsb_bits(self._answer.ack, 3)
        if self._answer.ack == ACK_OK and value & 4:
            parity = codec.parity(self._answer.data) ^ (1 if self._answer.spoil else 0)
            self._bits += codec.lsb_bits(self._answer.data, 32) + [parity]
        self._written = []
        self.state = "transfer"

    def _transfer(self, cycle: int, bit: int) -> None:
        """Rising edge number n of a transfer, the start bit being number 1 and the first turnaround number 9."""
        transfer = self._now
        assert transfer is not None
        transfer.rises.append(cycle)
        n = len(transfer.rises)
        sending = len(self._bits)
        if n < 9 + sending:
            self._put(cycle, self._bits[n - 9])
        elif n == 9 + sending:
            self._put(cycle, None)  # the host has sampled the last bit: let go
        elif n == 10 + sending:     # the turnaround
            if self._answer.ack != ACK_OK or transfer.request & 4:
                self._end(transfer)
        else:
            self.sampled.append(cycle)
            self._written.append(bit)
            if len(self._written) == 33:
                transfer.data = codec.from_lsb(self._written[:32])
                transfer.parity = self._written[32]
                self._end(transfer)

    def _end(self, transfer: Transfer) -> None:
        self.state = "idle"
        self._ones = 0
        self._counting = transfer
        self._now = None


def describe_request(request: int) -> str:
    return "0x%02x (%s %s A[3:2]=%d)" % (
        request, "AP" if request & 2 else "DP", "read" if request & 4 else "write", request >> 3 & 3)


def check_bus(sim: Sim, target: Target) -> List[str]:
    """Turnarounds, idle clocks, and the shape of both lines."""
    problems: List[str] = []
    bit = 1 << SWDIO
    for index, transfer in enumerate(target.transfers):
        if transfer.ack is None:
            continue
        rises = transfer.rises
        reading = transfer.ack == ACK_OK and transfer.request & 4
        last = 46 if reading else 13  # the clock of the turnaround that gives the line back to the host
        end = rises[last - 1] if len(rises) >= last else len(sim.oe_wave)
        if len(rises) >= 9:
            driven = [c for c in range(rises[8], end) if sim.oe_wave[c] & bit]
            if driven:
                clock = sum(1 for r in rises if r <= driven[0])
                problems.append("transfer %d: the chip drives SWDIO at cycle %d, after rising edge %d, when the line is "
                                "the target's" % (index, driven[0], clock))
        if target._now is transfer:
            problems.append("transfer %d stops after %d clocks" % (index, len(rises)))
        elif transfer.idle < IDLE_CLOCKS:
            problems.append("transfer %d is followed by %d idle clocks, at least %d needed"
                            % (index, transfer.idle, IDLE_CLOCKS))
    problems = first_of(problems)
    problems += check_clock(sim.wave, SWCLK, "SWCLK")
    problems += check_stable(sim.wave, SWDIO, "SWDIO", "SWCLK", target.sampled)
    return problems + contention(sim)


def check_requests(target: Target, wanted: Sequence[int]) -> List[str]:
    seen = [transfer.request for transfer in target.transfers]
    for index in range(max(len(seen), len(wanted))):
        want = describe_request(wanted[index]) if index < len(wanted) else "no more requests"
        saw = describe_request(seen[index]) if index < len(seen) else "none"
        if want != saw:
            hint = " (%s)" % target.notes[-1] if target.notes else ""
            return ["request %d: expected %s, the target got %s%s" % (index, want, saw, hint)]
    return []


class SwdDpidr(Bench):
    """Connect to a target that may be in JTAG or SWD mode, and read DPIDR."""

    name = "swd_dpidr"
    pins = PINS
    runs = (  # label, answers (one per command), delay of SWDIO, already in SWD mode, target there, one by one
        ("run A", (Answer(ACK_OK, 0x2BA01477),), 6, False, True, True),
        ("run B", (Answer(ACK_OK, 0x0BB11477), Answer(ACK_OK, 0x0BB11477)), 0, False, True, True),
        ("run C", (Answer(ACK_OK, 0x6BA02477, True), Answer(ACK_OK, 0x6BA02477)), 3, False, True, False),
        ("run D", (Answer(ACK_OK, 0x0BE12477, True), Answer(ACK_OK, 0x80000001)), 1, True, True, False),
        ("run E", (Answer(ACK_OK),), 0, False, False, True),
    )

    def run(self, make_chip: Callable[[], Chip], image: bytes) -> Result:
        problems: Dict[str, List[str]] = {}
        cycles = 0
        for label, answers, delay, connected, present, one_by_one in self.runs:
            sim = Sim(make_chip(), image, pull=PULL)
            target = Target(answers, delay, connected, present)
            commands: List[Command] = []
            for answer in answers:
                if present:
                    status = answer.ack | (8 if answer.spoil else 0)
                    commands.append((b"\x01", answer.data.to_bytes(4, "little"), bytes([status])))
                else:
                    commands.append((b"\x01", b"", b"\x07"))
            late = converse(sim, commands, one_by_one, target)
            cycles += sim.cycle
            found = check_requests(target, [DPIDR_READ] * len(answers))
            found += self.check_connects(target, connected)
            found += check_channels(sim, commands) + late + check_bus(sim, target)
            if found:
                problems[label] = found
                break
        passed, detail = finish(problems)
        return Result(self.name, passed, detail, cycles)

    @staticmethod
    def check_connects(target: Target, connected: bool) -> List[str]:
        """Every command sends the whole sequence, so there is a select sequence before each DPIDR read."""
        selects = sum(1 for note in target.notes if note.startswith("select sequence"))
        if selects < len(target.transfers):
            return ["the select sequence came %d times for %d reads of DPIDR" % (selects, len(target.transfers))]
        return []


class Write(NamedTuple):
    ap: int
    address: int
    data: int
    ack: int = ACK_OK


class Read(NamedTuple):
    ap: int
    address: int
    answer: Answer


class SwdWrite(Bench):
    """Register writes to a target that is already connected. Some are answered with WAIT or FAULT."""

    name = "swd_write"
    pins = PINS
    seed = 4500
    host_parity = False

    def runs(self) -> List[Tuple[str, int, bool, List[Write]]]:
        a, b, c, d = (int.from_bytes(payload(self.seed + k, 4), "little") for k in range(4))
        return [
            ("run A", 6, True, [
                Write(0, 0x0, 0x0000001E), Write(0, 0x4, 0x50000000), Write(0, 0x8, 0x00000000),
                Write(1, 0x0, a, ACK_WAIT), Write(1, 0x0, a), Write(1, 0x4, 0xFFFFFFFF), Write(1, 0xC, b),
            ]),
            ("run B", 0, False, [
                Write(1, 0x4, 0x80000000), Write(1, 0xC, c, ACK_FAULT), Write(0, 0x0, 0x0000001E),
                Write(1, 0xC, d), Write(1, 0x8, 0x00000001, ACK_WAIT), Write(0, 0x8, 0x7FFFFFFF),
            ]),
        ]

    def message(self, write: Write) -> bytes:
        data = write.data.to_bytes(4, "little")
        if self.host_parity:
            return bytes([codec.swd_request(write.ap, 0, write.address)]) + data + bytes([codec.parity(write.data)])
        return bytes([codec.swd_command(write.ap, 0, write.address)]) + data

    def run(self, make_chip: Callable[[], Chip], image: bytes) -> Result:
        problems: Dict[str, List[str]] = {}
        cycles = 0
        for label, delay, one_by_one, writes in self.runs():
            sim = Sim(make_chip(), image, pull=PULL)
            target = Target([Answer(write.ack) for write in writes], delay, connected=True)
            commands: List[Command] = [(self.message(write), b"", bytes([write.ack])) for write in writes]
            late = converse(sim, commands, one_by_one, target)
            cycles += sim.cycle
            found = check_requests(target, [codec.swd_request(write.ap, 0, write.address) for write in writes])
            found += self.check_data(target, writes)
            found += check_channels(sim, commands) + late + check_bus(sim, target)
            if found:
                problems[label] = found
                break
        passed, detail = finish(problems)
        return Result(self.name, passed, detail, cycles)

    @staticmethod
    def check_data(target: Target, writes: Sequence[Write]) -> List[str]:
        problems: List[str] = []
        for index, (transfer, write) in enumerate(zip(target.transfers, writes)):
            if write.ack != ACK_OK or transfer.data is None:
                continue
            if transfer.data != write.data:
                problems.append("write %d: WDATA is 0x%08x, the host gave 0x%08x" % (index, transfer.data, write.data))
            elif transfer.parity != codec.parity(write.data):
                problems.append("write %d: the parity bit of WDATA 0x%08x is %d" % (index, write.data, transfer.parity))
        return first_of(problems)


class SwdWriteHostParity(SwdWrite):
    name = "swd_write_hostparity"
    seed = 4600
    host_parity = True


class SwdRead(Bench):
    """Register reads from a target that is already connected, with every answer it can give."""

    name = "swd_read"
    pins = PINS
    seed = 4700

    def runs(self) -> List[Tuple[str, int, bool, List[Read]]]:
        a, b, c, d = (int.from_bytes(payload(self.seed + k, 4), "little") for k in range(4))
        return [
            ("run A", 6, True, [
                Read(0, 0x4, Answer(ACK_OK, 0xF0000040)), Read(1, 0xC, Answer(ACK_WAIT)), Read(1, 0xC, Answer(ACK_OK, a)),
                Read(0, 0xC, Answer(ACK_OK, 0xFFFFFFFF)), Read(1, 0x0, Answer(ACK_FAULT)),
                Read(0, 0x4, Answer(ACK_OK, 0x00000001)),
            ]),
            ("run B", 0, False, [
                Read(0, 0x0, Answer(ACK_OK, 0x2BA01477)), Read(1, 0x4, Answer(ACK_OK, b, True)),
                Read(0, 0xC, Answer(ACK_WAIT)), Read(0, 0x8, Answer(ACK_OK, 0x00000000)), Read(1, 0x8, Answer(ACK_FAULT)),
                Read(0, 0x4, Answer(ACK_OK, c)),
            ]),
            ("run C", 3, False, [
                Read(1, 0xC, Answer(ACK_OK, 0x80000000)), Read(1, 0xC, Answer(ACK_OK, 0x00000000, True)),
                Read(1, 0x0, Answer(ACK_OK, d)), Read(0, 0xC, Answer(ACK_OK, 0xFFFFFFFE, True)),
                Read(0, 0x4, Answer(ACK_OK, 0x55555555)),
            ]),
        ]

    def run(self, make_chip: Callable[[], Chip], image: bytes) -> Result:
        problems: Dict[str, List[str]] = {}
        cycles = 0
        for label, delay, one_by_one, reads in self.runs():
            sim = Sim(make_chip(), image, pull=PULL)
            target = Target([read.answer for read in reads], delay, connected=True)
            commands: List[Command] = []
            for read in reads:
                answer = read.answer
                data = answer.data.to_bytes(4, "little") if answer.ack == ACK_OK else b""
                commands.append((bytes([codec.swd_command(read.ap, 1, read.address)]), data,
                                 bytes([answer.ack | (8 if answer.spoil else 0)])))
            late = converse(sim, commands, one_by_one, target)
            cycles += sim.cycle
            found = check_requests(target, [codec.swd_request(read.ap, 1, read.address) for read in reads])
            found += check_channels(sim, commands) + late + check_bus(sim, target)
            if found:
                problems[label] = found
                break
        passed, detail = finish(problems)
        return Result(self.name, passed, detail, cycles)


BENCHES = [SwdDpidr(), SwdWriteHostParity(), SwdWrite(), SwdRead()]
