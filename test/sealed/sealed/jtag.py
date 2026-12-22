"""JTAG scenarios: jtag_idcode and jtag_scan. See ../SCENARIOS.md.

The bench's device is a test access port written from IEEE 1149.1: a sixteen-state controller clocked by the rising
edge of TCK, an instruction register that captures ...01, a one-bit BYPASS register that captures 0, a 32-bit IDCODE
register that Test-Logic-Reset selects, and TDO that changes after the falling edge and floats outside the shift states.
"""
from __future__ import annotations

import random
from typing import Callable, Dict, List, NamedTuple, Optional, Sequence, Tuple

from bakeoff.harness.chip import Chip
from bakeoff.harness.sim import MASK, Bench, Result, Sim

from . import codec
from .common import (
    Command,
    bits_needed,
    check_channels,
    check_clock,
    check_never_drives,
    check_stable,
    contention,
    converse,
    finish,
    pack_lsb,
)

PINS = {"TCK": 0, "TMS": 1, "TDI": 2, "TDO": 3}
TCK, TMS, TDI, TDO = (PINS[name] for name in ("TCK", "TMS", "TDI", "TDO"))
PULL = MASK & ~(1 << TCK)  # TCK is pulled low, the rest high


class Device(NamedTuple):
    """What sits behind the test access port. `registers` maps an instruction to a register name."""

    ir_length: int
    ir_capture: int
    idcode: int
    lengths: Dict[str, int]     # register name -> length
    registers: Dict[int, str]   # instruction -> register name; anything else selects BYPASS


class Tap:
    """The test access port, as an actor. `captures` holds what the device's own registers capture, scan by scan."""

    def __init__(self, device: Device, state: str, delay: int, captures: Sequence[int] = ()) -> None:
        self.device = device
        self.state = state
        self.delay = delay
        self.captures = list(captures)
        self.register = "IDCODE"
        self.shifter: List[int] = [0]
        self.log: List[Tuple] = []  # ("reset", TMS-high edges in a row), ("ir", value, bits), ("dr", register, value, bits)
        self.clocks: List[int] = []        # rising edges
        self.shift_clocks: List[int] = []  # those in a shift state
        self._taken: List[int] = []        # TDI bits of the scan under way
        self._high = 0                     # TMS-high edges in a row
        self._last = 0
        self._change: Optional[Tuple[int, Optional[int]]] = None

    def __call__(self, sim: Sim) -> None:
        line = sim.peek()
        tck = line >> TCK & 1
        if tck and not self._last:
            self._rise(sim.cycle, line >> TMS & 1, line >> TDI & 1)
        elif self._last and not tck:
            shifting = self.state in ("Shift-DR", "Shift-IR")
            self._change = (sim.cycle + self.delay, self.shifter[0] if shifting else None)
        self._last = tck
        if self._change is not None and sim.cycle >= self._change[0]:
            level = self._change[1]
            if level is None:
                sim.release(TDO)
            else:
                sim.set(TDO, level)
            self._change = None

    def _rise(self, cycle: int, tms: int, tdi: int) -> None:
        self.clocks.append(cycle)
        state = self.state
        device = self.device
        if state == "Test-Logic-Reset":
            self.register = "IDCODE"
            if not tms:
                self.log.append(("reset", self._high))
        elif state == "Capture-IR":
            self.shifter = codec.lsb_bits(device.ir_capture, device.ir_length)
            self._taken = []
        elif state == "Capture-DR":
            length = device.lengths[self.register]
            if self.register == "IDCODE":
                value = device.idcode
            elif self.register == "BYPASS":
                value = 0
            else:
                value = self.captures.pop(0) if self.captures else 0
            self.shifter = codec.lsb_bits(value, length)
            self._taken = []
        elif state in ("Shift-IR", "Shift-DR"):
            self.shift_clocks.append(cycle)
            self.shifter = self.shifter[1:] + [tdi]
            self._taken.append(tdi)
        self._high = self._high + 1 if tms else 0
        self.state = codec.TAP[state][tms]
        if self.state == "Update-IR":
            value = codec.from_lsb(self.shifter)
            self.register = device.registers.get(value, "BYPASS")
            self.log.append(("ir", codec.from_lsb(self._taken), len(self._taken)))
        elif self.state == "Update-DR":
            self.log.append(("dr", self.register, codec.from_lsb(self._taken), len(self._taken)))


def describe(event: Optional[Tuple]) -> str:
    if event is None:
        return "nothing"
    if event[0] == "reset":
        return "Test-Logic-Reset"
    if event[0] == "ir":
        return "an IR scan of %d bits, TDI 0x%x" % (event[2], event[1])
    if event[2] is None:
        return "a DR scan of %d bits" % event[3]
    return "a DR scan of %d bits, TDI 0x%x" % (event[3], event[2])


