"""Checks that the sealed benches pass right chips and catch wrong ones.

    python3 selftest.py            # every check, in parallel
    python3 selftest.py --jobs 1   # one at a time

First the reference codecs and bench-side devices are checked against published vectors. Then each bench runs against
a hand-written correct fake chip, against correct fakes at the limits the sheet allows, against fakes with one planted
fault each, and against chips that do nothing useful. A bench that passes a faulty fake is itself broken.
"""
from __future__ import annotations

import argparse
import concurrent.futures
import json
import os
import random
import sys
import tempfile
from pathlib import Path
from typing import Callable, Dict, List, Tuple

sys.dont_write_bytecode = True

import run as runner  # noqa: E402
from sealed import codec  # noqa: E402
from sealed.can import (  # noqa: E402
    CanRx,
    CanTx,
    CanTxHostCrc,
    Frame,
    awkward_frames,
    forgetful_stuff,
    hostcrc_message,
    message,
    stuffed_after,
)
from sealed.common import check_clock, check_stable, pack_lsb  # noqa: E402
from sealed.fakes import FakeCanRx, FakeCanTx, FakeJtag, FakeSwd  # noqa: E402
from sealed.jtag import Scan, Tap, plain_device, scan_reply  # noqa: E402
from sealed.swd import Answer, Target  # noqa: E402

from bakeoff.harness.chip import Chip  # noqa: E402
from bakeoff.harness.fakes import Noise, Script, Stuck  # noqa: E402
from bakeoff.harness.sim import Bench, Sim  # noqa: E402

# (label, bench name, fake, options, should it pass, text the failure detail must contain)
Case = Tuple[str, str, str, Dict[str, object], bool, str]

BENCHES: Dict[str, Bench] = {bench.name: bench for bench in runner.discover()}
FAKES: Dict[str, Callable[..., Chip]] = {
    "can_tx": FakeCanTx, "can_rx": FakeCanRx, "jtag": FakeJtag, "swd": FakeSwd,
    "script": Script, "stuck": Stuck, "noise": Noise,
}


# ---- the references ---------------------------------------------------------------------------------------------


def check_can_codec() -> List[str]:
    problems: List[str] = []
    # The CRC catalogue's check value for CRC-15/CAN: the nine ASCII bytes "123456789".
    digits = [bit for byte in b"123456789" for bit in codec.msb_bits(byte, 8)]
    if codec.crc15(digits) != 0x059E:
        problems.append("CRC-15/CAN of 123456789 is %04x, published 059e" % codec.crc15(digits))
    # A frame captured with a logic analyser from an MCP2515 (blog.qartis.com/can-bus): identifier 0x555, no data.
    captured = "0" + "10101010101" + "000" + "00100" + "110011101001100"
    sequence = codec.can_sequence(0x555, b"")
    if codec.crc15(codec.can_body(0x555, b"")) != 0b110011101001100:
        problems.append("the CRC of the captured frame is wrong")
    if "".join(map(str, codec.can_stuff(sequence))) != captured:
        problems.append("the captured frame does not come out bit for bit")
    # The published bound: 34 + 8n bits are stuffed, with at most floor((34 + 8n - 1) / 4) stuff bits, 24 for n = 8.
    worst = [0] * 5
    while len(worst) < 98:
        worst += [1 - worst[-1]] * 4
    if len(codec.can_stuff(worst[:98])) != 98 + 24:
        problems.append("the worst case takes %d stuff bits, not 24" % (len(codec.can_stuff(worst[:98])) - 98))
    rng = random.Random(1)
    for _ in range(3000):
        bits = [rng.random() < 0.8 for _ in range(rng.randrange(1, 120))]
        plain = [int(bit) for bit in bits]
        stuffed = codec.can_stuff(plain)
        text = "".join(map(str, stuffed))
        if codec.can_destuff(stuffed) != (plain, None) or "000000" in text or "111111" in text:
            problems.append("stuffing does not round-trip for %s" % plain)
            break
    if codec.can_destuff([0, 1, 1, 1, 1, 1, 1, 0])[1] != 6:
        problems.append("six equal bits are not a stuffing error")
    body = codec.can_body(0x123, b"\x01\x02")
    if codec.crc15(body + codec.msb_bits(codec.crc15(body), 15)) != 0:
        problems.append("the CRC of a frame with its CRC is not 0")
    if len(codec.can_sequence(0, bytes(8))) != 98 or len(codec.can_sequence(0, b"")) != 34:
        problems.append("a frame's stuffed part must be 34 + 8n bits long")
    return problems


def check_awkward_frames() -> List[str]:
    """The frames chosen for their stuff bits must have them, for every bench's seed."""
    problems: List[str] = []
    for bench in (CanTxHostCrc(), CanTx(), CanRx()):
        zero, one, header, joint, counted = awkward_frames(bench.seed)
        for frame, index, level in (
            (zero, 33 + 8 * len(zero.data), 1), (one, 33 + 8 * len(one.data), 0), (header, 20, 1),
            (joint, 18 + 8 * len(joint.data), None),
        ):
            got = stuffed_after(frame, index)
            if got is None or (level is not None and got != level):
                problems.append("%s: no stuff bit where one is wanted" % bench.name)
        sequence = codec.can_sequence(counted.identifier, counted.data)
        if codec.can_stuff(sequence) == forgetful_stuff(sequence):
            problems.append("%s: no run that starts with a stuff bit" % bench.name)
    if message(Frame(0x555, b"\x01")) != b"\x05\x55\x01\x01":
        problems.append("the host's form of a frame is wrong")
    if hostcrc_message(Frame(0x555, b""))[:2] != bytes([34, 0b01010101]):
        problems.append("the host's form of a bit sequence is wrong")
    return problems


def check_swd_codec() -> List[str]:
    problems: List[str] = []
    # The request bytes debug probes use, bit 0 first: DPIDR read, ABORT, CTRL/STAT and SELECT writes, CTRL/STAT and
    # RDBUFF reads, then MEM-AP CSW, TAR and DRW writes and CSW and DRW reads.
    known = [((0, 1, 0x0), 0xA5), ((0, 0, 0x0), 0x81), ((0, 0, 0x4), 0xA9), ((0, 0, 0x8), 0xB1), ((0, 1, 0x4), 0x8D),
             ((0, 1, 0xC), 0xBD), ((1, 0, 0x0), 0xA3), ((1, 0, 0x4), 0x8B), ((1, 0, 0xC), 0xBB), ((1, 1, 0x0), 0x87),
             ((1, 1, 0xC), 0x9F)]
    for fields, want in known:
        if codec.swd_request(*fields) != want:
            problems.append("request %s is %02x, published %02x" % (fields, codec.swd_request(*fields), want))
    # Arm IHI 0031C figure 5-3: the JTAG-to-SWD sequence as it appears on the wire.
    if codec.SWD_SELECT != [0, 1, 1, 1, 1, 0, 0, 1, 1, 1, 1, 0, 0, 1, 1, 1]:
        problems.append("the select sequence is not the specification's")
    for value, want in ((0, 0), (1, 1), (0xFFFFFFFF, 0), (0x80000000, 1), (0x2BA01477, 0), (0x0BB11477, 1)):
        if codec.parity(value) != want:
            problems.append("parity of %08x is not %d" % (value, want))
    return problems