def check_scans(tap: Tap, expected: Sequence[Tuple]) -> List[str]:
    """Compare the port's log, from its first Test-Logic-Reset on, with what the commands asked for."""
    first = next((k for k, event in enumerate(tap.log) if event[0] == "reset"), None)
    if first is None:
        return ["the TAP never goes through Test-Logic-Reset to Run-Test/Idle (it is in %s at the end)" % tap.state]
    seen: List[Tuple] = []
    for event in tap.log[first:]:
        if event[0] == "reset" and seen and seen[-1][0] == "reset":
            seen[-1] = ("reset", max(event[1], seen[-1][1]))  # two resets in a row are as good as one
        else:
            seen.append(event)
    problems = ["Test-Logic-Reset after only %d rising TCK edges in a row with TMS high (at least 5)" % event[1]
                for event in seen if event[0] == "reset" and event[1] < 5][:1]
    for index in range(max(len(seen), len(expected))):
        want = expected[index] if index < len(expected) else None
        saw = seen[index] if index < len(seen) else None
        same = want is not None and saw is not None and want[0] == saw[0]
        if same and want[0] == "ir":
            same = want == saw
        elif same and want[0] == "dr":
            same = want[3] == saw[3] and (want[2] is None or want[2] == saw[2])
        if not same:
            problems.append("TAP event %d: expected %s, saw %s" % (index, describe(want), describe(saw)))
            break
    if tap.state != "Run-Test/Idle":
        problems.append("the TAP is in %s at the end, not in Run-Test/Idle" % tap.state)
    return problems


def judge(sim: Sim, tap: Tap, commands: Sequence[Command], expected: Sequence[Tuple], late: List[str],
          tdi_matters: bool) -> List[str]:
    found = check_scans(tap, expected) + check_channels(sim, commands) + late
    found += check_clock(sim.wave, TCK, "TCK")
    found += check_stable(sim.wave, TMS, "TMS", "TCK", tap.clocks)
    if tdi_matters:
        found += check_stable(sim.wave, TDI, "TDI", "TCK", tap.shift_clocks)
    return found + check_never_drives(sim, TDO, "TDO") + contention(sim)


def plain_device(idcode: int) -> Device:
    """A four-bit instruction register with Arm's JTAG-DP encoding: IDCODE is 1110, BYPASS 1111."""
    return Device(4, 0b0001, idcode, {"IDCODE": 32, "BYPASS": 1}, {0b1110: "IDCODE"})


class JtagIdcode(Bench):
    """Reset the TAP and read IDCODE, several times over, from devices that start in different states."""

    name = "jtag_idcode"
    pins = PINS
    runs = (  # label, IDCODE, state the TAP starts in, TDO delay, how many commands, one by one
        ("run A", 0x4BA00477, "Shift-DR", 6, 1, True),
        ("run B", 0x80000001, "Pause-IR", 0, 2, True),
        ("run C", 0xFFFFFFFF, "Test-Logic-Reset", 3, 1, True),
        ("run D", 0x5A3C96F1, "Shift-IR", 1, 3, False),
        ("run E", 0x13631093, "Run-Test/Idle", 6, 2, False),
    )

    def run(self, make_chip: Callable[[], Chip], image: bytes) -> Result:
        problems: Dict[str, List[str]] = {}
        cycles = 0
        for label, idcode, state, delay, count, one_by_one in self.runs:
            sim = Sim(make_chip(), image, pull=PULL)
            tap = Tap(plain_device(idcode), state, delay)
            commands: List[Command] = [(b"\x01", idcode.to_bytes(4, "little"), b"")] * count
            expected: List[Tuple] = [("reset", 5), ("dr", "IDCODE", None, 32)] * count
            late = converse(sim, commands, one_by_one, tap)
            cycles += sim.cycle
            found = judge(sim, tap, commands, expected, late, tdi_matters=False)
            if found:
                problems[label] = found
                break
        passed, detail = finish(problems)
        return Result(self.name, passed, detail, cycles)


class Scan(NamedTuple):
    ir: int
    dr_bits: int
    tdi: int
    capture: Optional[int] = None  # what the selected register captures, when it is one of the device's own


def scan_message(ir_bits: int, scan: Scan) -> bytes:
    return bytes([ir_bits, scan.ir, scan.dr_bits]) + scan.tdi.to_bytes(bits_needed(scan.dr_bits), "little")