def check_swd_target() -> List[str]:
    """The target, clocked by hand in the order of Arm's figures 4-1 to 4-3, the line read before each rising edge."""
    problems: List[str] = []

    def play(answer: Answer, request: int, data: List[int], reading: bool) -> Tuple[List[int], Target]:
        target = Target([answer], 6, connected=True)
        sim = Sim(Script(), b"", pull=0xFE)
        drive = [0, 0] + codec.lsb_bits(request, 8) + [None] * 4  # idle, request, turnaround, ACK
        drive += [None] * 34 if reading else [None] + data        # RDATA, parity and turnaround, or turnaround and WDATA
        drive += [0] * 8
        out = []
        before = None
        for level in drive:
            sim.set(0, 0)
            if level is not None:
                sim.set(1, level)
            elif before is not None:
                sim.release(1)  # the host lets go; from then on the target sets the line
            before = level
            for clock in (0, 1):
                sim.set(0, clock)
                for _ in range(20):
                    target(sim)
                    line = sim.tick()
                if not clock:
                    out.append(line >> 1 & 1)
        return out, target

    value = 0x6BA02477  # an odd number of 1s
    out, target = play(Answer(1, value), 0xA5, [], True)
    if out[11:14] != [1, 0, 0] or out[14:46] != codec.lsb_bits(value, 32) or out[46] != 1:
        problems.append("a read returns ACK %s, data %08x, parity %d" % (out[11:14], codec.from_lsb(out[14:46]), out[46]))
    if target.state != "idle" or target.transfers[0].idle != 8:
        problems.append("a read is not 46 clocks long")
    out, target = play(Answer(1), 0xA9, codec.lsb_bits(0x50000001, 32) + [1], False)
    transfer = target.transfers[0]
    if out[11:14] != [1, 0, 0] or transfer.data != 0x50000001 or transfer.parity != 1 or transfer.idle != 8:
        problems.append("a write is taken as %s" % vars(transfer))
    out, target = play(Answer(2), 0xBD, [], False)
    if out[11:14] != [0, 1, 0] or target.transfers[0].idle != 8:
        problems.append("a WAIT answer is %s, with %d idle clocks after it" % (out[11:14], target.transfers[0].idle))
    return problems


def check_tap() -> List[str]:
    """The controller's published properties, and the port against a scan worked out by hand."""
    problems: List[str] = []
    if len(codec.TAP) != 16:
        problems.append("the TAP controller has %d states" % len(codec.TAP))
    for start in codec.TAP:
        state = start
        for _ in range(5):
            state = codec.TAP[state][1]
        if state != "Test-Logic-Reset":
            problems.append("five clocks with TMS high from %s do not reset" % start)
    state = "Shift-DR"
    for _ in range(4):
        state = codec.TAP[state][1]
    if state == "Test-Logic-Reset":
        problems.append("four clocks with TMS high reset from Shift-DR")
    state, path = "Test-Logic-Reset", []
    for tms in (0, 1, 1, 0, 0, 1, 0, 1, 0, 1, 1, 0):
        state = codec.TAP[state][tms]
        path.append(state)
    if path != ["Run-Test/Idle", "Select-DR-Scan", "Select-IR-Scan", "Capture-IR", "Shift-IR", "Exit1-IR", "Pause-IR",
                "Exit2-IR", "Shift-IR", "Exit1-IR", "Update-IR", "Run-Test/Idle"]:
        problems.append("the IR column of the state diagram is wrong")
    # Reset, then load BYPASS (1111) into a four-bit IR that captures 0001, then pass 1,0,1,1 through BYPASS.
    tap = Tap(plain_device(0x4BA00477), "Pause-DR", 0)
    sim = Sim(Script(), b"", pull=0xFE)
    steps = [(1, 0)] * 5 + [(0, 0), (1, 0), (1, 0), (0, 0), (0, 0), (0, 1), (0, 1), (0, 1), (1, 1), (1, 0), (0, 0)]
    steps += [(1, 0), (0, 0), (0, 0), (0, 1), (0, 0), (0, 1), (1, 1), (1, 0), (0, 0)]
    out = []
    for tms, tdi in steps:
        for level in (0, 1):
            sim.set(0, level)
            if not level:
                sim.set(1, tms)
                sim.set(2, tdi)
            for _ in range(10):
                tap(sim)
                line = sim.tick()
        out.append(line >> 3 & 1)
    if out[10:14] != [1, 0, 0, 0]:
        problems.append("the IR scan returns %s, not the captured 0001" % out[10:14])
    if out[19:23] != [0, 1, 0, 1]:
        problems.append("BYPASS returns %s, not a 0 and then TDI one clock late" % out[19:23])
    if [event[0] for event in tap.log[-3:]] != ["reset", "ir", "dr"] or tap.state != "Run-Test/Idle":
        problems.append("the port logged %s" % tap.log)
    if scan_reply(plain_device(1), Scan(15, 9, 0b110100101)) != pack_lsb([0, 1, 0, 1, 0, 0, 1, 0, 1]):
        problems.append("the expected reply of a BYPASS scan is wrong")
    return problems


def check_limits() -> List[str]:
    """The clock and data rules, one cycle inside and one cycle outside each limit the sheet gives."""
    problems: List[str] = []
    for move, fine in ((-6, True), (-5, False), (0, False), (6, False), (7, True)):  # the cycle of a change, from the edge
        wave = [0 if cycle < 50 + move else 2 for cycle in range(100)]
        if (not check_stable(wave, 1, "data", "clock", [50])) != fine:
            problems.append("data that changes %d cycles from the edge is judged wrongly" % move)
    for high, low, fine in ((24, 30, True), (23, 31, False), (36, 24, True), (37, 24, False), (30, 23, False), (30, 24, True),
                            (29, 24, False), (30, 36, True), (30, 37, False)):
        wave = ([0] * 40 + ([1] * high + [0] * low) * 8)
        if (not check_clock(wave, 0, "clock")) != fine:
            problems.append("a clock %d cycles high and %d low is judged wrongly" % (high, low))
    # With a delay of 0 or 6, the device's new level first shows that many cycles after the edge.
    for delay in (0, 6):
        tap = Tap(plain_device(0x4BA00476), "Capture-DR", delay)  # an IDCODE whose bit 0 is a 0, to see TDO fall
        sim = Sim(Script(), b"", pull=0xFE)
        sim.set(1, 0)
        for level in (0, 1, 0):
            sim.set(0, level)
            for _ in range(30):
                tap(sim)
                sim.tick()
        shown = next((cycle for cycle in range(60, 90) if not sim.wave[cycle] & 8), -1) - 60
        if shown != delay:
            problems.append("TDO with a delay of %d changes %d cycles after the falling edge" % (delay, shown))
        target = Target([Answer(1)], delay, connected=True)
        sim = Sim(Script(), b"", pull=0xFE)
        for clock, bit in enumerate(codec.lsb_bits(0xA5, 8) + [0, 0]):  # the ACK is 1, 0, 0: SWDIO falls after edge 10
            sim.set(0, 0)
            if clock < 8:
                sim.set(1, bit)
            elif clock == 8:
                sim.release(1)
            for level in (0, 1):
                sim.set(0, level)
                for _ in range(30):
                    target(sim)
                    sim.tick()
        shown = next((cycle for cycle in range(570, 600) if not sim.wave[cycle] & 2), -1) - 570
        if shown != delay:
            problems.append("SWDIO with a delay of %d changes %d cycles after the rising edge" % (delay, shown))
    return problems


def check_golden_model() -> List[str]:
    """Every scenario must reject the golden model with an empty program and with the project's UART example."""
    from bakeoff.cand_table.chip import TableChip
    from bakeoff.cand_table.compiler import compile_file
    from sealed import REPO

    images = {"an empty program": bytes([1]) + bytes(16) + b"\x01\x00" + bytes(8)}
    for name in ("uart_8e1_tx", "uart_8e1_rx"):
        images[name] = compile_file(REPO / "docs" / "examples" / (name + ".fsm")).image
    return ["%s passes with %s" % (name, label) for name, bench in BENCHES.items() for label, image in images.items()
            if bench.run(TableChip, image).passed]


def check_runner() -> List[str]:
    """run.py on a folder with no image, broken images, a do-nothing image and the project's own UART example."""
    problems: List[str] = []
    names = [bench.name for bench in runner.discover()]
    sheet = (Path(__file__).resolve().parent / "SCENARIOS.md").read_text(encoding="utf-8")
    listed = [line.split("`")[1] for line in sheet.splitlines() if line.startswith("### `")]
    if listed != names:
        problems.append("SCENARIOS.md lists %s, the benches are %s" % (listed, names))
    nothing = bytes([1]) + bytes(16) + b"\x01\x00" + bytes(8)
    from bakeoff.cand_table.compiler import compile_file
    from sealed import REPO

    uart = compile_file(REPO / "docs" / "examples" / "uart_8e1_tx.fsm").image
    images = [nothing, uart, nothing[:-1], nothing + b"\x00", b"", bytes([5]) + nothing[1:], b"\x00\x01\x00" + bytes(8)]
    wanted = ["fail", "fail", "invalid", "invalid", "invalid", "invalid", "invalid"]
    with tempfile.TemporaryDirectory() as folder:
        for name, image in zip(names, images):
            (Path(folder) / (name + ".bin")).write_bytes(image)
        result = Path(folder) / "result.json"
        with open(os.devnull, "w") as quiet:
            code = runner.judge(Path(folder), result, quiet)
        report = json.loads(result.read_text())
    got = [row["status"] for row in report["scenarios"]]
    if got != wanted + ["missing"] * (len(names) - len(wanted)):
        problems.append("statuses are %s" % got)
    if report["passed"] != 0 or report["total"] != len(names) or code != 1:
        problems.append("the summary is %d of %d, exit status %d" % (report["passed"], report["total"], code))
    if set(report["benches"]) != {"run.py"} | {"sealed/%s.py" % name for name in (
            "__init__", "can", "codec", "common", "fakes", "jtag", "swd")}:
        problems.append("the report does not record every bench file")
    if any(row["status"] != "pass" and not row["reason"] for row in report["scenarios"]):
        problems.append("a failure without a reason")
    return problems