def scan_reply(device: Device, scan: Scan) -> bytes:
    """TDO of the DR scan, by the definition of a shift register: its captured bits, then TDI delayed by its length."""
    name = device.registers.get(scan.ir, "BYPASS")
    captured = {"IDCODE": device.idcode, "BYPASS": 0}.get(name, scan.capture)
    stream = codec.lsb_bits(captured or 0, device.lengths[name]) + codec.lsb_bits(scan.tdi, scan.dr_bits)
    return pack_lsb(stream[: scan.dr_bits])


class JtagScan(Bench):
    """Shift an instruction, then a data register, and return its TDO. Four devices, with IRs of 4, 5, 8 and 2 bits."""

    name = "jtag_scan"
    pins = PINS
    seed = 4400

    def devices(self) -> List[Tuple[str, Device, str, int, List[Scan], bool]]:
        rng = random.Random(self.seed)

        def word(bits: int) -> int:
            return rng.getrandbits(bits)

        # Arm's JTAG-DP: DPACC and APACC are 35 bits long.
        arm = Device(4, 0b0001, 0x4BA00477, {"IDCODE": 32, "BYPASS": 1, "DPACC": 35, "APACC": 35},
                     {0b1110: "IDCODE", 0b1010: "DPACC", 0b1011: "APACC"})
        # The RISC-V debug transport module: a five-bit IR, a 32-bit DTMCS and a DMI register of 34 bits + address.
        riscv = Device(5, 0b00001, 0x10E31913, {"IDCODE": 32, "BYPASS": 1, "DTMCS": 32, "DMI": 41},
                       {0x01: "IDCODE", 0x10: "DTMCS", 0x11: "DMI"})
        # A part with an eight-bit IR, a 64-bit register and a short one.
        wide = Device(8, 0b01010101, 0x02A5D0DD, {"IDCODE": 32, "BYPASS": 1, "LONG": 64, "SHORT": 3},
                      {0x06: "IDCODE", 0x81: "LONG", 0x7E: "SHORT"})
        # The shortest instruction register IEEE 1149.1 allows.
        small = Device(2, 0b01, 0x1C5A60AB, {"IDCODE": 32, "BYPASS": 1, "USER": 12}, {0b01: "IDCODE", 0b10: "USER"})
        return [
            ("run A", arm, "Shift-DR", 6, [
                Scan(0b1110, 32, 0),
                Scan(0b1010, 35, word(35), word(35)),
                Scan(0b1011, 35, (1 << 35) - 1, 0),
                Scan(0b1010, 35, 0, (1 << 35) - 1),
                Scan(0b1111, 1, 1),
                Scan(0b1111, 9, 0b110100101),
            ], True),
            ("run B", riscv, "Exit1-IR", 0, [
                Scan(0x11, 41, word(41), word(41)),
                Scan(0x01, 32, word(32)),
                Scan(0x10, 32, 0xFFFFFFFF, 0x00005071),
                Scan(0x11, 41, 1 << 40 | 1, 1 << 40 | 1 << 7),
                Scan(0x1F, 7, 0b1011011),
            ], False),
            ("run C", wide, "Update-DR", 3, [
                Scan(0x81, 64, word(64), word(64)),
                Scan(0x7E, 3, 0b011, 0b101),
                Scan(0xFF, 8, 0xC5),
                Scan(0x81, 64, 1 << 63, 1),
                Scan(0x06, 33, 1 << 32 | 1),
            ], False),
            ("run D", small, "Pause-DR", 1, [
                Scan(0b10, 12, 0xA53, 0x9C6),
                Scan(0b11, 2, 0b01),
                Scan(0b01, 32, 0),
            ], True),
        ]

    def run(self, make_chip: Callable[[], Chip], image: bytes) -> Result:
        problems: Dict[str, List[str]] = {}
        cycles = 0
        for label, device, state, delay, scans, one_by_one in self.devices():
            sim = Sim(make_chip(), image, pull=PULL)
            tap = Tap(device, state, delay, [scan.capture for scan in scans if scan.capture is not None])
            commands: List[Command] = [
                (scan_message(device.ir_length, scan), scan_reply(device, scan), b"") for scan in scans
            ]
            expected: List[Tuple] = [("reset", 5)]
            for scan in scans:
                expected += [("ir", scan.ir, device.ir_length), ("dr", "", scan.tdi, scan.dr_bits)]
            late = converse(sim, commands, one_by_one, tap)
            cycles += sim.cycle
            found = judge(sim, tap, commands, expected, late, tdi_matters=True)
            if found:
                problems[label] = found
                break
        passed, detail = finish(problems)
        return Result(self.name, passed, detail, cycles)


BENCHES = [JtagIdcode(), JtagScan()]