CHECKS: List[Tuple[str, Callable[[], List[str]]]] = [
    ("CAN: CRC-15, stuffing and frame layout match the published vectors", check_can_codec),
    ("CAN: the awkward frames have their stuff bits where they should", check_awkward_frames),
    ("SWD: requests, parity and the select sequence match the published ones", check_swd_codec),
    ("SWD: the target answers clock by clock as Arm's figures show", check_swd_target),
    ("JTAG: the TAP controller and port behave as IEEE 1149.1 describes", check_tap),
    ("the clock, data and delay limits lie where the sheet puts them", check_limits),
    ("run.py reads images, refuses broken ones and passes none of the wrong ones", check_runner),
    ("every scenario rejects the golden model with an empty or unrelated program", check_golden_model),
]


# ---- the cases --------------------------------------------------------------------------------------------------


def can_cases() -> List[Case]:
    cases: List[Case] = []

    def send(bench: str, label: str, passes: bool, text: str = "", **options: object) -> None:
        if bench == "can_tx_hostcrc":
            options["host_crc"] = True
        cases.append(("%s %s %s" % (bench, "passes" if passes else "fails", label), bench, "can_tx", options, passes, text))

    for bench in ("can_tx_hostcrc", "can_tx"):
        send(bench, "a correct sender", True)
        send(bench, "a sender that reads the ACK slot at 45 cycles", True, sample=45)
        send(bench, "a sender that reads the ACK slot at 115 cycles", True, sample=115)
        send(bench, "a sender that waits longer between frames", True, gap=14)
        send(bench, "a sender with one edge 3 cycles late", True, late_edge=3)
        send(bench, "no stuffing", False, "bit", stuff="none")
        send(bench, "a stuff bit after six equal bits", False, "bit", stuff="six")
        send(bench, "a stuff bit left out of the next run", False, "bit", stuff="forgetful")
        send(bench, "a stuff bit of the wrong level", False, "bit", stuff="wrong_level")
        send(bench, "no stuff bit after the last CRC bit", False, "bit", stuff="not_last")
        send(bench, "a missing ACK reported as an ACK", False, "channel 2", always_acked=True)
        send(bench, "an ACK reported as missing", False, "channel 2", never_acked=True)
        send(bench, "an ACK read in the CRC delimiter's place", False, "channel 2", sample=6)
        send(bench, "an ACK read in the ACK delimiter's place", False, "channel 2", sample=175)
        send(bench, "a sender that acknowledges itself", False, "bit", drives_ack=True)
        send(bench, "an intermission of one bit", False, "recessive bits after the CRC", gap=9)
        send(bench, "a retransmission after a missing ACK", False, "frame", retransmit=True)
        send(bench, "an error flag after a missing ACK", False, "frame", error_flag=True)
        send(bench, "every frame sent twice", False, "frame", double=True)
        send(bench, "one edge 6 cycles late", False, "whole number", late_edge=6)
        send(bench, "a bit time of 122 cycles", False, "whole number", bit=122)
        send(bench, "250 kbit/s", False, "frame 0", bit=240)
        send(bench, "a sender without a status", False, "channel 2", silent=True)
        send(bench, "inverted levels", False, "", inverted=True)
        send(bench, "a chip that drives CAN_RX", False, "CAN_RX", drive_rx=True)
        send(bench, "the wrong level for 1 cycle beside an edge", False, "whole number", blip=1)
        send(bench, "the wrong level for 3 cycles beside an edge", False, "whole number", blip=3)
        send(bench, "one dominant cycle in the end of frame", False, "whole number", tail_blip=True)
    send("can_tx_hostcrc", "a sequence one bit short", False, "bit", drop_last_bit=True)
    send("can_tx", "a wrong CRC bit", False, "CRC", crc_flip=True)
    send("can_tx", "a CRC that starts from all ones", False, "CRC", crc_init=True)
    send("can_tx", "data bytes least significant bit first", False, "data byte", lsb_data=True)
    send("can_tx", "a recessive RTR bit", False, "RTR", rtr=True)
    send("can_tx", "a DLC one too large", False, "DLC", dlc_plus=True)

    def listen(label: str, passes: bool, text: str = "", **options: object) -> None:
        cases.append(("can_rx %s %s" % ("passes" if passes else "fails", label), "can_rx", "can_rx", options, passes, text))

    listen("a correct receiver", True)
    listen("a receiver that samples at 60 cycles", True, sample=60)
    listen("a receiver that samples at 100 cycles", True, sample=100)
    listen("an ACK 25 cycles late", True, ack_late=25, ack_length=105)
    listen("a receiver that only synchronises on SOF", False, "0.5%", resync=False)
    listen("no ACK", False, "no proper ACK", no_ack=True)
    listen("an ACK for a bad CRC", False, "outside the ACK slot", ack_bad=True)
    listen("an ACK in the CRC delimiter", False, "no proper ACK", ack_early_slot=True)
    listen("an ACK half a bit late", False, "no proper ACK", ack_late=60)
    listen("an ACK half a bit long", False, "no proper ACK", ack_length=60)
    listen("an ACK two bits long", False, "no proper ACK", ack_length=240)
    listen("no destuffing", False, "", no_destuff=True)
    listen("a stuff bit left out of the next run", False, "", forgetful=True)
    listen("a stuff bit after the last CRC bit taken for the delimiter", False, "", trailing_stuff=False)
    listen("a CRC that is not checked", False, "channel 2", ignore_crc=True)
    listen("no status", False, "channel 2", skip_status=True)
    listen("a report without the DLC", False, "channel 1", short_header=True)
    listen("data bytes least significant bit first", False, "channel 1", lsb_data=True)
    listen("a bad frame's bytes held back", False, "channel 1", drop_bad=True)
    listen("an error flag after a bad CRC", False, "", error_flag=True)
    listen("a receiver at 250 kbit/s", False, "", bit=240, sample=168)
    listen("a receiver 3% slow with no resynchronisation", False, "", bit=123.6, resync=False)
    return cases


def jtag_cases() -> List[Case]:
    cases: List[Case] = []

    def add(bench: str, label: str, passes: bool, text: str = "", **options: object) -> None:
        if bench == "jtag_idcode":
            options["idcode"] = True
        cases.append(("%s %s %s" % (bench, "passes" if passes else "fails", label), bench, "jtag", options, passes, text))

    for bench in ("jtag_idcode", "jtag_scan"):
        add(bench, "a correct controller", True)
        add(bench, "a period of 54 cycles", True, half=27)
        add(bench, "a period of 66 cycles", True, half=33)
        add(bench, "pauses of 200 cycles at every eighth clock", True, byte_gap=200)
        add(bench, "a clock that goes on in Run-Test/Idle", True, free_run=True)
        add(bench, "TDO read 25 cycles after the rising edge", True, sample=25)
        add(bench, "eight clocks of reset", True, resets=8)
        add(bench, "a pause half way through the scan", True, pause=True)
        add(bench, "four clocks of reset", False, "", resets=4)
        add(bench, "one shift clock too many", False, "DR scan", shift_extra=1)
        add(bench, "one shift clock too few", False, "DR scan", shift_extra=-1)
        add(bench, "TDO read at the falling edge", False, "channel 1", low_sample=3)
        add(bench, "TDO read before the falling edge", False, "channel 1", low_sample=1)
        add(bench, "reply bits in the wrong order", False, "channel 1", msb=True)
        add(bench, "reply bytes in the wrong order", False, "channel 1", big_endian=True)
        add(bench, "TMS changing with the rising edge", False, "", on_rise=True)
        add(bench, "a period of 50 cycles", False, "TCK", half=25)
        add(bench, "a period of 80 cycles", False, "TCK periods", half=40, duty=30)
        add(bench, "TCK high for 40 cycles of 60", False, "TCK is high", duty=40)
        add(bench, "TCK high for 15 cycles of 60", False, "TCK is high", duty=15)
        add(bench, "TCK resting high", False, "TCK is high", idle_high=True)
        add(bench, "a scan left in Update-DR", False, "", stay=True)
        add(bench, "a scan left in Exit1-DR", False, "", end_exit=True)
        add(bench, "a chip that drives TDO", False, "TDO", drive_tdo=True)
        add(bench, "an extra byte of reply", False, "channel 1", extra_byte=True)
        add(bench, "an unasked status byte", False, "channel 2", status=True)
        add(bench, "a chip that answers one command", False, "reply to command 1", one_command=True)
    add("jtag_idcode", "TDI held high", True, tdi=1)
    add("jtag_scan", "no IR scan", False, "IR scan", no_ir=True)
    add("jtag_scan", "an IR scan one bit short", False, "IR scan", ir_short=True)
    add("jtag_scan", "an IR scan of at least three bits", False, "IR scan of 2 bits", ir_least=3)
    add("jtag_scan", "a path from Update-IR straight to Select-DR-Scan", True, direct=True)
    add("jtag_scan", "unused reply bits set", False, "channel 1", dirty_pad=True)
    add("jtag_scan", "a reset before every command", False, "Test-Logic-Reset", reset_each=True)
    add("jtag_scan", "TDI most significant bit first", False, "DR scan", tdi_msb=True)
    add("jtag_scan", "the DR scan before the IR scan", False, "TAP event", swap=True)
    return cases


def swd_cases() -> List[Case]:
    cases: List[Case] = []
    modes = {"swd_dpidr": "dpidr", "swd_write_hostparity": "hostparity", "swd_write": "write", "swd_read": "read"}

    def add(bench: str, label: str, passes: bool, text: str = "", **options: object) -> None:
        options["mode"] = modes[bench]
        cases.append(("%s %s %s" % (bench, "passes" if passes else "fails", label), bench, "swd", options, passes, text))

    for bench in modes:
        writes = bench.startswith("swd_write")
        add(bench, "a correct host", True)
        add(bench, "a period of 54 cycles", True, half=27)
        add(bench, "a period of 66 cycles", True, half=33)
        add(bench, "pauses of 200 cycles at every eighth clock", True, byte_gap=200)
        add(bench, "SWDIO read in the middle of the low phase", True, low_sample=15)
        add(bench, "twenty idle clocks", True, idle=20)
        add(bench, "a clock that goes on with idle clocks", True, free_run=True)
        add(bench, "no turnaround before the ACK", False, "", turn=0)
        add(bench, "two turnaround clocks before the ACK", False, "", turn=2)
        add(bench, "a host that drives through the turnaround", False, "SWDIO", hog=True)
        add(bench, "a host that drives in the last turnaround", False, "drives SWDIO", grab=True)
        add(bench, "SWDIO read 10 cycles after the rising edge", False, "", sample=10)
        add(bench, "a wrong request parity bit", False, "parity", bad_request_parity=True)
        add(bench, "a park bit of 0", False, "park", park=0)
        add(bench, "a stop bit of 1", False, "", stop=1)
        add(bench, "seven idle clocks", False, "idle clocks", idle=7)
        add(bench, "no idle clocks", False, "", idle=0)
        add(bench, "SWDIO high while idle", False, "", idle_high=True)
        add(bench, "an ACK read most significant bit first", False, "channel 2", ack_msb=True)
        add(bench, "a status that always says OK", False, "channel 2", always_ok=True)
        add(bench, "SWDIO changing with the rising edge", False, "", on_rise=True)
        add(bench, "a period of 50 cycles", False, "SWCLK", half=25)
        add(bench, "a period of 80 cycles", False, "SWCLK periods", half=40, duty=30)
        add(bench, "SWCLK high for 40 cycles of 60", False, "SWCLK is high", duty=40)
        if writes:
            add(bench, "a wrong data parity bit", False, "parity bit of WDATA", bad_data_parity=True)
            add(bench, "a write with no turnaround after the ACK", False, "", turn_back=0)
            add(bench, "a write with two turnaround clocks after the ACK", False, "", turn_back=2)
        else:
            add(bench, "RDATA parity that is not checked", False, "channel 2", no_parity_check=True)
            add(bench, "every read reported as a parity error", False, "channel 2", always_bad_parity=True)
            add(bench, "reply bytes in the wrong order", False, "channel 1", big_endian=True)
            add(bench, "no turnaround after the data", False, "", turn_back=0)
            add(bench, "zeros pushed for an answer without data", False, "channel 1", push_on_error=True)
        add(bench, "data bits in the wrong order", False, "", msb=True)
        add(bench, "31 data bits", False, "", short=1)
        if bench != "swd_dpidr":
            add(bench, "a data phase after WAIT or FAULT", False, "", ignore_ack=True)
            add(bench, "a host that retries by itself on WAIT", False, "", retry=True)
            add(bench, "A[2] and A[3] swapped", False, "request", swap_address=True)
    add("swd_dpidr", "sixty clocks in each line reset", True, ones=60)
    add("swd_dpidr", "ten idle clocks after the line reset", True, reset_idle=10)
    add("swd_dpidr", "49 clocks in each line reset", False, "request 0", ones=49)
    add("swd_dpidr", "47 clocks in the second line reset", False, "request 0", ones_after=47)
    add("swd_dpidr", "no select sequence", False, "request 0", no_switch=True)
    add("swd_dpidr", "the select sequence most significant bit first", False, "request 0", select=0x79E7)
    add("swd_dpidr", "the SWD-to-JTAG sequence", False, "request 0", select=0xE73C)
    add("swd_dpidr", "one idle clock after the line reset", False, "request 0", reset_idle=1)
    return cases


def trivial_cases() -> List[Case]:
    cases: List[Case] = []
    for name in BENCHES:
        cases += [
            ("%s fails a chip that does nothing" % name, name, "script", {}, False, ""),
            ("%s fails a chip that holds every pin low" % name, name, "stuck", {"level": 0}, False, ""),
            ("%s fails a chip that holds every pin high" % name, name, "stuck", {"level": 1}, False, ""),
            ("%s fails a chip that drives noise" % name, name, "noise", {}, False, ""),
        ]
    return cases


def run_case(case: Case) -> Tuple[bool, str]:
    _, bench, fake, options, passes, text = case
    result = BENCHES[bench].run(lambda: FAKES[fake](**options), b"")
    if passes:
        return result.passed and not result.detail, result.detail
    return not result.passed and bool(result.detail) and text in result.detail, result.detail or "it passed"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--jobs", type=int, default=os.cpu_count() or 1)
    parser.add_argument("--only", help="run only the cases whose label contains this text")
    parser.add_argument("--reasons", action="store_true", help="print why each faulty fake fails")
    args = parser.parse_args()

    failures = 0
    total = 0

    def report(label: str, ok: bool, detail: str) -> None:
        nonlocal failures, total
        total += 1
        failures += not ok
        print("%s  %s%s" % ("ok  " if ok else "FAIL", label, "  (%s)" % detail if detail and (not ok or args.reasons) else ""))

    for label, check in CHECKS:
        if not args.only or args.only in label:
            found = check()
            report(label, not found, "; ".join(found[:3]))
    cases = [case for case in can_cases() + jtag_cases() + swd_cases() + trivial_cases()
             if not args.only or args.only in case[0]]
    if args.jobs > 1:
        with concurrent.futures.ProcessPoolExecutor(args.jobs) as pool:
            results = list(pool.map(run_case, cases))
    else:
        results = [run_case(case) for case in cases]
    for case, (ok, detail) in zip(cases, results):
        report(case[0], ok, detail)
    print("\n%d checks, %d failed" % (total, failures))
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
